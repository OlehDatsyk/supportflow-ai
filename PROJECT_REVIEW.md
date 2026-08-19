# Project Review - SupportFlow AI

Was made by Oleh Datsyk. This review was written honestly during development and
testing - it lists what was actually verified, what wasn't, and every real
limitation found. Nothing here is glossed over.

## What was tested, and how

This project was built and tested inside a Linux development sandbox with **no
OpenAI, Anthropic, or Gemini API keys available**. That constraint was treated as
a first-class test case rather than an obstacle, because "the app must not crash
when a provider is unavailable" is an explicit requirement.

**Verified end-to-end, with a live server (`uvicorn`) and real HTTP requests:**

- Server startup, `/api/health`, and the frontend loading with zero console errors
  (checked with a headless Chromium/Playwright run against every page: Dashboard,
  Tickets, Workflow, Knowledge Base, Human Review, Analytics, Customer Simulator,
  Settings - desktop and a 390px mobile viewport).
- Full ticket creation -> 12-step workflow execution -> storage, with **zero AI
  providers configured**: every non-AI step ran correctly, the local priority
  safety-net correctly raised priority based on message content, the RAG
  knowledge-base search returned correctly ranked matches independent of AI
  availability, and the ticket was correctly escalated to Human Review with a
  clear, accurate reason. No unhandled exception, no stack trace, no crash.
- The same flow with **mocked AI providers** standing in for OpenAI (since no real
  key was available), covering both branches of the decision logic:
  - A high-confidence, complete response -> `AUTO_RESOLVE`, ticket marked
    `Resolved`, response stored as `final_response`.
  - A response with `missing_information` set -> confidence lands in the 70-89%
    band -> `SUGGESTED_REVIEW`, ticket correctly routed to Human Review rather than
    auto-sent.
- Knowledge base CRUD (create/edit/delete/enable/disable/search) and confirmation
  that the vector index rebuilds after every change.
- Agent response flow: approve, send custom text, reject-and-rewrite, reopen,
  close, internal notes (and that notes are only returned via the notes endpoint,
  never included in `final_response`).
- Settings: threshold updates, and rejection of an invalid threshold pair
  (auto-resolve ≤ human-review) with a clear `400` error.
- Input validation: empty/oversized fields correctly rejected with `422`; an
  invalid `provider_mode` value degrades gracefully to `"auto"` instead of
  erroring.
- Basic security probes: a SQL-injection-shaped search string was handled safely
  (SQLAlchemy's parameterized queries - no raw SQL string concatenation exists
  anywhere in the codebase); HTML/script content submitted in a ticket subject is
  stored as-is (correct - sanitization strips control characters, not display
  formatting) and is escaped by the frontend on render (`escapeHtml()` is used for
  every user-supplied field placed into the DOM - audited manually, no
  unescaped interpolation of ticket/note/article content found).
- 404 handling for non-existent tickets/articles; pagination at and beyond the end
  of the result set.
- A **completely fresh virtual environment** install from `requirements.txt`
  (`pip install -r requirements.txt` with no pre-existing packages) followed by a
  clean server start and ticket creation, to confirm the dependency list is
  complete and correct.
- The exact Render production start command
  (`uvicorn app:app --host 0.0.0.0 --port $PORT`) with `$PORT` set via an
  environment variable, confirming the app binds correctly and responds on a
  non-default port.
- Project size and file count (see below).

**What could not be tested:**

- **Actual calls to the OpenAI, Anthropic, or Gemini APIs.** No API keys were
  available in this environment. The provider-specific request/response code
  (`ai_providers.py`) was written against each vendor's current official SDK and
  exercised structurally (the JSON-parsing, Pydantic validation, and fallback
  logic were all verified with mocked providers standing in for the real SDK
  calls), but a real network round-trip to any of the three providers was not
  performed. **Before relying on this for a live demo, run it once with at least
  one real API key and confirm a ticket classifies and responds as expected.**
- The Windows startup script (`Start App.bat`) could not be executed, because
  this development environment is Linux-only. It was written carefully against
  standard, well-established `.bat` patterns (`cd /d "%~dp0"`, `where python`,
  venv detection via checking for `venv\Scripts\python.exe`, PowerShell for the
  health-check poll) and reviewed line-by-line, but **has not been run on an
  actual Windows machine.**
- The macOS startup script (`Start App (Mac).command`) *was* syntax-checked
  (`bash -n`) and its logic mirrors the Linux testing that was performed
  end-to-end, but it was not executed via a real macOS double-click/Gatekeeper
  flow.
- An actual Render deployment (this requires a real Render account and a public
  GitHub repository, neither of which exist yet for this project). The exact
  build/start commands were verified locally against the same command line Render
  would run.
- Behavior under real concurrent load / multiple simultaneous users.
- PostgreSQL as the database backend (`DATABASE_URL` support is implemented and
  the ORM code is dialect-agnostic, but only SQLite was actually exercised).

## Known limitations (by design, documented rather than hidden)

- **RAG embeddings are TF-IDF, not a neural embedding model.** This was a
  deliberate tradeoff for a portfolio project that needs to start up quickly on
  any machine with no extra API key and no large model download. It works well
  for the seeded knowledge base but is less semantically flexible than an
  embedding model would be (e.g. it relies more on shared vocabulary than true
  semantic similarity). `rag.py`'s `VectorStore` class isolates this choice behind
  a small interface specifically so it can be swapped later.
- **Classification is one AI call, not four separate calls.** Steps 3-6 of the
  workflow (Classify Intent, Analyze Sentiment, Detect Priority, Extract Customer
  Information) are reported as four distinct steps in the UI because they
  represent four distinct analyses, but they're derived from a single structured
  AI response rather than four separate API calls. This is called out explicitly
  in the UI (each derived step's result includes a note) and in the README - it's
  a deliberate efficiency decision, not four features pretending to be real when
  they aren't.
- **No authentication system.** Support agents are a seeded, selectable list with
  no login/session/permissions model. This is appropriate for a single-tenant
  portfolio demo but would need to be added before any real multi-user use.
- **CORS defaults to `*`.** Fine for a demo/portfolio deployment; should be
  restricted via `ALLOWED_ORIGINS` for a real production deployment.
- **No rate limiting on ticket creation.** Nothing currently stops a script from
  submitting many tickets quickly, which would also mean many AI API calls (and
  cost) in a real deployment with keys configured. Worth adding
  (`slowapi`/reverse-proxy rate limiting) before any public-facing production use.
- **No automated test suite is included in the repository.** Testing for this
  submission was done interactively (live server + `curl` + a scripted Playwright
  browser pass + a mocked-provider Python script), as described above, rather
  than via `pytest`. A committed test suite covering `utils.compute_confidence`,
  `workflow.py`'s decision branches, and the API layer would be a reasonable next
  step and is listed under Future Improvements in the README.

## Files checked

| File | Status |
|---|---|
| `README.md` | Present |
| `INSTRUCTION.md` | Present |
| `PROJECT_REVIEW.md` | Present (this file) |
| `.gitignore` | Present - excludes `venv/`, `__pycache__/`, `.env`, the SQLite DB, and the Chroma index |
| `.env.example` | Present - no real keys, all three provider slots blank |
| `requirements.txt` | Present - verified against a completely fresh `pip install` |
| `LICENSE` | **Not present.** Not created for this submission, per instructions. If you intend to publish this publicly, add one (MIT is a common, permissive choice for a portfolio project) - GitHub can generate one for you when creating the repository. |

## Post-delivery fix: startup scripts

After initial delivery, the author reported that both startup scripts failed to
run from a double-click. Since this development environment cannot execute a
real `.bat` file or fully replicate macOS Gatekeeper/Finder behavior, the fix
combined concrete bugs found on close re-reading with defensive hardening for
failure modes that are outside the script's own control:

- **`Start App.bat` had two real, concrete bugs**, both fixed:
  1. It was saved with Unix (LF-only) line endings instead of Windows (CRLF).
     `cmd.exe` can misbehave with LF-only batch files, particularly around `set`
     and `goto`, which this script used. Now saved with proper CRLF endings
     (verified byte-for-byte).
  2. The line that launched the server used a fragile nested-quote
     `start "Title" cmd /k "..."` pattern that is well known to break when the
     project path contains spaces (e.g. a folder under "Program Files" or a
     path containing the project's own "SupportFlow AI" name). It's rewritten
     to generate a small standalone launcher `.bat` file in `%TEMP%` and start
     *that* file directly - a pattern with no ambiguous quoting.
  - Additionally hardened: Python detection now tries both the `py` launcher and
    `python` on PATH (some Windows installs only register one); the health-check
    loop no longer depends on delayed variable expansion (`!VAR!`), which some
    locked-down Windows environments disable via Group Policy - using it would
    have silently broken the health check on those machines without any error
    message.
- **`Start App (Mac).command`**: no bug was found in the script's own logic on
  re-review (it was already syntax-checked with `bash -n`, and its executable bit
  is correctly preserved through the project's zip file - verified with
  `zipinfo`). The most likely cause of a silent failure on macOS is Gatekeeper
  blocking a first-time double-click of a downloaded, unsigned script (common
  macOS behavior, not a bug in this file), or the executable bit being stripped
  by whatever tool the user extracted the zip with. Both `README.md` and
  `INSTRUCTION.md` now include explicit, step-by-step recovery instructions for
  each case.
- This could not be tested against real Windows/macOS hardware from this
  environment - if either script still doesn't run after this fix, the exact
  error message (visible by running it from an open Command Prompt/Terminal
  window instead of double-clicking, per the updated Troubleshooting section) is
  needed to diagnose further.

**Update:** the fix above (CRLF + safer quoting) was reported by the author as
insufficient - `Start App.bat` still flashed and closed instantly. Because that
symptom persists even with a syntactically clean script, the most likely
explanation is that the failure happens at the very boundary between Explorer
and `cmd.exe`, before any of the script's own error handling (including its
`pause` calls) ever gets a chance to run - no amount of internal error handling
can protect against a failure that occurs before the script starts executing.
The structural fix: `Start App.bat` was split into two files. `Start App.bat` is
now a two-line file whose only job is `cmd /k call "_run_windows.bat"` - `cmd
/k` keeps the window open and interactive unconditionally, regardless of how the
called script behaves or fails, because the persistence is a property of the
*wrapping shell*, not of any error-handling code inside the wrapped script. All
of the original startup logic moved unchanged into `_run_windows.bat`. This is a
strictly stronger guarantee than "the script pauses on every known error path"
(the previous fix), because it also covers unknown/unforeseen failure modes -
including a possible cause never confirmed but consistent with the reported
symptom: cmd.exe's well-documented quirk of mishandling a command line whose
first character is a double quote, which can occur when Explorer/AV software
re-wraps how it invokes a `.bat` file. Still not verified against real Windows
hardware - if this still doesn't work, the next diagnostic step is to open
Command Prompt and run `Start App.bat` from there, which will surface Windows'
own error text (e.g. "is not recognized," a SmartScreen block, or a permissions
error) that this environment cannot reproduce.

**Update 2 - real root cause found and fixed:** the `cmd /k` structural fix above
worked exactly as intended: it kept the window open through a crash, which let
the author paste the actual error text for the first time: `and/or was
unexpected at this time.`, printed right after the `[5/7] Checking .env
configuration file...` step. That is a concrete, fully-diagnosable bug, not a
guess. The cause: line 141 of `_run_windows.bat` read

```
echo       OpenAI, Anthropic (Claude), and/or Google Gemini API keys.
```

and this line sits inside a doubly-nested `if ( ... ) else ( ... )` block. Even
though the parentheses around `(Claude)` were only ever meant to print as
literal text, `cmd.exe` pre-scans the *entire contents* of a parenthesized block
for paren balance before it decides where the block actually ends - it does
this scan textually, without knowing that `(Claude)` is "inside an echo
string" rather than real block syntax. The unmatched-looking parens threw that
scan off, the parser lost track of the block's real closing `)`, and the next
line of text (`and/or ...`) got interpreted as a bare, unrecognized command
once execution fell outside the block the script's logic assumed it was still
inside. This exactly matches the reported symptom and its exact location in the
output. Fixed with a targeted, byte-exact replacement removing the parentheses
around `Claude` (`(Claude)` -> `Claude`); the printed text is unchanged in
meaning. Three more `echo` lines elsewhere in the same file that contained
literal parens - none of them the cause of this particular crash, since they
sit at block depth 0, but all needless residual risk - were also reworded to
avoid parens entirely (lines describing "using Python", "this can take a few
minutes", and "close that window"). A full manual audit plus a small purpose-
built checker script (which walks the file tracking batch block-nesting depth
and flags any literal `(`/`)` on a plain content line while a block is open)
confirms these were the only occurrences of this bug class in either startup
script, and both now pass cleanly. Unlike the two earlier fixes, this one is
based on the actual error message and its exact location in the script's
output, not on defensive reasoning about failure modes this environment cannot
reproduce.

## Code-quality notes

- No duplicated business logic was found between route handlers and services -
  `app.py` stays thin and delegates to `ticket_service.py`, `knowledge_base.py`,
  `workflow.py`, and `analytics.py`, as intended.
- One piece of intentional duplication worth naming: `workflow.py` originally had
  a `WorkflowEngine.run()` method and a near-identical module-level function; this
  was caught during development and removed in favor of a single
  `run_workflow()` orchestration function, so it isn't present in the delivered
  code - noted here so the review is honest about the process, not just the
  end state.
- Every AI provider SDK call is wrapped in provider-specific exception handling
  that maps to a small set of shared exception types (`AIAuthenticationError`,
  `AIRateLimitError`, `AIQuotaExceededError`, `AITimeoutError`, `AINetworkError`,
  `AIInvalidResponseError`), so `workflow.py` never needs to know which vendor
  SDK raised what.
- Error messages that get logged or displayed are passed through a redaction
  filter (`_sanitize_error` in `ai_providers.py`) that strips anything shaped like
  an OpenAI or Google API key before it's stored or shown, as an extra layer of
  defense beyond "we just never log the key in the first place."

## Project size and file count

Measured with the virtual environment (`venv/`) and `.git` excluded, as those are
never part of the GitHub repository:

- **Files:** 30 (well under the 100-file limit) - includes `_run_windows.bat`,
  added after initial delivery as part of the Windows startup-script fix above
- **Size:** ~536 KB (well under the 20 MB limit)

The largest tracked file is the vendored `static/js/vendor/chart.umd.min.js`
(~200 KB) - Chart.js is bundled locally rather than loaded from a CDN so the app
has no external runtime dependency for its charts and works identically offline,
in a sandboxed environment, or in a network that blocks third-party CDNs.

---

Was made by Oleh Datsyk.
