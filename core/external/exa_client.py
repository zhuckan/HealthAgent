import logging

from exa_py import Exa

from config import settings

logger = logging.getLogger(__name__)

_exa: Exa | None = None


def _get_exa() -> Exa:
    global _exa
    if _exa is None:
        if not settings.EXA_API_KEY:
            raise RuntimeError("EXA_API_KEY не задан в .env")
        _exa = Exa(api_key=settings.EXA_API_KEY)
    return _exa


def search_food_macros(name: str, brand: str | None = None) -> str | None:
    query = f"{brand + ' ' if brand else ''}{name} калорийность КБЖУ на 100 грамм"
    try:
        results = _get_exa().search(
            query,
            type="auto",
            num_results=settings.EXA_NUM_RESULTS,
            include_domains=settings.EXA_TRUSTED_DOMAINS,
            contents={"highlights": True},
        )
    except Exception as e:
        logger.warning("Exa search failed: %s", e)
        return None

    if not results.results:
        return None

    texts = []
    for r in results.results:
        snippet = ""
        if getattr(r, "highlights", None):
            snippet = r.highlights[0]
        elif getattr(r, "text", None):
            snippet = r.text[:500]
        if snippet:
            texts.append(f"--- {r.title} ({r.url}) ---\n{snippet}")

    return "\n\n".join(texts) if texts else None