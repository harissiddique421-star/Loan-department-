"""Tooba Foundation AI — the assistant module.

Kept apart from the loan portal: its own blueprint (/assistant), its own database schema (`ai`),
and it is switched off unless ASSISTANT_ENABLED=1. With the flag off every /assistant URL is a 404
and no menu link appears, so the existing site behaves exactly as before.

Phase 1 provides the foundation only: settings, the provider wrapper, the database migration and an
Admin status page with a real connection test. Chat, knowledge upload and the rest come in later phases.
"""
from . import config


def enabled():
    return config.load().enabled


def init_app(app, hooks):
    """hooks: dict with 'db' (Flask-SQLAlchemy), 'audit' (callable) — supplied by app.py so this
    package never imports app.py (no circular import)."""
    from .routes import bp, bind
    bind(hooks)
    app.register_blueprint(bp)
