# Search for Agents

AI-powered search engine for coding agents, delivering precise, verified, and evidence-backed web information under the `agent-search/1` contract.

## Architecture

- **Backend**: FastAPI + Uvicorn (`app/main.py`, `server.py`) exposing `POST /find`, `POST /inspect`, and `POST /open`.
- **Frontend**: React + Vite + JavaScript (`frontend/`) using the Fetch API and Vite's dev proxy.

## Backend Setup

1. Create and activate a Python virtual environment in the repository root:
   ```bash
   python -m venv .venv
   ```
2. Install dependencies:
   ```bash
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. Install Playwright's Chromium browser binary (for JS-rendered page fallback):
   ```bash
   .venv\Scripts\python.exe -m playwright install chromium
   ```
4. Copy `.env.example` to a local `.env` and set `YDC_API_KEY` to the shared team key provided privately by the team lead (never commit `.env` or expose keys):
   ```bash
   cp .env.example .env
   ```
5. Start the backend server (`http://127.0.0.1:8787`):
   ```bash
   .venv\Scripts\python.exe server.py --port 8787
   ```

## Frontend Setup

1. Install frontend dependencies:
   ```bash
   cd frontend
   npm install
   ```
   *(On Windows PowerShell with script execution restricted, use `npm.cmd install`.)*
2. Start the Vite development server (`http://127.0.0.1:5173`):
   ```bash
   npm run dev
   ```
3. Build for production:
   ```bash
   npm run build
   ```

## Development Proxy & URLs

- **Frontend Dev URL**: `http://127.0.0.1:5173`
- **Backend API URL**: `http://127.0.0.1:8787`
- **Vite Proxy (`frontend/vite.config.js`)**: Forwards `POST /find`, `POST /inspect`, and `POST /open` from `http://127.0.0.1:5173` to `http://127.0.0.1:8787` so no backend CORS changes are required.

## Find → Inspect → Open Workflow

1. **Find (`POST /find`)**: Enter a query (with optional `role` and `freshness.max_age_days` filters) to retrieve ranked sources with trust scores and explanations.
2. **Inspect (`POST /inspect`)**: Click any result card (or enter a URL manually) to fetch the page outline (`slice_id`, `kind`, `title`, `tokens`) and any page-level warnings.
3. **Open (`POST /open`)**: Select an outline slice to view its extracted text safely as untrusted plain text alongside `injection`, `partial`, and `other` warnings.

## Testing

- **Backend suite**: `.venv\Scripts\python.exe -m pytest tests/ -q`
- **Frontend unit tests**: `cd frontend && npm test`
- **Local benchmark smoke check** (Bash + Node.js 22+ + `YDC_API_KEY` in `.env`):
  ```bash
  ENGINE_CMD=".venv/Scripts/python.exe server.py --port 8787" PORT=8787 QUERY="Python asyncio" MODE=check bash run-benchmark.sh
  ```

See [TEAM_HANDOFF.md](TEAM_HANDOFF.md) for full team onboarding, module ownership, known limitations, Git workflow, and benchmark mode rules (`MODE=check`, `MODE=practice`, `MODE=final`).
