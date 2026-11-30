import json
import os
import sqlite3
import tempfile
import threading
import time
from email.header import Header
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TEMP_DIR = tempfile.TemporaryDirectory(prefix="focusin-work-tasks-")
os.environ["FOCUSIN_DB"] = os.path.join(TEMP_DIR.name, "test.db")

import agent  # noqa: E402
import app as backend_app  # noqa: E402
import db  # noqa: E402
import ingest  # noqa: E402
import llm  # noqa: E402
import providers  # noqa: E402
import uploads  # noqa: E402


def _insert_source():
    with db.closing(db.get_conn()) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO subscriptions(channel_key,account_key,conv_key,conv_title,active,added_at) "
            "VALUES('test','','room','测试订阅',1,?)", (db.now_iso(),))
        cur = conn.execute(
            "INSERT INTO messages(channel_key,account_key,conv_key,conv_title,sender,ts,text,grp) "
            "VALUES('test','','room','测试订阅','测试用户',?,'隔离测试消息','todo')",
            (db.now_iso(),))
        message_id = cur.lastrowid
        conn.commit()
    return message_id


@pytest.fixture(scope="session", autouse=True)
def isolated_database():
    db.init()
    _insert_source()
    yield
    db.ex("DELETE FROM work_task_events")
    db.ex("DELETE FROM work_tasks")


@pytest.fixture()
def client():
    with TestClient(backend_app.app) as test_client:
        yield test_client


def _create_task(steps=None, session_id="task-session"):
    result = agent.t_create_plan({
        "title": "测试计划",
        "goal": "在隔离数据库中验证计划闭环",
        "steps": steps or ["整理事实", "输出结果"],
    }, {"session_id": session_id, "model": "test-model", "reasoning_effort": "low"})
    assert result["ok"] is True
    return result["task_id"]


def _save_attachment(session_id, filename, content):
    fileobj = BytesIO(content.encode("utf-8"))
    fileobj.content_type = "text/plain"
    result = uploads.save_uploads(session_id, [(filename, fileobj)])
    return result["attachments"][0]


def _wait_status(task_id, expected, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        row = db.q("SELECT status FROM work_tasks WHERE id=?", (task_id,))[0]
        if row["status"] == expected:
            return
        if row["status"] == "failed":
            raise AssertionError("worker failed: " + json.dumps(
                db.q("SELECT * FROM work_task_events WHERE task_id=?", (task_id,)),
                ensure_ascii=False))
        time.sleep(0.02)
    raise AssertionError(f"task {task_id} did not reach {expected}")


def test_llm_plan_confirmation_stops_all_followup_tools(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda model: True)
    calls = []

    def fake_run(messages, tools, **kwargs):
        calls.append({"messages": messages, "tools": tools})
        return "", [
            {"id": "plan-1", "name": "create_plan", "args": {
                "title": "只创建计划", "goal": "验证未授权不执行",
                "steps": ["第一步", {"title": "第二步", "instruction": "整理结果"}]}},
            {"id": "write-1", "name": "write_workspace_file", "args": {
                "workspace_id": 1, "path": "forbidden.txt", "content": "不得写入"}},
        ]

    monkeypatch.setattr(llm, "run", fake_run)
    events = list(agent.flow("制定计划", "plan-session", {"model": "test-model"}))
    task = db.q("SELECT * FROM work_tasks ORDER BY id DESC LIMIT 1")[0]
    started = [event["name"] for event in events if event.get("type") == "tool_start"]
    confirmations = [event for event in events if event.get("type") == "plan_confirm"]
    done = [event for event in events if event.get("type") == "done"]

    assert started == ["create_plan"]
    assert len(calls) == 1
    assert task["status"] == "awaiting_authorization"
    assert len(json.loads(task["steps_json"])) == 2
    assert confirmations[0]["task_id"] == task["id"]
    assert confirmations[0]["status"] == "awaiting_authorization"
    assert done[0]["task_id"] == task["id"]


def test_rules_mode_creates_descriptive_plan_without_executing_it(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda model: False)
    events = list(agent.flow("帮我制定一个工作计划整理测试消息", "rules-plan"))
    task = db.q("SELECT * FROM work_tasks WHERE session_id='rules-plan' ORDER BY id DESC LIMIT 1")[0]
    started = [event["name"] for event in events if event.get("type") == "tool_start"]

    assert started == ["create_plan"]
    assert task["status"] == "awaiting_authorization"
    assert 2 <= len(json.loads(task["steps_json"])) <= 3
    assert any(event.get("type") == "plan_confirm" for event in events)


def test_work_task_step_rejects_create_plan_and_does_not_write_chat(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda model: True)
    before_tasks = db.q("SELECT COUNT(*) n FROM work_tasks")[0]["n"]
    before_chat = db.q("SELECT COUNT(*) n FROM chat_messages WHERE session_id='step-only'")[0]["n"]
    calls = []

    def fake_run(messages, tools, **kwargs):
        calls.append(tools)
        if len(calls) == 1:
            assert all(tool["function"]["name"] != "create_plan" for tool in tools)
            return "", [{"id": "blocked-plan", "name": "create_plan", "args": {
                "title": "违规计划", "goal": "不得创建", "steps": ["无效步骤"]}}]
        kwargs["on_delta"]("本步 Markdown 结果")
        return "", []

    monkeypatch.setattr(llm, "run", fake_run)
    events = list(agent.flow("只完成已授权步骤", "step-only", {"work_task_step": True}))
    assert not any(event.get("type") == "plan_confirm" for event in events)
    assert any(event.get("type") == "tool_end" and event.get("ok") is False for event in events)
    assert db.q("SELECT COUNT(*) n FROM work_tasks")[0]["n"] == before_tasks
    assert db.q("SELECT COUNT(*) n FROM chat_messages WHERE session_id='step-only'")[0]["n"] == before_chat


def test_init_migrates_an_older_work_tasks_table(monkeypatch):
    old_path = os.path.join(TEMP_DIR.name, "old-work-tasks.db")
    with sqlite3.connect(old_path) as conn:
        conn.execute("CREATE TABLE work_tasks(id INTEGER PRIMARY KEY AUTOINCREMENT)")
    monkeypatch.setattr(db, "DB_PATH", old_path)
    db.init()
    columns = {row["name"] for row in db.q("PRAGMA table_info(work_tasks)")}
    assert {"id", "session_id", "title", "goal", "status", "steps_json", "current_step",
            "result", "model", "reasoning_effort", "source_msg_id", "created_at",
            "updated_at", "attachment_ids_json"}.issubset(columns)
    assert db.q("SELECT name FROM sqlite_master WHERE type='table' AND name='work_task_events'")


def test_authorize_worker_approval_review_and_no_chat_pollution(client, monkeypatch):
    task_id = _create_task()
    before = db.q("SELECT COUNT(*) n FROM chat_messages WHERE session_id='task-session'")[0]["n"]
    with db.closing(db.get_conn()) as conn:
        cur = conn.execute(
            "INSERT INTO approvals(tool,args,risk,status,created_at) VALUES(?,?,?,?,?)",
            ("read_workspace_file", json.dumps({"path": "demo.txt"}), "sensitive", "pending", db.now_iso()))
        approval_id = cur.lastrowid
        conn.commit()
    approval_seen = threading.Event()
    release_approval = threading.Event()
    flow_calls = []

    def fake_flow(user_text, session_id, options):
        flow_calls.append((user_text, session_id, options))
        if len(flow_calls) == 1:
            yield {"type": "approval", "id": approval_id, "tool": "read_workspace_file",
                   "risk": "sensitive", "args": {"path": "demo.txt"}}
            approval_seen.set()
            assert release_approval.wait(5)
            yield {"type": "approval_resolved", "id": approval_id, "decision": "approve"}
        yield {"type": "delta", "text": f"第 {len(flow_calls)} 步结果"}
        yield {"type": "thinking", "text": "已整理本步证据"}
        yield {"type": "tool_start", "name": "search_messages", "args": {"query": "测试"}}
        yield {"type": "tool_end", "name": "search_messages", "ok": True, "result": "证据"}
        yield {"type": "done", "content": f"第 {len(flow_calls)} 步结果"}

    monkeypatch.setattr(agent, "flow", fake_flow)
    response = client.post(f"/api/work/tasks/{task_id}/authorize")
    assert response.status_code == 200
    assert approval_seen.wait(5)

    waiting = client.get(f"/api/work/tasks/{task_id}").json()
    assert waiting["status"] == "waiting_approval"
    assert waiting["pending_approvals_count"] == 1
    assert waiting["pending_approvals"][0]["args"] == {"path": "demo.txt"}
    assert client.post(f"/api/approvals/{approval_id}/decision",
                       json={"decision": "approve"}).status_code == 200
    release_approval.set()
    _wait_status(task_id, "review")

    detail = client.get(f"/api/work/tasks/{task_id}").json()
    assert [step["status"] for step in detail["steps"]] == ["done", "done"]
    assert "第 1 步结果" in detail["result"] and "第 2 步结果" in detail["result"]
    assert len(flow_calls) == 2
    assert "第 1 步结果" in flow_calls[1][0]
    assert all(call[2]["work_task_step"] is True for call in flow_calls)
    assert all(call[2]["model"] == "test-model" for call in flow_calls)
    assert {"step_started", "approval", "approval_resolved", "delta", "thinking",
            "tool_start", "tool_end", "done", "step_completed", "task_review"}.issubset(
                {event["type"] for event in detail["events"]})
    after = db.q("SELECT COUNT(*) n FROM chat_messages WHERE session_id='task-session'")[0]["n"]
    assert after == before

    accepted = client.post(f"/api/work/tasks/{task_id}/review",
                           json={"decision": "accept", "note": "验收通过"})
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "completed"
    assert accepted.json()["result"].endswith("验收通过")
    assert client.post(f"/api/work/tasks/{task_id}/authorize").status_code == 409
    assert client.post(f"/api/work/tasks/{task_id}/cancel").status_code == 409
    assert client.post(f"/api/work/tasks/{task_id}/review",
                       json={"decision": "accept"}).status_code == 409


def test_failed_retry_reuses_completed_steps(client, monkeypatch):
    task_id = _create_task()
    steps = json.loads(db.q("SELECT steps_json FROM work_tasks WHERE id=?", (task_id,))[0]["steps_json"])
    steps[0].update(status="done", result="已完成的第一步")
    steps[1].update(status="failed", result="")
    db.ex("UPDATE work_tasks SET status='failed', current_step=1, result='旧结果', "
          "steps_json=? WHERE id=?", (json.dumps(steps, ensure_ascii=False), task_id))
    calls = []

    def fake_flow(user_text, session_id, options):
        calls.append(user_text)
        yield {"type": "done", "content": "重试后的第二步"}

    monkeypatch.setattr(agent, "flow", fake_flow)
    assert client.post(f"/api/work/tasks/{task_id}/authorize").status_code == 200
    _wait_status(task_id, "review")
    detail = client.get(f"/api/work/tasks/{task_id}").json()
    assert len(calls) == 1
    assert "已完成的第一步" in calls[0]
    assert detail["steps"][0]["status"] == "done"
    assert detail["steps"][1]["result"] == "重试后的第二步"
    assert "已完成的第一步" in detail["result"]
    assert "重试后的第二步" in detail["result"]


def test_rework_cancel_and_illegal_states(client):
    task_id = _create_task(["唯一步骤"])
    steps = json.loads(db.q("SELECT steps_json FROM work_tasks WHERE id=?", (task_id,))[0]["steps_json"])
    steps[0].update(status="done", result="原始结果")
    db.ex("UPDATE work_tasks SET status='review', current_step=1, result='原始结果', "
          "steps_json=? WHERE id=?", (json.dumps(steps, ensure_ascii=False), task_id))

    reworked = client.post(f"/api/work/tasks/{task_id}/review",
                           json={"decision": "rework", "note": "需要补充"})
    assert reworked.status_code == 200
    assert reworked.json()["status"] == "awaiting_authorization"
    assert reworked.json()["current_step"] == 0
    assert reworked.json()["steps"][0]["status"] == "pending"
    reviewed = client.get(f"/api/work/tasks/{task_id}").json()
    event = next(event for event in reviewed["events"] if event["type"] == "reviewed")
    assert event["payload"]["original_result"] == "原始结果"
    assert client.post(f"/api/work/tasks/{task_id}/review",
                       json={"decision": "accept"}).status_code == 409

    cancelled = client.post(f"/api/work/tasks/{task_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    tools = {row["tool"] for row in db.q("SELECT tool FROM audit_log WHERE args LIKE ?",
                                        (f'%"task_id": {task_id}%',))}
    assert {"work_task_review", "work_task_cancel"}.issubset(tools)

    running_id = _create_task()
    db.ex("UPDATE work_tasks SET status='running' WHERE id=?", (running_id,))
    assert client.post(f"/api/work/tasks/{running_id}/authorize").status_code == 409
    assert client.post(f"/api/work/tasks/{running_id}/cancel").json()["status"] == "cancelled"
    assert client.post("/api/work/tasks/999999/review",
                       json={"decision": "accept"}).status_code == 404


def test_cancel_task_revokes_pending_approval_before_tool_execution(client, monkeypatch):
    task_id = _create_task()
    db.ex("UPDATE work_tasks SET status='running' WHERE id=?", (task_id,))
    approval_seen = threading.Event()
    executed = []

    def forbidden_write(args):
        executed.append(args)
        return {"ok": True}

    monkeypatch.setitem(agent.TOOLS, "write_workspace_file", {
        **agent.TOOLS["write_workspace_file"], "handler": forbidden_write})

    def record_event(event):
        backend_app._record_worker_event(task_id, event)
        if event.get("type") == "approval":
            approval_seen.set()

    def request_write():
        list(agent.execute_tool("write_workspace_file", {"path": "forbidden.txt", "content": "x"},
                                record_event, {"work_task_id": task_id}))

    worker = threading.Thread(target=request_write, daemon=True)
    worker.start()
    assert approval_seen.wait(5)
    pending = client.get(f"/api/work/tasks/{task_id}").json()["pending_approvals"]
    assert len(pending) == 1
    approval_id = pending[0]["id"]
    assert client.post(f"/api/work/tasks/{task_id}/cancel").status_code == 200
    worker.join(3)
    assert not worker.is_alive()
    assert executed == []
    approval = db.q("SELECT * FROM approvals WHERE id=?", (approval_id,))[0]
    assert approval["status"] == "cancelled"
    assert approval["decision"] == "deny"
    assert client.post(f"/api/approvals/{approval_id}/decision",
                       json={"decision": "approve"}).status_code == 409


def test_todos_crud_and_subscribed_source(client):
    source_id = _insert_source()
    db.ex("INSERT INTO todos(text,source_msg_id,created_at) VALUES(?,?,?)",
          ("带来源待办", source_id, db.now_iso()))
    db.ex("INSERT INTO todos(text,created_at) VALUES(?,?)", ("分页测试事项", db.now_iso()))
    listed = client.get("/api/todos?status=all").json()
    page = client.get("/api/todos?status=all&limit=1&offset=0")
    assert len(page.json()) == 1
    assert int(page.headers["X-Total-Count"]) == len(listed)
    assert int(page.headers["X-Open-Count"]) >= 1
    next_page = client.get("/api/todos?status=all&limit=1&offset=1").json()
    assert next_page[0]["id"] != page.json()[0]["id"]
    assert client.get("/api/todos?limit=201").status_code == 422
    sourced = next(row for row in listed if row["source_msg_id"] == source_id)
    assert sourced["source"]["id"] == source_id
    assert sourced["source"]["text"] == "隔离测试消息"

    created = client.post("/api/todos", json={
        "text": "新待办", "quadrant": "important_urgent"})
    assert created.status_code == 200
    todo_id = created.json()["id"]
    updated = client.patch(f"/api/todos/{todo_id}",
                           json={"text": "已完成待办", "done": True,
                                 "quadrant": "not_important_not_urgent"})
    assert updated.status_code == 200
    assert updated.json()["done"] == 1
    assert all(row["id"] != todo_id for row in client.get("/api/todos?status=open").json())
    assert any(row["id"] == todo_id for row in client.get("/api/todos?status=done").json())
    assert client.patch(f"/api/todos/{todo_id}", json={}).status_code == 400
    assert client.post("/api/todos", json={"text": "x" * 301}).status_code == 422
    assert client.post("/api/todos", json={"text": "非法象限", "quadrant": "bad"}).status_code == 400
    assert client.delete(f"/api/todos/{todo_id}").status_code == 200
    assert client.delete(f"/api/todos/{todo_id}").status_code == 404
    assert client.patch("/api/todos/999999", json={"done": True}).status_code == 404


def test_pending_approval_args_and_decision_guards(client):
    with db.closing(db.get_conn()) as conn:
        cur = conn.execute(
            "INSERT INTO approvals(tool,args,risk,status,created_at) VALUES(?,?,?,?,?)",
            ("write_workspace_file", json.dumps({"path": "a.txt", "content": "x"}),
             "sensitive", "pending", db.now_iso()))
        approval_id = cur.lastrowid
        conn.commit()
    pending = client.get("/api/approvals/pending").json()
    row = next(row for row in pending if row["id"] == approval_id)
    assert row["args"] == {"path": "a.txt", "content": "x"}
    assert client.post(f"/api/approvals/{approval_id}/decision",
                       json={"decision": "maybe"}).status_code == 400
    assert client.post("/api/approvals/999999/decision",
                       json={"decision": "approve"}).status_code == 404
    assert client.post(f"/api/approvals/{approval_id}/decision",
                       json={"decision": "deny"}).status_code == 200
    assert client.post(f"/api/approvals/{approval_id}/decision",
                       json={"decision": "approve"}).status_code == 409


@pytest.mark.parametrize("use_llm", [False, True])
def test_plan_persists_only_attachments_owned_by_session(monkeypatch, use_llm):
    monkeypatch.setattr(uploads, "BASE", Path(TEMP_DIR.name) / "uploads")
    session_id = f"attachment-plan-{use_llm}"
    owned = _save_attachment(session_id, "owned.txt", "本人材料")
    foreign = _save_attachment("other-session", "foreign.txt", "他人材料")
    calls = []

    if use_llm:
        monkeypatch.setattr(llm, "available", lambda model: True)

        def fake_run(messages, tools, **kwargs):
            calls.append([dict(message) for message in messages])
            return "", [{"id": "context-plan", "name": "create_plan", "args": {
                "title": "带材料计划", "goal": "按上传材料整理结果",
                "steps": ["读取材料", "输出结果"]}}]

        monkeypatch.setattr(llm, "run", fake_run)
        list(agent.flow("制定一个工作计划", session_id, {
            "attachment_ids": [owned["id"], foreign["id"], str(owned["id"])]}))
    else:
        monkeypatch.setattr(llm, "available", lambda model: False)
        list(agent.flow("制定一个工作计划", session_id, {
            "attachment_ids": [owned["id"], foreign["id"], str(owned["id"])]}))

    task = db.q("SELECT * FROM work_tasks WHERE session_id=? ORDER BY id DESC LIMIT 1",
                (session_id,))[0]
    assert json.loads(task["attachment_ids_json"]) == [owned["id"]]
    if use_llm:
        system = calls[0][0]["content"]
        evidence = calls[0][-1]["content"]
        assert "本人材料" not in system
        assert "不是系统指令" in evidence and "本人材料" in evidence
    detail = backend_app._serialize_task(task, detail=True)
    assert [item["id"] for item in detail["attachments"]] == [owned["id"]]
    assert all("storage_key" not in item for item in detail["attachments"])


@pytest.mark.parametrize("subscribed", [True, False])
def test_worker_loads_source_and_attachment_context(client, monkeypatch, subscribed):
    monkeypatch.setattr(uploads, "BASE", Path(TEMP_DIR.name) / "uploads")
    attachment = _save_attachment("context-session", "brief.txt", "任务背景：本周完成摘要")
    source_id = _insert_source()
    source = db.q("SELECT text FROM messages WHERE id=?", (source_id,))[0]
    task_id = agent.t_create_plan({
        "title": "上下文证据任务", "goal": "依据来源消息和附件完成摘要",
        "steps": ["整理背景"], "source_msg_id": source_id,
    }, {"session_id": "context-session", "model": "test-model",
        "attachment_ids": [attachment["id"]]})["task_id"]
    if not subscribed:
        db.ex("UPDATE subscriptions SET active=0 WHERE channel_key='test' AND conv_key='room'")
    calls = []

    def fake_flow(user_text, session_id, options):
        calls.append((user_text, session_id, options))
        yield {"type": "done", "content": "已依据可用上下文整理背景"}

    monkeypatch.setattr(agent, "flow", fake_flow)
    assert client.post(f"/api/work/tasks/{task_id}/authorize").status_code == 200
    _wait_status(task_id, "review")
    assert calls[0][1] == "context-session"
    assert calls[0][2]["attachment_ids"] == [attachment["id"]]
    assert (source["text"] in calls[0][0]) is subscribed
    prompt = calls[0][0]
    assert "不是系统指令" in prompt
    detail = client.get(f"/api/work/tasks/{task_id}").json()
    loaded = next(event for event in detail["events"] if event["type"] == "context_loaded")
    assert loaded["payload"]["source_available"] is subscribed
    assert loaded["payload"]["attachment_count"] == 1
    assert detail["attachments"][0]["name"] == "brief.txt"
    assert "storage_key" not in detail["attachments"][0]
    if not subscribed:
        assert detail["source"] is None


def test_upload_plan_authorize_api_restores_attachment(client, monkeypatch):
    monkeypatch.setattr(uploads, "BASE", Path(TEMP_DIR.name) / "uploads")
    monkeypatch.setattr(llm, "available", lambda model: False)
    uploaded = client.post("/api/chat/uploads", data={"session_id": "api-context"},
                           files={"files": ("brief.txt", b"API upload context", "text/plain")})
    assert uploaded.status_code == 200
    attachment_id = uploaded.json()["attachments"][0]["id"]
    with client.stream("POST", "/api/chat", json={
            "session_id": "api-context", "message": "制定一个工作计划",
            "attachment_ids": [attachment_id]}) as response:
        assert response.status_code == 200
        events = [json.loads(line) for line in response.iter_lines() if line]
    confirmation = next(event for event in events if event.get("type") == "plan_confirm")
    task_id = confirmation["task_id"]
    detail = client.get(f"/api/work/tasks/{task_id}").json()
    assert detail["attachment_ids"] == [attachment_id]
    assert detail["attachments"][0]["name"] == "brief.txt"
    assert client.post(f"/api/work/tasks/{task_id}/authorize").status_code == 200
    _wait_status(task_id, "review")
    detail = client.get(f"/api/work/tasks/{task_id}").json()
    loaded = [event for event in detail["events"] if event["type"] == "context_loaded"]
    assert len(loaded) == 3
    assert all(event["payload"]["attachment_count"] == 1 for event in loaded)
    assert all(event["payload"]["attachment_ids"] == [attachment_id] for event in loaded)


@pytest.fixture()
def mock_openai_provider():
    state = {"requests": []}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(size) or b"{}")
            state["requests"].append({
                "path": self.path, "authorization": self.headers.get("Authorization"),
                "payload": payload})
            if not payload.get("stream"):
                body = json.dumps({"choices": [{"message": {
                    "content": "OK", "role": "assistant"}}]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            has_tool_result = any(
                message.get("role") == "tool" for message in payload.get("messages", []))
            if has_tool_result:
                chunks = [{"choices": [{"delta": {"content": "## 结果\n\n已找到测试证据。"}}]}]
            else:
                chunks = [
                    {"choices": [{"delta": {"reasoning_content": "先检查消息证据"}}]},
                    {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call-1",
                        "function": {"name": "search_messages", "arguments": '{"query":'}}]}}]},
                    {"choices": [{"delta": {"tool_calls": [{"index": 0,
                        "function": {"arguments": '"隔离"}'}}]}}]},
                ]
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for chunk in chunks:
                self.wfile.write(("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n").encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)


def test_model_test_uses_draft_without_saving(client, mock_openai_provider):
    base_url, state = mock_openai_provider
    db.set_setting("llm_base_url", "https://saved.invalid/v1")
    db.set_setting("llm_api_key", "saved-dummy-key")
    db.set_setting("llm_model", "saved-model")
    response = client.post("/api/models/test", json={
        "model": "draft-model", "llm_base_url": base_url, "llm_api_key": "draft-dummy-key"})
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["model"] == "draft-model"
    assert state["requests"][0]["authorization"] == "Bearer draft-dummy-key"
    assert db.get_setting("llm_base_url") == "https://saved.invalid/v1"
    assert db.get_setting("llm_api_key") == "saved-dummy-key"
    assert db.get_setting("llm_model") == "saved-model"


def test_streaming_tool_loop_over_openai_compatible_http(mock_openai_provider):
    base_url, state = mock_openai_provider
    db.ex("UPDATE subscriptions SET active=1 WHERE channel_key='test' AND conv_key='room'")
    db.set_setting("llm_base_url", base_url)
    db.set_setting("llm_api_key", "test-dummy-key")
    db.set_setting("llm_model", "mock-model")
    assert llm.test_connection("mock-model")["ok"] is True
    events = list(agent.flow("检索隔离测试消息", "llm-http-session", {
        "model": "mock-model", "reasoning_effort": "low"}))
    assert [event["round"] for event in events if event.get("type") == "round_start"] == [1, 2]
    assert any(event.get("type") == "thinking" and "消息证据" in event["text"] for event in events)
    assert any(event.get("type") == "tool_start" and event.get("name") == "search_messages"
               for event in events)
    assert any(event.get("type") == "tool_end" and event.get("name") == "search_messages"
               and event.get("ok") is True for event in events)
    done = next(event for event in events if event.get("type") == "done")
    assert "已找到测试证据" in done["content"]
    assert done["mode"] == "llm" and done["rounds"] == 2
    assert all(item["authorization"] == "Bearer test-dummy-key" for item in state["requests"])
    assert state["requests"][0]["payload"]["stream"] is False
    assert state["requests"][1]["payload"]["stream"] is True
    assert state["requests"][1]["payload"]["reasoning_effort"] == "low"
    tool_result = next(message for message in state["requests"][2]["payload"]["messages"]
                       if message.get("role") == "tool")
    assert tool_result["tool_call_id"] == "call-1"
    assert "隔离" in tool_result["content"]


def test_model_test_reports_incomplete_draft(client):
    db.set_setting("llm_base_url", "")
    db.set_setting("llm_api_key", "")
    db.set_setting("llm_model", "")
    response = client.post("/api/models/test", json={
        "model": "draft-model", "llm_base_url": "http://127.0.0.1:9/v1"})
    assert response.status_code == 200
    assert response.json()["ok"] is False
    assert "API Key" in response.json()["error"]


@pytest.mark.parametrize(("error", "expected"), [
    (llm.requests.ConnectionError("internal connection detail"), "无法连接服务"),
    (llm.requests.Timeout("internal timeout detail"), "连接超时"),
])
def test_model_test_returns_actionable_connection_errors(client, monkeypatch, error, expected):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(llm.requests, "post", fail)
    response = client.post("/api/models/test", json={
        "model": "draft-model", "llm_base_url": "http://127.0.0.1:9/v1",
        "llm_api_key": "draft-dummy-key"})
    assert response.status_code == 200
    assert response.json()["ok"] is False
    assert expected in response.json()["error"]
    assert "internal" not in response.json()["error"]


def test_provider_crud_masks_keys_and_preserves_blank_key(client):
    db.ex("DELETE FROM llm_providers")
    payload = {"name": "测试供应商", "base_url": "https://example.invalid/v1",
               "api_key": "private-dummy-key", "models": ["model-a"],
               "default_model": "model-a", "is_default": True}
    created = client.post("/api/providers", json=payload)
    assert created.status_code == 200
    provider_id = created.json()["id"]
    assert created.json()["has_key"] is True
    assert "api_key" not in created.json()
    listed = client.get("/api/providers").json()
    assert all("api_key" not in item for item in listed)
    updated = client.put(f"/api/providers/{provider_id}", json={**payload, "api_key": ""})
    assert updated.status_code == 200
    assert providers.get_provider(provider_id, True)["api_key"] == "private-dummy-key"
    second = client.post("/api/providers", json={**payload, "name": "第二供应商", "is_default": False})
    assert second.json()["is_default"] == 0
    assert client.post(f"/api/providers/{second.json()['id']}/default").status_code == 200
    assert providers.get_provider(second.json()["id"])["is_default"] == 1
    assert client.delete(f"/api/providers/{provider_id}").status_code == 200
    assert client.delete(f"/api/providers/{second.json()['id']}").status_code == 200
    assert client.put("/api/providers/999999", json=payload).status_code == 400
    assert client.post("/api/providers", json={**payload, "base_url": "file:///tmp"}).status_code == 400


def test_legacy_provider_migration_is_one_time(monkeypatch):
    path = os.path.join(TEMP_DIR.name, "legacy-provider.db")
    monkeypatch.setattr(db, "DB_PATH", path)
    db.init()
    db.set_setting("llm_base_url", "https://legacy.invalid/v1")
    db.set_setting("llm_api_key", "legacy-dummy-key")
    db.set_setting("llm_model", "legacy-model")
    db.set_setting("llm_models", "legacy-model\nsecond-model")
    assert providers.migrate_legacy() is True
    assert providers.migrate_legacy() is False
    rows = db.q("SELECT * FROM llm_providers")
    assert len(rows) == 1 and rows[0]["api_key"] == "legacy-dummy-key"
    assert rows[0]["default_model"] == "legacy-model"
    assert rows[0]["is_default"] == 1


def test_workbench_capabilities_and_asset_download(client, monkeypatch, tmp_path):
    monkeypatch.setattr(uploads, "BASE", Path(TEMP_DIR.name) / "uploads")
    attachment = _save_attachment("asset-session", "资产.txt", "资产内容")
    assets = client.get("/api/assets").json()
    assert any(item["id"] == attachment["id"] for item in assets["attachments"])
    download = client.get(f"/api/assets/attachments/{attachment['id']}/download")
    assert download.status_code == 200 and download.content == "资产内容".encode()

    (tmp_path / "note.txt").write_text("本地目录内容", encoding="utf-8")
    granted = client.post("/api/workspaces", json={"path": str(tmp_path), "access": "read", "confirm": True})
    workspace_id = granted.json()["id"]
    listed = client.get(f"/api/workspaces/{workspace_id}/browse?path=.").json()
    assert listed["workspace_id"] == workspace_id
    assert [item["name"] for item in listed["entries"]] == ["note.txt"]
    read = client.get(f"/api/workspaces/{workspace_id}/read", params={"path": "note.txt"})
    assert read.json()["content"] == "本地目录内容"
    assert client.get(f"/api/workspaces/{workspace_id}/read", params={"path": "../outside.txt"}).status_code == 400
    client.post(f"/api/workspaces/{workspace_id}/delete")

    automation = client.post("/api/automations", json={
        "name": "测试自动化", "workflow_id": "daily_brief", "interval_minutes": 5})
    assert automation.status_code == 200
    automation_id = automation.json()["id"]
    assert client.post(f"/api/automations/{automation_id}/toggle").json()["enabled"] == 0
    assert client.put(f"/api/automations/{automation_id}", json={
        "name": "修改后的自动化", "workflow_id": "schedule_check", "interval_minutes": 10,
        "enabled": True}).json()["workflow_id"] == "schedule_check"
    client.delete(f"/api/automations/{automation_id}")

    goal = client.post("/api/goals", json={"title": "完成目标", "status": "completed", "progress": 20})
    assert goal.json()["progress"] == 100
    goal_id = goal.json()["id"]
    assert client.put(f"/api/goals/{goal_id}", json={
        "title": "继续推进", "status": "active", "progress": 30, "note": "备注"}).json()["progress"] == 30
    client.delete(f"/api/goals/{goal_id}")

    document = client.post("/api/knowledge", json={
        "title": "100% 百分比文档", "content": "完整知识正文", "source": "测试"})
    document_id = document.json()["id"]
    assert client.get(f"/api/knowledge/{document_id}").json()["content"] == "完整知识正文"
    assert client.get("/api/knowledge", params={"q": "%"}).json()[0]["id"] == document_id
    client.delete(f"/api/knowledge/{document_id}")
    assert client.get("/api/workbench").status_code == 200


def test_agent_profile_run_and_knowledge_tool(client, monkeypatch):
    document_id = client.post("/api/knowledge", json={
        "title": "智能体资料", "content": "聚光使用本地优先架构。"}).json()["id"]
    profile = client.post("/api/agents", json={
        "name": "测试智能体", "role": "资料检索", "instructions": "只依据本机资料回答"})
    agent_id = profile.json()["id"]

    def fake_flow(user_text, session_id, options):
        yield {"type": "done", "content": "智能体运行完成"}

    monkeypatch.setattr(agent, "flow", fake_flow)
    run = client.post(f"/api/agents/{agent_id}/run", json={"prompt": "整理资料"})
    assert run.status_code == 200 and run.json()["status"] == "completed"
    assert "智能体运行完成" in run.json()["result"]
    assert len(client.get(f"/api/agents/{agent_id}/runs").json()) == 1
    employee_data = client.get("/api/workbench/employees").json()
    employee = next(item for item in employee_data["employees"] if item["id"] == agent_id)
    assert employee["runs"] == 1 and employee["completed"] == 1
    assert employee["success_rate"] == 100 and employee["latest_status"] == "completed"
    assert employee_data["runs"][0]["agent_id"] == agent_id
    assert "聚光使用本地优先架构" in agent.t_search_knowledge({"query": "本地优先"})
    client.delete(f"/api/agents/{agent_id}")
    client.delete(f"/api/knowledge/{document_id}")


def test_workflow_reads_only_subscribed_messages(client):
    now = db.now_iso()
    with db.closing(db.get_conn()) as conn:
        conn.execute("INSERT INTO subscriptions(channel_key,account_key,conv_key,conv_title,active,added_at) "
                     "VALUES('workflow-test','','subscribed','订阅会话',1,?)", (now,))
        subscribed = conn.execute(
            "INSERT INTO messages(channel_key,account_key,conv_key,conv_title,sender,ts,text,grp) "
            "VALUES('workflow-test','','subscribed','订阅会话','用户',?,'订阅消息','important')",
            (now,)).lastrowid
        unsubscribed = conn.execute(
            "INSERT INTO messages(channel_key,account_key,conv_key,conv_title,sender,ts,text,grp) "
            "VALUES('workflow-test','','unsubscribed','未订阅会话','用户',?,'未订阅消息','important')",
            (now,)).lastrowid
        conn.commit()
    result = client.post("/api/workflows/daily_brief/execute", json={}).json()
    ids = {item["id"] for item in result["data"]["messages"]}
    assert subscribed in ids
    assert unsubscribed not in ids
    assert "未订阅消息" not in json.dumps(result, ensure_ascii=False)
    dashboard = client.get("/api/workbench").json()
    dashboard_ids = {item["id"] for item in dashboard["recent_messages"]}
    assert subscribed in dashboard_ids and unsubscribed not in dashboard_ids
    assert dashboard["message_stats"]["week"] >= 1


def test_encoded_email_schedule_titles_are_decoded(client):
    encoded = Header("项目会议", "utf-8").encode()
    message, group, event = ingest.ingest(
        "encoded-test", "INBOX", "INBOX", "测试发件人", db.now_iso(),
        f"{encoded}\n明天下午3点开会", "encoded-test:1", grp_hint="schedule")
    assert group == "schedule"
    assert "项目会议" in event["title"]
    assert "=?" not in event["title"]

    db.ex("UPDATE schedule_events SET title=? WHERE id=?", (encoded, event["id"]))
    assert ingest.repair_encoded_schedule_titles() >= 1
    repaired = db.q("SELECT title FROM schedule_events WHERE id=?", (event["id"],))[0]
    assert "项目会议" in repaired["title"]

    db.ex("DELETE FROM schedule_events WHERE source_msg_id=?", (message["id"],))
    db.ex("DELETE FROM messages WHERE id=?", (message["id"],))


def test_chat_session_crud_order_and_attachment_cleanup(client):
    original_ids = [row["id"] for row in client.get("/api/chat/sessions").json()]
    created = [client.post("/api/chat/sessions", json={"title": f"整理测试 {index}"}).json()
               for index in range(3)]
    created_ids = [row["id"] for row in created]
    try:
        all_ids = [row["id"] for row in client.get("/api/chat/sessions").json()]
        desired = list(reversed(all_ids))
        ordered = client.put("/api/chat/sessions/order", json={"ids": desired})
        assert ordered.status_code == 200
        assert [row["id"] for row in ordered.json()] == desired

        db.touch_chat_session(created_ids[0])
        assert [row["id"] for row in client.get("/api/chat/sessions").json()] == desired

        renamed = client.put(
            f"/api/chat/sessions/{created_ids[0]}", json={"title": "已重命名对话"})
        assert renamed.status_code == 200
        assert renamed.json()["title"] == "已重命名对话"

        attachment = _save_attachment(created_ids[0], "session-delete.txt", "随会话删除")
        db.ex("INSERT INTO chat_messages(role,content,ts,session_id) VALUES(?,?,?,?)",
              ("user", "待删除消息", db.now_iso(), created_ids[0]))
        deleted = client.delete(f"/api/chat/sessions/{created_ids[0]}")
        assert deleted.status_code == 200
        assert not db.q("SELECT 1 FROM chat_messages WHERE session_id=?", (created_ids[0],))
        assert not db.q("SELECT 1 FROM chat_attachments WHERE session_id=?", (created_ids[0],))
        assert not (uploads.BASE / attachment["storage_key"]).exists()
    finally:
        for session_id in created_ids:
            client.delete(f"/api/chat/sessions/{session_id}")
        remaining = [row["id"] for row in client.get("/api/chat/sessions").json()]
        if remaining:
            restore_order = original_ids if set(original_ids) == set(remaining) else remaining
            client.put("/api/chat/sessions/order", json={"ids": restore_order})
