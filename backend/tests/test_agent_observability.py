import json
import os
import tempfile
import threading

import pytest
import requests
from fastapi.testclient import TestClient

TEMP_DIR = tempfile.TemporaryDirectory(prefix="focusin-agent-observability-")
os.environ["FOCUSIN_DB"] = os.path.join(TEMP_DIR.name, "test.db")

import agent
import app as backend_app
import db
import llm
import observability
import skills
import workbench


@pytest.fixture(scope="module", autouse=True)
def database():
    db.init()
    yield
    db.ex("DELETE FROM agent_events")
    db.ex("DELETE FROM agent_llm_calls")
    db.ex("DELETE FROM agent_turns")
    db.ex("DELETE FROM knowledge_items")
    db.ex("DELETE FROM knowledge_sources")
    db.ex("DELETE FROM subscriptions")
    db.ex("DELETE FROM messages")
    db.ex("DELETE FROM chat_sessions")


@pytest.fixture()
def client():
    with TestClient(backend_app.app) as test_client:
        yield test_client


def _session(title="遥测测试会话"):
    return db.create_chat_session(title)


def test_context_chars_use_local_lengths():
    messages = [{"role": "system", "content": "系统"}, {"role": "user", "content": "用户消息"}]
    tools = [{"name": "search"}]
    result = observability.context_chars(messages, tools)
    assert result == {
        "total": 6, "system": 2, "conversation": 4,
        "tools": len(json.dumps(tools, ensure_ascii=False)), "unit": "characters",
    }


def test_observability_persists_usage_latency_tool_events_and_detail():
    session = _session()
    request_id = "a" * 16
    observability.start(request_id, session["id"], "test-model", "search", "feishu")
    observability.event(request_id, {"type": "round_start", "context": {"total": 6, "tools": 20}})
    observability.event(request_id, {"type": "tool_start", "name": "search_messages", "args": {"query": "测试"}})
    observability.event(request_id, {"type": "tool_end", "name": "search_messages", "ok": True})
    observability.llm_call(request_id, 1, {
        "model": "test-model", "status": "completed", "ttft_ms": 80, "duration_ms": 900,
        "usage": {"prompt_tokens": 120, "completion_tokens": 30,
                  "prompt_tokens_details": {"cached_tokens": 40}},
    })
    observability.finish(request_id, status="completed", rounds=1, tool_calls=1)
    metrics = observability.metrics(request_id)
    assert metrics["usage_reported"] is True
    assert metrics["input_tokens"] == 120
    assert metrics["output_tokens"] == 30
    assert metrics["cached_input_tokens"] == 40
    assert metrics["avg_ttft_ms"] == 80
    detail = observability.turn_detail(request_id)
    assert detail["session_title"] == session["title"]
    assert detail["events"][2]["duration_ms"] is not None
    assert detail["llm_calls"][0]["duration_ms"] == 900


def test_missing_usage_stays_empty_in_metrics_and_insights():
    session = _session("无用量会话")
    request_id = "b" * 16
    observability.start(request_id, session["id"])
    observability.llm_call(request_id, 1, {
        "model": "test-model", "status": "completed", "usage": None,
        "ttft_ms": None, "duration_ms": 250,
    })
    observability.finish(request_id)
    metrics = observability.metrics(request_id)
    assert metrics["usage_reported"] is False
    assert metrics["input_tokens"] is None
    assert metrics["output_tokens"] is None
    assert metrics["cached_input_tokens"] is None
    assert metrics["avg_ttft_ms"] is None
    result = workbench.insights(query="无用量会话")
    assert result["stats"]["input_tokens"] is None
    assert result["stats"]["cache_hit_rate"] is None
    assert result["stats"]["usage_reported"] is False


def test_skill_catalog_and_tool_schema_are_progressive(client):
    catalog = client.get("/api/skills").json()
    assert "attachments" in {item["id"] for item in catalog}
    assert all("instructions" not in item and "tools" not in item for item in catalog)
    search_names = {item["function"]["name"] for item in agent.tools_schema(allowed_names=skills.get("search")["tools"])}
    assert search_names == {"search_messages"}
    workspace_names = {item["function"]["name"] for item in agent.tools_schema(allowed_names=skills.get("workspace")["tools"])}
    assert "write_workspace_file" in workspace_names
    assert "create_plan" not in workspace_names


def test_new_workflow_skills_are_progressive_and_bounded(client):
    catalog = client.get("/api/skills").json()
    expected = {
        "daily-brief": {"list_schedule", "search_messages"},
        "meeting-prep": {"list_schedule", "search_messages", "search_knowledge"},
        "weekly-review": {"list_schedule", "search_messages"},
        "topic-research": {"search_knowledge", "search_messages", "list_workspace", "read_workspace_file"},
        "document-draft": {"search_messages", "search_knowledge", "save_draft"},
    }
    ids = {item["id"] for item in catalog}
    assert expected.keys() <= ids
    assert len(ids) == len(catalog)
    assert all("instructions" not in item and "tools" not in item for item in catalog)
    assert len({skill["id"] for skill in skills.SKILLS}) == len(skills.SKILLS)
    for skill_id, tool_names in expected.items():
        skill = skills.get(skill_id)
        assert set(skill["tools"]) == tool_names
        assert tool_names <= agent.TOOLS.keys()
        assert "write_workspace_file" not in tool_names
        assert "create_schedule" not in tool_names
        assert "update_schedule" not in tool_names
        assert "delete_schedule" not in tool_names
        actual = {item["function"]["name"] for item in agent.tools_schema(allowed_names=skill["tools"])}
        assert actual == tool_names


@pytest.mark.parametrize(("skill_id", "expected_calls"), [
    ("daily-brief", ["list_schedule", "search_messages"]),
    ("meeting-prep", ["list_schedule", "search_messages", "search_knowledge"]),
    ("weekly-review", ["list_schedule", "search_messages"]),
    ("topic-research", ["search_knowledge", "search_messages"]),
    ("document-draft", ["search_messages", "search_knowledge", "save_draft"]),
])
def test_new_skill_fallback_routes_and_enforces_whitelist(monkeypatch, skill_id, expected_calls):
    calls = []

    def execute(name, args, emit, context=None):
        calls.append((name, context or {}))
        if name == "save_draft":
            return {"ok": True, "draft_id": 1}
        return f"{name} 的真实结果"

    monkeypatch.setattr(agent, "execute_tool", execute)
    events = []
    content = []
    skill = skills.get(skill_id)
    agent._fallback_flow("整理近期工作资料", events.append, content, skill=skill, request_id="")
    assert [name for name, _ in calls] == expected_calls
    assert all(context["allowed_tools"] == skill["tools"] for _, context in calls)
    assert content and content[0].startswith("#") and len(content[0]) > 50
    assert events[-1]["type"] == "thinking_done"


def test_new_skill_rule_flow_persists_skill_and_safe_tools(monkeypatch):
    session = _session("每日简报规则会话")
    monkeypatch.setattr(llm, "available", lambda model="": False)
    events = list(agent.flow("生成今日简报", session["id"], {"skill_id": "daily-brief"}))
    tool_names = [event["name"] for event in events if event["type"] == "tool_start"]
    assert tool_names == ["list_schedule", "search_messages"]
    turn = observability.turn_detail(events[0]["request_id"])
    assert turn["status"] == "completed" and turn["skill_id"] == "daily-brief"
    assert turn["tool_calls"] == 2


def test_skill_and_cancellation_block_tool_before_execution():
    events = []
    blocked = agent.execute_tool("create_schedule", {"title": "不应创建", "start_at": "2099-01-01 10:00"},
                                 events.append, {"allowed_tools": ["search_messages"]})
    assert blocked["ok"] is False and "未加载" in blocked["reason"]
    cancelled = agent.execute_tool("search_messages", {"query": "测试"}, events.append,
                                   {"is_cancelled": lambda: True})
    assert cancelled["ok"] is False and "停止" in cancelled["reason"]
    assert not db.q("SELECT 1 FROM schedule_events WHERE title='不应创建'")


def test_fallback_skill_cannot_escape_into_unloaded_tools(monkeypatch):
    calls = []

    def execute(name, args, emit, context=None):
        calls.append(name)
        return "测试结果"

    monkeypatch.setattr(agent, "execute_tool", execute)
    output = []
    agent._fallback_flow("提醒我明天开会", output.append, [], skill=skills.get("search"), request_id="")
    assert calls == ["search_messages"]
    assert output


def test_message_search_stays_within_channel_and_subscriptions():
    now = db.now_iso()
    with db.closing(db.get_conn()) as conn:
        conn.execute("INSERT INTO subscriptions(channel_key,account_key,conv_key,conv_title,active,added_at) "
                     "VALUES('feishu','acct','subscribed','已订阅',1,?)", (now,))
        for channel, conv in [("feishu", "subscribed"), ("feishu", "unsubscribed"), ("email", "subscribed")]:
            conn.execute("INSERT INTO messages(channel_key,account_key,conv_key,conv_title,sender,ts,text,grp) "
                         "VALUES(?,?,?,?,?,?,?,?)", (channel, "acct", conv, conv, "测试用户", now,
                                                    "唯一关键词 渠道隔离", "important"))
        conn.commit()
    result = agent.t_search_messages({"query": "唯一关键词", "channel": "feishu"})
    assert "subscribed" in result
    assert "unsubscribed" not in result
    assert "email" not in result


def test_knowledge_search_merges_local_and_active_external_documents():
    db.ex("INSERT INTO knowledge_docs(title,content,source,created_at) VALUES(?,?,?,?)",
          ("本地唯一资料", "本地正文 唯一检索词", "本地", db.now_iso()))
    with db.closing(db.get_conn()) as conn:
        active = conn.execute("INSERT INTO knowledge_sources(kind,name,active,created_at) VALUES('ima','活动源',1,?)",
                              (db.now_iso(),)).lastrowid
        inactive = conn.execute("INSERT INTO knowledge_sources(kind,name,active,created_at) VALUES('ima','停用源',0,?)",
                                (db.now_iso(),)).lastrowid
        for source_id, title in [(active, "外部唯一资料"), (inactive, "停用唯一资料")]:
            conn.execute("INSERT INTO knowledge_items(source_id,external_id,title,content,kind,updated_at) "
                         "VALUES(?,?,?,?,'ima-document',?)", (source_id, str(source_id), title,
                                                             "外部正文 唯一检索词", db.now_iso()))
        conn.commit()
    rows = workbench.search_knowledge("唯一检索词")
    titles = {row["title"] for row in rows}
    assert "本地唯一资料" in titles and "外部唯一资料" in titles
    assert "停用唯一资料" not in titles


def test_insights_filters_and_run_detail_api(client):
    session = _session("洞察筛选会话")
    for request_id, status in [("c" * 16, "completed"), ("d" * 16, "failed")]:
        observability.start(request_id, session["id"], "test-model", "knowledge")
        observability.event(request_id, {"type": "done", "content": "完成"})
        observability.finish(request_id, status=status, rounds=1)
    result = client.get("/api/workbench/insights", params={"q": "洞察筛选", "status": "failed"}).json()
    assert result["stats"]["runs"] == 1
    assert result["stats"]["failed"] == 1
    assert result["filters"]["query"] == "洞察筛选"
    detail = client.get(f"/api/workbench/turns/{'d' * 16}").json()
    assert detail["status"] == "failed"
    assert detail["events"][0]["type"] == "done"
    assert client.get("/api/workbench/turns/not-a-run").status_code == 400
    assert client.get("/api/workbench/turns/" + "e" * 16).status_code == 404


def test_cancel_registry_and_approval_polling(client):
    request_id = "f" * 16
    agent._CANCELLED[request_id] = threading.Event()
    try:
        response = client.post(f"/api/chat/cancel/{request_id}")
        assert response.status_code == 200 and response.json()["ok"] is True
        assert agent.is_cancelled(request_id) is True
        assert client.post("/api/chat/cancel/invalid").status_code == 400
        assert client.post("/api/chat/cancel/" + "0" * 16).json()["ok"] is False
    finally:
        agent._CANCELLED.pop(request_id, None)
    events = []
    approved, approval_id = agent.request_approval("create_schedule", {}, "moderate", events.append,
                                                   is_cancelled=lambda: True)
    assert approved is False
    row = db.q("SELECT status,decision FROM approvals WHERE id=?", (approval_id,))[0]
    assert row["status"] == "cancelled" and row["decision"] == "deny"
    assert events[-1]["decision"] == "cancelled"


def test_delete_session_cascades_run_telemetry(client):
    session = _session("待删除会话")
    request_id = "1" * 16
    observability.start(request_id, session["id"])
    observability.event(request_id, {"type": "done"})
    observability.llm_call(request_id, 1, {"model": "test", "status": "completed", "usage": None})
    observability.finish(request_id)
    response = client.delete(f"/api/chat/sessions/{session['id']}")
    assert response.status_code == 200
    assert not db.q("SELECT 1 FROM agent_turns WHERE request_id=?", (request_id,))
    assert not db.q("SELECT 1 FROM agent_events WHERE request_id=?", (request_id,))
    assert not db.q("SELECT 1 FROM agent_llm_calls WHERE request_id=?", (request_id,))


def test_rule_flow_emits_request_id_and_persists_completed_turn(monkeypatch, client):
    session = _session("规则模式会话")
    monkeypatch.setattr(llm, "available", lambda model="": False)
    events = list(agent.flow("帮我检索测试消息", session["id"], {"skill_id": "search", "channel": "feishu"}))
    request_id = events[0]["request_id"]
    assert len(request_id) == 16
    assert all(event["request_id"] == request_id for event in events)
    assert events[-1]["type"] == "done"
    assert events[-1]["metrics"]["usage_reported"] is False
    turn = observability.turn_detail(request_id)
    assert turn["status"] == "completed" and turn["skill_id"] == "search" and turn["channel"] == "feishu"
    assert turn["events"][0]["type"] == "agent_start"
    messages = db.chat_messages(session["id"])
    assert len(messages) == 2
    assert [message["role"] for message in messages] == ["user", "assistant"]
    assert all(message["skill_id"] == "search" and message["channel"] == "feishu" for message in messages)
    history = client.get(f"/api/chat/sessions/{session['id']}/messages").json()
    assert all(message["skill_id"] == "search" and message["channel"] == "feishu" for message in history)


def test_invalid_skill_fails_without_saving_conversation(monkeypatch):
    session = _session("无效技能会话")
    monkeypatch.setattr(llm, "available", lambda model="": False)
    events = list(agent.flow("测试", session["id"], {"skill_id": "missing"}))
    assert events[-1]["type"] == "error"
    assert events[-1]["message"] == "技能不存在"
    assert db.chat_messages(session["id"]) == []
    assert not db.q("SELECT 1 FROM agent_turns WHERE request_id=?", (events[0]["request_id"],))


class _StreamResponse:
    def __init__(self, chunks, status=200, text=""):
        self.chunks = chunks
        self.status_code = status
        self.text = text
        self.encoding = None

    def raise_for_status(self):
        if self.status_code >= 400:
            response = requests.Response()
            response.status_code = self.status_code
            response._content = self.text.encode("utf-8")
            raise requests.HTTPError(response=response)

    def iter_lines(self, decode_unicode=True):
        for chunk in self.chunks:
            yield "data: " + json.dumps(chunk)


def test_llm_stream_records_real_usage_and_ttft(monkeypatch):
    chunks = [
        {"choices": [{"delta": {"content": "你好"}}]},
        {"choices": [{"delta": {"content": "，聚光"}}]},
        {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 3,
                                   "prompt_tokens_details": {"cached_tokens": 5}}},
    ]
    monkeypatch.setattr(llm, "config", lambda model="": {"base_url": "https://example.test/v1", "api_key": "test", "model": "test"})
    monkeypatch.setattr(llm.requests, "post", lambda *args, **kwargs: _StreamResponse(chunks))
    ticks = iter([10.0, 10.08, 10.5])
    monkeypatch.setattr(llm.time, "monotonic", lambda: next(ticks))
    deltas = []
    metrics = []
    text, calls = llm.run([{"role": "user", "content": "测试"}], on_delta=deltas.append, on_metrics=metrics.append)
    assert text == "你好，聚光" and calls == [] and deltas == ["你好", "，聚光"]
    assert metrics[0]["usage"]["prompt_tokens"] == 11
    assert metrics[0]["ttft_ms"] == 80
    assert metrics[0]["duration_ms"] == 500


def test_llm_retries_without_usage_option_when_provider_rejects_it(monkeypatch):
    payloads = []

    def post(url, headers, json, stream, timeout):
        payloads.append(dict(json))
        if len(payloads) == 1:
            return _StreamResponse([], status=400, text="unsupported parameter: stream_options")
        return _StreamResponse([{"choices": [{"delta": {"content": "OK"}}]}])

    monkeypatch.setattr(llm, "config", lambda model="": {"base_url": "https://example.test/v1", "api_key": "test", "model": "test"})
    monkeypatch.setattr(llm.requests, "post", post)
    text, _ = llm.run([{"role": "user", "content": "测试"}])
    assert text == "OK"
    assert "stream_options" in payloads[0] and "stream_options" not in payloads[1]
