# SupportFlow AI - Step-by-Step Instructions

Was made by Oleh Datsyk

This guide assumes no prior experience with this project. Follow it top to
bottom the first time; after that, jump to whichever section you need.

## 1. What SupportFlow AI is

SupportFlow AI is a working AI customer-support platform. It is not a chatbot demo
- it's a full workflow system: a customer (or you, testing it) submits a ticket, and
a 12-step engine classifies it, checks sentiment and priority, searches a knowledge
base, drafts a reply with a real AI model, scores its own confidence, and either
answers automatically or hands the ticket to a human agent for review.

## 2. What it does

- Accepts a support message (subject + body) from a customer or the built-in
  Customer Simulator.
- Runs it through a workflow engine that calls OpenAI, Anthropic Claude, and/or
  Google Gemini (whichever you've configured) to classify it and draft a response.
- Searches a local, editable knowledge base for relevant policy/help content and
  grounds the AI's response in it (RAG).
- Decides whether to auto-resolve the ticket or send it to a human review queue,
  based on a confidence score you can tune.
- Tracks everything - tickets, workflow runs, AI provider calls - in a local
  database, and shows it all in a dashboard.

## 3. Required software

- **Python 3.10 or later**
- **Visual Studio Code** (or any editor/IDE - VS Code is just what this guide uses)
- **Google Chrome** (recommended; any modern browser works)
- Internet access, for installing dependencies and calling AI provider APIs

## 4. Installing Python

1. Go to https://www.python.org/downloads/ and download the latest Python 3
   installer for your OS.
2. **Windows:** during installation, check **"Add Python to PATH"** before
   clicking Install.
3. **macOS:** the installer handles PATH automatically. Alternatively, if you use
   Homebrew: `brew install python3`.
4. Verify it worked by opening a terminal (Command Prompt/PowerShell on Windows,
   Terminal on macOS) and running:
   ```
   python --version
   ```
   (macOS may require `python3 --version` instead.)

## 5. Opening the project in Visual Studio Code

1. Extract the SupportFlow AI `.zip` file somewhere you'll remember (e.g. your
   Desktop or Documents folder).
2. Open VS Code.
3. **File -> Open Folder...** and select the extracted `supportflow-ai` folder.
4. You should see `app.py`, `config.py`, `templates/`, `static/`, etc. in the
   Explorer sidebar.

## 6. Installing dependencies

You can either use the startup scripts (section 12/13 below, recommended for a
first run) or do it manually:

1. Open a terminal inside VS Code: **Terminal -> New Terminal**.
2. Create a virtual environment:
   ```
   python -m venv venv
   ```
3. Activate it:
   - Windows: `venv\Scripts\activate`
   - macOS/Linux: `source venv/bin/activate`
4. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

## 7. Creating your `.env` file

1. Copy `.env.example` to a new file named `.env` in the same folder (the startup
   scripts do this automatically if you skip this step).
2. Open `.env` in VS Code. It contains empty slots for three API keys.

## 8. Adding your OpenAI key

1. Sign in at https://platform.openai.com/api-keys.
2. Create a new secret key and copy it.
3. In `.env`, set:
   ```
   OPENAI_API_KEY=sk-...
   ```

## 9. Adding your Claude (Anthropic) key

1. Sign in at https://console.anthropic.com/.
2. Create an API key under **API Keys** and copy it.
3. In `.env`, set:
   ```
   ANTHROPIC_API_KEY=sk-ant-...
   ```

## 10. Adding your Gemini key

1. Sign in at https://aistudio.google.com/apikey.
2. Create an API key and copy it.
3. In `.env`, set:
   ```
   GEMINI_API_KEY=AIza...
   ```

You do **not** need all three - the app works with any combination, including
none (see section 30).

## 11. Running the app manually

With your virtual environment activated (section 6):

```
uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```

Then open http://localhost:8000 in your browser. Press `CTRL+C` in the terminal to
stop the server.

## 12. Using Start App.bat (Windows)

Double-click **`Start App.bat`** in the project folder. It's a tiny file that
opens a window which stays open no matter what (this is deliberate, so you can
always read any error message) and hands off to `_run_windows.bat` in the same
folder, which does the real work: checks Python, creates or repairs the virtual
environment, installs dependencies, creates `.env` if missing, starts the server
in its own second window, waits until it's healthy, and opens Chrome
automatically. You only ever need to double-click `Start App.bat` - never
`_run_windows.bat` directly. See `README.md` for the full breakdown of what it
does.

## 13. Using Start App (Mac).command (macOS)

Double-click **`Start App (Mac).command`**. The first time, macOS may block it as
an unidentified developer script - right-click it and choose **Open**, then
confirm. It performs the same steps as the Windows script and opens Chrome (or
your default browser) once the server is healthy.

## 14. Opening the website

Once the server is running, visit **http://localhost:8000**. You'll land on the
**Dashboard**. The sidebar on the left gives you every page: Dashboard, Tickets,
Workflow, Knowledge Base, Human Review, Analytics, Customer Simulator, Settings.

## 15. Creating a customer ticket

The easiest way is the **Customer Simulator** page:

1. Click a pre-written example message (e.g. *"I was charged twice."*), or write
   your own subject/message.
2. Optionally fill in a customer name/email.
3. Choose an AI Provider Mode (Automatic is the default and recommended).
4. Click **Submit Ticket & Run Workflow**.

This creates a real database record and immediately runs it through the full
workflow - there's no separate "process this ticket" button to click afterward.

## 16. Running the workflow

The workflow runs automatically the moment a ticket is created (via the Simulator
or the API) - you don't trigger it manually. You can re-run it for an existing
ticket from its detail panel via **Re-run Workflow**, which is useful after
changing Settings thresholds or editing a knowledge-base article.

## 17. Understanding AI classification

Each ticket is classified into a **category** (Billing, Technical Support,
Login, ...), an **intent** (a short phrase like "Duplicate Charge"), and structured
customer information (name, email, order number, etc., only when actually present
in the message - nothing is invented). This happens in one combined AI call shown
as the "Classify Intent" step.

## 18. Understanding sentiment analysis

The same AI call also returns a **sentiment** (Positive, Neutral, Negative, Angry,
or Urgent) with a one-sentence explanation, shown in the "Analyze Sentiment" step
and as a colored badge throughout the UI.

## 19. Understanding priority

**Priority** (Low, Medium, High, Critical) comes from the AI's judgment of
urgency, customer impact, financial impact, and security implications - plus a
local safety-net rule that can *raise* (never lower) the priority if the raw
message contains unambiguous high-risk language, even if every AI provider is
unavailable.

## 20. Understanding knowledge-base search

Before drafting a response, the workflow searches your knowledge base for
relevant articles using the ticket's subject and message as the query. This is
real retrieval, not a keyword gimmick - see the next section.

## 21. Understanding RAG

RAG stands for Retrieval-Augmented Generation. Knowledge-base articles are split
into chunks, converted into TF-IDF vectors, and stored in a local Chroma vector
database. When a ticket arrives, its text is vectorized the same way and compared
against every chunk to find the most relevant ones. Those chunks are then handed
to the AI as grounding context, with an explicit instruction not to invent
anything beyond what's in them.

## 22. Understanding AI response generation

With the relevant knowledge-base excerpts in hand, a second AI call drafts a
customer-facing reply: polite, concise, grounded in the retrieved content, and
explicit about what information is still missing if the ticket doesn't have
enough to fully resolve.

## 23. Understanding confidence

Confidence isn't just "whatever the AI says." It blends four signals: the AI's
own reported confidence (40%), how good the knowledge-base match was (25%),
whether the classification was complete and consistent (20%), and whether the
response is complete with no missing information flagged (15%). You can see the
exact breakdown for any ticket on its **Evaluate Confidence** workflow step.

## 24. Understanding human escalation

A ticket is routed to **Human Review** instead of being auto-resolved whenever:
confidence falls below your configured Auto-Resolve threshold, priority is
Critical, sentiment is Angry or Urgent, the message contains security-related
language, it looks like a refund dispute, no relevant knowledge-base article was
found, or every AI provider failed. The exact reason(s) are shown on the ticket.

## 25. Reviewing tickets

Go to **Human Review** to see every ticket currently awaiting a decision, sorted
by priority. Click one to open its full detail panel: the original message, AI
classification, retrieved knowledge, the AI's suggested response (if any), and the
confidence breakdown.

## 26. Editing AI responses

In a ticket's detail panel, the **Agent Response** textarea is pre-filled with the
AI's suggested response (if one exists). Edit it freely, then either **Approve AI
Response** (send as-is), **Send Response** (send your edited version), or
**Reject & Write Custom** (write a completely different reply). Whatever is sent
becomes the ticket's final, customer-facing response.

## 27. Managing knowledge articles

Go to **Knowledge Base** to see every article. **+ New Article** opens a form for
title, category, tags, and content. Existing articles can be **Edit**ed,
**Disable**d (excluded from AI grounding without deleting them), re-**Enable**d,
or **Delete**d. Any change automatically re-indexes the vector store, so the very
next ticket benefits from it.

## 28. Viewing analytics

The **Analytics** page shows ticket breakdowns by category, priority, sentiment,
and status, plus AI provider usage and the human-escalation rate - all computed
live from the database. The **Dashboard** shows a condensed version plus your most
recent tickets.

## 29. Using Customer Simulator

See section 15. It's the fastest way to demo the whole system to someone else:
pick an example message, submit it, and watch the full 12-step workflow render in
real time on the right-hand side, including timing and the AI provider used for
each AI step.

## 30. Understanding AI fallback

In **Automatic** mode, the workflow tries OpenAI first, then Claude, then Gemini,
skipping any provider without a configured key, and using whichever one succeeds
first. If you explicitly select a single provider instead, only that provider is
tried - if it fails, the ticket is escalated with a clear error rather than
silently switching models. If **no** provider is configured (or all fail), the
ticket is still created and processed through every non-AI step, then correctly
routed to Human Review with an honest explanation - the app never pretends to have
an AI answer it doesn't have.

## 31. Troubleshooting

### "Start App.bat" doesn't do anything when I double-click it (Windows)

`Start App.bat` opens a window via `cmd /k`, which is designed to stay open no
matter what - including if something inside the real startup logic
(`_run_windows.bat`) fails unexpectedly. If a window still flashes and closes
instantly, or nothing appears at all, it means Windows itself is blocking the
file before it ever runs (not a bug in the script's logic). Work through these
in order:

- **Make sure the project was actually extracted, not run from inside the .zip.**
  Windows lets you open files while previewing a .zip archive without extracting
  it, and running a script from that temporary view can fail unpredictably.
  Right-click the downloaded `.zip` -> **Extract All...**, open the extracted
  folder, and double-click `Start App.bat` from there.
- **Windows shows a "Windows protected your PC" SmartScreen warning:** this can
  happen with scripts downloaded from the internet. Click **More info**, then
  **Run anyway**. This is a one-time warning per file.
- **The file may be "blocked" as downloaded from the internet:** right-click
  `Start App.bat` (and `_run_windows.bat`) -> **Properties**, and if there's an
  **Unblock** checkbox near the bottom of the General tab, check it, click Apply,
  and try again.
- **"Python was not found"**: install Python 3.10+ from
  https://www.python.org/downloads/ and make sure to check **"Add python.exe to
  PATH"** during setup, then try again. The script checks for both the `py`
  launcher and `python` on PATH, so either a standard installer or the Microsoft
  Store version of Python should work - but the Microsoft Store "app execution
  alias" stub for Python (if enabled with no real Python installed) can falsely
  appear present; if you're not sure, reinstall from python.org.
- **The project folder path has unusual characters** (e.g. certain accented
  characters or a very deeply nested path) - try moving the extracted
  `supportflow-ai` folder somewhere simple, like `C:\supportflow-ai` or your
  Desktop, and run the script from there.
- **Still stuck:** run the manual steps from section 11 in Command Prompt instead
  - they do exactly what the script automates, one step at a time, so you can see
  precisely where it fails.

### "Start App (Mac).command" doesn't do anything when I double-click it (macOS)

- **It opens in a text editor (TextEdit) instead of running:** the file lost its
  "executable" permission, usually because of how it was extracted or downloaded.
  Open **Terminal**, `cd` into the project folder, and run:
  ```
  chmod +x "Start App (Mac).command"
  ```
  Then double-click it again.
- **macOS shows "cannot be opened because it is from an unidentified developer"
  (or, on newer macOS, "Apple could not verify... malware"):** this is Gatekeeper,
  and it blocks a *plain double-click* the first time you run any downloaded
  script. Fix it with either:
  1. **Right-click (or Control-click) the file -> Open -> Open** (this bypasses the
     warning, once), or
  2. Go to **System Settings -> Privacy & Security**, scroll down, and click
     **"Open Anyway"** next to the message about this file, then try again.
- **Nothing visibly happens at all, no window, no error:** open Terminal, `cd`
  into the project folder, and run it directly so you can see any output:
  ```
  chmod +x "Start App (Mac).command"
  ./"Start App (Mac).command"
  ```
- **Still stuck:** run the manual steps from section 11 in Terminal instead - they
  do exactly what the script automates, one step at a time.

### Other issues

- **Dependency installation fails** - check your internet connection; corporate
  proxies/firewalls can block PyPI. Try `pip install -r requirements.txt` manually
  to see the full error.
- **Server won't start / port already in use** - another process is using port
  8000. Stop it, or run uvicorn with a different `--port` and adjust the URL.
- **Every ticket goes to Human Review with "AI providers failed"** - you likely
  have no API keys configured, or a key is invalid/out of quota. Check `.env` and
  the **Settings** page's AI Provider Status panel (it never shows the key itself,
  only whether one is configured).
- **Browser doesn't open automatically** - open http://localhost:8000 manually.
- **Chrome not found by the startup script** - it falls back to your OS default
  browser automatically; no action needed.

## 32. Uploading to GitHub

1. Create a new, empty repository on GitHub (do **not** initialize it with a
   README, since this project already has one).
2. In a terminal, inside the project folder:
   ```
   git init
   git add .
   git commit -m "Initial commit - SupportFlow AI"
   git branch -M main
   git remote add origin https://github.com/<your-username>/<your-repo>.git
   git push -u origin main
   ```
3. Double-check `.env` was **not** committed (it's excluded by `.gitignore` -
   verify with `git status` before your first commit).

## 33. Deploying to Render

1. Push the project to GitHub (section 32) if you haven't already.
2. Sign in at https://render.com and click **New -> Web Service**.
3. Connect your GitHub account/repository and select this repo.
4. Set:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app:app --host 0.0.0.0 --port $PORT`
5. Click **Create Web Service**. (Alternatively, use the included `render.yaml`
   via **New -> Blueprint** for a pre-filled setup.)

## 34. Adding Render environment variables

In your new Web Service, go to the **Environment** tab and add whichever of these
you use: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`. Save changes -
Render will automatically redeploy with the new variables available.

## 35. Finding the public Render URL

After the first successful deploy, Render shows your live URL at the top of the
service page, in the form `https://<your-service-name>.onrender.com`. That's the
link you share to demonstrate the app to anyone else - no local setup required on
their end.

## 36. Stopping the local application

- **Windows:** close the "SupportFlow AI Server" console window, or press
  `CTRL+C` inside it.
- **macOS:** press `CTRL+C` in the terminal window running the script (or just
  close the window - the script stops the server for you on exit).
- **Manual run:** press `CTRL+C` in whichever terminal is running `uvicorn`.

---

Was made by Oleh Datsyk.
