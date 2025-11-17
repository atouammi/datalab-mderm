"""
FILE: app/deps.py
"""

from fastapi import Depends


def get_db_placeholder():
    """Placeholder dependency that would return a DB session/connection.
    Replace with real database session (SQLAlchemy, asyncpg, etc.).
    """
    class Dummy:
        pass

    return Dummy()