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