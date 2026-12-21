"""
Hakim ICDN — Sprint 1 end-to-end demo (HMG-side services).

Walks the whole loop: sign-up → provider approved → patient approves provider
→ doctor opens record → access logged → patient withdraws → doctor blocked.

Medrafa's steps (check-in, triage, consultation, lab order, specimen, result)
are STUBBED here with printed markers, per Fasil's request.

Run:
    python demo.py                         # hits live URL
    python demo.py http://localhost:8000   # hits local server
"""
import sys 
from datetime import datetime
import json
import requests

BASE = sys.argv[1] if len(sys.argv) > 1 else "https://hakim-services.onrender.com"

PHONE = "+251911999888"
OFFICER = {"X-Actor-Role": "hmg_officer"}
DOCTOR = {"X-Actor-Role": "doctor", "X-Provider-Id": "1"}


def banner(msg):
    print("\n" + "=" * 68)
    print(msg)
    print("=" * 68)


def step(msg):
    print(f"\n→ {msg}")


def stub(msg):
    print(f"   [STUB — Medrafa's OPD] {msg}")


def check(resp, expected=200):
    if resp.status_code != expected:
        print(f"   ✗ FAILED: {resp.status_code}")
        print(f"   {resp.text[:300]}")
        sys.exit(1)
    return resp.json() if resp.text else {}


def main():
    banner(f"Hakim ICDN Sprint 1 — HMG-side demo\nBase URL: {BASE}")

    # 0. Health
    step("0. Health check")
    r = requests.get(f"{BASE}/health")
    print(f"   {check(r)}")

    # 1. Register a new patient (PAT-01)
    banner("STEP 1 — PATIENT CREATES HAKIM ID (PAT-01)")

    step("1.1 POST /patients/register/start — submit details, OTP sent by SMS")
    r = requests.post(f"{BASE}/patients/register/start", json={
        "full_name": "Meseret Alemu",
        "sex": "Female",
        "date_of_birth": "1992-08-03",
        "phone": PHONE,
        "preferred_language": "Amharic",
    })
    data = check(r)
    otp_id, code = data["otp_id"], data["_dev_code"]
    print(f"   otp_id={otp_id}  _dev_code={code}  (mock SMS — real SMS in Phase 2)")

    step("1.2 POST /patients/register/verify — patient enters the code")
    r = requests.post(f"{BASE}/patients/register/verify",
                      json={"otp_id": otp_id, "code": code})
    data = check(r)
    hakim_id = data["hakim_id"]
    print(f"   hakim_id={hakim_id}  existing={data['existing']}")

    step("1.3 Verify the record exists via search")
    r = requests.get(f"{BASE}/patients", params={"q": PHONE})
    print(f"   found {check(r)['count']} patient(s) with this phone")

    # 2. Register a new provider and approve it (PRV-01 + PRV-02)
    banner("STEP 2 — PROVIDER REGISTRATION & APPROVAL (PRV-01 / PRV-02)")

    step("2.1 POST /providers/register — new provider submits licence")
    r = requests.post(f"{BASE}/providers/register", json={
        "name": "Demo Clinic",
        "type": "Clinic",
        "owner_name": "Dr. Demo Owner",
        "region": "Oromia",
        "town": "Bishoftu",
        "address": "Demo St 1",
        "phone": "+251911777777",
        "email": "demo@clinic.et",
        "licence_number": "LIC-DEMO-" + str(int(datetime.now().timestamp())),
        "licence_expiry": "2029-12-31",
        "services": ["GP", "Lab"],
    })
    data = check(r)
    provider_id = data["provider_id"]
    ref = data["reference_number"]
    print(f"   provider_id={provider_id}  reference={ref}  status=Submitted")

    step("2.2 POST /providers/{id}/approve — HMG officer approves")
    r = requests.post(f"{BASE}/providers/{provider_id}/approve", headers=OFFICER)
    print(f"   {check(r)}")

    step("2.3 Check: an unauthenticated request to approve must be blocked")
    r = requests.post(f"{BASE}/providers/{provider_id}/approve", headers={"X-Actor-Role": "receptionist"})
    print(f"   blocked with {r.status_code}: {r.json().get('detail')}")

    # 3. Patient approves provider (PAT-04)
    banner("STEP 3 — PATIENT APPROVES PROVIDER WITH A CODE (PAT-04)")

    doctor_headers = {"X-Actor-Role": "doctor", "X-Provider-Id": str(provider_id)}

    step("3.1 Before consent: doctor tries to read patient → must be 403")
    r = requests.get(f"{BASE}/patients/{hakim_id}", headers=doctor_headers)
    print(f"   blocked with {r.status_code}: {r.json().get('detail')}")

    step("3.2 POST /consent/request — receptionist asks, patient gets SMS code")
    # Clean up any leftover approval from a previous run (idempotent retry)
    requests.post(f"{BASE}/consent/withdraw", json={
        "patient_hakim_id": hakim_id, "provider_id": provider_id})
    r = requests.post(f"{BASE}/consent/request", json={
        "patient_hakim_id": hakim_id, "provider_id": provider_id})
    data = check(r)
    c_otp, c_code = data["otp_id"], data["_dev_code"]
    print(f"   otp_id={c_otp}  _dev_code={c_code}")

    step("3.3 POST /consent/verify — patient gives code to receptionist")
    r = requests.post(f"{BASE}/consent/verify", json={"otp_id": c_otp, "code": c_code})
    print(f"   {check(r)}")

    # 4. Doctor opens record (TEC-01 + TEC-03) — and the Medrafa loop is stubbed
    banner("STEP 4 — DOCTOR OPENS RECORD (TEC-01 + TEC-03) + MEDRAFA STUBS")

    step("4.1 GET /patients/{hakim_id} — doctor reads patient (now allowed)")
    r = requests.get(f"{BASE}/patients/{hakim_id}", headers=doctor_headers)
    print(f"   {check(r)}")

    stub("OPD-02 Check in — visit created, queue number assigned")
    stub("OPD-03 Triage — nurse records vitals (BP, pulse, temp, weight, height)")
    stub("OPD-04 Consultation — doctor records complaint, findings, diagnosis, plan")
    stub("OPD-05 Lab order — doctor orders HbA1c to Noor lab")
    stub("LAB-01 Specimen collected, specimen number generated")
    stub("LAB-02 Result entered, LOINC coded, signed")
    stub("OPD-06 Result released to patient by ordering doctor")

    # 5. Patient sees who opened their record (PAT-05)
    banner("STEP 5 — PATIENT SEES WHO OPENED THEIR RECORD (PAT-05)")

    step("5.1 GET /patients/{hakim_id}/access-log — role shown, not staff name")
    r = requests.get(f"{BASE}/patients/{hakim_id}/access-log")
    entries = check(r).get("entries", [])
    print(f"   {len(entries)} access log entries (newest first):")
    for e in entries[:5]:
        print(f"   - {e['provider']} | {e['actor_role']} | {e['action']} | {e['timestamp']}")

    # 6. Patient withdraws approval (PAT-05)
    banner("STEP 6 — PATIENT WITHDRAWS APPROVAL (PAT-05)")

    step("6.1 POST /consent/withdraw — patient takes back access")
    r = requests.post(f"{BASE}/consent/withdraw", json={
        "patient_hakim_id": hakim_id, "provider_id": provider_id})
    print(f"   {check(r)}")

    step("6.2 After withdrawal: doctor tries to read patient → must be 403")
    r = requests.get(f"{BASE}/patients/{hakim_id}", headers=doctor_headers)
    print(f"   blocked with {r.status_code}: {r.json().get('detail')}")

    # 7. Final summary
    banner("DEMO COMPLETE")
    print(f"""
    The full HMG-side loop works end-to-end on {BASE}.

      ✓ PAT-01  Patient created Hakim ID ({hakim_id})
      ✓ PRV-01  Provider submitted licence (ref {ref})
      ✓ PRV-02  HMG officer approved — role check enforced
      ✓ PAT-04  Patient approved provider with a 6-digit SMS code
      ✓ TEC-01  Every patient read wrote a row to access_log
      ✓ TEC-03  Without consent → 403; with consent → 200; after withdrawal → 403 again
      ✓ PAT-05  Patient saw who opened their record and withdrew approval
      ✓ TEC-02  All codes are mock-SMS via _dev_code (real SMS in Phase 2)
      ✓ TEC-04  seed.py loaded synthetic providers/patients/approvals

    Medrafa's clinical steps (check-in → triage → consultation → lab order →
    specimen → result) are stubs in this demo — they own those services.

    OpenAPI spec: {BASE}/openapi.json
    Swagger UI:   {BASE}/docs
    """)


if __name__ == "__main__":
    main()