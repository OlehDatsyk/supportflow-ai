"""
SupportFlow AI - Configuration
Was made by Oleh Datsyk

Centralizes environment variables, default settings, and constant lists
used across the application. All secrets are read from environment
variables only -- nothing is ever hardcoded here.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from a local .env file if present.
# On Render (and other hosts) real environment variables are injected
# directly, so load_dotenv() simply becomes a no-op there.
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# --------------------------------------------------------------------------
# General
# --------------------------------------------------------------------------
APP_NAME = "SupportFlow AI"
APP_TAGLINE = "AI Customer Support Workflow"
APP_AUTHOR = "Was made by Oleh Datsyk"
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------
# Defaults to a local SQLite file for development. Set DATABASE_URL to a
# PostgreSQL connection string (e.g. on Render) to use Postgres instead --
# no other code changes are required because SQLAlchemy abstracts the
# dialect away.
DEFAULT_SQLITE_PATH = DATA_DIR / "supportflow.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_SQLITE_PATH}")

# --------------------------------------------------------------------------
# AI Provider credentials & models
# --------------------------------------------------------------------------
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-20241022")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

AI_REQUEST_TIMEOUT_SECONDS = float(os.getenv("AI_REQUEST_TIMEOUT_SECONDS", "30"))

# Default fallback order used in "Automatic" mode. Providers without a
# configured API key are skipped automatically.
DEFAULT_PROVIDER_ORDER = ["openai", "anthropic", "gemini"]

# --------------------------------------------------------------------------
# Confidence thresholds (overridable at runtime via the Settings table /
# the Settings page in the UI -- these are only the initial defaults).
# --------------------------------------------------------------------------
DEFAULT_AUTO_RESOLVE_THRESHOLD = 90.0
DEFAULT_HUMAN_REVIEW_THRESHOLD = 70.0

# --------------------------------------------------------------------------
# Domain constants
# --------------------------------------------------------------------------
CATEGORIES = [
    "Billing", "Technical Support", "Account", "Login", "Subscription",
    "Product", "Refund", "Shipping", "Complaint", "Feature Request",
    "General Question", "Other",
]

SENTIMENTS = ["Positive", "Neutral", "Negative", "Angry", "Urgent"]

PRIORITIES = ["Low", "Medium", "High", "Critical"]

STATUSES = [
    "New", "Processing", "Waiting for Customer", "Waiting for Human",
    "Resolved", "Closed",
]

TICKET_SOURCES = ["customer_form", "simulator", "api"]

# Keywords used purely as a defensive, local safety-net signal (NOT a
# replacement for AI classification) -- e.g. to avoid under-prioritizing a
# ticket when every AI provider is unavailable.
CRITICAL_KEYWORDS = [
    "security breach", "hacked", "data breach", "completely inaccessible",
    "entire business", "all my data", "unauthorized access", "fraud",
    "cannot access anything", "system down", "compromised",
]
HIGH_KEYWORDS = [
    "cannot log in", "can't log in", "locked out", "charged twice",
    "double charged", "not working", "urgent", "asap", "cancel my account",
]

# --------------------------------------------------------------------------
# CORS (kept permissive for a portfolio demo; tighten for production use)
# --------------------------------------------------------------------------
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*")
