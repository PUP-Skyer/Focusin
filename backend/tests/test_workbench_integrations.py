import os
import tempfile

import pytest
from fastapi.testclient import TestClient

TEMP_DIR = tempfile.TemporaryDirectory(prefix="focusin-workbench-integrations-")
os.environ["FOCUSIN_DB"] = os.path.join(TEMP_DIR.name, "test.db")

import app as backend_app
import db
import external_apps
import knowledge


@pytest.fixture(scope="module", autouse=True)
def database():
    db.init()
    yield
    db.ex("DELETE FROM knowledge_items")
    db.ex("DELETE FROM knowledge_sources")
    db.ex("DELETE FROM agent_runs")
    db.ex("DELETE FROM agent_profiles")


@pytest.fixture()
def client():
    with TestClient(backend_app.app) as test_client:
        yield test_client


def test_external_app_catalog_matches_supported_connectors(client):
    response = client.get("/api/external-apps")
    assert response.status_code == 200
    apps = {item["key"]: item for item in response.json()}
    assert list(apps) == ["trae", "deepseek-harness", "figma", "workbuddy", "kimi", "doubao"]
    assert apps["figma"]["mcp"]["remote"]["url"] == "https://mcp.figma.com/mcp"
    assert apps["doubao"]["web_url"] == "https://www.doubao.com/"
    assert client.post("/api/external-apps/unknown/launch", json={"confirm": True}).status_code == 400


def test_external_app_detection_checks_user_install_directory(tmp_path, monkeypatch):
    executable = tmp_path / "Programs" / "WorkBuddy" / "focusin-test-detection.exe"
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(external_apps.shutil, "which", lambda command: "")
    assert external_apps._find(("focusin-test-detection.exe",)) == str(executable)


def test_employee_presets_are_complete_and_callable(client):
    presets = client.get("/api/agents/presets").json()
    workflows = {item["id"] for item in client.get("/api/workflows").json()}
    assert len(presets) >= 6
    assert {"dev-assistant", "ops-oncall", "study-coach", "content-planner-evoflow", "docs-admin"} <= {item["key"] for item in presets}
    assert len({item["key"] for item in presets}) == len(presets)
    for preset in presets:
        assert preset["name"] and preset["role"] and preset["instructions"]
        assert preset["workflow_id"] in workflows
        assert preset["accent"].startswith("#")


def test_employee_preset_persists_prompt_workflow_and_binding(client):
    presets = client.get("/api/agents/presets").json()
    preset = next(item for item in presets if item["key"] == "knowledge")
    response = client.post("/api/agents", json={
        "name": "测试知识研究员", "role": preset["role"], "instructions": preset["instructions"],
        "workflow_id": preset["workflow_id"], "schedule": preset["schedule"],
        "integration_key": "figma", "preset_key": preset["key"], "accent": preset["accent"],
    })
    assert response.status_code == 200
    agent_id = response.json()["id"]
    profile = client.get(f"/api/agents/{agent_id}/runs").json()
    assert profile == []
    employees = client.get("/api/workbench/employees").json()["employees"]
    employee = next(item for item in employees if item["id"] == agent_id)
    assert employee["workflow_id"] == preset["workflow_id"]
    assert employee["preset_key"] == "knowledge"
    assert employee["integration_key"] == "figma"
    assert employee["integration_detected"] is True


def test_automation_editor_fields_and_schedule_validation(client):
    response = client.post("/api/automations", json={
        "name": "测试工作日简报", "workflow_id": "daily_brief", "interval_minutes": 30,
        "description": "只整理重点消息", "weekdays": [1, 3, 5], "expires_at": "2099-12-31",
        "output_mode": "merged", "direct_execution": False,
    })
    assert response.status_code == 200
    row = response.json()
    assert row["weekdays"] == "[1, 3, 5]"
    assert row["execution_location"] == "local"
    assert row["output_mode"] == "merged"
    payload = {**row, "weekdays": [1, 3, 5], "interval_minutes": 45}
    update = client.put(f"/api/automations/{row['id']}", json=payload)
    assert update.status_code == 200
    assert update.json()["interval_minutes"] == 45
    assert client.put(f"/api/automations/{row['id']}", json={**payload, "weekdays": []}).status_code == 400
    assert client.put(f"/api/automations/{row['id']}", json={**payload, "execution_location": "cloud"}).status_code == 400
    assert client.put(f"/api/automations/{row['id']}", json={**payload, "direct_execution": True}).status_code == 400
    assert client.put(f"/api/automations/{row['id']}", json={**payload, "agent_id": 999999}).status_code == 400
    client.delete(f"/api/automations/{row['id']}")
    expired = client.post("/api/automations", json={
        "name": "已过期自动化", "workflow_id": "daily_brief", "expires_at": "2000-01-01",
    })
    assert expired.status_code == 200
    assert expired.json()["enabled"] == 0 and expired.json()["next_run_at"] == ""
    toggled = client.post(f"/api/automations/{expired.json()['id']}/toggle")
    assert toggled.json()["enabled"] == 0 and toggled.json()["next_run_at"] == ""
    client.delete(f"/api/automations/{expired.json()['id']}")


def test_obsidian_read_only_index_and_tree(client, tmp_path):
    vault = tmp_path / "vault"
    (vault / "Projects").mkdir(parents=True)
    (vault / "Projects" / "focus.md").write_text("# 聚光计划\n\n只读索引测试", encoding="utf-8")
    (vault / ".obsidian").mkdir()
    (vault / ".obsidian" / "ignored.md").write_text("不应索引", encoding="utf-8")
    response = client.post("/api/knowledge/sources", json={
        "kind": "obsidian", "name": "测试 Obsidian", "path": str(vault),
    })
    assert response.status_code == 200
    source_id = response.json()["id"]
    tree = client.get("/api/knowledge/tree").json()
    source = next(item for item in tree if item["source"]["id"] == source_id)
    folder = source["nodes"][0]
    assert folder["label"] == "Projects" and folder["kind"] == "folder"
    assert folder["children"][0]["label"] == "focus.md"
    item_id = folder["children"][0]["document"]["id"]
    detail = client.get(f"/api/knowledge/items/{item_id}").json()
    assert "只读索引测试" in detail["content"]
    assert (vault / "Projects" / "focus.md").read_text(encoding="utf-8").startswith("# 聚光计划")
    client.delete(f"/api/knowledge/sources/{source_id}")


def test_local_work_directory_is_indexed_read_only_and_searchable(client, tmp_path):
    root = tmp_path / "workspace"
    (root / "src").mkdir(parents=True)
    (root / "src" / "main.py").write_text("print('focusin local knowledge')", encoding="utf-8")
    (root / "notes.txt").write_text("本地工作目录知识索引", encoding="utf-8")
    (root / "image.png").write_bytes(b"not indexed")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "ignored.js").write_text("ignored", encoding="utf-8")
    response = client.post("/api/knowledge/sources", json={
        "kind": "local", "name": "测试本地目录", "path": str(root),
    })
    assert response.status_code == 200, response.text
    source_id = response.json()["id"]
    assert response.json()["count"] == 2
    results = client.get("/api/knowledge", params={"q": "focusin local"}).json()
    result = next(item for item in results if item["kind"] == "text")
    tree = client.get("/api/knowledge/tree").json()
    source = next(item for item in tree if item["source"]["id"] == source_id)
    labels = {node["label"] for node in source["nodes"]}
    assert labels == {"src", "notes.txt"}
    detail = client.get(f"/api/knowledge/items/{result['id']}").json()
    assert "focusin local knowledge" in detail["content"]
    assert (root / "src" / "main.py").read_text(encoding="utf-8") == "print('focusin local knowledge')"
    client.delete(f"/api/knowledge/sources/{source_id}")


def test_ima_uses_official_read_only_endpoints(client, monkeypatch):
    calls = []

    class Response:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return {"code": 0, "data": self.payload}

    def post(url, json, timeout, headers):
        calls.append((url, json, headers))
        if url.endswith("/search_knowledge_base"):
            return Response({"info_list": [{"id": "kb-1", "name": "测试知识库"}], "is_end": True})
        if json.get("folder_id") == "folder-1":
            return Response({"knowledge_list": [{
                "media_id": "doc-2", "title": "子文件夹文档", "parent_folder_id": "folder-1",
            }], "is_end": True})
        return Response({"knowledge_list": [
            {"folder_id": "folder-1", "name": "项目资料", "parent_folder_id": "kb-1"},
            {"media_id": "doc-1", "title": "根目录文档", "parent_folder_id": "kb-1"},
        ], "is_end": True})

    monkeypatch.setattr(knowledge.requests, "post", post)
    monkeypatch.setenv("IMA_OPENAPI_CLIENTID", "test-client")
    monkeypatch.setenv("IMA_OPENAPI_APIKEY", "test-key")
    response = client.post("/api/knowledge/sources", json={"kind": "ima", "name": "测试 Ima"})
    assert response.status_code == 200
    source_id = response.json()["id"]
    sync = client.post(f"/api/knowledge/sources/{source_id}/sync")
    assert sync.status_code == 200 and sync.json()["count"] == 4
    assert calls[0][0] == "https://ima.qq.com/openapi/wiki/v1/search_knowledge_base"
    assert calls[0][2]["ima-openapi-clientid"] == "test-client"
    assert all(call[0].endswith(("/search_knowledge_base", "/get_knowledge_list")) for call in calls)
    tree = client.get("/api/knowledge/tree").json()
    source = next(item for item in tree if item["source"]["id"] == source_id)
    root = source["nodes"][0]
    assert root["label"] == "测试知识库" and root["kind"] == "ima-knowledge-base"
    folder = next(node for node in root["children"] if node["label"] == "项目资料")
    assert folder["kind"] == "ima-folder"
    assert folder["children"][0]["label"] == "子文件夹文档"
    detail = client.get(f"/api/knowledge/items/{folder['children'][0]['document']['id']}")
    assert detail.status_code == 200 and detail.json()["title"] == "子文件夹文档"
    client.delete(f"/api/knowledge/sources/{source_id}")
