"""Seed synthetic data for Sprint 1 demo. Safe to run multiple times."""
from dotenv import load_dotenv
import os, psycopg2

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

PROVIDERS = [
    # (name, type, owner, region, town, address, phone, email,
    #  licence, expiry, services, status, ref)
    ("Selam Clinic", "Clinic", "Dr. Selam Tadesse", "Oromia", "Bishoftu",
     "Main St 12", "+251911111111", "selam@clinic.et",
     "LIC-2026-0001", "2028-12-31", '["GP","Lab"]', "Active", "PRV-2026-000001"),
    ("Noor Diagnostic Center", "Laboratory", "Noor PLC", "Oromia", "Addis Ababa",
     "Bole Rd", "+251922222222", "info@noor.et",
     "LIC-2026-0002", "2029-06-30", '["Laboratory","Imaging"]', "Active", "PRV-2026-000002"),
    ("Hosaena Hospital", "Hospital", "Dr. Tesfaye", "SNNPR", "Hosaena",
     "Hospital Rd", "+251933333333", "admin@hosaena.et",
     "LIC-2026-0003", "2027-01-15", '["Inpatient","OPD","Emergency"]', "Submitted", "PRV-2026-000003"),
]

PATIENTS = [
    # (hakim_id, name, sex, dob, age, phone, language)
    ("HKM-10000001", "Ayantu Bekele", "Female", "1995-05-12", None, "+251911234567", "Amharic"),
    ("HKM-10000002", "Bekele Tadesse", "Male", "1985-03-15", None, "+251911234567", "Afan Oromo"),  # shared phone
    ("HKM-10000003", "Selamawit Girma", "Female", "2000-11-20", None, "+251922222222", "English"),
]


def main():
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor()

    print("Seeding providers...")
    for p in PROVIDERS:
        cur.execute(
            """INSERT INTO providers
               (name, type, owner_name, region, town, address, phone, email,
                licence_number, licence_expiry, services, status, reference_number)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s)
               ON CONFLICT (licence_number) DO NOTHING""",
            p
        )

    print("Seeding patients...")
    for p in PATIENTS:
        cur.execute(
            """INSERT INTO patients
               (hakim_id, full_name, sex, date_of_birth, age_years, phone, preferred_language)
               VALUES (%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (hakim_id) DO NOTHING""",
            p
        )

    # Seed one approval: Ayantu approved Selam Clinic (provider 1)
    print("Seeding one approved consent...")
    cur.execute("SELECT id FROM patients WHERE hakim_id = 'HKM-10000001'")
    p_row = cur.fetchone()
    cur.execute("SELECT id FROM providers WHERE licence_number = 'LIC-2026-0001'")
    pr_row = cur.fetchone()
    if p_row and pr_row:
        cur.execute(
            """INSERT INTO provider_approvals (patient_id, provider_id, approved_by_code)
               VALUES (%s, %s, TRUE)
               ON CONFLICT (patient_id, provider_id) DO NOTHING""",
            (p_row[0], pr_row[0])
        )

    conn.commit()

    # Summary
    cur.execute("SELECT COUNT(*) FROM providers")
    print(f"Providers: {cur.fetchone()[0]}")
    cur.execute("SELECT COUNT(*) FROM patients")
    print(f"Patients: {cur.fetchone()[0]}")
    cur.execute("SELECT COUNT(*) FROM provider_approvals")
    print(f"Approvals: {cur.fetchone()[0]}")

    cur.close(); conn.close()
    print("Done.")


if __name__ == "__main__":
    main()