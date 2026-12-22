# CONTEXT.md — Project History & Current State

Last updated: 2026-12-22

## Project Overview
**DiagnostiQ (PS-EDU-04: Personalised Learning Through Intelligent Diagnostic Question Selection)**
- Full-stack adaptive diagnostic quiz platform inspired by the NeurIPS 2020 Education Challenge (Eedi).
- Single-host deployment: FastAPI (`backend/app/main.py`) serves both REST APIs and the built React app (`frontend/dist`) at **`http://127.0.0.1:8000/`**.
- Desktop wrapper available via `DiagnostiQ Desktop.bat` (`backend/desktop_app.py` / `pywebview`).

## Completed Work (Chronological)
1. **ML Engine (`backend/ml/`)**: `data_loader.py`, `knowledge_tracing.py` (BKT + 2PL IRT), `misconception_detector.py`, `selector.py` (Active EIG + uncertainty + coverage constraints), `evaluate.py`.
2. **Backend API (`backend/app/`)**: FastAPI factory, SQLite persistence (`backend/data/diagnostic.db`), root diagnostic routes (`routers/diagnostic.py`) and `/api/*` catalog/analytics routes.
3. **Tracks & Question Bank**: `GATE CS (2024 & 2025)`, `B.Tech (Engineering)`, `Intermediate (Inter 11-12)`, `School Foundation` (120 questions, 4,129 historical responses, 28 concepts, 47 misconceptions).
4. **Dark Obsidian Theme**: Restyled all React components, pages, and Recharts visualizations to match the Infinity Hackathon reference screenshot (`#06070c` background, `#0e111a` cards, emerald `#22c55e`, cyan `#38bdf8`, amber `#f59e0b`, rose `#f43f5e`, `Space Grotesk` + `Inter` + `JetBrains Mono`).
5. **Supabase Integration (Backend Only)**:
   - Added `backend/app/supabase_client.py` (`SupabaseStore` using `httpx` PostgREST — zero extra SDK deps).
   - Added zero-dependency `.env` loader in `backend/app/config.py`.
   - Credentials stored ONLY in `backend/.env` (gitignored). Template in `backend/.env.example`.
   - Schema + RLS + `GRANT` statements in `backend/supabase_schema.sql`.
   - Verified live status: `"supabase": { "status": "connected", "error": null }`.
   - SQLite remains primary local store; Supabase mirroring is automatically disabled during temporary `pytest` DB runs.
6. **Authentication & RBAC (Zero Extra Deps)**:
   - `backend/app/security.py`: salted `scrypt` password hashing + HS256 JWT bearer tokens.
   - `ml_users` extended with `email`, `password_hash`, and `role` (`'user'` | `'admin'`).
   - Seeded default admin from `backend/.env` (`ADMIN_EMAIL=admin@diagnostiq.local`, `ADMIN_PASSWORD=admin123`).
   - Endpoints: `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, and admin-only (`require_admin`) `GET /auth/users`, `GET /admin/overview`, `GET /admin/users`, `GET /admin/users/{user_id}/insights`.
   - Mandatory `<AuthGate />` shown before accessing either dashboard.
7. **Two Dashboards**:
   - **Admin Dashboard** (`frontend/src/pages/AdminDashboardPage.jsx`): KPI cards, Accuracy by Track chart, Top Misconceptions chart, Hardest Questions table, searchable All Users table, and clickable Per-User Drill-Down (concept mastery bars, misconceptions caught, recommended pathway, session history).
   - **User Dashboard**: Adaptive Quiz (`QuizPage.jsx`), Pathway & Report (`ReportPage.jsx`), Benchmark (`BenchmarkPage.jsx`), Misconception Hub (`DashboardPage.jsx`).
8. **User Background Defaulting**:
   - `App.jsx` now passes `currentUser` into `QuizPage` and `DashboardPage`.
   - `QuizPage` pre-fills `learnerName` (`currentUser.username`), `trackFilter` (`currentUser.preferred_track`), and `selectedSubjects` (`currentUser.preferred_subjects`), and sends `learner_id: currentUser.user_id` to `POST /sessions/start` so sessions link accurately in the Admin Dashboard.
   - `DashboardPage` defaults its track filter to `currentUser.preferred_track`.
9. **Project Docs**: Created `AGENTS.md` and this `CONTEXT.md`.

## Important Commands (Windows PowerShell)
- **Start single-host server**:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
  ```
- **Run backend tests** (last run: **29 passed**):
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- **Rebuild frontend after editing `frontend/src/`** (always use `npm.cmd`, not `npm.ps1`):
  ```powershell
  cd frontend
  $env:PATH = "C:\Program Files\nodejs;" + $env:PATH
  npm.cmd run build
  ```

## Pending One-Time Check
- If not yet run in Supabase SQL Editor, execute the 3 `ALTER TABLE` lines from `backend/supabase_schema.sql` to add `email`, `password_hash`, and `role` to `public.ml_users`:
  ```sql
  ALTER TABLE public.ml_users ADD COLUMN IF NOT EXISTS email TEXT UNIQUE;
  ALTER TABLE public.ml_users ADD COLUMN IF NOT EXISTS password_hash TEXT NOT NULL DEFAULT '';
  ALTER TABLE public.ml_users ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'user';
  ```
