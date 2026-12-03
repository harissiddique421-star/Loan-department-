"""Checks whether the assistant's database migration (ai schema + pgvector) is applied.
The loan portal never depends on this: a missing migration only disables the assistant."""
from sqlalchemy import text

AI_TABLES = ("setting", "kb_category", "kb_document", "kb_chunk", "ingest_job", "conversation",
             "message", "feedback", "unanswered", "tool_call", "rate_limit")
MIGRATION = "supabase/migrations/20261203000000_ai_assistant_foundation.sql"


def check(engine):
    """Returns {'ready': bool, 'vector': bool, 'missing': [...], 'note': str}."""
    if engine.dialect.name != "postgresql":
        return {"ready": False, "vector": False, "missing": list(AI_TABLES),
                "note": "The assistant needs PostgreSQL (Supabase); local SQLite is not supported."}
    with engine.connect() as c:
        have = {r[0] for r in c.execute(text(
            "select table_name from information_schema.tables where table_schema = 'ai'"))}
        vector = bool(c.execute(text("select count(*) from pg_extension where extname = 'vector'")).scalar())
    missing = [t for t in AI_TABLES if t not in have]
    ready = vector and not missing
    note = "" if ready else f"Run {MIGRATION} in the Supabase SQL editor."
    return {"ready": ready, "vector": vector, "missing": missing, "note": note}
