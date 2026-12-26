# Search for Agents — Team Handoff Guide (Hack the Flame 2.0)

This document provides onboarding and operational instructions for teammates working on **Search for Agents** on the `integration` branch.

---

## 1. Project Overview & Architecture

**Search for Agents** is a local HTTP search, page-inspection, and slice-extraction engine for AI coding agents implementing the **`agent-search/1`** contract on `127.0.0.1:8787`.

- **Backend (Python / FastAPI / Uvicorn):**
  - Entrypoints: `server.py` (CLI `--host` / `--port` wrapper used by `run-benchmark.sh`) and `app/main.py` (`FastAPI(..., redirect_slashes=False)` with standardized error handlers from `app/routes/contract.py`).
  - `POST /find` (`app/routes/find.py`): Queries the You.com Search API (`app/services/search.py`), ranks results (`app/services/ranking.py`, `app/services/freshness.py`), enforces the 10-result and 64 KiB limits, and caches results (`app/utils/find_cache.py`).
  - `POST /inspect` (`app/routes/inspect.py`) & `POST /open` (`app/routes/open.py`): Fetches pages safely (`app/services/fetcher.py`, `app/services/pages.py`) with Playwright JS-rendering fallback (`app/services/rendering.py`), parses sections/tables/dates/hidden text (`app/services/parsing.py`), slices content (`app/services/slices.py`), enforces 64 KiB / 256 KiB reply caps (`app/services/limits.py`), and isolates authenticated caches (`app/utils/cache.py`).
  - Security & Schemas: SSRF URL preflight (`app/utils/url_safety.py`), prompt-injection detection (`app/services/security.py`), and shared Pydantic models (`app/schemas/models.py`).
- **Frontend (React 18 + Vite 6):**
  - Located in `frontend/` (`frontend/src/App.jsx`, `frontend/src/api/client.js`).
  - Provides a **Find → Inspect → Open** UI at `http://127.0.0.1:5173`, proxying `/find`, `/inspect`, and `/open` to `http://127.0.0.1:8787` via `frontend/vite.config.js`.

---

## 2. Windows Prerequisites & Complete Setup

### Prerequisites
- **Python** (3.11+ recommended; tested on Python 3.14.10)
- **Node.js 22+** (required by `run-benchmark.sh` and Vite 6)
- **Git** and **Git Bash** (if running `run-benchmark.sh`)

### Backend Setup
1. Create a virtual environment in the repository root:
   ```powershell
   python -m venv .venv
   ```
2. Install Python dependencies from `requirements.txt`:
   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. Install Playwright's Chromium browser binary (required for JS-rendered page fallback in M2):
   ```powershell
   .venv\Scripts\python.exe -m playwright install chromium
   ```

### Environment Variables & API Key Setup (`.env`)
Settings are loaded by `app/config.py` (`pydantic_settings.BaseSettings`) from environment variables and `.env` (which is gitignored).

1. **Shared team key policy:** The team uses **one dedicated shared You.com API key** across all four members.
2. **Independent local setup:** Each member must independently clone the public repository and create their own local `.env` from `.env.example`:
   ```powershell
   Copy-Item .env.example .env
   ```
3. **Configure `YDC_API_KEY`:** Enter the shared team key as `YDC_API_KEY` in your local `.env` (required for `POST /find`; without it, `/find` returns HTTP `503`).
4. **Private distribution & security rules:** The team lead distributes the shared key privately—never share or expose it via GitHub, `README.md`, commits, screenshots, or demo videos, and never commit `.env`, API keys, `PRODUCK_TEAM_PASS`, or `account` credentials.
5. **Quota awareness:** Monitor shared API usage and quota across the team, especially during live testing and benchmark runs.
6. Key defaults in `app/config.py`:
   - `HOST=127.0.0.1`, `PORT=8787`, `CONTRACT=agent-search/1`
   - `REQUEST_TIMEOUT_SECONDS=20.0`, `LARGE_SOURCE_TIMEOUT_SECONDS=60.0`
   - `FIND_INSPECT_MAX_BYTES=65536`, `OPEN_MAX_BYTES=262144`
   - `CACHE_TTL_SECONDS=300` (provisional)
   - `SEARCH_URL=https://ydc-index.io/v1/search`, `SEARCH_TIMEOUT_SECONDS=8.0`, `SEARCH_CANDIDATES=20`

### Frontend Setup
1. Install Node dependencies:
   ```powershell
   cd frontend
   npm install
   ```
   *(In Windows PowerShell with script execution restricted, use `npm.cmd install`.)*

---

## 3. Running & Testing the Application

### Start Backend (`http://127.0.0.1:8787`)
```powershell
.venv\Scripts\python.exe server.py --port 8787
```

### Start Frontend (`http://127.0.0.1:5173`)
```powershell
cd frontend
npm run dev
```
*(Or `npm.cmd run dev` in restricted PowerShell. Run `npm run build` to produce `frontend/dist/`.)*

### Run Automated Tests
- **Backend test suite** (mocked/offline; no live API key required):
  ```powershell
  .venv\Scripts\python.exe -m pytest tests/ -q
  ```
- **Frontend unit tests:**
  ```powershell
  cd frontend
  npm test
  ```
  *(Or `npm.cmd test`.)*

---

## 4. Team Ownership

| Member | Responsibilities | Primary Files |
|---|---|---|
| **M1** | Search & ranking (`POST /find`) | `app/routes/find.py`, `app/services/search.py`, `ranking.py`, `freshness.py`, `app/utils/find_cache.py` |
| **M2** | Retrieval, parsing, rendering & slicing (`POST /inspect`, `POST /open`) | `app/routes/inspect.py`, `open.py`, `app/services/fetcher.py`, `pages.py`, `parsing.py`, `rendering.py`, `slices.py`, `limits.py`, `app/utils/cache.py` |
| **M3** | URL security & prompt-injection detection | `app/utils/url_safety.py`, `app/services/security.py` |
| **M4** | Integration, shared schemas, server setup, testing & frontend | `server.py`, `app/main.py`, `app/config.py`, `app/schemas/models.py`, `app/routes/contract.py`, `frontend/`, `tests/unit/test_contract_schemas.py`, `tests/integration/` |

---

## 5. Known Limitations & Unresolved Issues

1. **`source.search_url` is not implemented in `/find`:** Requests containing `source.search_url` return HTTP `501` (`{"error": {"code": "unsupported", ...}}`).
2. **Cookie-only `account` authentication in `/inspect` and `/open`:** `fetcher.py` forwards `account.cookie` only to the initial request origin. Form-based login using `account.username`, `account.password`, and `account.login_url` is not implemented.
3. **Playwright Chromium must be installed separately:** If `playwright install chromium` is skipped on a new machine, JS-rendered page fallback fails silently and falls back to plain HTTP HTML.
4. **Dual cache utilities:** `app/utils/cache.py` (M2) and `app/utils/find_cache.py` (M1) are separate in-memory TTL caches.
5. **Separate frontend server in dev:** FastAPI serves only the JSON API; the frontend runs on Vite (`127.0.0.1:5173`) and proxies API calls to `127.0.0.1:8787`.

---

## 6. Git Branching & Pull Request Workflow

- **`integration`** is the active integration branch where M1, M2, M3, and M4 work is combined.
- **`main`** is reserved for verified releases promoted from `integration`.
- **Workflow for teammates:**
  1. Sync with `origin/integration` and create a feature branch:
     ```powershell
     git fetch origin
     git checkout -b feature/<member>-<topic> origin/integration
     ```
  2. Keep changes scoped to your module; do not modify shared schemas (`app/schemas/models.py`) or another member's files without team agreement.
  3. Run both backend (`pytest tests/ -q`) and frontend (`npm test`) tests before pushing.
  4. Open a Pull Request targeting `integration` and wait for M4/team review before merging.
  5. Never commit `.env`, `.venv/`, `frontend/node_modules/`, or secrets.

---

## 7. Benchmark Runner Instructions (`run-benchmark.sh`)

The official runner `run-benchmark.sh` requires **Bash**, **Node.js 22+**, and a valid `YDC_API_KEY` in `.env`.

- **`MODE=check` (Local smoke check — safe to run anytime):**
  Starts the server locally and verifies `/find` → `/inspect` → `/open` against `agent-search/1` without submitting to the remote benchmark service.
  ```bash
  ENGINE_CMD=".venv/Scripts/python.exe server.py --port 8787" PORT=8787 QUERY="Python asyncio" MODE=check bash run-benchmark.sh
  ```
- **`MODE=practice` (Practice leaderboard run — shared team quota):**
  Submits a practice run to `https://bench.hack.produck.dev/v1/runs` (teams share 50 non-void practice runs per team name/IP). Keep the printed resume handle and result URL private.
- **`MODE=final` (Official scored submission — DO NOT run without whole-team approval):**
  Only **one** non-void final run is allowed per team/IP during the finals window. Never execute `MODE=final` without explicit approval from the entire team.
