"""TEMPORARY app for testing M2 routes until M4 pushes main.py."""
from fastapi import FastAPI

from app.routes.contract import install_error_handlers
from app.routes.inspect import router as inspect_router
from app.routes.open import router as open_router

app = FastAPI()
install_error_handlers(app)
app.include_router(inspect_router)
app.include_router(open_router)
