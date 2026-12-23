# Sağlık Asistanı: a multilingual voice health assistant

A voice-first web app that lets elderly and chronically ill people in Germany record their health in **Turkish, German or English**, and hands their doctor a **German clinical report** as PDF and HL7 FHIR.

> This is a portfolio project. It is **not a medical device** and is not ready for real patient data. See the [medical disclaimer](#medical-disclaimer).

## The problem

Many older immigrants in Germany speak Turkish at home and struggle to describe symptoms in German. Blood pressure readings live on scraps of paper, doses are forgotten, and relatives find out late. Typing into a small form is often not an option.

| Need | What the app does |
|---|---|
| "I cannot type well" | One large button, spoken answers, nothing is saved until the user confirms |
| "My doctor speaks German" | Voice notes become structured data and a German report |
| "I forget my tablets" | Reminder, second reminder after 15 minutes, missed-dose alert after 30 |
| "My family should know" | Critical values and missed doses can notify relatives, only with separate consent |
| "Emergencies" | Permanent buttons for 112 and the on-call doctor line 116 117 |

A sentence such as *"Sabah ilacımı içtim ama tansiyonum 16'ya 10 çıktı ve başım dönüyor"* becomes:

```json
{ "systolic": 160, "diastolic": 100, "symptom": "dizziness", "medication_taken": true }
```

## Architecture

```mermaid
flowchart LR
    U["Patient<br/>phone or tablet PWA"] -->|HTTPS| N["Nginx<br/>TLS, rate limit"]
    N --> F["Next.js<br/>TypeScript"]
    F -->|/api| B["FastAPI"]
    B --> S["faster-whisper<br/>speech to text"]
    B --> P["Rule-based<br/>extraction"]
    B --> T["Piper<br/>text to speech"]
    B --> V["Field encryption<br/>AES-256-GCM"]
    V --> DB[("PostgreSQL<br/>data and outbox")]
    B -. wake up .-> R[("Redis<br/>signals, rate limits")]
    R -.-> W["Alert worker"]
    W --> DB
    E["Escalation worker<br/>every 30 s"] --> DB
    E -->|Web Push| U
    W --> C["Notifier adapters<br/>Telegram, e-mail, SMS"]
    C --> FAM["Relatives"]
    B --> OUT["German PDF and<br/>FHIR R4 bundle"]
```

### Design decisions

| Decision | Reason |
|---|---|
| Self-hosted speech recognition and synthesis | Voice recordings are health data; they are not sent to a cloud AI service or written to disk |
| Rules instead of an LLM for extraction | Deterministic, testable, cannot invent a value |
| Confirm before save, with extra doubt checks | A misheard number must not reach a medical report unnoticed |
| Transactional outbox in PostgreSQL | An alarm and its pending messages are committed together; losing Redis loses nothing |
| Server-side sessions, not JWT | Instant revocation on logout or account deletion |
| Notifier behind an adapter interface | A new channel is one new class; the alarm logic does not change |

## Privacy and GDPR

Health data is special category data (Art. 9). The app implements these technical measures; it does **not** claim to be certified or legally compliant.

- **Envelope encryption**: a key encryption key wraps one data key per user; fields are encrypted with AES-256-GCM, bound to their table, user and row, so ciphertext cannot be moved elsewhere. Key rotation is supported.
- **Blind index** (HMAC) for login, so the e-mail address is not stored in clear text.
- **Explicit, versioned consent**, unchecked by default. Sharing values with relatives is a second, separate consent. Both can be withdrawn.
- **Data subject rights**: export (Art. 15 and 20) and account deletion including the user's key (Art. 17) in the API.
- **Data minimisation**: no medication names in push notifications or family messages; validation errors never echo the input.
- **Security**: Argon2id passwords, HttpOnly Secure SameSite cookies, login rate limit, per-user query scoping, Web Push endpoint allow list against SSRF.

External services that can receive data, all optional: the browser vendor's push service (encrypted payload), Telegram, an SMTP server and an SMS gateway. Telegram bot messages are not end to end encrypted and need a legal assessment before real use.

Still required before real use: a data protection impact assessment, processing agreements, EU hosting review, a privacy policy and legal review of the consent texts.

## HL7 FHIR

A report can be downloaded as a FHIR R4 document bundle: `Composition`, `Patient`, `Observation`, `MedicationStatement`.

| Data | Coding |
|---|---|
| Blood pressure | LOINC `85354-9` with components `8480-6` and `8462-4`, UCUM `mm[Hg]` |
| Symptoms | SNOMED CT, for example `404640003` dizziness |

The structure is validated in tests with `fhir.resources`. It is **not** validated against German KBV or MIO profiles. Commercial use of SNOMED CT in Germany needs a licence through BfArM.

## Run with Docker

Requirements: Docker with Compose v2.24+, Python 3.10+, about 4 GB of RAM.

```bash
python3 scripts/init_secrets.py
pip install huggingface_hub
python3 scripts/download_model.py
python3 scripts/download_voices.py de
cp .env.example .env
docker compose up --build
```

Open http://localhost:3000 (Chrome or Firefox; the session cookie is `Secure`). API docs are at http://localhost:8000/docs.

`scripts/init_secrets.py` creates the keys in `secrets/`. Back that folder up: without it the stored data cannot be decrypted.

For a public server with HTTPS, see [DEPLOY.md](DEPLOY.md).

### Try the notification channels

Fill in `.env`, then from `backend/`:

```bash
python -m app.services.notifier --telegram <chat-id> --email <address>
```

This sends a real message on every channel you configured.

## Tests

The suite covers encryption and tampering, key rotation, access isolation, consent, the voice parser, critical thresholds, reminder escalation, the outbox, FHIR and PDF output.

```bash
cd backend
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/test pytest
```

Use an empty database: the tests drop its tables. Without `TEST_DATABASE_URL` the database tests are skipped. A GitHub Actions workflow runs the tests, the frontend build and a container smoke test.

## Known limitations

- Speech recognition was tested with synthetic voices only, not with real elderly speakers.
- Alarm thresholds (systolic below 85 or above 180, glucose below 60 or above 300 mg/dl) are examples, not clinically validated, and not set per patient.
- A critical value is sent to relatives without a cancel countdown.
- Spoken reminders work only while the app is open; otherwise a push notification is shown.
- No e-mail verification, password reset, phone calls, or consent step for the relatives.
- Data export, account deletion and consent withdrawal have no screens yet.

## Third-party licences

`piper-tts` is GPL-3.0. The Turkish voice `tr_TR-dfki-medium` is CC BY-NC-SA 4.0, which forbids commercial use; the German voice `de_DE-thorsten-medium` is CC0.

## Medical disclaimer

This software is for **information and demonstration purposes only**. It is **not a medical device**, does not diagnose, treat or monitor any condition, and does not replace a doctor. Alarms and reminders can be late or fail. In an emergency call **112**. For non-urgent medical help outside practice hours in Germany call **116 117**.
