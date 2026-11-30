# Verifly — Enterprise Liveness Platform

Production-oriented liveness stack:

- **React UI** (`src/liveness`) — capture + challenge presentation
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

Copy `.env.example` to `.env`:

- `VERIFLY_API_KEY` — required on mutating API routes (`X-API-Key`)
- `VITE_LIVENESS_API_URL` / `VITE_LIVENESS_API_KEY` — frontend → API

YAML defaults: `backend/configs/default.yaml`

## API (v1)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | service + model status |
| POST | `/v1/sessions` | create shuffled challenge session |
| GET | `/v1/sessions/{id}` | session state |
| POST | `/v1/sessions/{id}/frames` | multipart frame |
| POST | `/v1/sessions/{id}/frames/json` | base64 frame |
| POST | `/v1/sessions/{id}/retry` | retry failed challenge |
| POST | `/v1/sessions/{id}/capture` | store portrait |
| POST | `/v1/sessions/{id}/confirm` | finalize |
| GET | `/v1/sessions/{id}/result` | verdict |

## Architecture

Browser captures frames → FastAPI `SessionService` → `FramePipeline` (YOLO → quality → anti-spoof → landmarks → gestures) → `ChallengeOrchestrator` → SQLite audit.

Server verdict is authoritative; the UI does not decide challenge pass/fail locally.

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
