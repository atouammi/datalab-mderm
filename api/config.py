"""
FILE: app/config.py
"""

from pydantic_settings import BaseSettings
from pydantic import AnyHttpUrl
from typing import List

class Settings(BaseSettings):
    PROJECT_NAME: str = "fastapi-app"
    PROJECT_VERSION: str = "0.1.0"
    BACKEND_CORS_ORIGINS: List[str] = ["*"]
    DEBUG: bool = True


class Config:
    env_file = ".env"

settings = Settings()