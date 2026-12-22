# Architecture — PS-EDU-04 Adaptive Diagnostic Learning Engine

This document outlines the system architecture, ML methodology, data model, and extension path to the real **NeurIPS 2020 Education Challenge (Eedi)** dataset.

## 1. System Overview

```mermaid
flowchart TB
    subgraph Client["Frontend (React + Vite + Tailwind + Recharts)"]
        Quiz["Adaptive Diagnostic Quiz"]
        Report["Diagnostic Report & Study Plan"]
        Dash["Misconception & Cohort Hub"]
        Bench["Model Benchmark Lab"]
    end

    subgraph API["Backend (FastAPI + Pydantic v2)"]
        Routers["REST Routers (/api/*)"]
        Engine["DiagnosticEngine Service"]
    end

    subgraph ML["Adaptive ML Engine (Pure Python / Zero Heavy Deps)"]
        IRT["2PL IRT Calibrator & MAP Updater"]
        BKT["Per-Concept BKT Tracker"]
        Misc["Beta Misconception Posterior"]
        Sel["Hybrid Adaptive Selector"]
        Eval["Offline Holdout & Sim Evaluator"]
    end

    subgraph Store["Persistence & Data"]
        CSV["data/sample_eedi_mini.csv & responses"]
        DB["SQLite (diagnostic.db)"]
    end

    Client <-->|"JSON / HTTP (Vite proxy in dev)"| Routers
    Routers --> Engine
    Engine --> ML
    Engine <--> DB
    CSV --> Engine
```

## 2. ML Methodology

### 2.1 2-Parameter Logistic Item Response Theory (`backend/app/ml/irt.py`)
Each item $j$ has difficulty $b_j$ and discrimination $a_j$; each student $i$ has latent ability $\theta_i \in [-3.5, 3.5]$:

$$P(\text{correct}_{ij} = 1 \mid \theta_i) = \sigma\bigl(a_j(\theta_i - b_j)\bigr) = \frac{1}{1 + \exp\bigl(-a_j(\theta_i - b_j)\bigr)}$$

- **Offline Calibration**: Alternating regularized Newton-Raphson updates fit $(a_j, b_j)$ and historical abilities $\theta_i$ with $\mathcal{N}(0, 1)$ prior identifiability centering.
- **Online Ability Estimation**: After each live response, $\theta$ is updated via MAP Newton-Raphson, yielding a closed-form posterior standard error:

$$\text{SE}(\theta) = \frac{1}{\sqrt{\sigma_0^{-2} + \sum_{q \in \text{answered}} I_q(\theta)}}, \quad I_q(\theta) = a_q^2 P_q(1 - P_q)$$

### 2.2 Bayesian Knowledge Tracing (`backend/app/ml/bkt.py`)
Per-concept mastery $P(L_t)$ updates using standard BKT parameters (`p_init=0.35`, `p_learn=0.14`, `p_slip=0.10`, `p_guess=0.22`), followed by the learning transition:

$$P(L_t \mid \text{obs}_t) = P(L_{t-1} \mid \text{obs}_t) + \bigl(1 - P(L_{t-1} \mid \text{obs}_t)\bigr) \cdot p_T$$

Concept uncertainty is measured via normalized Bernoulli entropy $H(P(L)) \in [0, 1]$, peaking at $P(L) = 0.5$.

### 2.3 Distractor-Aware Misconception Diagnosis (`backend/app/ml/misconceptions.py`)
Inspired by **NeurIPS 2020 Education Challenge Task 2** (predicting the exact distractor chosen):
- Every wrong option (`A`–`D`) carries a structured misconception code, description, category, and remediation tip.
- Each student maintains a Beta posterior $\text{Beta}(\alpha_m, \beta_m)$ initialized from empirical cohort rates.
- Selecting a distractor mapped to misconception $m$ adds evidence $\alpha_m \mathrel{+}= 2.2$; answering correctly on an item exposing $m$ adds $\beta_m \mathrel{+}= 0.9$.
- Status transitions: `monitoring` → `suspected` (≥1 trigger, posterior ≥0.35) → `confirmed` (≥2 triggers, posterior ≥0.55) or `cleared`.

### 2.4 Hybrid Adaptive Question Selector (`backend/app/ml/selector.py`)
Every unanswered question $q$ is scored by a transparent weighted objective:

$$\text{Score}(q) = 0.34 \cdot \tilde{I}_q(\theta) + 0.24 \cdot H(P(L_{c_q})) + 0.27 \cdot G_{\text{misc}}(q) + 0.15 \cdot \text{Coverage}(c_q)$$

where:
- $\tilde{I}_q(\theta)$ is min-max normalized Fisher Information across remaining candidates.
- $H(P(L_{c_q}))$ targets concepts with highest mastery uncertainty.
- $G_{\text{misc}}(q)$ boosts questions containing distractors that probe currently suspected misconceptions (confirming or refuting hypotheses quickly).
- $\text{Coverage}(c_q) = \frac{1}{1 + 1.4 \cdot \text{attempts}(c_q)}$ promotes balanced topic exploration early in a session.

The selector also supports `irt`, `bkt`, and `random` modes for live A/B comparison and offline benchmarking.

## 3. SQLite Schema (`backend/app/db.py`)

| Table | Purpose |
| --- | --- |
| `students` | Pre-seeded demo learners & newly created profiles |
| `sessions` | Session config, strategy, live $\theta$, SE, serialized BKT mastery map |
| `session_responses` | Ordered response log with chosen distractor, misconception ID, timing, $\theta$/SE trace |
| `benchmark_cache` | Cached output from the simulated adaptive benchmark lab |

## 4. Verification Strategy

- `backend/tests/test_data_loader.py`: Schema completeness, distractor coverage, summary integrity.
- `backend/tests/test_ml_models.py`: Fisher info peak, MAP monotonicity, BKT bounds/entropy, misconception detection, holdout ROC-AUC.
- `backend/tests/test_selector.py`: Multi-strategy execution, no-repeat guarantee, misconception probe scoring.
- `backend/tests/test_api.py`: End-to-end FastAPI lifecycle against an isolated temporary SQLite database.
