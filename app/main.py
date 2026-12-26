"""FastAPI application entry point."""

from fastapi import FastAPI

from app.config import settings

app = FastAPI(title="Search for Agents")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)