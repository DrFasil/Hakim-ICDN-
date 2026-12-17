from fastapi import FastAPI, HTTPException, Header
from typing import Optional
from pydantic import BaseModel, Field
from dotenv import load_dotenv
import os, random, string, json
from datetime import datetime, timedelta, timezone
import psycopg2

load_dotenv()
app = FastAPI(title="Hakim Shared Services", version="0.2.0")

# ---------- helpers ----------

def get_db():
    return psycopg2.connect(os.getenv("DATABASE_URL"))

def generate_code():
    return f"{random.randint(0, 999999):06d}"

def generate_hakim_id():
    return "HKM-" + "".join(random.choices(string.digits, k=8))

def levenshtein(a: str, b: str) -> int:
    a, b = a.lower(), b.lower()
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]

def log_access(cur, patient_id, action, actor_role=None, provider_id=None,
               resource_type=None, resource_id=None):
    cur.execute(
        """INSERT INTO access_log
           (patient_id, actor_role, provider_id, action, resource_type, resource_id)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (patient_id, actor_role, provider_id, action, resource_type, resource_id)
    )

# ---------- health ----------

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.get("/health/db")
def health_db():
    try:
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM patients;")
        count = cur.fetchone()[0]
        cur.close(); conn.close()
        return {"status": "ok", "patients_count": count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---------- PAT-01: register patient ----------

class RegisterStart(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    sex: str = Field(pattern="^(Male|Female|Other)$")
    date_of_birth: Optional[str] = None
    age_years: Optional[int] = Field(default=None, ge=0, le=130)
    phone: str = Field(min_length=5, max_length=20)
    preferred_language: str = Field(pattern="^(English|Amharic|Afan Oromo)$")

    
class RegisterVerify(BaseModel):
    otp_id: int
    code: str = Field(min_length=6, max_length=6)

@app.post("/patients/register/start")
def register_start(body: RegisterStart):
    # validate DOB
    if body.date_of_birth:
        try:
            dob = datetime.strptime(body.date_of_birth, "%Y-%m-%d").date()
            if dob > datetime.now().date():
                raise HTTPException(status_code=422, detail="Date of birth is in the future")
        except ValueError:
            raise HTTPException(status_code=422, detail="Invalid date format. Use YYYY-MM-DD")
    if not body.date_of_birth and body.age_years is None:
        raise HTTPException(status_code=422, detail="Either date_of_birth or age_years is required")

    conn = get_db(); cur = conn.cursor()
    try:
        code = generate_code()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
        payload = json.dumps(body.model_dump())
        cur.execute(
            """INSERT INTO otp_codes (phone, code, purpose, payload, expires_at)
               VALUES (%s, %s, 'patient_registration', %s, %s) RETURNING id""",
            (body.phone, code, payload, expires_at)
        )
        otp_id = cur.fetchone()[0]
        conn.commit()
        return {"otp_id": otp_id, "message": "OTP sent", "_dev_code": code}
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()

@app.post("/patients/register/verify")
def register_verify(body: RegisterVerify):
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute(
            """SELECT id, phone, code, purpose, payload, expires_at, used, attempts
               FROM otp_codes WHERE id = %s""",
            (body.otp_id,)
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="OTP not found")
        otp_id, phone, code, purpose, payload, expires_at, used, attempts = row

        if purpose != "patient_registration":
            raise HTTPException(status_code=400, detail="Wrong OTP purpose")
        if used:
            raise HTTPException(status_code=400, detail="OTP already used")
        if attempts >= 5:
            raise HTTPException(status_code=429, detail="Too many attempts. Try again in 30 minutes.")
        if expires_at < datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="OTP expired")
        if body.code != code:
            cur.execute("UPDATE otp_codes SET attempts = attempts + 1 WHERE id = %s", (otp_id,))
            conn.commit()
            raise HTTPException(status_code=401, detail="Wrong code")

        # mark used
        cur.execute("UPDATE otp_codes SET used = TRUE WHERE id = %s", (otp_id,))

        # payload is a dict (psycopg2 auto-decodes JSONB)
        data = payload
        name = data["full_name"]
        sex = data["sex"]
        dob = data.get("date_of_birth")
        age = data.get("age_years")
        lang = data["preferred_language"]

        # exact match: same sex + DOB + phone + name
        existing = None
        if dob:
            cur.execute(
                """SELECT id, hakim_id FROM patients
                   WHERE LOWER(full_name) = LOWER(%s) AND sex = %s
                     AND date_of_birth = %s AND phone = %s
                   LIMIT 1""",
                (name, sex, dob, phone)
            )
            existing = cur.fetchone()

        if existing:
            conn.commit()
            return {"hakim_id": existing[1], "existing": True,
                    "message": "Existing Hakim ID returned"}

        hakim_id = generate_hakim_id()
        cur.execute(
            """INSERT INTO patients
               (hakim_id, full_name, sex, date_of_birth, age_years, phone, preferred_language)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (hakim_id, name, sex, dob, age, phone, lang)
        )
        patient_id = cur.fetchone()[0]
        conn.commit()
        return {
            "hakim_id": hakim_id,
            "patient_id": patient_id,
            "existing": False,
            "qr": f"hakim://patient/{hakim_id}"
        }
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()

# ---------- PAT-01: search + get ----------

@app.get("/patients")
def search_patients(q: str, x_actor_role: str = Header(default="system")):
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute(
            """SELECT id, hakim_id, full_name, sex, date_of_birth, age_years, phone
               FROM patients
               WHERE phone = %s OR LOWER(full_name) LIKE LOWER(%s)
               LIMIT 20""",
            (q, f"%{q}%")
        )
        rows = cur.fetchall()
        return {"count": len(rows), "results": [
            {"id": r[0], "hakim_id": r[1], "full_name": r[2], "sex": r[3],
             "date_of_birth": str(r[4]) if r[4] else None,
             "age_years": r[5], "phone": r[6]}
            for r in rows
        ]}
    finally:
        cur.close(); conn.close()

@app.get("/patients/{hakim_id}")
def get_patient(hakim_id: str, x_actor_role: str = Header(default="system")):
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute(
            """SELECT id, hakim_id, full_name, sex, date_of_birth, age_years,
                      phone, preferred_language, created_at
               FROM patients WHERE hakim_id = %s""",
            (hakim_id,)
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Patient not found")
        log_access(cur, row[0], "view", actor_role=x_actor_role,
                   resource_type="patient", resource_id=row[0])
        conn.commit()
        return {
            "id": row[0], "hakim_id": row[1], "full_name": row[2],
            "sex": row[3], "date_of_birth": str(row[4]) if row[4] else None,
            "age_years": row[5], "phone": row[6], "preferred_language": row[7],
            "created_at": str(row[8])
        }
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()

# ---------- PAT-06: duplicate matching ----------

@app.get("/duplicates/check")
def check_duplicates(full_name: str, sex: str, date_of_birth: str, phone: str):
    conn = get_db(); cur = conn.cursor()
    try:
        dob = datetime.strptime(date_of_birth, "%Y-%m-%d").date()
        cur.execute(
            """SELECT id, hakim_id, full_name, sex, date_of_birth, phone
               FROM patients WHERE sex = %s AND EXTRACT(YEAR FROM date_of_birth) = %s""",
            (sex, dob.year)
        )
        candidates = cur.fetchall()
        possible = []
        for c in candidates:
            dist = levenshtein(full_name, c[2])
            if dist <= 2:
                possible.append({
                    "id": c[0], "hakim_id": c[1], "full_name": c[2],
                    "sex": c[3], "date_of_birth": str(c[4]), "phone": c[5],
                    "name_distance": dist,
                    "exact": (c[2].lower() == full_name.lower()
                              and str(c[4]) == date_of_birth
                              and c[5] == phone)
                })
        return {"candidates": possible}
    finally:
        cur.close(); conn.close()