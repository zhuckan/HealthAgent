import os
from dotenv import load_dotenv

load_dotenv()

# --- Telegram ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_USER_ID = int(os.getenv("TELEGRAM_USER_ID", "0"))

# --- API keys ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
EXA_API_KEY = os.getenv("EXA_API_KEY", "")

# --- Qdrant ---
QDRANT_URL = os.getenv("QDRANT_HOST", "http://localhost:6333")

# --- Gemini models ---
# Primary - быстрая модель для основных ответов
GEMINI_PRIMARY_MODEL = os.getenv("GEMINI_PRIMARY_MODEL", "gemini-3.8-flash")
# Fallback - если primary исчерпал квоту, используем стабильную 2.5-flash
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.5-flash")
# Fallback Lite - самая легкая и быстрая на случай, если и 2.5 не ответит
GEMINI_FALLBACK_LITE_MODEL = os.getenv("GEMINI_FALLBACK_LITE_MODEL", "gemini-3-flash-preview")

# --- LLM retry / fallback ---
LLM_PRIMARY_RETRY_ATTEMPTS = int(os.getenv("LLM_PRIMARY_RETRY_ATTEMPTS", "1"))
LLM_FALLBACK_RETRY_ATTEMPTS = int(os.getenv("LLM_FALLBACK_RETRY_ATTEMPTS", "3"))
LLM_RETRY_INITIAL_WAIT = float(os.getenv("LLM_RETRY_INITIAL_WAIT", "1"))
LLM_RETRY_MAX_WAIT = float(os.getenv("LLM_RETRY_MAX_WAIT", "8"))
LLM_TIMEOUT_SECONDS = int(os.getenv("LLM_TIMEOUT_SECONDS", "180"))
LLM_MAX_OUTPUT_TOKENS = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "8192"))
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.3"))
LLM_CIRCUIT_FAILURE_THRESHOLD = int(os.getenv("LLM_CIRCUIT_FAILURE_THRESHOLD", "3"))
LLM_CIRCUIT_COOLDOWN_SECONDS = int(os.getenv("LLM_CIRCUIT_COOLDOWN_SECONDS", "60"))

# --- Embeddings / RAG ---
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-large")
VECTOR_SIZE = int(os.getenv("VECTOR_SIZE", "1024"))
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "3"))

# --- SQLite ---
DB_PATH = os.getenv("DB_PATH", "health_cache.db")

# --- Files ---
PROFILE_PATH = os.getenv("PROFILE_PATH", "user_profile.json")
COACH_FRAME_PATH = "knowledge_base/coach_frame.md"
LIKES_PATH = "knowledge_base/personal/likes.md"
DISLIKES_PATH = "knowledge_base/personal/dislikes.md"

# --- Data files ---
FOODS_SEED_PATH = "data/foods_seed.json"
ED_PATTERNS_PATH = "data/ed_patterns.json"

# --- Timezone ---
TIMEZONE = os.getenv("TIMEZONE", "Europe/Moscow")

# --- Guardrails ---
BMR_FLOOR_MULTIPLIER = 1.10
ABS_MIN_KCAL = {"male": 1500, "female": 1200}
MAX_DEFICIT_PCT = 25
PROTEIN_PER_KG_MIN = 1.6
PROTEIN_PER_KG_DEFAULT = 1.8
MIN_FAT_PER_KG = 0.6
FIBER_PER_1000_KCAL = 14
MIN_VALID_WEIGHT_KG = 40.0
MAX_VALID_WEIGHT_KG = 300.0

# --- OpenFoodFacts ---
OFF_SEARCH_DELAY_SECONDS = float(os.getenv("OFF_SEARCH_DELAY_SECONDS", "6.0"))
OFF_TIMEOUT_SECONDS = int(os.getenv("OFF_TIMEOUT_SECONDS", "15"))
OFF_PAGE_SIZE = int(os.getenv("OFF_PAGE_SIZE", "5"))

# --- Exa ---
EXA_TRUSTED_DOMAINS = [
    "calorizator.ru",
    "health-diet.ru",
    "openfoodfacts.org",
    "skurikhin.ru",
    "fitness100.com",
]
EXA_NUM_RESULTS = int(os.getenv("EXA_NUM_RESULTS", "3"))

# --- Sanity bounds for macros per 100g ---
MAX_KCAL_PER_100G = 1000.0
MAX_MACRO_PER_100G = 100.0