import os
from dotenv import load_dotenv

load_dotenv()

# --- Telegram ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_USER_ID = int(os.getenv("TELEGRAM_USER_ID", 0))

# --- API keys ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
EXA_API_KEY = os.getenv("EXA_API_KEY")

# --- Qdrant (единый URL вместо host+port) ---
QDRANT_URL = os.getenv("QDRANT_HOST", "http://localhost:6333")

# --- Модели Gemini (актуальные на декабрь 2026) ---
GEMINI_PRIMARY_MODEL = os.getenv("GEMINI_PRIMARY_MODEL", "gemini-3.8-flash")
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.0-flash")
GEMINI_FALLBACK_LITE_MODEL = os.getenv("GEMINI_FALLBACK_LITE_MODEL", "gemini-2.0-flash-lite")

# --- Retry / fallback ---
LLM_PRIMARY_RETRY_ATTEMPTS = int(os.getenv("LLM_PRIMARY_RETRY_ATTEMPTS", "1"))
LLM_FALLBACK_RETRY_ATTEMPTS = int(os.getenv("LLM_FALLBACK_RETRY_ATTEMPTS", "3"))
LLM_RETRY_INITIAL_WAIT = float(os.getenv("LLM_RETRY_INITIAL_WAIT", "1"))
LLM_RETRY_MAX_WAIT = float(os.getenv("LLM_RETRY_MAX_WAIT", "8"))
LLM_TIMEOUT_SECONDS = int(os.getenv("LLM_TIMEOUT_SECONDS", "180"))
LLM_MAX_OUTPUT_TOKENS = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "8192"))
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.3"))

# --- Circuit breaker ---
LLM_CIRCUIT_FAILURE_THRESHOLD = int(os.getenv("LLM_CIRCUIT_FAILURE_THRESHOLD", "3"))
LLM_CIRCUIT_COOLDOWN_SECONDS = int(os.getenv("LLM_CIRCUIT_COOLDOWN_SECONDS", "60"))

# --- SQLite ---
DB_PATH = "health_cache.db"

# --- Файлы ---
PROFILE_PATH = "user_profile.json"
COACH_FRAME_PATH = "knowledge_base/coach_frame.md"

# --- Guardrails ---
BMR_FLOOR_MULTIPLIER = 1.10
ABS_MIN_KCAL = {"male": 1500, "female": 1200}
MAX_DEFICIT_PCT = 25
PROTEIN_PER_KG_MIN = 1.6
PROTEIN_PER_KG_DEFAULT = 1.8
MIN_FAT_PER_KG = 0.6
FIBER_PER_1000_KCAL = 14