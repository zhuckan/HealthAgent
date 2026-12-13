# RedPill Health

A local Telegram bot for weight and nutrition tracking.
Single user, data stored in SQLite, semantic memory in Qdrant.
LLM requests go through Gemini with automatic fallback.
No emoji in code — they appear only in messages sent to the user.

## Features

- Log morning and evening weight.
- Log meals in free form: "buckwheat Uvelka 150g, chicken 100g".
- Cascading nutrition lookup: local cache -> OpenFoodFacts -> Exa + LLM.
- Calculate macros per 100g and totals per meal.
- Warm personalized comment after each entry.
- Generate a 3-day meal plan tailored to goals and preferences.
- Semantic memory: every entry is embedded and stored in Qdrant, so the agent
  remembers similar meals, weight patterns, and past plans.
- Guardrails: no unsafe deficit suggestions, eating-disorder signal detection.

## Installation

1. Install Python 3.12.
2. Create a virtual environment: `python -m venv .venv && source .venv/bin/activate`.
3. Install dependencies: `pip install -r requirements.txt`.
4. Copy `.env.example` to `.env` and fill in:
   - `TELEGRAM_BOT_TOKEN` — from @BotFather;
   - `TELEGRAM_USER_ID` — from @userinfobot;
   - `GEMINI_API_KEY` — aistudio.google.com;
   - `EXA_API_KEY` — exa.ai;
   - `QDRANT_HOST` — default `http://localhost:6333`.
5. Start Qdrant (for semantic memory): `docker compose up -d`.
   Skip this step if you only want SQLite storage — the bot works either way.

## First Run

```bash
python -m scripts.init_profile
python -m scripts.seed_food_cache
python bot.py
```

`init_profile` computes BMR, TDEE, and target macros from `user_profile.json`.
`seed_food_cache` loads 39 base products into the local cache so the most
frequent requests never hit the network.

## Structure

```
bot.py                  — Telegram bot entry point
config/                 — settings
core/                   — parser, food lookup, LLM client, RAG memory, guardrails
knowledge_base/         — coach frame and personal preferences
scripts/                — init_profile, seed_food_cache
user_profile.json       — user profile (edited manually)
health_cache.db         — SQLite database (created automatically)
qdrant_storage/         — Qdrant data (created automatically by Docker)
```

## Semantic Memory (RAG)

Two storage layers work together:

- **SQLite** (`health_cache.db`) answers exact questions: "how many calories
  yesterday", "average weight over 14 days".
- **Qdrant** (vector database) answers semantic questions: "when did I eat
  salmon last time", "which meals did the agent suggest before", "when did my
  weight plateau".

Every food entry, weight entry, meal plan, and chat exchange is embedded with
`intfloat/multilingual-e5-large` (runs locally via fastembed, no API cost).
Before each reply the agent retrieves the top-K similar memories and adds them
to the prompt.

If Qdrant is not running, the bot falls back to SQLite-only mode automatically.

## Models

Default chain: `gemini-3.8-flash` -> `gemini-2.0-flash` -> `gemini-2.0-flash-lite`.
Override via `.env` (`GEMINI_PRIMARY_MODEL`, `GEMINI_FALLBACK_MODEL`,
`GEMINI_FALLBACK_LITE_MODEL`).
On 429/503 a circuit breaker opens for 60 seconds and the next call skips the
primary model.

## License

Private project, local use only.