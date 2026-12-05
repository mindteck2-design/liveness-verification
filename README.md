# Verifly — Enterprise Liveness Platform

Production-oriented liveness stack:

- **React UI** (`src/liveness`) — capture + challenge presentation, using Ant Design 6 compact controls
- **Senior-citizen KYC portal** (`src/kyc`) — registration, linked liveness, case outcomes, and management metrics
- **Ant Design 6** — shared compact theme, shell, forms, tables, feedback, and Ant Design Plots charts
- **Python FastAPI** (`backend/`) — authoritative sessions, YOLO face detect, MediaPipe landmarks, quality + anti-spoof, audit DB
- **cv2 lab harness** — server/webcam YOLO validation
- **Cross-platform runners** — Linux/macOS `scripts/run.sh`, Windows `scripts/run.ps1`

## Quick start

### Linux / macOS

```bash
chmod +x scripts/run.sh
./scripts/run.sh
```

API: `http://127.0.0.1:8000` · UI: Vite default (`http://127.0.0.1:5173`)

Lab webcam (same inference pipeline):

```bash
./scripts/run.sh --lab
```

API only:

```bash
./scripts/run.sh --api-only
```

### Windows (PowerShell)

```powershell
.\scripts\run.ps1
.\scripts\run.ps1 -Lab
.\scripts\run.ps1 -ApiOnly
```

### Docker

```bash
docker compose up --build
```

## Configuration

Copy `.env.example` to `.env`. Development mode uses the example admin login (`admin` / `VeriflyDev!2026`) and pre-fills both fields on the sign-in page. These development credentials are returned only by the login-info endpoint while `APP_ENV=development`; change them before deployment. Configure a unique admin account for production:

- `VERIFLY_ADMIN_USERNAME` / `VERIFLY_ADMIN_PASSWORD` — admin account for all cases, dashboard analytics, and manual review
- `VITE_LIVENESS_API_URL` — frontend → API
- `SEED_DEMO_DATA` — inserts 100 synthetic KYC cases on an empty database at startup; set to `false` when demo data is not wanted (especially production)

Users can register from the full-screen sign-in page with a password of at least 12 characters; user accounts can access only cases they created. Admins are configured through the environment and cannot self-register. Passwords for registered users are stored as PBKDF2 hashes. The API issues revocable, eight-hour bearer sessions; the frontend keeps the active token in tab-scoped session storage. Never use the development credentials outside local development.

Seeded customer IDs and KYC references use the `DEMO-` prefix. Demo records are inserted only when the KYC case table is empty, so subsequent starts do not duplicate them or mix them into an existing case database.

YAML defaults: `backend/configs/default.yaml`

## API (v1)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | service + model status |
| GET | `/v1/auth/login-info` | return sign-in defaults (password is included only in development mode) |
| POST | `/v1/auth/login` | sign in as a registered user or configured admin |
| POST | `/v1/auth/register` | create a user account and sign in |
| GET | `/v1/auth/me` | return the current authenticated role |
| POST | `/v1/auth/logout` | revoke the current session |
| POST | `/v1/sessions` | create shuffled challenge session |
| GET | `/v1/sessions/{id}` | session state |
| POST | `/v1/sessions/{id}/frames` | multipart frame |
| POST | `/v1/sessions/{id}/frames/json` | base64 frame |
| POST | `/v1/sessions/{id}/retry` | retry failed challenge |
| POST | `/v1/sessions/{id}/capture` | store portrait |
| POST | `/v1/sessions/{id}/confirm` | finalize |
| GET | `/v1/sessions/{id}/result` | verdict |
| POST | `/v1/kyc/cases` | create a consented KYC case and its linked liveness session |
| GET | `/v1/kyc/cases` | list KYC cases |
| GET | `/v1/kyc/cases/{id}` | get a KYC case and its liveness outcome |
| POST | `/v1/kyc/cases/{id}/restart` | start a new liveness attempt for a non-final case |
| POST | `/v1/kyc/cases/{id}/review` | record a manual KYC review decision |
| GET | `/v1/kyc/dashboard` | aggregated KYC counts and monthly outcomes |

The login banner photo is an Indian senior using a laptop, provided by Pexels under its [free-use license](https://www.pexels.com/license/).

## Architecture

Browser captures frames → FastAPI `SessionService` → `FramePipeline` (YOLO → quality → anti-spoof → landmarks → gestures) → `ChallengeOrchestrator` → SQLite audit.

Server verdict is authoritative; the UI does not decide challenge pass/fail locally.

The KYC dashboard counts final approvals separately from completed liveness. A passing liveness result is not proof of identity and does not automatically approve KYC. Users can access only cases they created; admins can view all cases, use the dashboard, and perform manual review. Review audit identity comes from the authenticated admin account. This prototype is not production-ready for real customer data without approved identity checks, email verification, login/signup rate limiting, encryption, consent/privacy notices, and retention controls.

**Architecture guide (plain language + diagrams):** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)  
**Internal execution deep dive** (`process_frame` → `analyze` → `apply_frame`): [`docs/INTERNAL_EXECUTION.md`](docs/INTERNAL_EXECUTION.md)

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python scripts/download_models.py
pytest
uvicorn backend.app.main:app --reload --port 8000
```
