"""FastAPI application entry point."""

from fastapi import FastAPI

from app.config import settings
from app.routes.contract import install_error_handlers
from app.routes.find import router as find_router
from app.routes.inspect import router as inspect_router
from app.routes.open import router as open_router

# The contract forbids redirects
app = FastAPI(title="Search for Agents", redirect_slashes=False)
install_error_handlers(app)
app.include_router(find_router)
app.include_router(inspect_router)
app.include_router(open_router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)
