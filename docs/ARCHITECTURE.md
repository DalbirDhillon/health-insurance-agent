# Health Insurance AI System - Complete Architecture

## Overview
This is a production-ready AI system for multi-language financial service voice agents with knowledge-grounded responses and real-time nudges.

## Components

### Q1: Voice Agent (English - India)
- **Framework**: Flask + Twilio
- **File**: `app/main.py`
- **Features**: 
  - State machine conversation flow
  - Knowledge-base integration
  - Qualification rules
  - Human escalation
  - Call recording & transcription

### Q2: Knowledge Base (RAG)
- **Framework**: ChromaDB + LangChain
- **Files**: `kb/ingest.py`, `kb/vectorstore.py`, `kb/retriever.py`
- **Features**:
  - Unstructured data cleaning
  - PII redaction
  - Duplicate removal
  - Semantic embedding & retrieval
  - Citation & source tracking

### Q3: Multilingual Bots
- **Philippines Bot** (`app/philippines_bot.py`): Life Insurance
  - Language: English + Filipino/Tagalog + Taglish
  - TTS: Polly.Joanna (Filipino voice)
  - ASR: Google/Twilio fil-PH
  
- **Indonesia Bot** (`app/indonesia_bot.py`): Consumer Finance
  - Language: Formal + Colloquial Bahasa Indonesia
  - TTS: Polly.Joanna (Indonesian voice)
  - ASR: Google/Twilio id-ID + Regional accents

### Q4: Real-Time Nudge Engine
- **Signal Detection**: Call transcript analysis
- **Signals**: Cross-sell, Compliance, Frustration, Payment difficulty
- **Delivery**: REST API + Server-Sent Events (SSE)
- **Latency**: <2 seconds (P95)

## Deployment Options

### Option 1: Heroku (Recommended for Demo)
```bash
heroku login
heroku create <app-name>
git push heroku main