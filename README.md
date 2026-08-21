# Health Insurance Voice Agent — Knowledge-Grounded Lead Qualification

Covers **Question 1** (Knowledge-Grounded Voice Agent) and **Question 2**
(Production-Ready Knowledge Base) of the AI Engineer Assessment, for the
use case: **health-insurance lead qualification**.

The voice agent (Q1) is connected to a real retrieval pipeline (Q2) —
nothing is hardcoded into the system prompt. Facts about plans, riders,
FAQs, and objection responses live in a Chroma vector store and are
retrieved per-turn with a relevance threshold; if nothing crosses the
threshold, the agent explicitly says it doesn't know rather than
inventing an answer.

---

## 1. Architecture

```
                    ┌─────────────────────────────────────────┐
                    │              RAW SOURCES                 │
                    │  website HTML · FAQ/objections markdown   │
                    │  qualification rules markdown             │
                    │  (data/raw_sources/)                       │
                    └───────────────────┬─────────────────────┘
                                         │
                                 kb/ingest.py
                    extract → clean → dedupe → normalize →
                    PII redact → chunk → structure (KBRecord)
                                         │
                                         ▼
                              kb/vectorstore.py
                    OpenAI embeddings → Chroma (persisted, data/chroma_db/)
                                         │
                    ┌────────────────────┴────────────────────┐
                    │                                           │
          tests/test_retrieval.py                    app/agent.py
          (5+ query verdicts, Q2 evidence)      best_answer_context() per turn
                                                          │
                                                          ▼
                                                    app/flow.py
                                     state machine: greeting → collect_info
                                     → qualify → answer_questions → wrap_up
                                                          │
                              ┌───────────────────────────┼───────────────────────────┐
                              ▼                           ▼                           ▼
                       app/state.py                app/actions.py             app/main.py
                    in-memory call state       mock CRM lead + callback   Flask + Twilio webhooks
                                                 JSON (data/leads.json,      (/voice, /voice/respond)
                                                  data/callbacks.json)
```

**Why this shape:**
- **Retrieval is a hard gate, not a suggestion.** `best_answer_context()`
  returns `grounded: False` if nothing clears the relevance threshold
  (0.30 cosine-derived score). The LLM is never called to "wing it" — the
  fallback line is templated, not generated, so it can't hallucinate.
- **Qualification is deterministic code, not LLM judgment.** `compute_qualification_tier()`
  in `app/agent.py` implements the exact HOT/WARM/COLD rules from
  `data/raw_sources/qualification_rules.md`. This is a reliability choice:
  lead scoring needs to be consistent and auditable, not vary by LLM sampling.
- **Escalation/human-request/distress detection runs on every turn**,
  before any other stage logic, via regex pattern matching in `app/agent.py`
  (`detect_human_request`, `detect_distress_or_dispute`). This guarantees the
  bot can't get "stuck" mid-flow and refuse to hand off.

---

## 2. Setup

```bash
# 1. clone / unzip this repo, then:
python -m venv venv && source venv/bin/activate   # or venv\Scripts\activate on Windows
pip install -r requirements.txt

# 2. configure environment
cp .env.example .env
# fill in OPENAI_API_KEY, TWILIO_* , PUBLIC_BASE_URL (see below)

# 3. build the knowledge base (Question 2)
python -m kb.ingest_runner
# -> extracts data/raw_sources/*, cleans/dedupes/redacts PII, embeds, persists to data/chroma_db/

# 4. run retrieval tests (Question 2 required evidence)
python -m tests.test_retrieval
# -> writes data/retrieval_test_results.md with 7 queries, sources, relevance, verdicts

# 5. test the conversation flow WITHOUT telephony (fast iteration)
python -m tests.simulate_calls               # interactive REPL
python -m tests.simulate_calls --scripted     # runs required 5 test scenarios,
                                               # writes data/test_calls/*.json

# 6. run the real voice server
python -m app.main
# in a second terminal:
ngrok http 5000
# copy the https ngrok URL into PUBLIC_BASE_URL in .env, and set it (with /voice
# appended) as the Voice webhook on your Twilio phone number in the Twilio console.
```

### requirements.txt version note
The prompt specified `chromadb==0.4.0`, which is not published on PyPI
(the earliest installable 0.4.x releases start at 0.4.3, and this
project's `langchain==0.0.350` needs `chromadb>=0.4.0`). This repo pins
`chromadb==0.4.22` as the closest compatible, actually-installable
version — flagging this explicitly rather than silently changing it.

---

## 3. Knowledge Base (Question 2)

### Data collection & cleaning (`kb/ingest.py`)
| Step | Implementation |
|---|---|
| Website extraction | `BeautifulSoup`, explicitly strips `<nav>`, `<header>`, `<footer>`, `<script>`, `<style>` before extracting plan cards / rider table |
| Document parsing | Regex-based Q/A, objection, and rule-block parsing for the markdown exports |
| Extraction failure handling | `extract_html` logs + skips any `.plan-card` missing a title (flagged as a source error) rather than silently emitting a blank record |
| Duplicate removal | Explicit `[DUPLICATE OF ABOVE]` markers dropped; additionally a normalized-content SHA-256 hash catches near-duplicates across all sources |
| Terminology standardization | `normalize_terminology()` — e.g. `PED` → `pre-existing disease (PED)` |
| PII protection | `kb/pii.py` — regex detection of phone/email; question+answer pairs built around a named one-off customer example are **dropped entirely** (not just masked), since the surrounding sentence is customer-specific, not canonical content. See the raw `data/raw_sources/faqs_and_objections.md` "Rohan Mehta" example for the case this catches. |

### Schema (`kb/schema.py`)
```python
KBRecord(
    record_id="kb_plan_001",
    title="Family Floater Plus",
    content="Family Floater Plus covers the whole family ...",
    category="plan",              # plan | rider | faq | objection | qualification_rule | escalation_rule
    source="website_scrape_plans.html#family-floater-plus",
    version="1.0",
    pii=False,
    plan_name="Family Floater Plus",
)
```
Every record embeds `source` and `record_id` into Chroma metadata, so
every retrieval result is traceable back to the origin document.

### Chunking & retrieval
- Records are already near-atomic (one plan / one FAQ / one rule block);
  `chunk_text()` only splits if a record exceeds 800 chars.
- Retrieval: OpenAI `text-embedding-3-small` embeddings, Chroma cosine
  similarity, top-3 by default.
- **Relevance gate:** `min_relevance=0.30` in `best_answer_context()`. Below
  this, the caller gets the "I don't have that on file" fallback instead
  of a generated (possibly hallucinated) answer.
- **Citation method:** every grounded LLM call receives `[Title] chunk text`
  blocks and the caller-facing debug/log layer records which `record_id`s
  were cited (see `app/flow.py` `_handle_answer_questions` logging).

### Retrieval testing evidence
Run `python -m tests.test_retrieval` — produces `data/retrieval_test_results.md`
with 7 test queries (exceeds the required 5), each showing: query, retrieved
chunk, source reference, relevance score + explanation, and a verdict
(correct / partially correct / incorrect). Includes one deliberately
out-of-scope query (claim dispute) to confirm the KB correctly returns no
confident match and routes to escalation instead of guessing.

---

## 4. Voice Agent (Question 1)

### Conversation flow (`app/flow.py`)
```
greeting → collect_info (7 slots) → qualify (HOT/WARM/COLD, deterministic)
   → answer_questions (KB-grounded loop) → wrap_up → ended
```
Global interrupts (checked every turn, any stage): human-agent request,
distress/dispute language → immediate escalation, bypassing the current stage.

### Qualification logic
Implements the tiers from `data/raw_sources/qualification_rules.md` exactly:
- **HOT**: age in band, timeline ≤30 days, sum insured ≥5L, no serious/manageable pre-existing condition
- **WARM**: eligible but undecided timing, or one manageable condition (diabetes/hypertension)
- **COLD**: outside age band, unparseable/declined age, or a serious condition (cancer/heart disease/kidney) requiring underwriter review

### Grounded objection handling & fallback
`app/agent.py::generate_grounded_reply()` — retrieves KB context, and only
if `grounded=True` does it call the LLM (with a system prompt that
forbids inventing facts and forbids quoting binding premiums). If
`grounded=False`, a templated fallback line is returned directly — the
LLM is not invoked, so there's no path to hallucination on ungrounded
questions.

### Optional business action (implemented)
`app/actions.py` — `create_lead_record()` writes a mock CRM summary to
`data/leads.json` after qualification (and posts to `CRM_WEBHOOK_URL` if
configured); `schedule_callback()` writes to `data/callbacks.json` on any
escalation, capturing the reason and a snapshot of collected lead fields.

### Required test coverage
`tests/simulate_calls.py --scripted` runs all five required scenarios
(cooperative customer, objection, incomplete/conflicting details,
out-of-scope question, human-assistance request) and writes full JSON
transcripts to `data/test_calls/`. These were run and inspected during
development — see "Known bugs found & fixed" below for what testing caught.

For **live phone-call recordings** (required deliverable): after
configuring Twilio per Setup step 6, place at least 3 real calls covering
the same scenarios, and export the call recordings + Twilio's transcript
from the Twilio Console (Monitor → Logs → Calls). Save recordings to
`recordings/` (gitignored) and reference them in the video walkthrough —
this repo provides the working system these calls are placed against; the
audio recordings themselves must be produced against a live Twilio number.

---

## 5. Known Limitations & Production Improvements

| Limitation | Production fix |
|---|---|
| Call state stored in-process memory (`app/state.py`) | Move to Redis — required as soon as the Flask app runs more than one worker/instance, since Twilio may hit different processes across turns |
| Slot extraction (`extract_lead_fields`) is regex-based | Replace with a structured LLM extraction call (function calling) for robustness to open-ended phrasing; regex was chosen here to avoid an extra latency-costly LLM round-trip on every turn, at the cost of missing unusual phrasings (see `03_incomplete_conflicting_details` transcript, where age/city end up stored as raw unparsed text) |
| Relevance threshold (0.30) is a fixed heuristic | Tune against a larger labeled query set; consider a cross-encoder re-ranker on top of the bi-encoder retrieval for higher precision |
| PII detection is regex-based (phone/email patterns only) | Add a dedicated PII/NER model (e.g. Presidio) for names, addresses, ID numbers not caught by regex |
| No authentication/rate-limiting on `/voice/*` endpoints | Add Twilio request signature validation (`X-Twilio-Signature`) before trusting webhook payloads in production |
| `/admin/calls` exposes raw transcripts with no auth | Debug-only; must be removed or auth-gated before production deployment |
| Single language (English) | Question 3 of this assessment (separate deliverable) covers Filipino/Taglish and Bahasa Indonesia localization patterns that would extend this same architecture |

---

## 6. Repository Structure
```
health_insurance_agent/
├── app/
│   ├── main.py        # Flask + Twilio webhooks (the callable voice interface)
│   ├── flow.py         # conversation state machine
│   ├── agent.py         # qualification logic, grounded LLM calls, escalation detection
│   ├── state.py           # in-memory call state
│   └── actions.py          # mock CRM lead creation + callback scheduling
├── kb/
│   ├── schema.py       # KBRecord dataclass + taxonomy
│   ├── pii.py           # PII detection/redaction
│   ├── ingest.py          # extract -> clean -> dedupe -> structure
│   ├── ingest_runner.py     # entry point: build + embed + persist
│   └── vectorstore.py         # Chroma wrapper, retrieval + citation
├── data/
│   ├── raw_sources/       # messy input: HTML scrape, markdown FAQ/rules exports
│   ├── chroma_db/           # persisted vector store (generated, gitignored)
│   ├── leads.json             # mock CRM output (generated)
│   ├── callbacks.json           # escalation log (generated)
│   └── test_calls/                # scripted test transcripts (generated)
├── tests/
│   ├── simulate_calls.py  # text-based call simulator (no telephony needed)
│   └── test_retrieval.py    # Q2 retrieval-testing evidence generator
├── requirements.txt
├── .env.example
└── README.md (this file)
```
---

## 7. Question 3: Native-Language Voice Bots

### Philippines Life Insurance Bot
**File:** `app/philippines_bot.py`  
**Language:** English + Filipino/Tagalog + Taglish (code-switching)  
**Sector:** Life Insurance / Bancassurance  
**TTS/ASR:** Polly.Joanna (Filipino voice), Google/Twilio `fil-PH`

#### Features
- **Natural code-switching:** Bot responds in same language customer uses
  - Customer asks in Tagalog → responds in Tagalog/Taglish
  - Customer uses English → responds in English
  - Customer mixes both → follows naturally without jarring switches
- **Localized terminology:** `premium` (bayad), `policy` (proteksyon), `beneficiary` (tumatanggap), `rider` (dagdag coverage), `coverage` (proteksyon)
- **Cultural tone:** Warm, respectful, uses "po", "ate/kuya" for politeness
- **Flows:** Lead qualification, premium reminders, policy renewal, cross-sell

#### Configuration
```python
# config/philippines_prompts.py
PHILIPPINES_SYSTEM_PROMPT        # Full system prompt with language rules
PHILIPPINES_QUALIFICATION_RULES  # Age, income tiers, products
PHILIPPINES_OBJECTIONS           # Localized objection responses (EN + TL)






## Architecture

Live Call Audio (Twilio/Recording)
        │
        ▼
Streaming Transcription (Twilio ASR)
        │
        ├─ Agent: "...let me explain..."
        ├─ Customer: "I have two cars"  ← SIGNAL DETECTED
        │
        ▼
app/q4_nudge_engine.py
  _extract_signals()          ← Analyze transcript chunk with LLM
  ├─ Missed cross-sell?       ← YES: "customer mentioned 2 cars"
  ├─ Compliance gap?
  ├─ Rising frustration?
  ├─ Payment difficulty?
  └─ Buying signal?
        │
        ▼
_generate_nudges()           ← Create actionable nudges
  ├─ Priority: high/critical
  ├─ Confidence: 0-100
  ├─ Cooldown: prevent duplicates (30s per signal type)
  └─ Suppress low-confidence or already-shown nudges
        │
        ▼
app/q4_streaming.py          ← Deliver in real-time
  ├─ REST API: GET /q4/nudges/<call_sid>
  ├─ SSE Stream: GET /q4/stream-nudges/<call_sid>
  └─ Dashboard: GET /q4/demo (live UI)      






## Complete Directory Tree

  health_insurance_agent/
├── app/
│ ├── init.py
│ ├── main.py # Q1: Flask + Twilio webhooks
│ ├── flow.py # Q1: Conversation state machine
│ ├── agent.py # Q1: Qualification + grounded LLM
│ ├── state.py # Q1: In-memory call state
│ ├── actions.py # Q1: Mock CRM lead + callbacks
│ ├── philippines_bot.py # Q3: Filipino/Taglish bot
│ ├── indonesia_bot.py # Q3: Bahasa Indonesia bot
│ ├── q4_nudge_engine.py # Q4: Signal extraction + nudge generation
│ └── q4_streaming.py # Q4: REST API + SSE delivery
├── config/
│ ├── init.py
│ ├── philippines_prompts.py # Q3: PH system prompts + rules
│ └── indonesia_prompts.py # Q3: ID system prompts + rules
├── kb/
│ ├── init.py
│ ├── schema.py # Q2: KBRecord dataclass
│ ├── pii.py # Q2: PII detection
│ ├── ingest.py # Q2: Data cleaning pipeline
│ ├── ingest_runner.py # Q2: Entry point (build KB)
│ └── vectorstore.py # Q2: Chroma wrapper + retrieval
├── data/
│ ├── raw_sources/ # Q2: Input data (HTML, markdown)
│ │ ├── website_scrape_plans.html
│ │ ├── faqs_and_objections.md
│ │ └── qualification_rules.md
│ ├── chroma_db/ # Q2: Persisted embeddings (generated)
│ ├── call_logs/ # Q1: Call transcripts (generated)
│ ├── leads.json # Q1: Mock CRM (generated)
│ ├── callbacks.json # Q1: Escalation log (generated)
│ ├── test_calls/ # Q1: Test scenarios (generated)
│ ├── q3_philippines/ # Q3: Philippines bot transcripts (generated)
│ ├── q3_indonesia/ # Q3: Indonesia bot transcripts (generated)
│ ├── q4_results/ # Q4: Nudge test results (generated)
│ └── retrieval_test_results.md # Q2: Retrieval evidence (generated)
├── tests/
│ ├── init.py
│ ├── simulate_calls.py # Q1: Text-based call simulator
│ ├── test_retrieval.py # Q2: Retrieval test evidence
│ ├── test_q3_philippines.py # Q3: Philippines test scenarios
│ ├── test_q3_indonesia.py # Q3: Indonesia test scenarios
│ └── test_q4_nudges.py # Q4: Nudge test scenarios
├── static/
│ └── q4_dashboard.html # Q4: Live nudge dashboard (optional)
├── docs/
│ ├── ARCHITECTURE.md # Design deep-dive
│ └── DEPLOYMENT.md # Heroku/Docker/AWS setup
├── recordings/ # Live call recordings (gitignored)
│ ├── call_001.wav # Q1 recording 1
│ ├── call_002.wav # Q1 recording 2
│ ├── call_003.wav # Q1 recording 3
│ ├── ph_call_001.wav # Q3 Philippines recording 1
│ ├── ph_call_002.wav # Q3 Philippines recording 2
│ ├── id_call_001.wav # Q3 Indonesia recording 1
│ └── id_call_002.wav # Q3 Indonesia recording 2
├── .env.example # Template (no secrets)
├── .gitignore # Excludes .env, pycache, recordings/
├── requirements.txt # Pinned dependencies
├── Procfile # Heroku deployment
├── README.md # This file (complete)
└── SUBMISSION.md # Final checklist for evaluators