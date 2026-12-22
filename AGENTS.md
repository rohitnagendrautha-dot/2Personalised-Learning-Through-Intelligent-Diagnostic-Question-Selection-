# AGENTS.md

Guidance for AI coding agents working in this repository (**DiagnostiQ / PS-EDU-04: Personalised Learning Through Intelligent Diagnostic Question Selection**).

## Repository Layout

- `backend/` — FastAPI API, SQLite + optional Supabase persistence, and adaptive ML engine
  - `app/main.py` — FastAPI factory (`create_app()`), CORS, lifespan initialization, and static mount of `frontend/dist` at `/`
  - `app/config.py` — Paths, CORS, hyperparameters, and zero-dependency `.env` loader (`backend/.env`)
  - `app/supabase_client.py` — `SupabaseStore` PostgREST client (`httpx`-based; zero extra SDK deps)
  - `app/ml_service.py` — Primary `DiagnosticMLService` (root routes: `/health`, `/concepts`, `/sessions/*`, `/evaluate/benchmark`, `/auth/*`, `/questions/custom`)
  - `app/engine.py` — Secondary `DiagnosticEngine` backing `/api/*` routers (`health`, `catalog`, `sessions`, `analytics`)
  - `ml/` — Standalone ML modules (`data_loader.py`, `knowledge_tracing.py`, `misconception_detector.py`, `selector.py`, `evaluate.py`)
  - `supabase_schema.sql` — Postgres DDL for `ml_users`, `ml_custom_questions`, `ml_sessions`, `ml_session_answers`
  - `data/diagnostic.db` — Local SQLite database (gitignored)
  - `tests/` — `pytest` unit and API tests
- `frontend/` — React + Vite + Tailwind CSS + Recharts UI
  - `src/api/client.js` — Relative same-origin fetch wrapper (`API_BASE = ''`)
  - `src/components/` — `Navbar`, `QuestionCard`, `MasterySidebar`, `SelectionRationale`, `StatCard`, `Icons`
  - `src/pages/` — `QuizPage`, `ReportPage`, `BenchmarkPage`, `DashboardPage`
- `data/` — Canonical CSV datasets (`sample_eedi_mini.csv`, `sample_student_responses.csv`, `raw/` for real NeurIPS 2020 Eedi data)
- `DiagnostiQ Desktop.bat` / `backend/desktop_app.py` — Native desktop wrapper (`pywebview`) serving `frontend/dist` via FastAPI

## Environment & Commands (Windows PowerShell)

- **Python venv**: `backend\.venv\Scripts\python.exe`
- **Node/npm**: Execution policy blocks `npm.ps1`; always use **`npm.cmd`**:
  ```powershell
  cd frontend
  $env:PATH = "C:\Program Files\nodejs;" + $env:PATH
  npm.cmd run build
  ```
- **Run single-host server (Frontend + Backend + Swagger)**:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
  ```
  - App: `http://127.0.0.1:8000/`
  - Docs: `http://127.0.0.1:8000/docs`
  - Health (includes `supabase.status`): `http://127.0.0.1:8000/health`
- **Run backend tests**:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m pytest -v
  ```

## Supabase & Persistence Conventions

- Credentials live ONLY in `backend/.env` (`SUPABASE_URL`, `SUPABASE_KEY`), which is gitignored. Never hardcode secrets in source files; keep `backend/.env.example` as the template.
- SQLite (`backend/data/diagnostic.db`) remains the primary local store so offline mode and isolated `pytest` runs always succeed.
- `DiagnosticMLService` automatically disables Supabase mirroring when `db_path` differs from the default `DB_PATH` (e.g., temporary `pytest` databases).
- When modifying SQLite schema in `ml_service.py`, keep `backend/supabase_schema.sql` in sync.

## Single-Host Frontend/Backend Rule

- Keep `frontend/src/api/client.js` using relative same-origin paths (`API_BASE = ''`).
- After any edit in `frontend/src/`, run `npm.cmd run build` in `frontend/` so `frontend/dist/` updates for both the single-host server and `DiagnostiQ Desktop.bat`.

## UI Theme

- Dark obsidian dashboard theme (`#06070c` background, `#0e111a` cards, `#1f2536` borders) with emerald (`#22c55e`), sky/cyan (`#38bdf8`), amber (`#f59e0b`), and rose (`#f43f5e`) accents.
- Fonts: `Space Grotesk` (headings), `Inter` (body), `JetBrains Mono` (badges/IDs/metrics).
