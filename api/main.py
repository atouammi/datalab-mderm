# FastAPI project scaffold
# Files included below separated by clear headers. Save each section to the filename shown.

"""
FILE: app/main.py
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging

from api import router as api_router
from config import settings

logger = logging.getLogger("uvicorn.error")

app = FastAPI(title=settings.PROJECT_NAME, version=settings.PROJECT_VERSION)

# CORS (adjust origins in config)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# include routers
app.include_router(api_router, prefix="/api")

print("API routes included under /api")


@app.on_event("startup")
async def startup_event():
    logger.info("Starting up...")


@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down...")


@app.get("/", tags=["root"])
async def read_root():
    return {"ok": True, "project": settings.PROJECT_NAME}