# Search for Agents - M4 Integration

## Overview
M4 handles integration of modules developed by Members 1, 2, and 3. This package orchestrates the search engine for coding agents.

## Responsibilities
- FastAPI application entry point (`app/main.py`)
- Shared Pydantic schemas (`app/schemas/models.py`)
- Integration of M1, M2, M3 modules
- Unit and integration testing
- Frontend dashboard (after backend integration)

## Three Required Endpoints
- **POST /find** - Agent search endpoint
- **POST /inspect** - Inspection endpoint
- **POST /open** - Open a specific slice from an inspected source

## Architectural Rules
- Official benchmark request/response specifications override all draft schemas
- Shared interfaces must be agreed upon before implementation
- Do not invent missing API contracts
- Keep secrets in environment variables
- Never commit API keys or the Produck team pass

## Directory Structure
```
app/
├── main.py          # FastAPI entry point
├── config.py        # Settings management
├── routes/          # API route definitions
├── schemas/         # Pydantic schemas
├── services/        # Module integration services
└── utils/           # Helper utilities
```

## Development
- Run tests: `.venv\Scripts\python.exe -m pytest tests/`
- Run dev server: `.venv\Scripts\python.exe server.py --port 8787` (or `uvicorn app.main:app --host 127.0.0.1 --port 8787 --reload`)