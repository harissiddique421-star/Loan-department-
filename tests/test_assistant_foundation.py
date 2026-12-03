"""Tooba Foundation AI, Phase 1: feature flag, access control, provider wrapper, status page,
and (PostgreSQL only) the ai schema migration with its Row Level Security."""
import types as pytypes

import pytest

import assistant
from assistant import config, providers, schema
from conftest import appmod


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("ASSISTANT_ENABLED", "1")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


# ------------------------------------------------------------------ flag and access
def test_flag_off_hides_everything(admin, monkeypatch):
    monkeypatch.delenv("ASSISTANT_ENABLED", raising=False)
    assert admin.get("/assistant/status").status_code == 404
    assert admin.post("/assistant/status/test").status_code == 404
    assert b"AI Assistant" not in admin.get("/admin").data


def test_admin_sees_status_page(admin, on):
    r = admin.get("/assistant/status")
    assert r.status_code == 200
    assert b"AI Assistant status" in r.data
    assert b"GEMINI_API_KEY" in r.data          # key missing is shown plainly
    assert b"AI Assistant" in admin.get("/admin").data


def test_non_admins_refused(staff, reviewer, on):
    assert staff.get("/assistant/status").status_code == 403
    assert reviewer.get("/assistant/status").status_code == 403
    assert staff.post("/assistant/status/test").status_code == 403


def test_anonymous_redirected_to_login(on):
    r = appmod.app.test_client().get("/assistant/status")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_test_without_key_makes_no_call(admin, on, monkeypatch):
    called = []
    monkeypatch.setattr(providers, "get_provider", lambda s: called.append(s))
    r = admin.post("/assistant/status/test", follow_redirects=True)
    assert "GEMINI_API_KEY set nahi hai" in r.get_data(as_text=True)
    assert not called


# ------------------------------------------------------------------ provider wrapper
class FakeModels:
    """Stands in for google-genai's client.models in tests only."""
    def __init__(self, dim=768, fail=False):
        self.dim, self.fail, self.calls = dim, fail, []

    def generate_content(self, model, contents, config=None):
        self.calls.append(("generate", model, contents, config))
        if self.fail:
            raise RuntimeError("quota exceeded")
        usage = pytypes.SimpleNamespace(prompt_token_count=5, candidates_token_count=1)
        return pytypes.SimpleNamespace(text="OK", usage_metadata=usage)

    def generate_content_stream(self, model, contents, config=None):
        self.calls.append(("stream", model, contents, config))
        for t in ("Assalam ", "o ", "alaikum"):
            yield pytypes.SimpleNamespace(text=t)

    def embed_content(self, model, contents, config=None):
        self.calls.append(("embed", model, contents, config))
        return pytypes.SimpleNamespace(embeddings=[pytypes.SimpleNamespace(values=[0.1] * self.dim)
                                                  for _ in contents])


def fake_provider(**kw):
    s = config.load()
    return providers.GeminiProvider(s, client=pytypes.SimpleNamespace(models=FakeModels(**kw)))


def test_gemini_maps_roles_and_config():
    p = fake_provider()
    r = p.generate([providers.Message("user", "salam"), providers.Message("assistant", "ji"),
                    providers.Message("user", "loan?")], system="Be brief", max_output_tokens=50, temperature=0)
    _, model, contents, cfg = p.client.models.calls[0]
    assert model == config.DEFAULT_CHAT_MODEL
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    assert cfg == {"system_instruction": "Be brief", "max_output_tokens": 50, "temperature": 0}
    assert (r.text, r.input_tokens, r.output_tokens) == ("OK", 5, 1)


def test_gemini_stream_and_embed():
    p = fake_provider()
    assert "".join(p.stream([providers.Message("user", "hi")])) == "Assalam o alaikum"
    v = p.embed(["a", "b"], task="query")
    assert len(v) == 2 and len(v[0]) == config.EMBED_DIM
    assert p.client.models.calls[-1][3] == {"task_type": "RETRIEVAL_QUERY", "output_dimensionality": 768}


def test_wrong_embedding_size_rejected():
    with pytest.raises(providers.ProviderError):
        fake_provider(dim=3072).embed(["a"])


def test_sdk_errors_become_provider_errors():
    with pytest.raises(providers.ProviderError, match="quota"):
        fake_provider(fail=True).generate([providers.Message("user", "x")])


def test_missing_key_not_configured(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(providers.ProviderNotConfigured):
        providers.get_provider(config.load())


def test_connection_test_success_is_audited(admin, on, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    p = fake_provider()
    monkeypatch.setattr("assistant.routes.get_provider", lambda s: p)
    r = admin.post("/assistant/status/test", follow_redirects=True)
    assert "Connection theek hai" in r.get_data(as_text=True)
    assert [c[0] for c in p.client.models.calls] == ["generate", "embed"]
    assert p.client.models.calls[0][1] == config.DEFAULT_FAST_MODEL
    with appmod.app.app_context():
        row = appmod.AuditLog.query.filter_by(action="assistant.test_connection").order_by(
            appmod.AuditLog.id.desc()).first()
        assert row.new_value == "ok"


def test_connection_test_failure_shown(admin, on, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    p = fake_provider(fail=True)
    monkeypatch.setattr("assistant.routes.get_provider", lambda s: p)
    r = admin.post("/assistant/status/test", follow_redirects=True)
    assert "Connection nahi hua: quota exceeded" in r.get_data(as_text=True)


def test_key_never_rendered(admin, on, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secret-value-123")
    assert b"secret-value-123" not in admin.get("/assistant/status").data


def test_schema_check_on_this_database():
    with appmod.app.app_context():
        info = schema.check(appmod.db.engine)
    if appmod.USING_SQLITE:
        assert not info["ready"] and "PostgreSQL" in info["note"]
    else:
        assert info == {"ready": True, "vector": True, "missing": [], "note": ""}


# ------------------------------------------------------------------ PostgreSQL: migration + RLS
def as_actor(c, role, uid, kind=None):
    c.execute("set role tooba_app")
    c.execute("select set_config('app.role', %s, false), set_config('app.user_id', %s, false), "
              "set_config('app.actor_kind', %s, false)", (role, str(uid), kind or ""))


def reset(c):
    c.execute("reset role")
    c.execute("select set_config('app.role', '', false), set_config('app.user_id', '', false), "
              "set_config('app.actor_kind', '', false)")


def test_pg_vector_and_categories(pg):
    assert pg.execute("select extversion from pg_extension where extname = 'vector'").fetchone()
    assert pg.execute("select count(*) from ai.kb_category").fetchone()[0] == 12


def test_pg_migration_is_rerunnable(pg):
    import conftest
    pg.execute(open([f for f in conftest.migration_files() if "ai_assistant" in f][0]).read())
    assert pg.execute("select count(*) from ai.kb_category").fetchone()[0] == 12


def test_pg_documents_by_visibility(pg):
    try:
        as_actor(pg, "Admin", 1)
        for vis in ("public", "staff", "admin"):
            pg.execute("insert into ai.kb_document (title, visibility, source_type) values (%s, %s, 'manual')",
                       (f"rls-{vis}", vis))
        seen = lambda: {r[0] for r in pg.execute("select visibility from ai.kb_document where title like 'rls-%'")}
        assert seen() == {"public", "staff", "admin"}
        as_actor(pg, "Staff", 2)
        assert seen() == {"public", "staff"}
        import psycopg
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            pg.execute("insert into ai.kb_document (title, source_type) values ('x', 'manual')")
        as_actor(pg, "Public", 2, kind="public")     # Phase 5 public account with the same numeric id
        assert seen() == {"public"}
        as_actor(pg, "anon", "")
        assert seen() == set()
    finally:
        reset(pg)
        pg.execute("delete from ai.kb_document where title like 'rls-%'")


def test_pg_conversations_are_private(pg):
    try:
        as_actor(pg, "Staff", 2)
        cid = pg.execute("insert into ai.conversation (owner_kind, owner_id, title) values ('staff', 2, 'mine') "
                         "returning id").fetchone()[0]
        pg.execute("insert into ai.message (conversation_id, role, content) values (%s, 'user', 'salam')", (cid,))
        import psycopg
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            pg.execute("insert into ai.conversation (owner_kind, owner_id) values ('staff', 3)")
        as_actor(pg, "Staff", 3)
        assert pg.execute("select count(*) from ai.message where conversation_id = %s", (cid,)).fetchone()[0] == 0
        as_actor(pg, "Public", 2, kind="public")      # same id, different kind: still not the owner
        assert pg.execute("select count(*) from ai.conversation where id = %s", (cid,)).fetchone()[0] == 0
        as_actor(pg, "Admin", 1)                       # Admin may read for quality review
        assert pg.execute("select count(*) from ai.message where conversation_id = %s", (cid,)).fetchone()[0] == 1
    finally:
        reset(pg)
        pg.execute("delete from ai.conversation where title = 'mine'")


def test_pg_tool_call_append_only(pg):
    import psycopg
    try:
        as_actor(pg, "Staff", 2)
        pg.execute("insert into ai.tool_call (actor_kind, actor_id, tool, outcome) values ('staff', 2, 'x', 'ok')")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            pg.execute("insert into ai.tool_call (actor_kind, actor_id, tool, outcome) values ('staff', 9, 'x', 'ok')")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            pg.execute("delete from ai.tool_call")
    finally:
        reset(pg)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):   # even the owner role cannot edit history
        pg.execute("update ai.tool_call set detail = 'changed'")


def test_pg_vector_search_works(pg):
    try:
        as_actor(pg, "Admin", 1)
        d = pg.execute("insert into ai.kb_document (title, visibility, source_type) values ('vec-test', 'staff', "
                       "'manual') returning id").fetchone()[0]
        v1 = "[" + ",".join(["1"] + ["0"] * 767) + "]"
        v2 = "[" + ",".join(["0", "1"] + ["0"] * 766) + "]"
        pg.execute("insert into ai.kb_chunk (document_id, chunk_index, content, embedding) values "
                   "(%s, 0, 'Bike project ki tafseel', %s), (%s, 1, 'Medical camp', %s)", (d, v1, d, v2))
        as_actor(pg, "Staff", 2)
        top = pg.execute("select content from ai.kb_chunk "
                         "order by embedding operator(extensions.<=>) %s::extensions.vector limit 1",
                         (v2,)).fetchone()
        assert top[0] == "Medical camp"
        assert pg.execute("select count(*) from ai.kb_chunk where tsv @@ plainto_tsquery('simple', 'bike')"
                          ).fetchone()[0] == 1
    finally:
        reset(pg)
        pg.execute("delete from ai.kb_document where title = 'vec-test'")
