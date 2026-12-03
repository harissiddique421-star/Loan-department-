"""HTTP routes of the assistant. Phase 1: Admin-only status page and provider connection test."""
import time
from flask import Blueprint, abort, render_template, request, flash, redirect, url_for
from flask_login import current_user, login_required

from . import config, schema
from .providers import Message, ProviderError, get_provider

bp = Blueprint("assistant", __name__, url_prefix="/assistant")
_hooks = {}


def bind(hooks):
    _hooks.update(hooks)


@bp.before_request
def _gate():
    # Server-side checks; hiding the menu link is not the protection.
    if not config.load().enabled:
        abort(404)


def _admin_only():
    if not current_user.is_authenticated:
        abort(401)
    if current_user.role != "Admin":
        abort(403)


@bp.route("/status")
@login_required
def status():
    _admin_only()
    s = config.load()
    db = _hooks["db"]
    try:
        dbinfo = schema.check(db.engine)
    except Exception as e:  # never break the page over a status check
        dbinfo = {"ready": False, "vector": False, "missing": [], "note": f"Check failed: {e.__class__.__name__}"}
    return render_template("assistant/status.html", s=s, dbinfo=dbinfo)


@bp.route("/status/test", methods=["POST"])
@login_required
def test_connection():
    """Makes one real, tiny request to the provider: a short reply and one embedding."""
    _admin_only()
    s = config.load()
    audit = _hooks["audit"]
    db = _hooks["db"]
    if not s.provider_configured:
        flash("GEMINI_API_KEY set nahi hai. Vercel settings mein add karein, phir redeploy.")
        return redirect(url_for("assistant.status"))
    started = time.monotonic()
    try:
        p = get_provider(s)
        reply = p.generate([Message("user", "Reply with the single word: OK")],
                           model=s.fast_model, max_output_tokens=10, temperature=0)
        vec = p.embed(["Tooba Foundation"], task="query")
        ms = int((time.monotonic() - started) * 1000)
        ok = bool(reply.text.strip()) and len(vec) == 1
        msg = (f"Connection theek hai ({ms} ms). Model {reply.model} ne jawab diya: "
               f"\"{reply.text.strip()[:40]}\". Embedding size: {len(vec[0])}.") if ok else \
              "Provider ne khaali jawab diya."
    except ProviderError as e:
        ok, msg = False, f"Connection nahi hua: {e}"
    audit("assistant.test_connection", entity="assistant", new="ok" if ok else "failed",
          reason=None if ok else msg[:300])
    db.session.commit()
    flash(msg)
    return redirect(url_for("assistant.status"))
