from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.security import APIKeyHeader
from fastapi.responses import HTMLResponse
from typing import Optional, List
from pydantic import BaseModel, Field
from dotenv import load_dotenv
import os, random, string, json
from datetime import datetime, timedelta, timezone
import psycopg2

load_dotenv()

API_KEY = os.getenv("API_KEY")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def require_api_key(x_api_key: str = Depends(api_key_header)):
    if not API_KEY:
        raise HTTPException(status_code=500, detail="Server API_KEY not configured")
    if not x_api_key or x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header")

app = FastAPI(
    title="Hakim Shared Services",
    version="0.3.0",
    dependencies=[Depends(require_api_key)],
)

@app.get("/", response_class=HTMLResponse)
def root():
    return """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Hakim Shared Services</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
           background: #070B0C; color: #FDFBF7; margin: 0; padding: 40px 20px;
           display: flex; justify-content: center; }
    .card { max-width: 640px; background: #0D1315; border: 1px solid #D9AA5A;
            border-radius: 20px; padding: 36px; box-shadow: 0 20px 60px rgba(0,0,0,.4); }
    h1 { margin: 0 0 6px; color: #F6DF9F; font-size: 26px; letter-spacing: .02em; }
    .sub { color: #EBC67A; font-size: 12px; letter-spacing: .15em;
           text-transform: uppercase; margin-bottom: 24px; }
    p { color: #b8b8b8; line-height: 1.6; font-size: 14px; }
    .links { display: grid; gap: 10px; margin-top: 24px; }
    a { display: block; padding: 14px 18px; background: rgba(217,170,90,.08);
        border: 1px solid rgba(217,170,90,.3); border-radius: 12px;
        color: #F6DF9F; text-decoration: none; font-weight: 600;
        font-size: 14px; transition: all .2s; }
    a:hover { background: rgba(217,170,90,.18); border-color: #D9AA5A; }
    a span { display: block; font-size: 11px; color: #888; font-weight: 400;
             margin-top: 3px; }
    .footer { margin-top: 24px; padding-top: 20px;
              border-top: 1px solid rgba(217,170,90,.2);
              color: #666; font-size: 11px; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Hakim Shared Services</h1>
    <div class="sub">Sprint 1 · HMG-side API</div>
    <p>Identity, provider approval, consent, and audit services for the Hakim ICDN
       platform. Medrafa's clinical services (OPD, LAB) call these over REST.</p>
    <div class="links">
      <a href="/docs">Swagger UI — interactive API docs
        <span>Try every endpoint from the browser</span></a>
      <a href="/openapi.json">OpenAPI 3.1 spec
        <span>Machine-readable specification for Medrafa's integration</span></a>
      <a href="/health">Health check
        <span>Is the service up?</span></a>
      <a href="/health/db">Database health
        <span>Neon Postgres connectivity + patient count</span></a>
    </div>
    <div class="footer">
      Hakim Medical Group PLC · Sprint 1 (Dec 2026) · Built with FastAPI + Neon Postgres
    </div>
  </div>
</body>
</html>
"""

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

def send_otp_sms(phone: str, code: str, language: str) -> dict:
    """
    Single entry point for SMS delivery (TEC-02).
    
    MOCK — returns the code in the response for testing.
    When Medrafa's SMS service (HKM-41) is ready, replace the body of
    this function with an HTTP call to their API. No other code changes needed.
    """
    return {
        "_dev_code": code,
        "_dev_sms": f"Would send to {phone} ({language})"
    }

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

@app.post("/patients/register/start", tags=["PAT-01"])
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
        sms = send_otp_sms(body.phone, code, body.preferred_language)
        return {"otp_id": otp_id, "message": "OTP sent", **sms}
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()

@app.post("/patients/register/verify", tags=["PAT-01"])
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

@app.get("/patients", tags=["PAT-01"])
def search_patients(q: str, x_actor_role: Optional[str] = Header(default=None)):
    if x_actor_role is None:
        raise HTTPException(status_code=403, detail="X-Actor-Role header required")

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

@app.get("/patients/{hakim_id}", tags=["PAT-01"])
def get_patient(
    hakim_id: str,
    x_actor_role: Optional[str] = Header(default=None),
    x_provider_id: Optional[int] = Header(default=None),
):
    if x_actor_role is None:
        raise HTTPException(status_code=403, detail="X-Actor-Role header required")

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

        patient_id = row[0]

        # TEC-03: provider roles must have consent
        provider_roles = {"doctor", "nurse", "receptionist", "lab_technologist"}
        if x_actor_role in provider_roles:
            if x_provider_id is None:
                raise HTTPException(status_code=400, detail="X-Provider-Id header required for provider roles")
            cur.execute(
                """SELECT id, approved_by_code FROM provider_approvals
                   WHERE patient_id = %s AND provider_id = %s AND withdrawn_at IS NULL""",
                (patient_id, x_provider_id)
            )
            approval = cur.fetchone()
            if not approval:
                raise HTTPException(status_code=403, detail="Provider does not have access to this patient")

        log_access(cur, patient_id, "view", actor_role=x_actor_role,
                   provider_id=x_provider_id,
                   resource_type="patient", resource_id=patient_id)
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

@app.get("/duplicates/check", tags=["PAT-06"])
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


# ============================================================
# PRV-01 + PRV-02: provider registration and approval
# ============================================================

class ProviderRegister(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(pattern="^(Clinic|Hospital|Laboratory)$")
    owner_name: str = Field(min_length=1, max_length=200)
    region: str = Field(min_length=1, max_length=100)
    town: str = Field(min_length=1, max_length=100)
    address: Optional[str] = None
    phone: str = Field(min_length=5, max_length=20)
    email: Optional[str] = None
    licence_number: str = Field(min_length=1, max_length=100)
    licence_expiry: str  # YYYY-MM-DD
    services: List[str] = []

class ProviderReject(BaseModel):
    reason: str = Field(min_length=1)

@app.post("/providers/register", tags=["PRV-01,PRV-02"])
def provider_register(body: ProviderRegister):
    # validate licence expiry
    try:
        expiry = datetime.strptime(body.licence_expiry, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid licence_expiry. Use YYYY-MM-DD")
    if expiry < datetime.now().date():
        raise HTTPException(status_code=422, detail="Licence has expired")

    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM providers WHERE licence_number = %s", (body.licence_number,))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="This licence is already registered. Contact HMG.")

        ref = "PRV-" + str(datetime.now().year) + "-" + f"{random.randint(0, 999999):06d}"
        cur.execute(
            """INSERT INTO providers
               (name, type, owner_name, region, town, address, phone, email,
                licence_number, licence_expiry, services, reference_number)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s) RETURNING id""",
            (body.name, body.type, body.owner_name, body.region, body.town,
             body.address, body.phone, body.email, body.licence_number,
             expiry, json.dumps(body.services), ref)
        )
        provider_id = cur.fetchone()[0]
        conn.commit()
        return {
            "provider_id": provider_id,
            "reference_number": ref,
            "status": "Submitted",
            "message": "Waiting for approval",
            "_dev_sms": f"Reference {ref} — submitted to HMG."
        }
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()


@app.get("/providers", tags=["PRV-01,PRV-02"])
def list_providers(status: Optional[str] = None, x_actor_role: Optional[str] = Header(default=None)):
    conn = get_db(); cur = conn.cursor()
    try:
        if status:
            cur.execute(
                """SELECT id, name, type, town, licence_number, licence_expiry,
                          status, reference_number, submitted_at
                   FROM providers WHERE status = %s ORDER BY submitted_at ASC""",
                (status,)
            )
        else:
            cur.execute(
                """SELECT id, name, type, town, licence_number, licence_expiry,
                          status, reference_number, submitted_at
                   FROM providers ORDER BY submitted_at ASC"""
            )
        rows = cur.fetchall()
        return {"count": len(rows), "results": [
            {"id": r[0], "name": r[1], "type": r[2], "town": r[3],
             "licence_number": r[4], "licence_expiry": str(r[5]),
             "status": r[6], "reference_number": r[7], "submitted_at": str(r[8])}
            for r in rows
        ]}
    finally:
        cur.close(); conn.close()


@app.get("/providers/{provider_id}", tags=["PRV-01,PRV-02"])
def get_provider(provider_id: int, x_actor_role: Optional[str] = Header(default=None)):
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute(
            """SELECT id, name, type, owner_name, region, town, address, phone, email,
                      licence_number, licence_expiry, services, status, reference_number,
                      submitted_at, approved_by, approved_at, rejection_reason
               FROM providers WHERE id = %s""",
            (provider_id,)
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Provider not found")
        return {
            "id": row[0], "name": row[1], "type": row[2], "owner_name": row[3],
            "region": row[4], "town": row[5], "address": row[6], "phone": row[7],
            "email": row[8], "licence_number": row[9], "licence_expiry": str(row[10]),
            "services": row[11], "status": row[12], "reference_number": row[13],
            "submitted_at": str(row[14]), "approved_by": row[15],
            "approved_at": str(row[16]) if row[16] else None,
            "rejection_reason": row[17]
        }
    finally:
        cur.close(); conn.close()


@app.post("/providers/{provider_id}/approve", tags=["PRV-01,PRV-02"])
def approve_provider(provider_id: int, x_actor_role: Optional[str] = Header(default=None)):
    if x_actor_role != "hmg_officer":
        raise HTTPException(status_code=403, detail="Only HMG network officers can approve providers")
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("SELECT id, status FROM providers WHERE id = %s", (provider_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Provider not found")
        if row[1] != "Submitted":
            raise HTTPException(status_code=400, detail=f"Cannot approve provider with status '{row[1]}'")
        cur.execute(
            "UPDATE providers SET status = 'Active', approved_at = NOW() WHERE id = %s",
            (provider_id,)
        )
        conn.commit()
        return {"provider_id": provider_id, "status": "Active", "message": "Provider approved"}
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()


@app.post("/providers/{provider_id}/reject", tags=["PRV-01,PRV-02"])
def reject_provider(provider_id: int, body: ProviderReject, x_actor_role: Optional[str] = Header(default=None)):
    if x_actor_role != "hmg_officer":
        raise HTTPException(status_code=403, detail="Only HMG network officers can reject providers")
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("SELECT id, status FROM providers WHERE id = %s", (provider_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Provider not found")
        if row[1] != "Submitted":
            raise HTTPException(status_code=400, detail=f"Cannot reject provider with status '{row[1]}'")
        cur.execute(
            "UPDATE providers SET status = 'Rejected', rejection_reason = %s WHERE id = %s",
            (body.reason, provider_id)
        )
        conn.commit()
        return {"provider_id": provider_id, "status": "Rejected", "reason": body.reason}
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()


# ============================================================
# PAT-04 + PAT-05: patient approves provider by code + withdrawal
# ============================================================

class ConsentRequest(BaseModel):
    patient_hakim_id: str
    provider_id: int

class ConsentVerify(BaseModel):
    otp_id: int
    code: str = Field(min_length=6, max_length=6)

class ConsentWithdraw(BaseModel):
    patient_hakim_id: str
    provider_id: int

class VisitOnlyRegistration(BaseModel):
    patient_hakim_id: str
    provider_id: int
    reason: str = "Patient cannot receive SMS"

@app.post("/consent/request", tags=["PAT-04"])
def consent_request(body: ConsentRequest):
    """Provider asks to open a patient's record. Sends a code by SMS to the patient."""
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute(
            """SELECT id, phone, full_name, preferred_language FROM patients
               WHERE hakim_id = %s""",
            (body.patient_hakim_id,)
        )
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Patient not found")

        cur.execute(
            "SELECT id, name, status FROM providers WHERE id = %s",
            (body.provider_id,)
        )
        prov = cur.fetchone()
        if not prov:
            raise HTTPException(status_code=404, detail="Provider not found")
        if prov[2] != "Active":
            raise HTTPException(status_code=400, detail=f"Provider is not Active (status={prov[2]})")

        patient_id, phone, patient_name, lang = p
        provider_id, provider_name, _ = prov

        # If already approved and not withdrawn, return early
        cur.execute(
            """SELECT id FROM provider_approvals
               WHERE patient_id = %s AND provider_id = %s AND withdrawn_at IS NULL""",
            (patient_id, provider_id)
        )
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Provider already has access")

        code = generate_code()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
        payload = json.dumps({
            "patient_id": patient_id,
            "provider_id": provider_id,
            "provider_name": provider_name,
        })
        cur.execute(
            """INSERT INTO otp_codes (phone, code, purpose, payload, expires_at)
               VALUES (%s, %s, 'provider_access', %s, %s) RETURNING id""",
            (phone, code, payload, expires_at)
        )
        otp_id = cur.fetchone()[0]
        conn.commit()
        sms = send_otp_sms(phone, code, lang)
        return {
            "otp_id": otp_id,
            "message": f"Code sent to patient's phone. Provider: {provider_name}",
            "_dev_phone": phone,
            **sms,
        }
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()


@app.post("/consent/verify", tags=["PAT-04"])
def consent_verify(body: ConsentVerify):
    """Patient gives the code to the receptionist → provider gets access."""
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute(
            """SELECT id, code, purpose, payload, expires_at, used, attempts
               FROM otp_codes WHERE id = %s""",
            (body.otp_id,)
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="OTP not found")
        otp_id, code, purpose, payload, expires_at, used, attempts = row

        if purpose != "provider_access":
            raise HTTPException(status_code=400, detail="Wrong OTP purpose")
        if used:
            raise HTTPException(status_code=400, detail="OTP already used")
        if attempts >= 5:
            raise HTTPException(status_code=429, detail="Too many attempts")
        if expires_at < datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="OTP expired")
        if body.code != code:
            cur.execute("UPDATE otp_codes SET attempts = attempts + 1 WHERE id = %s", (otp_id,))
            conn.commit()
            raise HTTPException(status_code=401, detail="Wrong code")

        cur.execute("UPDATE otp_codes SET used = TRUE WHERE id = %s", (otp_id,))

        data = payload
        patient_id = data["patient_id"]
        provider_id = data["provider_id"]
        provider_name = data["provider_name"]

        # Upsert — if withdrawn previously, re-activate
        cur.execute(
            """INSERT INTO provider_approvals (patient_id, provider_id, approved_by_code)
               VALUES (%s, %s, TRUE)
               ON CONFLICT (patient_id, provider_id)
               DO UPDATE SET withdrawn_at = NULL, approved_at = NOW(), approved_by_code = TRUE
               RETURNING id""",
            (patient_id, provider_id)
        )
        approval_id = cur.fetchone()[0]
        conn.commit()
        return {
            "approval_id": approval_id,
            "patient_id": patient_id,
            "provider_id": provider_id,
            "provider_name": provider_name,
            "message": "Provider approved. Access granted.",
        }
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()


@app.post("/consent/withdraw", tags=["PAT-05"])
def consent_withdraw(body: ConsentWithdraw):
    """Patient withdraws a provider's approval."""
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM patients WHERE hakim_id = %s", (body.patient_hakim_id,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Patient not found")
        patient_id = p[0]

        cur.execute(
            """UPDATE provider_approvals
               SET withdrawn_at = NOW()
               WHERE patient_id = %s AND provider_id = %s AND withdrawn_at IS NULL
               RETURNING id""",
            (patient_id, body.provider_id)
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="No active approval found")
        conn.commit()
        return {"approval_id": row[0], "status": "Withdrawn",
                "message": "Provider can no longer open this patient's record"}
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()


@app.post("/consent/visit-only", tags=["PAT-04"])
def consent_visit_only(body: VisitOnlyRegistration):
    """Register a patient for THIS visit only when they cannot receive SMS."""
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM patients WHERE hakim_id = %s", (body.patient_hakim_id,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Patient not found")
        patient_id = p[0]

        cur.execute("SELECT id, status FROM providers WHERE id = %s", (body.provider_id,))
        prov = cur.fetchone()
        if not prov:
            raise HTTPException(status_code=404, detail="Provider not found")

        cur.execute(
            """INSERT INTO provider_approvals (patient_id, provider_id, approved_by_code)
               VALUES (%s, %s, FALSE)
               ON CONFLICT (patient_id, provider_id)
               DO UPDATE SET withdrawn_at = NULL, approved_at = NOW(), approved_by_code = FALSE
               RETURNING id""",
            (patient_id, body.provider_id)
        )
        approval_id = cur.fetchone()[0]
        conn.commit()
        return {
            "approval_id": approval_id,
            "status": "Hakim ID not confirmed",
            "message": "Registered for this visit only — no data from other providers will be shown",
        }
    except HTTPException:
        conn.rollback(); raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cur.close(); conn.close()


@app.get("/patients/{hakim_id}/access-log", tags=["PAT-07"])
def patient_access_log(hakim_id: str):
    """PAT-05: patient sees who opened their record (role only, not staff name)."""
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM patients WHERE hakim_id = %s", (hakim_id,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Patient not found")
        patient_id = p[0]

        cur.execute(
            """SELECT al.id, COALESCE(pr.name, 'Unknown provider'), al.actor_role,
                      al.action, al.timestamp
               FROM access_log al
               LEFT JOIN providers pr ON pr.id = al.provider_id
               WHERE al.patient_id = %s
               ORDER BY al.timestamp DESC
               LIMIT 100""",
            (patient_id,)
        )
        rows = cur.fetchall()
        if not rows:
            return {"entries": [], "message": "No activity yet."}
        return {"entries": [
            {"id": r[0], "provider": r[1], "actor_role": r[2],
             "action": r[3], "timestamp": str(r[4])}
            for r in rows
        ]}
    finally:
        cur.close(); conn.close()


@app.get("/consent/check")
def consent_check(patient_hakim_id: str, provider_id: int):
    """Helper: does this provider currently have access to this patient?"""
    conn = get_db(); cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM patients WHERE hakim_id = %s", (patient_hakim_id,))
        p = cur.fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Patient not found")
        patient_id = p[0]
        cur.execute(
            """SELECT id, approved_by_code FROM provider_approvals
               WHERE patient_id = %s AND provider_id = %s AND withdrawn_at IS NULL""",
            (patient_id, provider_id)
        )
        row = cur.fetchone()
        return {
            "approved": row is not None,
            "approval_id": row[0] if row else None,
            "approved_by_code": row[1] if row else None,
            "note": ("Hakim ID not confirmed — visit only" if (row and not row[1]) else None)
        }
    finally:
        cur.close(); conn.close()