"""Application configuration and default ML hyperparameters."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


def _load_dotenv_file(env_path: Path) -> None:
    """Populate os.environ from a local .env file without extra dependencies."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


_load_dotenv_file(BASE_DIR / "backend" / ".env")
_load_dotenv_file(BASE_DIR / ".env")

DATA_DIR = Path(os.getenv("EEDI_DATA_DIR", str(BASE_DIR / "data")))
QUESTIONS_CSV = Path(os.getenv("EEDI_QUESTIONS_CSV", str(DATA_DIR / "sample_eedi_mini.csv")))
RESPONSES_CSV = Path(os.getenv("EEDI_RESPONSES_CSV", str(DATA_DIR / "sample_student_responses.csv")))
DB_PATH = Path(os.getenv("EEDI_DB_PATH", str(BASE_DIR / "backend" / "data" / "diagnostic.db")))

# Supabase cloud database settings (loaded from backend/.env)
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()

# Auth & seeded admin settings (loaded from backend/.env)
AUTH_SECRET = os.getenv("AUTH_SECRET", "diagnostiq-dev-secret-change-in-prod").strip()
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@diagnostiq.local").strip().lower()
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "Admin").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123").strip()

# Default 2PL IRT hyperparameters
IRT_THETA_MIN = -3.5
IRT_THETA_MAX = 3.5
IRT_PRIOR_MEAN = 0.0
IRT_PRIOR_VAR = 1.0

# Default BKT hyperparameters
BKT_P_INIT = 0.35
BKT_P_LEARN = 0.14
BKT_P_SLIP = 0.10
BKT_P_GUESS = 0.22

# Default Hybrid Adaptive Selector weights (normalized to sum to 1.0)
SELECTOR_WEIGHTS = {
    "fisher_info": 0.34,
    "bkt_entropy": 0.24,
    "misconception_probe": 0.27,
    "coverage_bonus": 0.15,
}

# CORS origins for local Vite dev servers
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if origin.strip()
]

# Pre-seeded demo student profiles (names + target archetypes for realistic initial state)
DEMO_STUDENTS = [
    {"student_id": "stu-maya", "display_name": "Maya Patel", "grade_level": "Year 8", "archetype": "Fraction & percentage misconceptions"},
    {"student_id": "stu-lucas", "display_name": "Lucas Chen", "grade_level": "Year 9", "archetype": "Developing algebra learner"},
    {"student_id": "stu-zara", "display_name": "Zara Ahmed", "grade_level": "Year 8", "archetype": "Strong arithmetic, sign errors"},
]
