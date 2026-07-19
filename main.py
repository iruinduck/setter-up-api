"""Thin entrypoint shim so both ``uvicorn main:app`` and
``uvicorn app.main:app`` work. The real application factory lives in
:mod:`app.main`.
"""
from app.main import app  # noqa: F401