import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_USER_ID = int(os.getenv("TELEGRAM_USER_ID", 0))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
EXA_API_KEY = os.getenv("EXA_API_KEY")

QDRANT_URL = os.getenv("QDRANT_HOST", "http://localhost:6333")

# Коллекции Qdrant
QDRANT_FOOD_LOG = "food_log"
QDRANT_WEIGHT_LOG = "weight_log"
QDRANT_MEAL_HISTORY = "meal_history"
QDRANT_KNOWLEDGE = "knowledge_base"

# SQLite
DB_PATH = "health_cache.db"

# Файлы
PROFILE_PATH = "user_profile.json"
COACH_FRAME_PATH = "knowledge_base/coach_frame.md"

# Guardrails
BMR_FLOOR_MULTIPLIER = 1.10
ABS_MIN_KCAL = {"male": 1500, "female": 1200}
MAX_DEFICIT_PCT = 25
PROTEIN_PER_KG_MIN = 1.6
PROTEIN_PER_KG_DEFAULT = 1.8
MIN_FAT_PER_KG = 0.6
FIBER_PER_1000_KCAL = 14