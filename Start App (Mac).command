#!/usr/bin/env bash
# =========================================================================
#  SupportFlow AI - macOS Startup Script
#  Was made by Oleh Datsyk
# =========================================================================

set -u

# Always run from the folder this script lives in, no matter where it was
# double-clicked from or moved to.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || { echo "[ERROR] Could not change into $SCRIPT_DIR"; read -r -p "Press Enter to close..."; exit 1; }

fail() {
    echo ""
    echo "[ERROR] $1"
    echo ""
    read -r -p "Press Enter to close this window..."
    exit 1
}

echo ""
echo "============================================================"
echo "  SupportFlow AI - AI Customer Support Workflow"
echo "  Was made by Oleh Datsyk"
echo "============================================================"
echo ""

# -------------------------------------------------------------------------
# 1. Confirm the project was extracted correctly
# -------------------------------------------------------------------------
if [ ! -f "$SCRIPT_DIR/app.py" ]; then
    fail "app.py was not found in this folder. Make sure this script is in the same folder as app.py."
fi

# -------------------------------------------------------------------------
# 2. Check for Python 3
# -------------------------------------------------------------------------
echo "[1/7] Checking for Python 3..."
if command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
else
    fail "Python 3 was not found. Install it from https://www.python.org/downloads/ (or 'brew install python3') and try again."
fi
echo "      Found $($PYTHON_BIN --version)"

# -------------------------------------------------------------------------
# 3. Detect a missing or broken virtual environment and recreate it
# -------------------------------------------------------------------------
echo "[2/7] Checking virtual environment..."
VENV_OK=1
if [ ! -x "$SCRIPT_DIR/venv/bin/python3" ]; then
    VENV_OK=0
fi
if [ "$VENV_OK" = "1" ]; then
    "$SCRIPT_DIR/venv/bin/python3" -c "import sys" >/dev/null 2>&1 || VENV_OK=0
fi

if [ "$VENV_OK" = "0" ]; then
    echo "      Virtual environment missing or broken - recreating it..."
    rm -rf "$SCRIPT_DIR/venv"
    "$PYTHON_BIN" -m venv "$SCRIPT_DIR/venv" || fail "Failed to create the virtual environment."
    echo "      Virtual environment created."
else
    echo "      Existing virtual environment looks OK."
fi

# -------------------------------------------------------------------------
# 4. Activate the virtual environment
# -------------------------------------------------------------------------
echo "[3/7] Activating virtual environment..."
# shellcheck disable=SC1091
source "$SCRIPT_DIR/venv/bin/activate" || fail "Could not activate the virtual environment."

# -------------------------------------------------------------------------
# 5. Install/update dependencies
# -------------------------------------------------------------------------
echo "[4/7] Installing dependencies from requirements.txt..."
echo "      (this can take a few minutes the first time)"
python -m pip install --upgrade pip >/dev/null 2>&1
python -m pip install -r "$SCRIPT_DIR/requirements.txt" || fail "Failed to install dependencies. Check your internet connection and try again."
echo "      Dependencies installed."

# -------------------------------------------------------------------------
# 6. Check for .env and create it from .env.example if missing
# -------------------------------------------------------------------------
echo "[5/7] Checking .env configuration file..."
if [ ! -f "$SCRIPT_DIR/.env" ]; then
    if [ -f "$SCRIPT_DIR/.env.example" ]; then
        cp "$SCRIPT_DIR/.env.example" "$SCRIPT_DIR/.env"
        echo "      Created .env from .env.example."
    else
        echo "      No .env.example found - skipping .env creation."
    fi
    echo ""
    echo "      -----------------------------------------------------------"
    echo "      IMPORTANT: Open the .env file in this folder and add your"
    echo "      OpenAI, Anthropic (Claude), and/or Google Gemini API keys."
    echo "      SupportFlow AI will still start without them, but every"
    echo "      ticket will be routed straight to Human Review until at"
    echo "      least one AI provider is configured."
    echo "      -----------------------------------------------------------"
    echo ""
else
    echo "      Found existing .env file."
fi

# -------------------------------------------------------------------------
# 7. Start the FastAPI server (logs stream to this window)
# -------------------------------------------------------------------------
echo "[6/7] Starting the SupportFlow AI server..."
python -m uvicorn app:app --host 0.0.0.0 --port 8000 --reload > /tmp/supportflow_ai_server.log 2>&1 &
SERVER_PID=$!

cleanup() {
    echo ""
    echo "Stopping SupportFlow AI server..."
    kill "$SERVER_PID" >/dev/null 2>&1
}
trap cleanup EXIT

# -------------------------------------------------------------------------
# 8. Wait for /api/health before opening the browser
# -------------------------------------------------------------------------
echo "[7/7] Waiting for the server to become healthy..."
HEALTHY=0
for _ in $(seq 1 40); do
    if curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:8000/api/health" 2>/dev/null | grep -q "200"; then
        HEALTHY=1
        break
    fi
    if ! kill -0 "$SERVER_PID" >/dev/null 2>&1; then
        break
    fi
    sleep 1
done

if [ "$HEALTHY" != "1" ]; then
    echo ""
    echo "[ERROR] The server did not become healthy in time. Recent server log:"
    echo "------------------------------------------------------------"
    tail -n 40 /tmp/supportflow_ai_server.log 2>/dev/null
    echo "------------------------------------------------------------"
    read -r -p "Press Enter to close this window..."
    exit 1
fi

echo "      Server is healthy!"
echo ""
echo "============================================================"
echo "  SupportFlow AI is running at: http://localhost:8000"
echo "============================================================"
echo ""

# -------------------------------------------------------------------------
# 9. Open Google Chrome automatically, falling back to the default browser
# -------------------------------------------------------------------------
if [ -d "/Applications/Google Chrome.app" ]; then
    open -a "Google Chrome" "http://localhost:8000"
else
    echo "      Google Chrome was not found - opening your default browser instead."
    open "http://localhost:8000"
fi

echo "Server logs (tailing /tmp/supportflow_ai_server.log below)."
echo "Press CTRL+C in this window (or close it) to stop the server."
echo ""
tail -f -n 20 /tmp/supportflow_ai_server.log
