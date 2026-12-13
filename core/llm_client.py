"""Gemini-клиент с fallback primary → fallback → lite и circuit breaker."""
import logging
from typing import Tuple

import google.generativeai as genai
from tenacity import (
    retry, retry_if_exception, stop_after_attempt, wait_exponential_jitter,
)

from config import settings

logger = logging.getLogger(__name__)

genai.configure(api_key=settings.GEMINI_API_KEY)

# Транзиентные ошибки, при которых имеет смысл retry/fallback
_TRANSIENT_NAMES = {
    "ResourceExhausted", "ServiceUnavailable", "DeadlineExceeded",
    "TimeoutError", "ConnectionError", "ReadTimeout", "APIError",
}

_circuit_failures = 0
_circuit_open_until = 0.0


def _is_transient(exc: BaseException) -> bool:
    return exc.__class__.__name__ in _TRANSIENT_NAMES


@retry(
    retry=retry_if_exception(_is_transient),
    wait=wait_exponential_jitter(
        initial=settings.LLM_RETRY_INITIAL_WAIT,
        max=settings.LLM_RETRY_MAX_WAIT,
    ),
    stop=stop_after_attempt(settings.LLM_PRIMARY_RETRY_ATTEMPTS),
    reraise=True,
)
def _invoke_primary(prompt: str) -> str:
    model = genai.GenerativeModel(settings.GEMINI_PRIMARY_MODEL)
    resp = model.generate_content(prompt)
    return resp.text.strip()


@retry(
    retry=retry_if_exception(_is_transient),
    wait=wait_exponential_jitter(
        initial=settings.LLM_RETRY_INITIAL_WAIT,
        max=settings.LLM_RETRY_MAX_WAIT,
    ),
    stop=stop_after_attempt(settings.LLM_FALLBACK_RETRY_ATTEMPTS),
    reraise=True,
)
def _invoke_fallback(prompt: str, model_name: str) -> str:
    model = genai.GenerativeModel(model_name)
    resp = model.generate_content(prompt)
    return resp.text.strip()


def generate_text(prompt: str, label: str = "llm") -> Tuple[str, str]:
    """Возвращает (текст, имя_модели). Пробует primary → fallback → lite."""
    global _circuit_failures, _circuit_open_until

    import time
    if time.monotonic() < _circuit_open_until:
        logger.warning("%s: circuit open, skip primary", label)
    else:
        try:
            text = _invoke_primary(prompt)
            _circuit_failures = 0
            logger.info("%s: primary %s", label, settings.GEMINI_PRIMARY_MODEL)
            return text, settings.GEMINI_PRIMARY_MODEL
        except Exception as e:
            if not _is_transient(e):
                logger.error("%s: NOT transient (%s)", label, e.__class__.__name__)
                raise
            _circuit_failures += 1
            if _circuit_failures >= settings.LLM_CIRCUIT_FAILURE_THRESHOLD:
                _circuit_open_until = time.monotonic() + settings.LLM_CIRCUIT_COOLDOWN_SECONDS
            logger.warning("%s: primary down (%s) -> fallback", label, e.__class__.__name__)

    for model_name in (settings.GEMINI_FALLBACK_MODEL, settings.GEMINI_FALLBACK_LITE_MODEL):
        try:
            text = _invoke_fallback(prompt, model_name)
            logger.info("%s: fallback %s", label, model_name)
            return text, model_name
        except Exception as e:
            logger.warning("%s: fallback %s failed (%s)", label, model_name, e.__class__.__name__)

    raise RuntimeError(f"All Gemini models failed for {label}")