"""
Semantic memory layer.

SQLite (database.py) отвечает на точные вопросы: "сколько ккал вчера".
Qdrant (этот модуль) отвечает на смысловые: "что я ела похожего на это".
Если Qdrant недоступен — все функции молча возвращают пустой список,
бот продолжает работать на SQLite.
"""
import logging
import uuid
from datetime import datetime
from typing import List

from fastembed import TextEmbedding
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from config import settings

logger = logging.getLogger(__name__)

client = QdrantClient(url=settings.QDRANT_URL)
_embedder = TextEmbedding(model_name="intfloat/multilingual-e5-large")

VECTOR_SIZE = 1024

COLL_FOOD = "food_memory"
COLL_WEIGHT = "weight_memory"
COLL_PLANS = "meal_plan_memory"
COLL_CHAT = "chat_memory"

_rag_enabled = True


def _embed(text: str) -> List[float]:
    return list(_embedder.embed([text]))[0].tolist()


def init_rag() -> bool:
    """Создаёт коллекции. Если Qdrant недоступен — отключает RAG, не падает."""
    global _rag_enabled
    try:
        for name in (COLL_FOOD, COLL_WEIGHT, COLL_PLANS, COLL_CHAT):
            if not client.collection_exists(name):
                client.create_collection(
                    collection_name=name,
                    vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
                )
                logger.info("Created Qdrant collection %s", name)
        _rag_enabled = True
        return True
    except Exception as e:
        logger.warning("RAG disabled (Qdrant not available): %s", e)
        _rag_enabled = False
        return False


def _upsert(collection: str, text: str, payload: dict) -> None:
    if not _rag_enabled:
        return
    try:
        client.upsert(
            collection_name=collection,
            points=[PointStruct(id=str(uuid.uuid4()), vector=_embed(text), payload=payload)],
        )
    except Exception as e:
        logger.warning("Qdrant upsert failed (%s): %s", collection, e)


def _search(collection: str, query: str, limit: int) -> List[dict]:
    if not _rag_enabled:
        return []
    try:
        result = client.query_points(
            collection_name=collection,
            query=_embed(query),
            limit=limit,
        )
        return [hit.payload for hit in result.points]
    except Exception as e:
        logger.warning("Qdrant search failed (%s): %s", collection, e)
        return []


# --- Food memory ---

def save_food_entry(
    date: str,
    time: str,
    slot: str,
    items: list[dict],
    meal: dict,
) -> None:
    summary = ", ".join(f"{i['name']} {i['grams']}г" for i in items)
    text = (
        f"{date} {time} {slot}: {summary}. "
        f"Итого {meal['kcal']:.0f} ккал, Б {meal['protein']:.0f}, "
        f"Ж {meal['fat']:.0f}, У {meal['carbs']:.0f}."
    )
    _upsert(COLL_FOOD, text, {
        "date": date, "time": time, "slot": slot,
        "items": items, "meal": meal,
    })


def find_similar_foods(query: str, limit: int = 3) -> List[dict]:
    return _search(COLL_FOOD, query, limit)


# --- Weight memory ---

def save_weight_entry(
    date: str,
    time: str,
    weight: float,
    period: str,
    context: dict | None = None,
) -> None:
    text = f"{date} {time} {period}: вес {weight} кг."
    _upsert(COLL_WEIGHT, text, {
        "date": date, "time": time, "weight": weight,
        "period": period, "context": context or {},
    })


def find_similar_weights(query: str, limit: int = 3) -> List[dict]:
    return _search(COLL_WEIGHT, query, limit)


# --- Meal plans memory ---

def save_meal_plan(plan: dict, status: str = "shown") -> None:
    text = "Меню на 3 дня. "
    for day in plan.get("days", []):
        text += f"{day.get('date', '')}: "
        for meal in day.get("meals", []):
            text += f"{meal.get('slot', '')} {meal.get('name', '')} ({meal.get('kcal', 0):.0f} ккал); "
    _upsert(COLL_PLANS, text, {
        "plan": plan,
        "status": status,
        "saved_at": datetime.now().isoformat(),
    })


def find_similar_meal_plans(query: str, limit: int = 3) -> List[dict]:
    return _search(COLL_PLANS, query, limit)


# --- Chat memory ---

def save_chat(user_message: str, bot_message: str) -> None:
    text = f"Пользователь: {user_message}. Ответ: {bot_message[:500]}"
    _upsert(COLL_CHAT, text, {
        "user_message": user_message,
        "bot_message": bot_message,
        "date": datetime.now().isoformat(),
    })


def find_similar_chat(query: str, limit: int = 3) -> List[dict]:
    return _search(COLL_CHAT, query, limit)