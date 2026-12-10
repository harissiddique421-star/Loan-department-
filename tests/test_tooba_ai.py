"""Tooba AI: private chats, Gemini call (mocked), limits and the database policies."""
import pytest
import tooba_ai
from conftest import uid, PG, pg_admin, DBNAME


def rows(sql_pg, orm):
    """Reads as the database owner on PostgreSQL (RLS hides chats outside a request), else via the ORM."""
    if PG:
        with pg_admin(DBNAME) as c:
            return c.execute(sql_pg).fetchall()
    return orm()


@pytest.fixture
def gemini(monkeypatch):
    """Fake Gemini HTTP endpoint; records what the app sent."""
    calls = []

    class Resp:
        def __init__(self, status, body): self.status_code, self._b = status, body
        def json(self): return self._b

    state = {"status": 200, "text": "Walaikum Assalam! **Zaroor** madad karunga.\n- pehla\n- doosra"}

    def post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "json": json, "headers": headers})
        if state["status"] != 200:
            return Resp(state["status"], {"error": {"status": "X"}})
        return Resp(200, {"status": "completed", "steps": [
            {"type": "thought", "signature": "abc"},
            {"type": "model_output", "content": [{"type": "text", "text": state["text"]}]}],
            "usage": {"total_input_tokens": 50, "total_output_tokens": 20, "total_thought_tokens": 5}})

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(tooba_ai.requests, "post", post)
    return calls, state


def ask(client, msg, cid=None):
    url = f"/ai/{cid}/ask" if cid else "/ai/ask"
    return client.post(url, data={"message": msg}, headers={"Accept": "application/json"})


def test_every_role_sees_tooba_ai(admin, staff, reviewer):
    for c in (admin, staff, reviewer):
        r = c.get("/ai")
        assert r.status_code == 200
        assert "Tooba AI" in r.get_data(as_text=True)


def test_ask_creates_private_chat_and_answers(staff, staff2, admin, gemini, appm):
    calls, _ = gemini
    r = ask(staff, "Assalam o Alaikum, ek message likhne mein madad karein")
    j = r.get_json()
    assert r.status_code == 200 and j["ok"]
    assert "<b>Zaroor</b>" in j["answer_html"] and "<li>pehla</li>" in j["answer_html"]
    cid = j["conversation_id"]
    # key goes in the header only; the system prompt is the loan-department one
    sent = calls[-1]
    assert sent["headers"]["x-goog-api-key"] == "test-key"
    assert "Loan Department" in sent["json"]["system_instruction"]
    assert sent["json"]["input"][-1] == {"type": "user_input", "content": [{"type": "text", "text": "Assalam o Alaikum, ek message likhne mein madad karein"}]}
    assert sent["json"]["store"] is False
    # follow-up sends the history
    ask(staff, "Aur chhota kar dein", cid)
    kinds = [s["type"] for s in calls[-1]["json"]["input"]]
    assert kinds == ["user_input", "model_output", "user_input"]
    page = staff.get(f"/ai/{cid}").get_data(as_text=True)
    assert "Aur chhota kar dein" in page
    # nobody else can open, rename, delete or post into it — Admin included
    for other in (staff2, admin):
        assert other.get(f"/ai/{cid}").status_code == 404
        assert other.post(f"/ai/{cid}/rename", data={"title": "x"}).status_code == 404
        assert other.post(f"/ai/{cid}/delete").status_code == 404
        assert ask(other, "hi", cid).status_code == 404
        assert "Aur chhota" not in other.get("/ai").get_data(as_text=True)
    with appm.app.app_context():
        n = rows(f"select id from audit_log where action = 'ai.answer' and entity_id = {int(cid)}",
                 lambda: appm.AuditLog.query.filter_by(action="ai.answer", entity_id=cid).all())
        assert len(n) == 2


def test_answer_html_is_escaped(staff, gemini):
    _, state = gemini
    state["text"] = "<script>alert(1)</script> **ok**"
    j = ask(staff, "test").get_json()
    assert "<script>" not in j["answer_html"] and "&lt;script&gt;" in j["answer_html"]


def test_rename_and_delete(staff, gemini, appm):
    cid = ask(staff, "rename test").get_json()["conversation_id"]
    staff.post(f"/ai/{cid}/rename", data={"title": "  Naya   naam "})
    assert "Naya naam" in staff.get(f"/ai/{cid}").get_data(as_text=True)
    assert staff.post(f"/ai/{cid}/delete").status_code == 302
    assert staff.get(f"/ai/{cid}").status_code == 404
    with appm.app.app_context():
        kept = rows(f"select deleted_at from ai_conversation where id = {int(cid)}",
                    lambda: [(appm.db.session.get(appm.AiConversation, cid).deleted_at,)])
    assert kept[0][0] is not None   # kept, only hidden


def test_gemini_failure_is_friendly_and_question_kept(staff, gemini, appm):
    _, state = gemini
    state["status"] = 429
    r = ask(staff, "busy test")
    assert r.status_code == 502 and "masroof" in r.get_json()["error"]
    def orm():
        m = appm.AiMessage.query.filter_by(content="busy test").first()
        return [(m.conversation_id,)] if m else []
    with appm.app.app_context():
        q = rows("select conversation_id from ai_message where content = 'busy test'", orm)
        assert q, "the question is kept"
        st = rows(f"select status from ai_message where conversation_id = {int(q[0][0])} and role = 'assistant'",
                  lambda: [(m.status,) for m in appm.AiMessage.query.filter_by(conversation_id=q[0][0], role="assistant")])
        assert [r[0] for r in st] == ["error"]


def test_not_configured_and_validation(staff, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = ask(staff, "hello")
    assert r.status_code == 503 and "GEMINI_API_KEY" in r.get_json()["error"]
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert ask(staff, "   ").status_code == 400
    assert ask(staff, "x" * (tooba_ai.MAX_MESSAGE_CHARS + 1)).status_code == 400


def test_daily_limit(reviewer, gemini, monkeypatch):
    monkeypatch.setenv("AI_DAILY_MESSAGE_LIMIT", "2")
    ask(reviewer, "one"); ask(reviewer, "two")
    r = ask(reviewer, "three")
    assert r.status_code == 429


def test_requires_login(appm):
    c = appm.app.test_client()
    assert c.get("/ai").status_code == 302
    assert c.post("/ai/ask", data={"message": "x"}).status_code == 302


def test_history_budget_keeps_recent_and_starts_with_user(monkeypatch):
    class M:
        def __init__(self, role, content, status="complete"): self.role, self.content, self.status = role, content, status
    monkeypatch.setenv("AI_HISTORY_TOKENS", "2000")
    msgs = [M("user", "a" * 3000), M("assistant", "b" * 3000), M("user", "c" * 3000), M("assistant", "", "error"), M("user", "last")]
    steps = tooba_ai.history_steps(msgs)
    assert steps[0]["type"] == "user_input" and steps[-1]["content"][0]["text"] == "last"
    assert all(s["content"][0]["text"] for s in steps)


def test_rls_keeps_chats_private(pg, staff, staff2, gemini):
    """PostgreSQL only: the database itself hides another user's chats."""
    cid = ask(staff, "rls test").get_json()["conversation_id"]
    pg.execute("set role tooba_app")
    try:
        pg.execute("select set_config('app.user_id', %s, false), set_config('app.role', 'Admin', false)", (str(uid("admin")),))
        assert pg.execute("select count(*) from ai_conversation where id = %s", (cid,)).fetchone()[0] == 0
        assert pg.execute("select count(*) from ai_message where conversation_id = %s", (cid,)).fetchone()[0] == 0
        pg.execute("select set_config('app.user_id', %s, false)", (str(uid("staff1")),))
        assert pg.execute("select count(*) from ai_conversation where id = %s", (cid,)).fetchone()[0] == 1
    finally:
        pg.execute("reset role")
