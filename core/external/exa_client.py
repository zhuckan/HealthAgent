from exa_py import Exa
from config import settings

exa = Exa(api_key=settings.EXA_API_KEY)

TRUSTED_DOMAINS = [
    "calorizator.ru", "health-diet.ru",
    "openfoodfacts.org", "skurikhin.ru", "fitness100.com",
]

def search_food_macros(name: str, brand: str | None = None):
    query = f"{brand + ' ' if brand else ''}{name} калорийность КБЖУ на 100 грамм"
    try:
        results = exa.search(
            query, type="auto", num_results=3,
            include_domains=TRUSTED_DOMAINS,
            contents={"highlights": True},
        )
    except Exception:
        return None

    if not results.results:
        return None

    # Отдаём текст — LLM извлечёт КБЖУ (в food_lookup.py)
    texts = []
    for r in results.results:
        snippet = r.highlights[0] if r.highlights else getattr(r, "text", "")[:500]
        texts.append(f"--- {r.title} ({r.url}) ---\n{snippet}")
    return "\n\n".join(texts)