"""TEMPORARY app for testing M2 routes until M4 pushes main.py."""
from fastapi import FastAPI

from app.routes.inspect import router

app = FastAPI()
app.include_router(router)
