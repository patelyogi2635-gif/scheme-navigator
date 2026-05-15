"""
frontend/app.py — YojanaAI Streamlit UI
Calls FastAPI backend. Supports PDF export + multilingual.
Run: streamlit run frontend/app.py
"""
import sys, uuid, io
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st
import requests

API_URL = "http://localhost:8000"

st.set_page_config(page_title="YojanaAI", page_icon="🇮🇳", layout="centered")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@400;600;700&display=swap');
html,body,[class*="css"]{font-family:'Sora',sans-serif;}
.main{background:#fff;} .block-container{max-width:780px;padding-top:2rem;}
#MainMenu,header,footer{visibility:hidden;}
.top-banner{background:linear-gradient(135deg,#f77f11,#e86207);color:white;padding:1.5rem 2rem;border-radius:16px;margin-bottom:1rem;}
.top-banner h1{font-size:1.6rem;font-weight:700;margin:0;}
.top-banner p{font-size:0.85rem;margin:4px 0 0;opacity:0.9;}
.stats-row{display:flex;gap:12px;margin-bottom:1rem;}
.stat-card{flex:1;background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:12px;text-align:center;}
.stat-num{font-size:1.4rem;font-weight:700;color:#f77f11;}
.stat-lbl{font-size:0.7rem;color:#64748b;margin-top:2px;}
.user-bubble{background:#f77f11;color:white;padding:12px 16px;border-radius:18px 18px 4px 18px;max-width:80%;margin-left:auto;margin-bottom:10px;font-size:0.9rem;}
.bot-bubble{background:#f8fafc;border:1px solid #e2e8f0;color:#1e293b;padding:12px 16px;border-radius:18px 18px 18px 4px;max-width:90%;margin-bottom:10px;font-size:0.9rem;}
.scheme-card{border:1px solid #e2e8f0;border-radius:14px;padding:16px;margin-bottom:12px;background:white;}
.score-badge{background:#fff7ed;color:#f77f11;font-weight:700;padding:4px 10px;border-radius:20px;font-size:0.8rem;}
.doc-have{background:#f0fdf4;color:#166534;padding:3px 8px;border-radius:12px;font-size:0.72rem;display:inline-block;margin:2px;}
.doc-missing{background:#fef2f2;color:#991b1b;padding:3px 8px;border-radius:12px;font-size:0.72rem;display:inline-block;margin:2px;border:1px solid #fecaca;}
.apply-btn{display:inline-block;background:#f77f11;color:white!important;padding:6px 14px;border-radius:8px;text-decoration:none;font-size:0.8rem;font-weight:600;margin-top:8px;}
.lang-badge{background:#e0f2fe;color:#0369a1;padding:2px 8px;border-radius:10px;font-size:0.7rem;font-weight:600;display:inline-block;margin-bottom:6px;}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="top-banner">
  <h1>🇮🇳 YojanaAI</h1>
  <p>Government Scheme Navigator · 150+ Schemes · 10 Languages · Free</p>
</div>
<div class="stats-row">
  <div class="stat-card"><div class="stat-num">150+</div><div class="stat-lbl">Schemes</div></div>
  <div class="stat-card"><div class="stat-num">10+</div><div class="stat-lbl">Languages</div></div>
  <div class="stat-card"><div class="stat-num">28</div><div class="stat-lbl">States</div></div>
  <div class="stat-card"><div class="stat-num">Free</div><div class="stat-lbl">Always</div></div>
</div>
""", unsafe_allow_html=True)

if "messages"   not in st.session_state: st.session_state.messages   = []
if "session_id" not in st.session_state: st.session_state.session_id = str(uuid.uuid4())
if "last_schemes" not in st.session_state: st.session_state.last_schemes = []
if "last_profile"  not in st.session_state: st.session_state.last_profile  = {}

URGENCY = {"urgent":("🔴 URGENT","#dc2626"),"soon":("🟡 SOON","#d97706"),"open":("🟢 OPEN","#16a34a"),"unknown":("⚪","#64748b")}

def scheme_card(s, idx):
    urg_label, urg_color = URGENCY.get(s.get("deadline_urgency","unknown"),("⚪","#64748b"))
    days = s.get("days_remaining",-1)
    days_txt = f" · {days} days left" if days and days>0 and s.get("deadline_urgency") in ("urgent","soon") else ""
    have    = "".join(f'<span class="doc-have">✅ {d}</span>' for d in s.get("already_have",[])[:5])
    missing = "".join(f'<span class="doc-missing">❗ {d}</span>' for d in s.get("missing_documents",[])[:5])
    no_miss = "<span style='color:#16a34a;font-size:0.8rem'>✅ All documents ready!</span>" if not s.get("missing_documents") else ""
    return f"""
<div class="scheme-card">
  <div style="margin-bottom:6px"><span style="color:{urg_color};font-weight:600;font-size:0.8rem">{urg_label}{days_txt}</span></div>
  <div style="display:flex;justify-content:space-between;align-items:flex-start">
    <div><p style="font-weight:700;font-size:0.95rem;margin:0">{idx}. {s.get('name','')}</p>
    <p style="font-size:0.75rem;color:#64748b;margin:2px 0 0">{s.get('ministry','')}</p></div>
    <span class="score-badge">{s.get('eligibility_score',0)}/100</span>
  </div>
  {'<div style="margin-top:8px;font-size:0.82rem;color:#475569"><b>✅ Why:</b> '+s.get("eligibility_reason","")+'</div>' if s.get("eligibility_reason") else ""}
  {'<div style="margin-top:6px;font-size:0.82rem;color:#475569"><b>💰</b> '+str(s.get("benefits",""))[:180]+'</div>' if s.get("benefits") else ""}
  <div style="margin-top:10px">{have}</div>
  <div style="margin-top:4px">{missing}{no_miss}</div>
  <a class="apply-btn" href="{s.get('apply_url','#')}" target="_blank">🔗 Apply Now →</a>
</div>"""

def generate_pdf_bytes(profile, schemes):
    """Generate PDF and return as bytes for download."""
    import tempfile
    from utils.pdf_exporter import generate_pdf
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        path = generate_pdf(profile, schemes, f.name)
    return open(path, "rb").read()

# Chat history
for msg in st.session_state.messages:
    if msg["role"] == "user":
        st.markdown(f'<div class="user-bubble">🧑 {msg["text"]}</div>', unsafe_allow_html=True)
    else:
        # Show detected language badge
        if msg.get("lang") and msg["lang"] != "en":
            from utils.translator import LANG_NAMES
            lang_name = LANG_NAMES.get(msg["lang"], msg["lang"])
            st.markdown(f'<span class="lang-badge">🌐 Detected: {lang_name}</span>', unsafe_allow_html=True)
        st.markdown(f'<div class="bot-bubble">🤖 {msg["text"]}</div>', unsafe_allow_html=True)
        for i, s in enumerate(msg.get("schemes",[]),1):
            st.markdown(scheme_card(s,i), unsafe_allow_html=True)

if not st.session_state.messages:
    st.markdown('<div class="bot-bubble">🤖 <b>नमस्ते! I am YojanaAI.</b><br>Tell me about yourself in <b>any language</b> — Hindi, Gujarati, Tamil, English — and I\'ll find every scheme you qualify for.</div>', unsafe_allow_html=True)
    st.markdown('<p style="font-size:0.75rem;color:#64748b;font-weight:600;margin-bottom:6px">⚡ Try an example:</p>', unsafe_allow_html=True)
    prompts = [
        "👨‍🌾 Farmer, 2 acres, Gujarat, income 1.5 lakh",
        "👩‍🎓 SC student, engineering, Maharashtra",
        "હું ખેડૂત છું, 2 એકર જમીન, ગુજરાત",   # Gujarati
        "मैं किसान हूं, 2 एकड़ जमीन, गुजरात",     # Hindi
    ]
    cols = st.columns(2)
    for i, p in enumerate(prompts):
        if cols[i%2].button(p, use_container_width=True, key=f"q{i}"):
            st.session_state._qp = p; st.rerun()

user_input = None
if hasattr(st.session_state, "_qp"):
    user_input = st.session_state._qp; del st.session_state._qp

# PDF download button (shows after results)
if st.session_state.last_schemes:
    try:
        pdf_bytes = generate_pdf_bytes(st.session_state.last_profile, st.session_state.last_schemes)
        st.download_button(
            label="📥 Download PDF Report",
            data=pdf_bytes,
            file_name="yojana_schemes.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    except Exception as e:
        st.caption(f"PDF unavailable: {e}")

with st.form("chat_form", clear_on_submit=True):
    c1,c2 = st.columns([5,1])
    typed = c1.text_input("msg", label_visibility="collapsed", placeholder="Type in any language — Hindi, Gujarati, English...")
    if c2.form_submit_button("Send →", use_container_width=True) and typed.strip():
        user_input = typed.strip()

st.markdown('<div style="text-align:center;font-size:0.72rem;color:#94a3b8;margin-top:4px">💡 WhatsApp · Free · No signup · 📞 14567</div>', unsafe_allow_html=True)

if user_input:
    st.session_state.messages.append({"role":"user","text":user_input})
    with st.spinner("🔍 Searching schemes..."):
        try:
            res  = requests.post(f"{API_URL}/query", json={"message":user_input,"session_id":st.session_state.session_id}, timeout=60)
            data = res.json()
            if data.get("followup_question"):
                st.session_state.messages.append({"role":"bot","text":data["followup_question"],"schemes":[]})
            else:
                schemes = data.get("eligible_schemes",[])
                profile = data.get("profile",{})
                st.session_state.last_schemes = schemes
                st.session_state.last_profile  = profile
                summary = data.get("final_response","").split("\n")[0] or f"Found {data.get('scheme_count',0)} schemes!"
                st.session_state.messages.append({"role":"bot","text":summary,"schemes":schemes})
        except Exception as e:
            st.session_state.messages.append({"role":"bot","text":f"❌ Start backend: `uvicorn api.main:app --reload --port 8000`\n\nError: {e}","schemes":[]})
    st.rerun()