# PS-EDU-04: Personalised Learning Through Intelligent Diagnostic Question Selection

A full-stack adaptive diagnostic learning platform inspired by the **NeurIPS 2020 Education Challenge (Eedi diagnostic questions)**. Instead of only scoring right/wrong, **DiagnostiQ** maps every wrong distractor to a specific mathematical misconception, updates student ability ($\theta$) and per-concept mastery in real time, and selects the next highest-information question using Bayesian **Expected Information Gain (Mutual Information)** with transparent explanations.

---

## Key Features

- **Active EIG Diagnostic Selection (`backend/ml/selector.py`)**: Computes exact Bayesian Mutual Information $I(\Theta; Y_q \mid \mathcal{D})$ in bits, blended with uncertainty sampling, misconception probing, and topic coverage constraints.
- **Hybrid Knowledge Tracing (`backend/ml/knowledge_tracing.py`)**: Combines **2PL Item Response Theory (IRT)** (regularized calibration + MAP ability estimation + discrete posterior grid) with per-concept **Bayesian Knowledge Tracing (BKT)**.
- **Distractor-Aware Misconception Diagnosis (`backend/ml/misconception_detector.py`)**: Predicts both `P(correct)` and full A–D distractor probabilities using historical priors, Beta misconception posteriors, and option-text/metadata similarity.
- **Interactive Adaptive Quiz UI (`frontend/`)**: Includes a confidence calibration selector (*Guessing / Unsure / Confident / Certain*), an expandable **"Information Gain (+bits)"** badge, instant distractor misconception feedback, a live Knowledge Panel ($\theta$, SE, concept mastery bars, questions remaining), a **Personalised Learning Pathway & Report**, and an **Adaptive vs. Random Benchmark** lab.

---

## One-Command Quick Start

### Backend (FastAPI on port `8000`)

From the repository root (assuming `backend/.venv` is created with `pip install -r backend/requirements.txt`):

```powershell
cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

> First-time setup if `.venv` doesn't exist yet:
> ```powershell
> cd backend; python -m venv .venv; .\.venv\Scripts\pip.exe install -r requirements.txt; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
> ```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### Frontend (React + Vite + Tailwind + Recharts on port `5173`)

Requires **Node.js 18+ (LTS)**. From the repository root:

```powershell
cd frontend; npm install; npm run dev
```

Open `http://localhost:5173`. Vite proxies `/health`, `/concepts`, `/sessions`, `/evaluate`, and `/api` directly to `http://127.0.0.1:8000`.

### Run Backend Tests & Offline Evaluation

```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest
```

Run the standalone ML benchmark report (`ROC-AUC`, `MRR`, `Top-1`, and questions-to-convergence):

```powershell
cd backend; .\.venv\Scripts\python.exe -m ml.evaluate
```

---

## Synthetic Demo Data vs. Real NeurIPS 2020 Eedi Data

> **Important Distinction**
> - **Synthetic Demo Data (Included by Default)**: `data/sample_eedi_mini.csv` (48 verified MCQs across 4 math strands, 12 concepts, and 23 misconceptions) and `data/sample_student_responses.csv` (2,788 simulated student responses across 80 learners) are **synthetically generated** for immediate, self-contained local demos and reproducible testing. Each distractor is explicitly authored with a mathematical misconception label and remediation tip.
> - **Real NeurIPS 2020 Eedi Data (Optional Drop-In)**: Not bundled due to dataset size and licensing. If you place the official Eedi CSVs (`train_task_1_2.csv`, `question_metadata_task_1_2.csv`, `subject_metadata.csv`) into `data/raw/` (git-ignored), `ml/data_loader.py` automatically detects and loads them on startup.
>   - Note that the public Eedi tabular release provides `QuestionId` / `SubjectId` / `AnswerValue` rather than raw question text or authored distractor explanations; use `backend/scripts/convert_eedi.py` if you want to export a converted canonical CSV subset.

---

## REST API & Sample Examples

### Core Diagnostic Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Service status, dataset source, counts, and `seeded_session_id` |
| `GET` | `/concepts` | Concept mastery definitions, BKT parameters, thresholds, and misconceptions |
| `POST` | `/sessions/start` | Create a learner session and return the initial adaptive question |
| `POST` | `/sessions/{session_id}/answer` | Record answer, update mastery & misconceptions, return diagnosis + next question |
| `GET` | `/sessions/{session_id}/report` | Personalised learning pathway, weak concepts, misconceptions, practice order |
| `POST` | `/evaluate/benchmark` | Run Adaptive vs. Random/Linear benchmark and return chart metrics |

Additional cohort analytics & question bank endpoints are also available under `/api/analytics/overview`, `/api/questions`, and `/api/students`.

### Sample API Walkthrough (PowerShell / JSON)

**1. Start an adaptive session (`POST /sessions/start`)**

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/sessions/start" `
  -ContentType "application/json" `
  -Body '{"learner_name":"Aarav Sharma","subject_filter":"All Subjects","max_questions":5,"strategy":"active_eig"}'
```

Sample response (abbreviated):

```json
{
  "session_id": "diag-7f9a31c20b",
  "learner_name": "Aarav Sharma",
  "strategy": "active_eig",
  "max_questions": 5,
  "ability_theta": 0.0,
  "ability_se": 1.0,
  "next_question": {
    "question_id": "Q014",
    "step_number": 1,
    "concept_name": "Distributive Property & Expanding",
    "question_text": "Expand 5(2y - 3).",
    "options": { "A": "10y - 3", "B": "10y - 15", "C": "7y - 15", "D": "10y + 15" },
    "predicted_p_correct": 0.521,
    "expected_information_gain_bits": 0.2418
  }
}
```

**2. Submit an answer (`POST /sessions/{session_id}/answer`)**

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/sessions/diag-7f9a31c20b/answer" `
  -ContentType "application/json" `
  -Body '{"question_id":"Q014","selected_option":"A","response_time_ms":9400}'
```

Sample response (abbreviated):

```json
{
  "session_id": "diag-7f9a31c20b",
  "step": 1,
  "completed": false,
  "diagnosis": {
    "is_correct": false,
    "correct_option": "B",
    "theta_before": 0.0,
    "theta_after": -0.5812,
    "mastery_before": 0.35,
    "mastery_after": 0.2571,
    "detected_misconception": {
      "misconception_id": "M-ALG-DIST-PARTIAL",
      "name": "Distributes only to the first term inside parentheses",
      "remediation": "Draw arrows from the outside factor to every term inside the brackets and multiply each one.",
      "posterior_probability": 0.5621
    }
  },
  "next_question": { "question_id": "Q006", "step_number": 2 }
}
```

**3. Fetch the personalised report (`GET /sessions/{session_id}/report`)**

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/sessions/diag-7f9a31c20b/report"
```

---

## Repository Structure

```text
.
├── backend/
│   ├── ml/                       # Core modular ML package
│   │   ├── data_loader.py        # Real Eedi CSV loader + synthetic cache fallback
│   │   ├── knowledge_tracing.py  # BKT + 2PL IRT tracker & P(correct) predictor
│   │   ├── misconception_detector.py # Correctness & distractor/misconception predictor
│   │   ├── selector.py           # Active EIG / Mutual Information selector + constraints
│   │   └── evaluate.py           # AUC, MRR/Top-1, convergence vs. baselines CLI
│   ├── app/
│   │   ├── main.py               # FastAPI app, CORS, startup seed & lifespan
│   │   ├── ml_service.py         # DiagnosticMLService + SQLite session persistence
│   │   ├── routers/diagnostic.py # /health, /concepts, /sessions/*, /evaluate/benchmark
│   │   └── routers/              # Extended /api/* catalog & cohort analytics
│   ├── scripts/                  # generate_dataset.py & convert_eedi.py
│   └── tests/                    # 27 pytest unit & TestClient integration tests
├── frontend/                     # React + Vite + Tailwind + Recharts app
├── data/                         # Synthetic CSVs + git-ignored raw/ folder
└── docs/ARCHITECTURE.md          # System diagram & mathematical derivations
```
