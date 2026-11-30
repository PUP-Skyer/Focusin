import copy
import os
import tempfile

import pytest
from fastapi.testclient import TestClient

TEMP_DIR = tempfile.TemporaryDirectory(prefix="focusin-workflow-builder-")
os.environ["FOCUSIN_DB"] = os.path.join(TEMP_DIR.name, "test.db")

import app as backend_app
import db
from workflow_builder import templates


@pytest.fixture(scope="module", autouse=True)
def database():
    db.init()
    yield
    db.ex("DELETE FROM workflow_runs")
    db.ex("DELETE FROM automations")
    db.ex("DELETE FROM custom_workflows")
    db.ex("DELETE FROM subscriptions")
    db.ex("DELETE FROM messages WHERE dedup_key LIKE 'workflow-builder-%'")


@pytest.fixture()
def client():
    with TestClient(backend_app.app) as test_client:
        yield test_client


def template_payload():
    return copy.deepcopy(templates()[1])


def test_workflow_template_save_and_run(client):
    payload = template_payload()
    response = client.post("/api/workflow-builder", json=payload)
    assert response.status_code == 200, response.text
    workflow = response.json()
    assert workflow["key"] == f"custom:{workflow['id']}"
    assert workflow["nodes"][0]["config"]["mode"] == "schedule"
    assert any(item["id"] == workflow["key"] for item in client.get("/api/workflows").json())
    run = client.post(f"/api/workflows/{workflow['key']}/execute", json={})
    assert run.status_code == 200
    assert run.json()["status"] == "completed"
    assert len(run.json()["steps"]) == 4
    assert run.json()["data"]["count"] >= 0
    client.delete(f"/api/workflow-builder/{workflow['id']}")


def test_agent_answer_nodes_execute_and_persist_viewport(client, monkeypatch):
    monkeypatch.setattr("agent.llm.available", lambda model="": False)
    payload = {
        "name": "智能体研究流程", "description": "入口、智能体步骤与最终答案",
        "viewport": {"x": 12, "y": 34, "zoom": 0.8},
        "nodes": [
            {"id": "start", "type": "trigger", "title": "开始", "config": {"mode": "manual"}, "x": 0, "y": 0},
            {"id": "research", "type": "agent", "title": "整理研究结论", "config": {"goal": "整理资料并给出结论", "model": "", "reasoning_effort": "medium"}, "x": 260, "y": 0},
            {"id": "answer", "type": "answer", "title": "最终答案", "config": {"title": "研究结论"}, "x": 520, "y": 0},
        ],
        "edges": [{"source": "start", "target": "research"}, {"source": "research", "target": "answer"}],
    }
    response = client.post("/api/workflow-builder", json=payload)
    assert response.status_code == 200, response.text
    workflow = response.json()
    assert workflow["viewport"] == payload["viewport"]
    assert workflow["edges"] == payload["edges"], workflow
    result = client.post(f"/api/workflows/{workflow['key']}/execute", json={}).json()
    assert result["status"] == "completed"
    assert [step["name"] for step in result["steps"]] == ["开始", "整理研究结论", "最终答案"]
    assert result["data"]["title"] == "研究结论"
    assert "content" in result["data"], result
    client.delete(f"/api/workflow-builder/{workflow['id']}")


def test_workflow_rejects_cycles_and_unreachable_nodes(client):
    payload = template_payload()
    payload["edges"].append({"source": "summary", "target": "messages"})
    assert client.post("/api/workflow-builder", json=payload).status_code == 400
    payload = template_payload()
    payload["edges"] = []
    assert client.post("/api/workflow-builder", json=payload).status_code == 400


def test_custom_workflow_reads_only_subscribed_messages(client):
    db.ex("INSERT INTO messages(channel_key,account_key,conv_key,conv_title,sender,ts,text,grp,dedup_key) "
          "VALUES('test','account','builder-conv','搭建测试','测试用户',?,?,'important','workflow-builder-subscribed')",
          (db.now_iso(), "唯一工作流关键词"))
    db.ex("INSERT INTO messages(channel_key,account_key,conv_key,conv_title,sender,ts,text,grp,dedup_key) "
          "VALUES('test','account','private-conv','未订阅','测试用户',?,?,'important','workflow-builder-private')",
          (db.now_iso(), "唯一工作流关键词"))
    db.ex("INSERT INTO subscriptions(channel_key,account_key,conv_key,conv_title,active) "
          "VALUES('test','account','builder-conv','搭建测试',1)")
    payload = template_payload()
    payload["nodes"] = [payload["nodes"][0], {**payload["nodes"][1], "config": {"query": "唯一工作流关键词"}}]
    payload["edges"] = [{"source": "start", "target": "messages"}]
    workflow = client.post("/api/workflow-builder", json=payload).json()
    result = client.post(f"/api/workflows/{workflow['key']}/execute", json={}).json()
    assert result["data"]["count"] == 1
    assert result["data"]["records"][0]["conv_key"] == "builder-conv"
    client.delete(f"/api/workflow-builder/{workflow['id']}")


def test_automation_binds_custom_workflow_and_delete_is_guarded(client):
    workflow = client.post("/api/workflow-builder", json=template_payload()).json()
    automation = client.post("/api/automations", json={
        "name": "自定义晨间简报", "workflow_id": workflow["key"], "interval_minutes": 30,
    })
    assert automation.status_code == 200
    assert client.delete(f"/api/workflow-builder/{workflow['id']}").status_code == 400
    client.delete(f"/api/automations/{automation.json()['id']}")
    assert client.delete(f"/api/workflow-builder/{workflow['id']}").status_code == 200


def test_automation_run_now_records_builtin_and_custom_history(client):
    builtin = client.post("/api/automations", json={
        "name": "内置工作流运行", "workflow_id": "daily_brief", "interval_minutes": 30,
    }).json()
    response = client.post(f"/api/automations/{builtin['id']}/run")
    assert response.status_code == 200, response.text
    assert response.json()["last_run_at"]
    history = client.get(f"/api/automations/{builtin['id']}/history")
    assert history.status_code == 200
    assert history.json()[0]["workflow_id"] == "daily_brief"
    assert history.json()[0]["automation_id"] == builtin["id"]
    assert isinstance(history.json()[0]["result"]["data"], dict)

    workflow = client.post("/api/workflow-builder", json=template_payload()).json()
    custom = client.post("/api/automations", json={
        "name": "自定义工作流运行", "workflow_id": workflow["key"], "interval_minutes": 30,
    }).json()
    assert client.post(f"/api/automations/{custom['id']}/run").status_code == 200
    history = client.get(f"/api/automations/{custom['id']}/history").json()
    assert history[0]["workflow_id"] == workflow["key"]
    assert history[0]["result"]["status"] == "completed"
    client.delete(f"/api/automations/{builtin['id']}")
    client.delete(f"/api/automations/{custom['id']}")
    client.delete(f"/api/workflow-builder/{workflow['id']}")


def test_automation_run_now_returns_404_for_missing_automation(client):
    assert client.post("/api/automations/2147483647/run").status_code == 404
    assert client.get("/api/automations/2147483647/history").status_code == 404


def test_failed_automation_run_is_recorded_in_history(client):
    automation = client.post("/api/automations", json={
        "name": "失败记录", "workflow_id": "daily_brief", "interval_minutes": 30,
    }).json()
    db.ex("UPDATE automations SET workflow_id='missing-workflow' WHERE id=?", (automation["id"],))
    assert client.post(f"/api/automations/{automation['id']}/run").status_code == 400
    history = client.get(f"/api/automations/{automation['id']}/history").json()
    assert history[0]["status"] == "failed"
    assert history[0]["automation_id"] == automation["id"]
    client.delete(f"/api/automations/{automation['id']}")


def test_manual_workflow_cannot_be_scheduled(client):
    workflow = client.post("/api/workflow-builder", json=template_payload()).json()
    update = client.put(f"/api/workflow-builder/{workflow['id']}", json={
        **template_payload(), "name": "手动流程", "nodes": [{**template_payload()["nodes"][0],
        "config": {"mode": "manual"}}], "edges": [],
    })
    assert update.status_code == 200
    response = client.post("/api/automations", json={
        "name": "错误绑定", "workflow_id": workflow["key"],
    })
    assert response.status_code == 400
    client.delete(f"/api/workflow-builder/{workflow['id']}")
