<div align="center">

# 🇮🇳 YojanaAI

### AI-powered Government Scheme Navigator for India

[![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)](https://python.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2-green)](https://langchain-ai.github.io/langgraph/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi)](https://fastapi.tiangolo.com)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.39-FF4B4B?logo=streamlit)](https://streamlit.io)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

**Find every government scheme you qualify for — in your language, on any device.**

[Live Demo](#) · [WhatsApp Bot](#whatsapp) · [API Docs](http://localhost:8000/docs)

</div>

---

## 🎯 Problem

India has **1,000+ government welfare schemes** worth ₹15+ lakh crore annually.  
Most eligible citizens never apply — because they simply **don't know they exist**.

**YojanaAI changes that.**

---

## ✨ What It Does

```
User: "I am a farmer with 2 acres in Gujarat, income 1.5 lakh"
  ↓
YojanaAI: Found 10 schemes you qualify for!

  📌 1. PM Kisan Samman Nidhi    ← ₹6,000/year  ✅ All docs ready
  📌 2. Pradhan Mantri Fasal Bima ← Crop insurance ❗ Need: Sowing Certificate
  📌 3. Kisan Credit Card         ← ₹3 lakh at 4% ✅ All docs ready
  ...
```

Works in **Hindi, Gujarati, Tamil, Marathi, Bengali** and 6 more Indian languages.  
Available on **Web (Streamlit)** and **WhatsApp** — no app install needed.

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Entry Points                          │
│         Streamlit UI          WhatsApp (Twilio)          │
└──────────────────┬───────────────────┬──────────────────┘
                   │                   │
                   ▼                   ▼
           ┌───────────────────────────────┐
           │        FastAPI Backend         │
           │    Session Store (30 min TTL)  │
           └────────────────┬──────────────┘
                            │
                            ▼
           ┌───────────────────────────────┐
           │      LangGraph Agent (7 nodes) │
           │                               │
           │  translate_input              │
           │       ↓                       │
           │  extract_profile  (Groq LLM)  │
           │       ↓                       │
           │  retrieve_schemes (ChromaDB)  │
           │       ↓                       │
           │  check_eligibility (LLM)      │
           │       ↓                       │
           │  track_deadlines              │
           │       ↓                       │
           │  advise_documents             │
           │       ↓                       │
           │  format_response              │
           │       ↓                       │
           │  translate_output             │
           └────────────────┬──────────────┘
                            │
              ┌─────────────┴─────────────┐
              │                           │
              ▼                           ▼
        ChromaDB                    Groq LLM
    (75+ schemes                (llama-3.3-70b)
     embedded locally)          (free tier)
```

---

## 🛠️ Tech Stack

| Layer | Technology | Why |
|---|---|---|
| **LLM** | Groq `llama-3.3-70b-versatile` | Free, fast (500 tok/s), Indian context aware |
| **Orchestration** | LangGraph | Multi-node stateful agent pipeline |
| **Vector DB** | ChromaDB (local) | No cost, persistent, semantic search |
| **Embeddings** | `all-MiniLM-L6-v2` | Free, local, no API key |
| **Translation** | `deep-translator` | Hindi/Gujarati/Tamil → English → back |
| **API** | FastAPI + Uvicorn | Production-ready REST + WhatsApp webhook |
| **Frontend** | Streamlit | Rapid deployment, chat UI |
| **WhatsApp** | Twilio Sandbox | Zero app install, 2G compatible |
| **PDF** | fpdf2 | Downloadable scheme checklist |
| **Data** | myscheme.gov.in scrape + curated seed | 75+ verified schemes |

**Total API cost: ₹0** — All tools are free tier.

---

## 📁 Project Structure

```
scheme_navigator/
├── agents/                  # LangGraph nodes
│   ├── profile_extractor.py  # LLM parses user text → structured JSON
│   ├── followup_asker.py     # asks missing fields intelligently
│   ├── scheme_retriever.py   # ChromaDB semantic search
│   ├── eligibility_checker.py # hard rules + LLM scoring
│   ├── deadline_tracker.py   # 🔴🟡🟢 urgency classification
│   ├── document_advisor.py   # smart pre-fill, shows only missing
│   └── response_formatter.py # scheme cards output
│
├── graph/
│   ├── state.py              # AgentState TypedDict
│   └── navigator_graph.py    # LangGraph StateGraph
│
├── api/
│   ├── main.py               # FastAPI: /query + /whatsapp
│   └── session.py            # In-memory session store
│
├── data/
│   ├── models.py             # Pydantic Scheme model
│   ├── scraper.py            # myscheme.gov.in HTML scraper
│   ├── ingest.py             # ChromaDB embedding pipeline
│   └── gujarat_schemes.py    # Gujarat state-specific schemes
│
├── utils/
│   ├── logger.py             # Loguru setup
│   ├── translator.py         # Multilingual: detect + translate
│   └── pdf_exporter.py       # fpdf2 PDF report generator
│
├── frontend/
│   └── app.py                # Streamlit chat UI
│
├── scripts/
│   ├── run_pipeline.py       # Phase 1: scrape + embed
│   ├── verify_pipeline.py    # ChromaDB verification
│   ├── test_agent.py         # Agent integration tests
│   ├── test_api.py           # API endpoint tests
│   └── test_whatsapp.py      # WhatsApp webhook simulation
│
├── config/
│   └── settings.py           # Pydantic-settings central config
│
├── Dockerfile
├── docker-compose.yml
├── render.yaml               # Free deployment on Render
└── requirements.txt
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.11
- Free [Groq API key](https://console.groq.com) (takes 1 min)

### 1. Clone & Setup

```bash
git clone https://github.com/patelyogi2635/scheme-navigator.git
cd scheme-navigator
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Mac/Linux
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env and add your Groq key:
# GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxx
```

### 3. Build the database

```bash
python scripts/run_pipeline.py
```

### 4. Run

**Terminal 1 — API:**
```bash
uvicorn api.main:app --reload --port 8000
```

**Terminal 2 — Frontend:**
```bash
streamlit run frontend/app.py
```

Open → **http://localhost:8501**

---

## 🐳 Docker

```bash
# Build and run everything
docker compose up --build

# First time: seed the database
docker compose --profile setup up pipeline
```

Services:
- API → http://localhost:8000
- Frontend → http://localhost:8501
- API docs → http://localhost:8000/docs

---

## 📱 WhatsApp Integration

1. Get free [Twilio account](https://console.twilio.com)
2. Go to **Messaging → Try it out → Send a WhatsApp message**
3. Expose API with ngrok: `.\ngrok.exe http 8000`
4. Set webhook: `https://your-ngrok-url.ngrok-free.app/whatsapp`
5. WhatsApp **+1 415 523 8886** with your sandbox join code

Users can then message in any language and get scheme results instantly.

---

## 🌐 API Reference

### `POST /query`
```json
{
  "message": "I am a farmer with 2 acres in Gujarat",
  "session_id": "user-123"
}
```

Response:
```json
{
  "profile": {"occupation": "farmer", "land_acres": 2.0, "state": "Gujarat"},
  "eligible_schemes": [...],
  "scheme_count": 10,
  "followup_question": null,
  "final_response": "Found 10 schemes..."
}
```

### `POST /whatsapp`
Twilio TwiML webhook — returns XML response.

### `GET /health`
```json
{"status": "healthy"}
```

### `GET /session/{session_id}`
View current user session and profile.

---

## 🧪 Testing

```bash
# Verify ChromaDB
python scripts/verify_pipeline.py

# Test agent pipeline
python scripts/test_agent.py

# Test API endpoints (start API first)
python scripts/test_api.py

# Test WhatsApp webhook locally
python scripts/test_whatsapp.py
```

---

## 🗺️ Roadmap

- [x] Phase 1 — Data pipeline (ChromaDB + 75+ schemes)
- [x] Phase 2 — LangGraph 7-node agent
- [x] Phase 3 — Streamlit chat UI
- [x] Phase 4A — FastAPI REST backend
- [x] Phase 4B — WhatsApp integration
- [x] Phase 5C — Multilingual (10 Indian languages)
- [x] Phase 5D — PDF export
- [x] Phase 5E — Gujarat state-specific schemes
- [x] Phase 6 — Docker + deployment config
- [ ] Phase 7 — Daily cron refresh of scheme database
- [ ] Phase 8 — Form pre-fill automation
- [ ] Phase 9 — Voice input (Bhashini API)

---

## 🤝 Impact

> India has **800+ million** citizens eligible for at least one government scheme.
> Less than **30%** successfully apply due to awareness and access gaps.
> YojanaAI aims to bridge this gap using AI — at zero cost to the user.

---

## 👨‍💻 Author

**Yogi Patel** — AI/ML Engineer  
📍 Gujarat, India  
🔗 [GitHub](https://github.com/patelyogi2635) · [LinkedIn](https://linkedin.com/in/patelyogi2635)

*Built during internship at Tech Elecon Pvt. Ltd., Anand, Gujarat*

---

## 📄 License

MIT License — free to use, modify, and distribute.

---

<div align="center">
<b>If this helped you, ⭐ star the repo!</b><br>
<i>Every star helps more citizens discover their schemes.</i>
</div>
