"""
api/session.py
──────────────
In-memory session store for multi-turn conversations.
Keyed by phone number (WhatsApp) or session_id (web).
Auto-expires after 30 minutes of inactivity.
"""
from __future__ import annotations
import time
from typing import Dict, Any, Optional

SESSION_TTL = 30 * 60   # 30 minutes

class SessionStore:
    def __init__(self):
        self._store: Dict[str, Dict[str, Any]] = {}

    def _purge_expired(self):
        now = time.time()
        expired = [k for k, v in self._store.items() if now - v["last_active"] > SESSION_TTL]
        for k in expired:
            del self._store[k]

    def get(self, session_id: str) -> Dict[str, Any]:
        self._purge_expired()
        if session_id not in self._store:
            self._store[session_id] = {
                "profile":      {},
                "history":      [],
                "last_active":  time.time(),
            }
        return self._store[session_id]

    def update_profile(self, session_id: str, profile: dict):
        sess = self.get(session_id)
        sess["profile"].update(profile)
        sess["last_active"] = time.time()

    def add_history(self, session_id: str, role: str, text: str):
        sess = self.get(session_id)
        sess["history"].append({"role": role, "text": text})
        sess["last_active"] = time.time()

    def clear(self, session_id: str):
        if session_id in self._store:
            del self._store[session_id]


store = SessionStore()