"""
api/main.py — YojanaAI FastAPI Backend
Run: uvicorn api.main:app --reload --port 8000
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional

from graph.navigator_graph import run_agent
from api.session import store
from utils.logger import logger

app = FastAPI(title="YojanaAI API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


# ── Schemas ───────────────────────────────────────────────────
class QueryRequest(BaseModel):
    message:    str
    session_id: Optional[str] = "web-default"
    profile:    Optional[dict] = None

class QueryResponse(BaseModel):
    session_id:         str
    profile:            dict
    followup_question:  Optional[str]
    eligible_schemes:   list
    final_response:     str
    scheme_count:       int
    error:              Optional[str]


# ── Health ────────────────────────────────────────────────────
@app.get("/")
def root():
    return {"service": "YojanaAI API", "status": "online", "version": "1.0.0"}

@app.get("/health")
def health():
    return {"status": "healthy"}


# ── Web query ─────────────────────────────────────────────────
@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest):
    sid     = req.session_id or "web-default"
    sess    = store.get(sid)
    profile = req.profile or sess["profile"]
    logger.info(f"[WEB] session={sid} | message='{req.message[:60]}'")
    store.add_history(sid, "user", req.message)

    try:
        result = run_agent(req.message, profile)
    except Exception as e:
        logger.error(f"Agent error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    if result.get("profile"):
        store.update_profile(sid, result["profile"])

    followup      = result.get("followup_question")
    response_text = result.get("final_response", "")
    store.add_history(sid, "bot", followup or response_text)

    return QueryResponse(
        session_id        = sid,
        profile           = store.get(sid)["profile"],
        followup_question = followup,
        eligible_schemes  = result.get("eligible_schemes", []),
        final_response    = response_text,
        scheme_count      = len(result.get("eligible_schemes", [])),
        error             = result.get("error"),
    )


# ── WhatsApp webhook ──────────────────────────────────────────
def _twiml(message: str) -> Response:
    safe = (message
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;"))
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f"<Response><Message>{safe}</Message></Response>"
    )
    return Response(content=xml, media_type="application/xml")


def _format_whatsapp(result: dict) -> str:
    if result.get("followup_question"):
        return f"🤖 {result['followup_question']}"

    schemes = result.get("eligible_schemes", [])
    if not schemes:
        return "😔 No matching schemes found.\n\nPlease share:\n• Your state\n• Annual income\n• Occupation"

    urgency_emoji = {"urgent":"🔴","soon":"🟡","open":"🟢","unknown":"⚪","expired":"⛔"}
    lines = [f"🇮🇳 Found *{len(schemes)} schemes* for you!\n"]

    for i, s in enumerate(schemes[:5], 1):
        urg      = urgency_emoji.get(s.get("deadline_urgency", "unknown"), "⚪")
        days     = s.get("days_remaining", -1)
        days_txt = f" ({days} days left!)" if s.get("deadline_urgency") in ("urgent","soon") and days > 0 else ""
        benefits = str(s.get("benefits") or "")[:120]
        missing  = s.get("missing_documents", [])

        lines.append(f"{urg} *{i}. {s.get('name','')}*{days_txt}")
        if benefits:
            lines.append(f"   💰 {benefits}")
        lines.append(f"   {'❗ Need: ' + ', '.join(missing[:2]) if missing else '✅ All documents ready!'}")
        lines.append(f"   🔗 {s.get('apply_url','')}")
        lines.append("")

    if len(schemes) > 5:
        lines.append(f"_...and {len(schemes)-5} more. Visit myscheme.gov.in_")
    lines.append("📞 Helpline: 14567 (free)")
    return "\n".join(lines)


@app.post("/whatsapp")
async def whatsapp_webhook(request: Request):
    form       = await request.form()
    body       = str(form.get("Body", "")).strip()
    sender     = str(form.get("From", "unknown"))
    session_id = sender.replace("whatsapp:", "").replace("+", "")

    if not body:
        return _twiml("Please describe yourself to find government schemes.")

    logger.info(f"[WHATSAPP] from={sender} | msg='{body[:60]}'")
    store.add_history(session_id, "user", body)

    if body.lower() in ("reset", "start over", "restart", "new", "clear"):
        store.clear(session_id)
        return _twiml("🔄 Session reset. Tell me about yourself to find schemes!")

    sess = store.get(session_id)
    try:
        result = run_agent(body, sess["profile"])
    except Exception as e:
        logger.error(f"WhatsApp agent error: {e}")
        return _twiml("❌ Something went wrong. Please try again.")

    if result.get("profile"):
        store.update_profile(session_id, result["profile"])

    reply = _format_whatsapp(result)
    store.add_history(session_id, "bot", reply)
    return _twiml(reply)


# ── Session debug ─────────────────────────────────────────────
@app.get("/session/{session_id}")
def get_session(session_id: str):
    sess = store.get(session_id)
    return {"session_id": session_id, "profile": sess["profile"], "history_count": len(sess["history"])}

@app.delete("/session/{session_id}")
def clear_session(session_id: str):
    store.clear(session_id)
    return {"cleared": session_id}