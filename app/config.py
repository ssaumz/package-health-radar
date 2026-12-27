"""Shared paths, environment loading, and static constants."""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, ".env"), override=True)



def serverless() -> bool:
    """On Vercel: no shared memory or lasting disk between requests."""
    return bool(os.getenv("VERCEL"))


# Vercel's filesystem is read-only apart from /tmp, which is private to one instance.
DB_PATH = os.getenv("PACKAGE_RADAR_DB") or (
    "/tmp/package_health.db" if serverless() else os.path.join(ROOT, "package_health.db")
)
STATIC_DIR = os.path.join(ROOT, "static")
DASHBOARD_INDEX = os.path.join(STATIC_DIR, "dashboard-dist", "index.html")
CLASSIC_INDEX = os.path.join(STATIC_DIR, "index.html")

STARTER_PACKAGES = (
    "requests",
    "httpx",
    "fastapi",
    "django",
    "flask",
    "pydantic",
    "numpy",
    "pandas",
    "pytest",
    "rich",
)

CURATED_REPOSITORIES = {
    "pycrypto": "pycrypto/pycrypto",
    "nose": "nose-devs/nose",
    "pep8": "PyCQA/pep8",
    "flask-script": "smurfix/flask-script",
    "onedrivesdk": "OneDrive/onedrive-sdk-python",
    "google-generativeai": "google-gemini/deprecated-generative-ai-python",
    "boto": "boto/boto",
    "pyrogram": "pyrogram/pyrogram",
    "gurobipy-stubs": "Gurobi/gurobipy-stubs",
    "typed-ast": "python/typed_ast",
}


def llm_status() -> dict[str, Any]:
    """Return non-secret LLM provider configuration status."""
    provider = os.getenv("LLM_PROVIDER", "groq").lower()
    if provider == "groq":
        return {
            "provider": "groq",
            "configured": bool(os.getenv("GROQ_API_KEY")),
            "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        }
    if provider == "openai":
        return {
            "provider": "openai",
            "configured": bool(os.getenv("OPENAI_API_KEY")),
            "model": os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        }
    if provider == "ollama":
        return {
            "provider": "ollama",
            "configured": True,
            "model": os.getenv("OLLAMA_MODEL", "qwen2.5:7b"),
        }
    return {"provider": provider, "configured": False, "model": ""}
