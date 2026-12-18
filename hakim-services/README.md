# Hakim ICDN — Sprint 1 Shared Services (HMG side)

Shared services for Sprint 1 of the Hakim Integrated Care Delivery Network.
Medrafa's clinical services (OPD-01→06, LAB-01/02) call these over REST.

**Team:** HMG · **Sprint:** 1 (14–28 Dec 2026) · **Branch:** `feature/fastapi-skeleton`

---

## Live deployment

| Item | URL |
|---|---|
| Base URL | https://hakim-services.onrender.com |
| Swagger UI | https://hakim-services.onrender.com/docs |
| OpenAPI spec | https://hakim-services.onrender.com/openapi.json |
| Health check | https://hakim-services.onrender.com/health |

**Stack:** Python 3.12.11 (Render) · FastAPI 0.124 · psycopg2 (raw SQL) · Neon Postgres  
**Hosting:** Render (free tier, web service) · **DB:** Neon Postgres (synthetic data only)

No secrets are committed. `DATABASE_URL` and `JWT_SECRET` live in Render's
environment variables (and in a local `.env` file that is git-ignored).

---

## What's built (HMG side)

| Story | Title | Status | Notes |
|---|---|---|---|
| **PAT-01** | Create a Hakim ID on the patient portal | ✅ Done | register start/verify, search, get; exact-match returns existing ID |
| **PAT-04** | Approve a provider to open my record with a code | ✅ Done | 6-digit code, 10-min expiry, single use, visit-only fallback |
| **PAT-05** | See who opened my record + withdraw approval | ✅ Done | access-log view (role only, no staff name) + withdraw |
| **PAT-06** | Review possible duplicate registrations | 🟡 Partial | matching rule done (`/duplicates/check`); review queue deferred |
| **PRV-01** | Submit provider registration with licence | ✅ Done | expiry check, duplicate licence check, reference number |
| **PRV-02** | Review and approve provider registrations | ✅ Done | list, detail, approve, reject (role-checked: `hmg_officer` only) |
| **TEC-01** | Record every access to patient data | 🟡 Partial | written on patient read; search logging deferred |
| **TEC-02** | Send SMS in English, Amharic, Afan Oromo | 🟡 Mock | returns `_dev_code` in response; real SMS in Phase 2 |
| **TEC-03** | Restrict provider staff to their own patients | ✅ Basic | header role + consent check; JWT auth in Phase 2 |
| **TEC-04** | Load synthetic test data | ✅ Done | `seed.py` |

**Deferred this sprint** (per Fasil's email): PAT-02 (offline campaign sync),
PAT-03 (patient result view — Medrafa's clinical step), PRV-03, PRV-04,
PAY-01/02, REG-01/02.

---

## API overview (19 endpoints)

### Infrastructure
| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Home page (links to docs, spec, health) |
| GET | `/health` | Service is up |
| GET | `/health/db` | DB reachable + patient count |

### PAT-01 — Patient registration and lookup
| Method | Path | Purpose |
|---|---|---|
| POST | `/patients/register/start` | Submit details, receive OTP (`_dev_code` in dev) |
| POST | `/patients/register/verify` | Verify OTP → Hakim ID (or existing ID on exact match) |
| GET | `/patients?q=` | Search by phone or name |
| GET | `/patients/{hakim_id}` | Read patient (requires consent for provider roles) |

### PAT-06 — Duplicate matching
| Method | Path | Purpose |
|---|---|---|
| GET | `/duplicates/check` | Possible + exact matches for a candidate |

### PRV-01 / PRV-02 — Provider registration and approval
| Method | Path | Purpose |
|---|---|---|
| POST | `/providers/register` | Submit provider with licence |
| GET | `/providers?status=` | List providers, optional status filter |
| GET | `/providers/{provider_id}` | Provider detail |
| POST | `/providers/{provider_id}/approve` | HMG officer approves (`X-Actor-Role: hmg_officer`) |
| POST | `/providers/{provider_id}/reject` | HMG officer rejects with reason |

### PAT-04 / PAT-05 — Consent and withdrawal
| Method | Path | Purpose |
|---|---|---|
| POST | `/consent/request` | Provider asks for access → SMS code sent to patient |
| POST | `/consent/verify` | Patient gives code → access granted |
| POST | `/consent/withdraw` | Patient withdraws provider access |
| POST | `/consent/visit-only` | Fallback when patient cannot receive SMS |
| GET | `/consent/check` | Does this provider have access to this patient? |

### PAT-05 / TEC-01 — Access log
| Method | Path | Purpose |
|---|---|---|
| GET | `/patients/{hakim_id}/access-log` | Patient sees who opened their record (role only) |

---

## Auth model (Sprint 1 demo)

For Sprint 1 the caller identifies themselves via headers:

| Header | Values | Used for |
|---|---|---|
| `X-Actor-Role` | `system` (default), `doctor`, `nurse`, `receptionist`, `lab_technologist`, `hmg_officer` | Role check + access_log |
| `X-Provider-Id` | integer | Provider context for consent check |

**Real JWT authentication is deferred to Phase 2.** The header approach is enough
for the Sprint 1 demo and demonstrates the role-check pattern (403 without consent,
403 without `hmg_officer` on approve/reject).

Example — doctor reads a patient (requires consent):

```bash
curl -H "X-Actor-Role: doctor" -H "X-Provider-Id: 1" \
  https://hakim-services.onrender.com/patients/HKM-44630361