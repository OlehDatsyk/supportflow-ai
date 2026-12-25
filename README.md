# SupportFlow AI

> **Live demo:** [supportflow-ai-hjty.onrender.com](https://supportflow-ai-hjty.onrender.com) · **Repository:** [OlehDatsyk/supportflow-ai](https://github.com/OlehDatsyk/supportflow-ai)
>
> Hosted on Render's free plan, so the first visit after a quiet spell can take up to a minute while the service wakes up.

**AI Customer Support Workflow** - Was made by Oleh Datsyk

SupportFlow AI is a real, working customer-support automation platform. A customer
submits a ticket, and a 12-step workflow engine classifies it, checks sentiment,
determines priority, extracts structured information, searches a local knowledge
base with a lightweight RAG pipeline, drafts a response with a real AI model, scores
its own confidence, and either auto-resolves the ticket or routes it to a human
support agent. Every one of those steps is a real, working piece of code - nothing
in this project is a mockup, a "demo response," or a hardcoded fake result.

It's built as a portfolio project to demonstrate practical, production-shaped AI
engineering: a multi-provider AI abstraction with automatic fallback, structured
output validation, retrieval-augmented generation, a human-in-the-loop review
system, and a FastAPI + SQLAlchemy backend behind a responsive vanilla-JS frontend.

---

## Features

- **12-step workflow engine** - receive, validate, classify, analyze sentiment,
  detect priority, extract customer info, search the knowledge base, generate a
  response, evaluate confidence, decide, store, and update analytics - as small,
  independently testable steps, not one giant function.
- **Three real AI providers** behind one interface - OpenAI, Anthropic Claude, and
  Google Gemini - with automatic fallback if a provider fails, and a manual
  Automatic / OpenAI / Claude / Gemini selector in the UI.
- **Structured, validated AI output** - every AI response is parsed as JSON and
  validated against a Pydantic schema before anything downstream trusts it.
- **Lightweight local RAG** over an editable knowledge base, using Chroma as the
  vector store.
- **A confidence model that doesn't just trust the AI** - blends the model's
  self-reported confidence with knowledge-base match quality, classification
  consistency, and response completeness into one score, with configurable
  auto-resolve / human-review thresholds.
- **Human-in-the-loop review queue** - nothing dangerous happens automatically;
  low-confidence, high-risk, or AI-unavailable tickets always land in front of a
  human agent, who can approve, edit, or fully rewrite the response.
- **Automatic escalation rules** - critical priority, angry/urgent sentiment,
  security language, refund disputes, missing knowledge-base coverage, or AI
  provider failure all force human review even if the confidence score is high.
- **Full ticket system** with categories, statuses, internal notes (never shown to
  the customer), agent assignment, and a message thread.
- **Customer Simulator** - one-click example messages or a custom message, creates
  a real ticket, and shows the live 12-step workflow run.
- **Dashboard & Analytics** - ticket volume, resolution rate, AI success rate,
  human-escalation rate, and breakdowns by category/priority/sentiment/status/
  provider, computed live from the database (nothing is hardcoded).
- **Workflow visualization page** - inspect any ticket's actual step-by-step run,
  including per-step duration, the AI provider used, and any error.
- **No fake features.** Every button in the UI calls a real endpoint backed by
  real logic.

---

## Workflow architecture

```
Customer Message
      |
      v
 1. Receive Ticket
      |
 2. Validate Input
      |
 3. Classify Intent          -----\
      |                            |  one combined, structured AI call
 4. Analyze Sentiment         -----|  (category, intent, sentiment, priority,
      |                            |   confidence, extracted customer info)
 5. Detect Priority           -----|
      |                            |
 6. Extract Customer Info     -----/
      |
 7. Search Knowledge Base (RAG retrieval)
      |
 8. Generate Response (AI call, grounded in retrieved KB context)
      |
 9. Evaluate Confidence (AI confidence + KB match quality +
      |                  classification consistency + response completeness)
      v
 10. Decide: AUTO-RESOLVE  or  HUMAN REVIEW
      |                              |
      v                              v
 Ticket resolved automatically   Ticket enters the Human Review queue
      |                              |
      \------------------------------/
                    |
                    v
 11. Store Result (ticket, workflow run, AI provider logs)
                    |
                    v
 12. Update Analytics
```

Steps 3-6 are reported separately in the UI because they represent four distinct
analyses, but they come from a single structured AI call for efficiency - this is
documented, not hidden. Step 8 is a second, separate AI call that only happens
after the knowledge base has been searched, so the model is grounded in real
article content instead of inventing policy.

**The workflow never crashes.** If an AI provider fails, the engine falls back to
the next configured provider. If every provider fails (or none are configured),
the ticket is still saved, correctly flagged, and routed to Human Review with a
clear reason - it never throws an unhandled error back at the customer.

---

## AI providers

| Provider | SDK | Used for |
|---|---|---|
| **OpenAI** | `openai` (official Python SDK) | Classification & response generation |
| **Anthropic Claude** | `anthropic` (official Python SDK) | Classification & response generation |
| **Google Gemini** | `google-genai` (official Python SDK) | Classification & response generation |

All three implement the same `AIProvider` interface (`ai_providers.py`):
`classify_ticket()`, `generate_response()`, `summarize_ticket()`, and
`analyze_sentiment()`. Nothing else in the codebase imports a vendor SDK directly -
the workflow engine only ever talks to `AIProviderManager`.

**Automatic fallback:** in "Automatic" mode, the engine tries providers in order
(OpenAI -> Claude -> Gemini by default), skipping any that aren't configured. If a
provider raises an authentication error, rate limit, quota, timeout, network, or
invalid-response error, it's logged and the next provider is tried. If you select
a specific provider instead of Automatic, that provider is used without fallback -
if it fails, the ticket is escalated with a clear reason rather than silently
switching models. The active provider is always shown in the UI as
*"Powered by OpenAI / Claude / Gemini."*

The app works correctly with **zero, one, two, or three** providers configured -
with none configured, tickets are created and processed through every non-AI step
(validation, priority safety net, knowledge-base search) and then routed to Human
Review, which is honest, tested, degraded-mode behavior rather than a fake AI
response.

---

## Technology stack

- **Backend:** Python 3.10+, FastAPI, Uvicorn
- **Database:** SQLAlchemy ORM over SQLite by default; swap to PostgreSQL by
  setting `DATABASE_URL` - no other code changes required
- **AI:** `openai`, `anthropic`, `google-genai` official SDKs; Pydantic for
  structured-output validation
- **RAG:** `chromadb` (local persistent vector store) + `scikit-learn` TF-IDF
  embeddings
- **Frontend:** vanilla HTML/CSS/JavaScript single-page app (no build step),
  Chart.js for analytics charts (vendored locally, no CDN dependency)

---

## Database

SQLite by default, stored at `data/supportflow.db` (created automatically on first
run). Tables: `customers`, `tickets`, `messages`, `knowledge_articles`,
`workflow_runs`, `ai_provider_logs`, `support_agents`, `internal_notes`,
`settings`. All database access goes through `database.py` / `ticket_service.py` /
`knowledge_base.py` - never directly from route handlers - so switching to
PostgreSQL (e.g. on Render) only requires setting `DATABASE_URL`; the ORM models
and queries are dialect-agnostic.

---

## RAG (Retrieval-Augmented Generation)

```
Knowledge Base articles
      |
      v
Chunking (sliding window, sentence-boundary aware)
      |
      v
TF-IDF embeddings (scikit-learn, fit on the current KB corpus)
      |
      v
Chroma persistent vector store (data/chroma/)
      |
      v
Cosine-similarity search -> top-k relevant chunks
      |
      v
Passed as grounding context to the response-generation AI call
```

Embeddings are computed locally with TF-IDF instead of calling an external
embeddings API. This is a deliberate "lightweight" choice: the whole pipeline runs
fully offline with no extra API key and no large model download, which matters for
a project meant to start up quickly on any machine. `rag.py`'s `VectorStore` class
is the only place that knows about Chroma or TF-IDF - swapping in a different
embedding model or a different vector database (Pinecone, Weaviate, pgvector, ...)
only requires changing that one file.

The response-generation prompt explicitly instructs the model to use only facts
present in the retrieved excerpts and to say so honestly when nothing relevant was
found, instead of inventing a policy.

---

## Installation

**Requirements:** Python 3.10+ and internet access (for installing dependencies
and for calling AI provider APIs - everything else runs locally).

```bash
git clone <your-repo-url>
cd supportflow-ai
python -m venv venv

# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env   # Windows: copy .env.example .env
```

Then edit `.env` and add whichever API key(s) you have (see below), and run:

```bash
uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```

Open **http://localhost:8000** in your browser.

For a no-typing setup, use the startup scripts described below instead.

---

## API key setup

Copy `.env.example` to `.env` and fill in any of the following. You can leave all
three blank to explore the app in degraded (Human-Review-only) mode.

```
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
GEMINI_API_KEY=AIza...
```

- OpenAI keys: https://platform.openai.com/api-keys
- Anthropic keys: https://console.anthropic.com/
- Google Gemini keys: https://aistudio.google.com/apikey

**Never commit your `.env` file.** It's already listed in `.gitignore`.

---

## Windows startup

Double-click **`Start App.bat`**. It will:

1. Move into its own folder (works from any install location).
2. Verify `app.py` exists (i.e. the project was extracted correctly).
3. Check that Python is installed.
4. Detect a missing or broken virtual environment and recreate it if needed.
5. Activate the virtual environment and install `requirements.txt`.
6. Create `.env` from `.env.example` if it doesn't exist yet, and explain that API
   keys should be added.
7. Start the server in its own window (`uvicorn app:app --host 127.0.0.1 --port
   8000 --reload`) so logs stay visible.
8. Wait for `/api/health` to respond.
9. Open the app in Google Chrome (falling back to your default browser if Chrome
   isn't installed).

`Start App.bat` is intentionally a two-line file: it launches the real logic,
which lives in `_run_windows.bat`, inside `cmd /k`. That guarantees the window
stays open no matter what happens next - even a crash inside `_run_windows.bat`
can't make the window flash and close before you can read it, because `_run_windows.bat`
runs inside an already-open, always-persistent shell rather than being the
top-level process itself. (Don't double-click `_run_windows.bat` directly - always
start from `Start App.bat`.) It looks for Python via both the `py` launcher and
`python` on PATH, and starts the server via a small generated launcher file
rather than an inline quoted command, so it works correctly even when the
project's folder path contains spaces. If you still see a problem, see
`INSTRUCTION.md` -> Troubleshooting.

## macOS startup

Double-click **`Start App (Mac).command`** (you may need to right-click -> Open the
first time, since it's an unsigned script - macOS Gatekeeper blocks a plain
double-click on the very first run of any downloaded script). If it opens in a
text editor instead of running, it lost its executable bit in transit; run
`chmod +x "Start App (Mac).command"` in Terminal once and try again. See
`INSTRUCTION.md` -> Troubleshooting for the full walkthrough of both of these
cases. Once it runs, it performs the same steps as the Windows script, using
`python3` / `venv/bin/activate`, starts the server with
`uvicorn app:app --host 0.0.0.0 --port 8000 --reload`, waits for `/api/health`,
and opens Chrome (or your default browser). If startup fails, the terminal window
stays open with the server log so you can see what went wrong.

---

## Render deployment

1. Push this project to a GitHub repository.
2. On [Render](https://render.com), choose **New -> Web Service** and connect the
   repository (or use the included `render.yaml` Blueprint).
3. Configure:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app:app --host 0.0.0.0 --port $PORT`
4. Add environment variables (see below) under the service's **Environment** tab.
5. Deploy. Render assigns a public URL like `https://supportflow-ai.onrender.com`.

The app always binds to `0.0.0.0` and reads the port from Render's `$PORT`
variable in production - port `8000` is only used for local development.

---

## Environment variables

| Variable | Required | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | No | Enables OpenAI as an AI provider |
| `ANTHROPIC_API_KEY` | No | Enables Claude as an AI provider |
| `GEMINI_API_KEY` | No | Enables Gemini as an AI provider |
| `OPENAI_MODEL` | No | Override the OpenAI model (default `gpt-4o-mini`) |
| `ANTHROPIC_MODEL` | No | Override the Claude model (default `claude-3-5-haiku-20241022`) |
| `GEMINI_MODEL` | No | Override the Gemini model (default `gemini-2.0-flash`) |
| `AI_REQUEST_TIMEOUT_SECONDS` | No | Per-request AI timeout (default `30`) |
| `DATABASE_URL` | No | Defaults to local SQLite; set to a PostgreSQL URL for Render/production |
| `ALLOWED_ORIGINS` | No | CORS origin(s); defaults to `*` for demo purposes |

At least one AI provider key is recommended for a live demo, but none are
strictly required for the app to run.

---

## Security

- API keys are read only from environment variables - never hardcoded, never
  stored in the database, never logged, and never sent to the frontend.
- All user input (ticket subject/message, KB articles, notes, responses) is
  length-capped and sanitized (`utils.sanitize_text`) before storage.
- AI provider error messages are sanitized to strip anything that looks like a
  key before being logged or shown.
- Every ORM query goes through SQLAlchemy's parameterized query builder - no raw
  SQL string concatenation anywhere.
- A global exception handler returns a generic `500` message and logs details
  server-side only; stack traces are never sent to the client.
- CORS defaults to permissive (`*`) for easy local/demo use; tighten
  `ALLOWED_ORIGINS` for a real production deployment.
- The workflow engine never performs an automatic action that can't be reviewed -
  low-confidence and high-risk tickets always require a human decision.

---

## Project limitations

- Embeddings are TF-IDF, not a neural embedding model - retrieval quality is
  good for the seeded knowledge base but is less semantically nuanced than an
  embedding model like `text-embedding-3-small`. The `VectorStore` class is
  intentionally isolated so a stronger embedding backend can be dropped in later.
  See `PROJECT_REVIEW.md` for the reasoning behind this tradeoff and how to
  swap it out.
- There's no authentication/login system - this is a single-tenant portfolio demo,
  not a multi-customer SaaS product.
- SQLite is used by default; under heavy concurrent write load you would want
  PostgreSQL (supported via `DATABASE_URL`, but not exercised in testing here).
- Support agents are seeded, not self-service accounts - there's no agent
  login/auth, just an assignable list.
- Live AI provider integration (actual OpenAI/Claude/Gemini API calls) could not
  be tested in this development environment because no API keys were available;
  see `PROJECT_REVIEW.md` for exactly what was and wasn't verified.

## Future improvements

- Swap TF-IDF for a real embedding model (local `sentence-transformers` or a
  provider embeddings endpoint) behind the same `VectorStore` interface.
- Add authentication for support agents and role-based permissions.
- Add outbound email/notification integration for ticket updates.
- Add streaming AI responses in the UI for a more real-time feel.
- Add PostgreSQL-specific migration tooling (Alembic) for production schema
  changes.

---

Was made by Oleh Datsyk.

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 Oleh Datsyk.
