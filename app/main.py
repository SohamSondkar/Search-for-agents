"""FastAPI application entry point."""

from fastapi import FastAPI

from app.config import settings
from app.routes.find import router as find_router

app = FastAPI(title="Search for Agents", redirect_slashes=False)
app.include_router(find_router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)