CREATE TABLE IF NOT EXISTS patients (
    id SERIAL PRIMARY KEY,
    hakim_id VARCHAR(20) UNIQUE NOT NULL,
    full_name VARCHAR(200) NOT NULL,
    sex VARCHAR(10) NOT NULL,
    date_of_birth DATE,
    phone VARCHAR(20) NOT NULL,
    preferred_language VARCHAR(10) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS access_log (
    id SERIAL PRIMARY KEY,
    patient_id INTEGER,
    actor_role VARCHAR(30),
    action VARCHAR(50) NOT NULL,
    timestamp TIMESTAMPTZ DEFAULT NOW()
);

-- Add new columns to existing tables (safe if they already exist)
ALTER TABLE patients ADD COLUMN IF NOT EXISTS age_years INTEGER;
ALTER TABLE patients ADD COLUMN IF NOT EXISTS assurance_level VARCHAR(30) DEFAULT 'phone_verified';
ALTER TABLE access_log ADD COLUMN IF NOT EXISTS actor_id INTEGER;
ALTER TABLE access_log ADD COLUMN IF NOT EXISTS provider_id INTEGER;
ALTER TABLE access_log ADD COLUMN IF NOT EXISTS resource_type VARCHAR(30);
ALTER TABLE access_log ADD COLUMN IF NOT EXISTS resource_id INTEGER;

-- OTP codes (used for patient registration + consent + password reset)
CREATE TABLE IF NOT EXISTS otp_codes (
    id SERIAL PRIMARY KEY,
    phone VARCHAR(20) NOT NULL,
    code VARCHAR(6) NOT NULL,
    purpose VARCHAR(30) NOT NULL,
    payload JSONB,
    expires_at TIMESTAMPTZ NOT NULL,
    used BOOLEAN DEFAULT FALSE,
    attempts INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Providers
CREATE TABLE IF NOT EXISTS providers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    type VARCHAR(50) NOT NULL,
    owner_name VARCHAR(200) NOT NULL,
    region VARCHAR(100) NOT NULL,
    town VARCHAR(100) NOT NULL,
    address TEXT,
    phone VARCHAR(20) NOT NULL,
    email VARCHAR(200),
    licence_number VARCHAR(100) UNIQUE NOT NULL,
    licence_expiry DATE NOT NULL,
    services JSONB,
    status VARCHAR(30) DEFAULT 'Submitted',
    reference_number VARCHAR(50) UNIQUE,
    submitted_at TIMESTAMPTZ DEFAULT NOW(),
    approved_by INTEGER,
    approved_at TIMESTAMPTZ,
    rejection_reason TEXT
);

-- Patient approved provider (consent)
CREATE TABLE IF NOT EXISTS provider_approvals (
    id SERIAL PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    provider_id INTEGER NOT NULL REFERENCES providers(id),
    approved_at TIMESTAMPTZ DEFAULT NOW(),
    withdrawn_at TIMESTAMPTZ,
    approved_by_code BOOLEAN DEFAULT TRUE,
    UNIQUE(patient_id, provider_id)
);