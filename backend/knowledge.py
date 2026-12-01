import json
import os
from pathlib import Path

import requests

import db
import doc_parser
import rag

MAX_DOCUMENT_SIZE = 200000
TEXT_EXTENSIONS = doc_parser.TEXT_EXTENSIONS
LOCAL_EXTENSIONS = doc_parser.SUPPORTED_EXTENSIONS
IGNORED_DIRECTORIES = {
    ".git", ".idea", ".vscode", ".venv", "venv", "node_modules", "__pycache__", "dist", "build",
}


def sources():
    rows = db.q("SELECT * FROM knowledge_sources ORDER BY id DESC")
    for row in rows:
        config = json.loads(row.get("config_json") or "{}")
        row["path"] = config.get("path", "")
        row["configured"] = bool(config.get("path")) if row["kind"] in ("obsidian", "local") else bool(
            os.environ.get("IMA_OPENAPI_CLIENTID") and os.environ.get("IMA_OPENAPI_APIKEY"))
    return rows


def _directory_path(value, label):
    path = Path(value).expanduser().resolve()
    if not path.is_dir():
        raise ValueError(f"{label}目录不存在")
    if path.parent == path or any(path == Path(anchor) for anchor in ("C:/", "C:/Windows")):
        raise ValueError("不能直接索引磁盘根目录或系统目录")
    return path


def _vault_path(value):
    return _directory_path(value, "Obsidian 库")


def add_source(kind, name, path=""):
    if kind not in ("obsidian", "local", "ima"):
        raise ValueError("不支持的知识库类型")
    name = str(name or "").strip()[:120]
    if not name:
        raise ValueError("请填写知识库名称")
    config = {}
    if kind in ("obsidian", "local"):
        config["path"] = str(_directory_path(path, "Obsidian 库" if kind == "obsidian" else "本地工作目录"))
    source_id = db.insert("INSERT INTO knowledge_sources(kind,name,config_json,active,created_at) "
                          "VALUES(?,?,?,1,?)", (kind, name, json.dumps(config), db.now_iso()))
    if kind in ("obsidian", "local"):
        count = _sync_directory(source_id, {".md"} if kind == "obsidian" else LOCAL_EXTENSIONS,
                                "markdown" if kind == "obsidian" else "text")
        return {**db.q("SELECT * FROM knowledge_sources WHERE id=?", (source_id,))[0], "count": count}
    return db.q("SELECT * FROM knowledge_sources WHERE id=?", (source_id,))[0]


def _sync_obsidian(source_id):
    return _sync_directory(source_id, {".md"}, "markdown")


def _sync_directory(source_id, extensions, item_kind):
    row = db.q("SELECT * FROM knowledge_sources WHERE id=?", (source_id,))[0]
    root = _directory_path(json.loads(row["config_json"])["path"], "知识库")
    indexed = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in IGNORED_DIRECTORIES)
        for filename in sorted(files):
            if Path(filename).suffix.lower() not in extensions:
                continue
            path = Path(current) / filename
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                size_limit = doc_parser.MAX_DOCUMENT_BYTES if doc_parser.is_document(path) else MAX_DOCUMENT_SIZE
                if path.stat().st_size > size_limit:
                    continue
                if doc_parser.is_document(path):
                    parsed = doc_parser.extract_text(path, max_chars=MAX_DOCUMENT_SIZE)
                    if not parsed["ok"] or not parsed["text"]:
                        continue
                    content = parsed["text"]
                else:
                    content = path.read_text(encoding="utf-8-sig", errors="replace")[:MAX_DOCUMENT_SIZE]
            except OSError:
                continue
            relative = path.relative_to(root).as_posix()
            indexed.append((relative, content))
            if len(indexed) >= 500:
                break
        if len(indexed) >= 500:
            break
    old_ids = [r["id"] for r in db.q("SELECT id FROM knowledge_items WHERE source_id=?", (source_id,))]
    for oid in old_ids:
        rag.delete_source("knowledge_item", oid)
    db.ex("DELETE FROM knowledge_items WHERE source_id=?", (source_id,))
    source_name = row.get("name") or "本地知识库"
    for relative, content in indexed:
        title = Path(relative).stem
        first_line = next((line.strip().lstrip("#").strip() for line in content.splitlines() if line.strip()), "")
        if first_line:
            title = first_line[:160]
        db.ex("INSERT INTO knowledge_items(source_id,external_id,parent_id,title,path,content,kind,updated_at) "
              "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(source_id,external_id) DO UPDATE SET "
              "title=excluded.title,path=excluded.path,content=excluded.content,updated_at=excluded.updated_at",
              (source_id, relative, relative.rpartition("/")[0], title, relative, content, item_kind, db.now_iso()))
    for item in db.q("SELECT * FROM knowledge_items WHERE source_id=?", (source_id,)):
        try:
            rag.index_knowledge_item(item, source_name=source_name)
        except Exception:  # noqa: BLE001
            pass
    db.ex("UPDATE knowledge_sources SET last_synced_at=?,last_error='' WHERE id=?", (db.now_iso(), source_id))
    return len(indexed)


def _ima_post(path, body):
    client_id = os.environ.get("IMA_OPENAPI_CLIENTID", "")
    api_key = os.environ.get("IMA_OPENAPI_APIKEY", "")
    if not client_id or not api_key:
        raise ValueError("请先在运行 FocusIn 的环境中配置 IMA_OPENAPI_CLIENTID 与 IMA_OPENAPI_APIKEY")
    try:
        response = requests.post("https://ima.qq.com" + path, json=body, timeout=20,
                                 headers={"ima-openapi-clientid": client_id, "ima-openapi-apikey": api_key})
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise ValueError("Ima 连接失败，请检查网络与官方凭据") from exc
    except ValueError as exc:
        raise ValueError("Ima 返回了无法解析的数据") from exc
    if payload.get("error") or payload.get("code") not in (None, 0, "0"):
        raise ValueError("Ima 暂未接受凭据，请在官方开放平台检查权限")
    return payload.get("data", payload)


def _records(value):
    if isinstance(value, list):
        return value
    if not isinstance(value, dict):
        return []
    for key in ("items", "list", "records", "info_list", "knowledge_list", "knowledge_base_list", "note_list", "result"):
        if isinstance(value.get(key), list):
            return value[key]
    return []


def _record_id(record, index):
    return str(record.get("id") or record.get("knowledge_id") or record.get("doc_id")
               or record.get("media_id") or record.get("folder_id") or record.get("knowledge_base_id")
               or f"ima-{index}")


def _store_ima(source_id, external_id, parent_id, title, kind, content=""):
    db.ex("INSERT INTO knowledge_items(source_id,external_id,parent_id,title,path,content,kind,updated_at) "
          "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(source_id,external_id) DO UPDATE SET "
          "parent_id=excluded.parent_id,title=excluded.title,content=excluded.content,updated_at=excluded.updated_at",
          (source_id, external_id, parent_id, str(title)[:160], "", str(content or "")[:200000], kind, db.now_iso()))


def sync_ima(source_id, query=""):
    records = []
    cursor = ""
    for _ in range(20):
        payload = _ima_post("/openapi/wiki/v1/search_knowledge_base", {
            "query": query.strip()[:200], "cursor": cursor, "limit": 50,
        })
        records.extend(item for item in _records(payload) if isinstance(item, dict))
        cursor = str(payload.get("next_cursor") or "")
        if payload.get("is_end") or not cursor or len(records) >= 20:
            break
    indexed = []
    bases = []
    for index, record in enumerate(records[:20]):
        name = record.get("name") or record.get("title") or record.get("knowledge_base_name")
        base_id = _record_id(record, index)
        if name and base_id:
            bases.append((base_id, str(name)))
    for base_id, name in bases:
        external_id = f"kb:{base_id}"
        indexed.append((external_id, "", name, "ima-knowledge-base", ""))
        queue = [base_id]
        seen = set()
        while queue and len(indexed) < 500 and len(seen) < 100:
            folder_id = queue.pop(0)
            if folder_id in seen:
                continue
            seen.add(folder_id)
            cursor = ""
            for _ in range(20):
                body = {"cursor": cursor, "limit": 50, "knowledge_base_id": base_id}
                if folder_id != base_id:
                    body["folder_id"] = folder_id
                payload = _ima_post("/openapi/wiki/v1/get_knowledge_list", body)
                for record in _records(payload):
                    if not isinstance(record, dict):
                        continue
                    parent = str(record.get("parent_folder_id") or "")
                    parent_key = f"kb:{base_id}" if not parent or parent == base_id else f"folder:{parent}"
                    child_id = record.get("folder_id")
                    if child_id:
                        child_key = f"folder:{child_id}"
                        title = record.get("name") or record.get("title")
                        if title:
                            indexed.append((child_key, parent_key, str(title), "ima-folder", ""))
                            queue.append(str(child_id))
                    else:
                        media_id = record.get("media_id")
                        title = record.get("title") or record.get("name")
                        if media_id and title:
                            indexed.append((f"doc:{media_id}", parent_key, str(title), "ima-document",
                                            record.get("highlight_content") or ""))
                    if len(indexed) >= 500:
                        break
                cursor = str(payload.get("next_cursor") or "")
                if payload.get("is_end") or not cursor or len(indexed) >= 500:
                    break
    old_ids = [r["id"] for r in db.q("SELECT id FROM knowledge_items WHERE source_id=?", (source_id,))]
    for oid in old_ids:
        rag.delete_source("knowledge_item", oid)
    db.ex("DELETE FROM knowledge_items WHERE source_id=?", (source_id,))
    for values in indexed:
        _store_ima(source_id, *values)
    src_row = db.q("SELECT name FROM knowledge_sources WHERE id=?", (source_id,))
    source_name = src_row[0]["name"] if src_row else "Ima"
    for item in db.q("SELECT * FROM knowledge_items WHERE source_id=?", (source_id,)):
        try:
            rag.index_knowledge_item(item, source_name=source_name)
        except Exception:  # noqa: BLE001
            pass
    db.ex("UPDATE knowledge_sources SET last_synced_at=?,last_error='' WHERE id=?", (db.now_iso(), source_id))
    return len(indexed)


def sync(source_id):
    row = db.q("SELECT * FROM knowledge_sources WHERE id=?", (source_id,))
    if not row:
        raise ValueError("知识库不存在")
    try:
        if row[0]["kind"] == "obsidian":
            count = _sync_obsidian(source_id)
        elif row[0]["kind"] == "local":
            count = _sync_directory(source_id, LOCAL_EXTENSIONS, "text")
        else:
            count = sync_ima(source_id)
        return {"ok": True, "count": count}
    except ValueError as exc:
        db.ex("UPDATE knowledge_sources SET last_error=? WHERE id=?", (str(exc), source_id))
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        message = "本地目录读取失败，请检查目录是否仍然可用"
        db.ex("UPDATE knowledge_sources SET last_error=? WHERE id=?", (message, source_id))
        raise ValueError(message) from exc


def remove(source_id):
    for row in db.q("SELECT id FROM knowledge_items WHERE source_id=?", (source_id,)):
        rag.delete_source("knowledge_item", row["id"])
    db.ex("DELETE FROM knowledge_items WHERE source_id=?", (source_id,))
    db.ex("DELETE FROM knowledge_sources WHERE id=?", (source_id,))


def tree(query=""):
    query = query.strip().lower()
    result = []
    for source in sources():
        rows = db.q("SELECT * FROM knowledge_items WHERE source_id=? ORDER BY id", (source["id"],))
        nodes = {}
        roots = []
        root_keys = set()
        for row in rows:
            if row["kind"] not in ("markdown", "text"):
                key = row["external_id"]
                nodes[key] = {"key": f"{source['id']}:{key}", "label": row["title"],
                              "kind": row["kind"], "children": [], "document": row}
                continue
            relative = row["path"] or row["title"]
            parts = relative.replace("\\", "/").split("/")
            parent = ""
            for index, part in enumerate(parts):
                key = "/".join(parts[:index + 1])
                is_leaf = index == len(parts) - 1
                if key not in nodes:
                    node = {"key": f"{source['id']}:{key}", "label": part, "kind": "document" if is_leaf else "folder",
                            "children": [], "document": None}
                    nodes[key] = node
                if is_leaf:
                    nodes[key]["document"] = row
                if not parent:
                    if key not in root_keys:
                        roots.append(nodes[key])
                        root_keys.add(key)
                elif nodes[key] not in nodes[parent]["children"]:
                    nodes[parent]["children"].append(nodes[key])
                parent = key
        for row in rows:
            if row["kind"] in ("markdown", "text"):
                continue
            node = nodes[row["external_id"]]
            parent = nodes.get(row.get("parent_id") or "")
            if parent and parent is not node and node not in parent["children"]:
                parent["children"].append(node)
            elif node not in roots:
                roots.append(node)
        def prune(node):
            kept = []
            for child in node["children"]:
                if child["kind"] in ("document", "ima-document"):
                    if not query or query in (child["label"] + " " + (child["document"].get("content") or "")).lower():
                        kept.append(child)
                else:
                    prune(child)
                    if child["children"]:
                        kept.append(child)
            node["children"] = kept
        roots = [node for node in roots if node["kind"] == "folder" or not query or query in (
            node["label"] + " " + (node["document"].get("content") or "")).lower()]
        for node in roots:
            prune(node)
        if not query or any(node["children"] or query in node["label"].lower() for node in roots):
            result.append({"source": source, "nodes": roots})
    return result
