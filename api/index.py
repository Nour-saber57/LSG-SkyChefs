"""Vercel entry point: the FastAPI application serves the API and the pages.

See docs/DEPLOYMENT_VERCEL.md for the required environment variables.
"""

from backend.login.main import app  # noqa: F401
