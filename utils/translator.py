"""
utils/translator.py — Multilingual support
Uses deep-translator (free, no API key needed).

Flow:
  detect language → translate to English → run agent → translate back
"""
from __future__ import annotations
from deep_translator import GoogleTranslator
from langdetect import detect, DetectorFactory
from utils.logger import logger

DetectorFactory.seed = 42   # reproducible detection

# Map langdetect codes → display names
LANG_NAMES = {
    "en": "English",  "hi": "Hindi",    "gu": "Gujarati",
    "ta": "Tamil",    "te": "Telugu",   "mr": "Marathi",
    "bn": "Bengali",  "pa": "Punjabi",  "kn": "Kannada",
    "ml": "Malayalam","ur": "Urdu",     "or": "Odia",
}

def detect_language(text: str) -> str:
    """Returns ISO 639-1 code e.g. 'hi', 'gu', 'en'"""
    try:
        code = detect(text)
        logger.info(f"Detected language: {code} ({LANG_NAMES.get(code, code)})")
        return code
    except Exception:
        return "en"

def to_english(text: str, source_lang: str) -> str:
    """Translate any Indian language → English."""
    if source_lang == "en":
        return text
    try:
        translated = GoogleTranslator(source=source_lang, target="en").translate(text)
        logger.info(f"Translated [{source_lang}→en]: '{text[:50]}' → '{translated[:50]}'")
        return translated or text
    except Exception as e:
        logger.warning(f"Translation failed: {e}, using original")
        return text

def from_english(text: str, target_lang: str) -> str:
    """Translate English → target language."""
    if target_lang == "en":
        return text
    try:
        # Split into chunks (GoogleTranslator has 5000 char limit)
        chunks, size = [], 4000
        for i in range(0, len(text), size):
            chunks.append(text[i:i+size])

        translated_chunks = []
        for chunk in chunks:
            t = GoogleTranslator(source="en", target=target_lang).translate(chunk)
            translated_chunks.append(t or chunk)

        result = "".join(translated_chunks)
        logger.info(f"Translated [en→{target_lang}]: {len(text)} → {len(result)} chars")
        return result
    except Exception as e:
        logger.warning(f"Back-translation failed: {e}, returning English")
        return text

def translate_pipeline(user_input: str) -> tuple[str, str]:
    """
    Detect language and translate to English.
    Returns (english_text, detected_language_code)
    """
    lang = detect_language(user_input)
    english = to_english(user_input, lang)
    return english, lang