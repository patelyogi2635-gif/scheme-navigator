"""
agents/llm.py
─────────────
Groq LLM singleton — one client, reused by all agents.
Model: llama-3.3-70b-versatile (free tier, fast, capable)
"""
from groq import Groq
from config.settings import settings
from utils.logger import logger

_client: Groq | None = None


def get_llm() -> Groq:
    global _client
    if _client is None:
        if not settings.GROQ_API_KEY:
            raise ValueError(
                "GROQ_API_KEY is missing.\n"
                "1. Get free key at https://console.groq.com\n"
                "2. Add to your .env file:  GROQ_API_KEY=your_key_here"
            )
        _client = Groq(api_key=settings.GROQ_API_KEY)
        logger.info(f"Groq client ready — model: {settings.GROQ_MODEL}")
    return _client


def chat(system: str, user: str, temperature: float | None = None) -> str:
    """
    Single-turn LLM call. Returns assistant message text.
    All agents use this — keeps Groq calls consistent.
    """
    client = get_llm()
    response = client.chat.completions.create(
        model=settings.GROQ_MODEL,
        temperature=temperature if temperature is not None else settings.GROQ_TEMPERATURE,
        max_tokens=settings.GROQ_MAX_TOKENS,
        messages=[
            {"role": "system",  "content": system},
            {"role": "user",    "content": user},
        ],
    )
    return response.choices[0].message.content.strip()