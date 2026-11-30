import json
import secrets

import agent
import db
import workbench

NODE_TYPES = {
    "trigger": {"title": "触发器", "desc": "手动运行或加入本地自动化", "fields": {"mode": "触发方式"}},
    "agent": {"title": "智能体步骤", "desc": "按目标处理上游结果，可切换模型与思考强度", "fields": {"goal": "任务目标", "model": "模型", "reasoning_effort": "思考强度"}},
    "messages": {"title": "消息检索", "desc": "仅检索已订阅群聊", "fields": {"query": "关键词"}},
    "knowledge": {"title": "知识检索", "desc": "检索本地文档与外部知识索引", "fields": {"query": "关键词"}},
    "schedule": {"title": "日程读取", "desc": "读取近期日程与待确认项", "fields": {}},
    "filter": {"title": "关键词筛选", "desc": "按标题或正文筛选上游结果", "fields": {"keyword": "包含关键词"}},
    "answer": {"title": "最终答案", "desc": "指定用户看到的最终输出", "fields": {"title": "答案标题"}},
    "summary": {"title": "结果汇总", "desc": "整理上游结果并保留来源", "fields": {"title": "汇总标题"}},
    "draft": {"title": "保存草稿", "desc": "只保存草稿，不自动发送", "fields": {"title": "草稿标题"}},
}


def _decode(value, fallback):
    try:
        result = json.loads(value or "")
    except (TypeError, ValueError):
        return fallback
    return result if isinstance(result, type(fallback)) else fallback


def _clean_graph(draft):
    raw_nodes = draft.get("nodes")
    raw_edges = draft.get("edges")
    if not isinstance(raw_nodes, list) or not 1 <= len(raw_nodes) <= 24:
        raise ValueError("工作流需包含 1–24 个节点")
    if not isinstance(raw_edges, list) or len(raw_edges) > 48:
        raise ValueError("连线数量不能超过 48")
    nodes = []
    ids = set()
    for raw in raw_nodes:
        if not isinstance(raw, dict):
            raise TypeError("节点格式无效")
        node_id = str(raw.get("id") or "").strip()[:40]
        kind = raw.get("type")
        if not node_id or node_id in ids or kind not in NODE_TYPES:
            raise ValueError("节点 ID 重复或节点类型无效")
        ids.add(node_id)
        config = raw.get("config") if isinstance(raw.get("config"), dict) else {}
        config = {key: str(config.get(key) or "").strip()[:2000]
                  for key in NODE_TYPES[kind]["fields"]}
        nodes.append({"id": node_id, "type": kind,
                      "title": str(raw.get("title") or NODE_TYPES[kind]["title"]).strip()[:80],
                      "config": config, "x": max(0, min(2400, int(raw.get("x") or 0))),
                      "y": max(0, min(2400, int(raw.get("y") or 0)))})
    edges = []
    pairs = set()
    for raw in raw_edges:
        if not isinstance(raw, dict):
            raise TypeError("连线格式无效")
        source, target = str(raw.get("source") or ""), str(raw.get("target") or "")
        if source not in ids or target not in ids or source == target:
            raise ValueError("连线引用了无效节点")
        if (source, target) in pairs:
            continue
        pairs.add((source, target))
        edges.append({"source": source, "target": target})
    triggers = [node for node in nodes if node["type"] == "trigger"]
    if len(triggers) != 1:
        raise ValueError("工作流必须且只能有一个触发器")
    trigger = triggers[0]
    if trigger["config"].get("mode") not in ("manual", "schedule"):
        trigger["config"]["mode"] = "manual"
    reachable, pending = set(), [trigger["id"]]
    while pending:
        current = pending.pop()
        if current in reachable:
            continue
        reachable.add(current)
        pending.extend(edge["target"] for edge in edges if edge["source"] == current)
    if reachable != ids:
        raise ValueError("所有节点都必须连接到触发器")
    indegree = {node_id: 0 for node_id in ids}
    children = {node_id: [] for node_id in ids}
    for edge in edges:
        indegree[edge["target"]] += 1
        children[edge["source"]].append(edge["target"])
    queue = [node_id for node_id, degree in indegree.items() if degree == 0]
    visited = 0
    while queue:
        current = queue.pop(0)
        visited += 1
        for child in children[current]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if visited != len(nodes):
        raise ValueError("工作流不能包含循环连线")
    return nodes, edges


def _viewport(draft):
    value = draft.get("viewport") if isinstance(draft.get("viewport"), dict) else {}
    try:
        x = max(-5000, min(5000, float(value.get("x", 0))))
        y = max(-5000, min(5000, float(value.get("y", 0))))
        zoom = max(0.25, min(2, float(value.get("zoom", 1))))
    except (TypeError, ValueError):
        return {"x": 0, "y": 0, "zoom": 1}
    return {"x": x, "y": y, "zoom": zoom}


def _public(row):
    return {"id": row["id"], "database_id": row["id"], "key": f"custom:{row['id']}", "name": row["name"],
            "title": row["name"], "description": row["description"],
            "desc": row["description"], "tag": "自定义", "custom": True,
            "nodes": _decode(row.get("nodes_json"), []),
            "edges": _decode(row.get("edges_json"), []),
            "viewport": _decode(row.get("canvas_json"), {}),
            "updated_at": row["updated_at"]}


def catalog():
    return [_public(row) for row in db.q("SELECT * FROM custom_workflows ORDER BY id DESC")]


def get(key):
    if not key.startswith("custom:"):
        return None
    try:
        workflow_id = int(key.split(":", 1)[1])
    except ValueError:
        return None
    rows = db.q("SELECT * FROM custom_workflows WHERE id=?", (workflow_id,))
    return _public(rows[0]) if rows else None


def save(draft, workflow_id=None):
    name = str(draft.get("name") or "").strip()[:80]
    if not name:
        raise ValueError("请填写工作流名称")
    description = str(draft.get("description") or "").strip()[:500]
    nodes, edges = _clean_graph(draft)
    viewport = _viewport(draft)
    now = db.now_iso()
    if workflow_id:
        if not db.q("SELECT 1 FROM custom_workflows WHERE id=?", (workflow_id,)):
            raise ValueError("工作流不存在")
        db.ex("UPDATE custom_workflows SET name=?,description=?,nodes_json=?,edges_json=?,canvas_json=?,updated_at=? WHERE id=?",
              (name, description, json.dumps(nodes, ensure_ascii=False),
               json.dumps(edges, ensure_ascii=False), json.dumps(viewport), now, workflow_id))
    else:
        workflow_id = db.insert(
            "INSERT INTO custom_workflows(name,description,nodes_json,edges_json,canvas_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
            (name, description, json.dumps(nodes, ensure_ascii=False),
             json.dumps(edges, ensure_ascii=False), json.dumps(viewport), now, now))
    return get(f"custom:{workflow_id}")


def delete(workflow_id):
    row = db.q("SELECT id FROM custom_workflows WHERE id=?", (workflow_id,))
    if not row:
        raise ValueError("工作流不存在")
    if db.q("SELECT 1 FROM automations WHERE workflow_id=? LIMIT 1", (f"custom:{workflow_id}",)):
        raise ValueError("请先删除或改绑引用此工作流的自动化")
    db.ex("DELETE FROM custom_workflows WHERE id=?", (workflow_id,))
    return {"ok": True}


def templates():
    return [
        {"key": "research", "name": "资料研究", "description": "知识库与消息交叉检索，汇总带来源的结论。",
         "nodes": [
             {"id": "start", "type": "trigger", "title": "手动研究", "config": {"mode": "manual"}, "x": 50, "y": 180},
             {"id": "notes", "type": "knowledge", "title": "查找资料", "config": {"query": "项目"}, "x": 280, "y": 80},
             {"id": "messages", "type": "messages", "title": "查找消息", "config": {"query": "项目"}, "x": 280, "y": 270},
             {"id": "summary", "type": "summary", "title": "研究结论", "config": {"title": "资料研究摘要"}, "x": 540, "y": 180}],
         "edges": [{"source": "start", "target": "notes"}, {"source": "start", "target": "messages"},
                   {"source": "notes", "target": "summary"}, {"source": "messages", "target": "summary"}]},
        {"key": "morning", "name": "晨间简报", "description": "每天汇总重点消息与日程，可绑定自动化执行。",
         "nodes": [
             {"id": "start", "type": "trigger", "title": "定时触发", "config": {"mode": "schedule"}, "x": 50, "y": 180},
             {"id": "messages", "type": "messages", "title": "重点消息", "config": {"query": ""}, "x": 280, "y": 80},
             {"id": "schedule", "type": "schedule", "title": "近期日程", "config": {}, "x": 280, "y": 270},
             {"id": "summary", "type": "summary", "title": "晨间重点", "config": {"title": "晨间重点简报"}, "x": 540, "y": 180}],
         "edges": [{"source": "start", "target": "messages"}, {"source": "start", "target": "schedule"},
                   {"source": "messages", "target": "summary"}, {"source": "schedule", "target": "summary"}]},
        {"key": "draft", "name": "回复草稿", "description": "检索上下文并保存回复草稿，不自动外发。",
         "nodes": [
             {"id": "start", "type": "trigger", "title": "手动触发", "config": {"mode": "manual"}, "x": 50, "y": 160},
             {"id": "messages", "type": "messages", "title": "检索上下文", "config": {"query": ""}, "x": 280, "y": 160},
             {"id": "draft", "type": "draft", "title": "保存草稿", "config": {"title": "回复草稿"}, "x": 540, "y": 160}],
         "edges": [{"source": "start", "target": "messages"}, {"source": "messages", "target": "draft"}]},
    ]


def _records(value):
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        return [value]
    return []


def _messages(query):
    pattern = f"%{query}%" if query else "%"
    return db.q("""SELECT m.id,m.ts,m.conv_title,m.sender,m.text,m.grp,m.channel_key,
        m.account_key,m.conv_key FROM messages m WHERE m.grp!='chatter' AND m.text LIKE ?
        AND EXISTS(SELECT 1 FROM subscriptions s WHERE s.active=1 AND s.channel_key=m.channel_key
        AND s.account_key=m.account_key AND s.conv_key=m.conv_key)
        ORDER BY m.ts DESC,m.id DESC LIMIT 20""", (pattern,))


def _schedule():
    return db.q("""SELECT e.id,e.title,e.start_at,e.status FROM schedule_events e
        LEFT JOIN messages m ON m.id=e.source_msg_id WHERE e.status!='dismissed'
        AND (e.source_msg_id IS NULL OR EXISTS(SELECT 1 FROM subscriptions s WHERE s.active=1
        AND s.channel_key=m.channel_key AND s.account_key=m.account_key AND s.conv_key=m.conv_key))
        AND e.start_at>=? ORDER BY e.start_at LIMIT 20""", (db.now_iso()[:10] + " 00:00",))


def _run_agent(node, inputs):
    goal = node["config"].get("goal") or node["title"]
    evidence = json.dumps(inputs, ensure_ascii=False)[:12000] or "暂无上游结果"
    prompt = (f"请完成工作流步骤「{node['title']}」。\n任务目标：{goal}\n\n"
              f"以下是上游节点提供的真实资料，请仅依据这些资料和授权工具完成本步：\n{evidence}\n\n"
              "输出本步 Markdown 结果，保留关键出处；不要代发消息，不要修改工作区。")
    options = {"work_task_step": True, "session_id": f"workflow-{secrets.token_hex(4)}",
               "model": node["config"].get("model", ""),
               "reasoning_effort": node["config"].get("reasoning_effort", "medium")}
    answer = ""
    for event in agent.flow(prompt, options["session_id"], options):
        if event.get("type") == "delta":
            answer += event.get("text", "")
        elif event.get("type") == "done":
            answer = event.get("content") or answer
            if event.get("error"):
                raise ValueError(event["error"])
        elif event.get("type") == "error":
            raise ValueError(event.get("message") or "智能体步骤执行失败")
    answer = answer.strip() or "本步未生成内容。"
    return {"title": node["title"], "summary": answer.splitlines()[0][:160],
            "content": answer, "records": [], "count": 0}


def _run_node(node, inputs):
    kind, config = node["type"], node["config"]
    if kind == "trigger":
        return {"trigger": config.get("mode", "manual")}
    if kind == "agent":
        return _run_agent(node, inputs)
    if kind == "answer":
        value = inputs[-1] if inputs else []
        if isinstance(value, dict) and value.get("summary"):
            if config.get("title"):
                return {**value, "title": config["title"]}
            return value
        records = _records(value)
        title = config.get("title") or node["title"]
        return {"title": title, "summary": f"{title}：整理 {len(records)} 条结果。",
                "records": records[:50], "count": len(records)}
    if kind == "messages":
        return _messages(config.get("query", ""))
    if kind == "schedule":
        return _schedule()
    if kind == "knowledge":
        query = config.get("query", "")
        local = workbench.search_knowledge(query)
        external = []
        if query:
            pattern = f"%{query}%"
            external = db.q("SELECT id,title,path,kind,substr(content,1,360) excerpt FROM knowledge_items "
                            "WHERE title LIKE ? OR content LIKE ? ORDER BY id DESC LIMIT 10", (pattern, pattern))
        return local + [{**row, "source": f"外部知识 #{row['id']}"} for row in external]
    records = [item for value in inputs for item in _records(value)]
    if kind == "filter":
        keyword = config.get("keyword", "").lower()
        return [item for item in records if not keyword or keyword in json.dumps(item, ensure_ascii=False).lower()]
    if kind == "draft":
        content = "\n\n".join(
            f"## {item.get('title') or item.get('conv_title') or '结果'}\n"
            f"{item.get('text') or item.get('excerpt') or item.get('start_at') or ''}"
            for item in records[:12]) or "暂无可用于草稿的上游结果。"
        title = config.get("title") or "工作流草稿"
        agent.execute_tool("save_draft", {"title": title, "content": content[:20000]}, lambda event: None)
        return {"draft_title": title, "records": len(records)}
    title = config.get("title") or node["title"]
    summary = f"{title}：整理 {len(records)} 条结果。"
    return {"title": title, "summary": summary, "records": records[:50], "count": len(records)}


def execute(key, session_id="", automation_id=0):
    workflow = get(key)
    if not workflow:
        raise ValueError("自定义工作流不存在")
    nodes = {node["id"]: node for node in workflow["nodes"]}
    incoming = {node_id: [] for node_id in nodes}
    children = {node_id: [] for node_id in nodes}
    for edge in workflow["edges"]:
        incoming[edge["target"]].append(edge["source"])
        children[edge["source"]].append(edge["target"])
    remaining = {node_id: len(sources) for node_id, sources in incoming.items()}
    ready = [node_id for node_id in nodes if not remaining[node_id]]
    outputs, steps = {}, []
    while ready:
        current = ready.pop(0)
        node = nodes[current]
        result = _run_node(node, [outputs[source] for source in incoming[current]])
        outputs[current] = result
        steps.append({"name": node["title"], "status": "done", "detail": NODE_TYPES[node["type"]]["desc"]})
        for child in children[current]:
            remaining[child] -= 1
            if not remaining[child]:
                ready.append(child)
    terminal = [node_id for node_id in nodes if not children[node_id]]
    terminal_results = []
    for node_id in terminal:
        value = outputs[node_id]
        if isinstance(value, dict) and value.get("summary"):
            terminal_results.append(value)
        else:
            records = _records(value)
            terminal_results.append({"title": nodes[node_id]["title"],
                                     "summary": f"{nodes[node_id]['title']}：整理 {len(records)} 条结果。",
                                     "records": records[:50], "count": len(records)})
    final = terminal_results[-1] if terminal_results else {
        "summary": f"工作流已完成 {len(steps)} 个节点。", "records": []}
    result = {"id": secrets.token_hex(8), "workflow_id": key, "title": workflow["name"],
              "status": "completed", "steps": steps, "summary": final["summary"],
              "data": final, "graph": {"nodes": workflow["nodes"], "edges": workflow["edges"]}}
    db.ex("INSERT INTO workflow_runs(id,session_id,workflow_id,status,result,created_at,automation_id) VALUES(?,?,?,?,?,?,?)",
          (result["id"], session_id, key, "completed", json.dumps(result, ensure_ascii=False), db.now_iso(), automation_id))
    if session_id:
        db.ex("INSERT INTO chat_messages(role,content,ts,session_id) VALUES(?,?,?,?)",
              ("assistant", final["summary"], db.now_iso(), session_id))
        db.touch_chat_session(session_id)
    return result
