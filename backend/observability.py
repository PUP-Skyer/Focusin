import json
import time

import db

_TOOL_STARTED = {}


def start(request_id, session_id, model="", skill_id="", channel=""):
    db.ex("INSERT INTO agent_turns(request_id,session_id,status,model,skill_id,channel,created_at,updated_at) "
          "VALUES(?,?,?,?,?,?,?,?)", (request_id, session_id, "running", model, skill_id, channel,
                                      db.now_iso(), db.now_iso()))


def event(request_id, event, started=None):
    kind = event.get("type", "")
    name = event.get("name") or ""
    duration_ms = None
    if kind == "tool_start":
        _TOOL_STARTED[(request_id, name)] = time.monotonic()
    elif kind == "tool_end":
        started = _TOOL_STARTED.pop((request_id, name), started)
        if started is not None:
            duration_ms = max(0, round((time.monotonic() - started) * 1000))
    payload = {"text": str(event.get("text") or "")[:500]}
    if kind in ("agent_start", "done"):
        payload = {key: value for key, value in event.items() if key not in ("request_id", "content")}
    elif kind == "round_start":
        payload = {"context": event.get("context") or {}}
    elif kind == "tool_start":
        payload = {"args": event.get("args") or {}}
    elif kind == "approval":
        payload = {"tool": event.get("tool"), "risk": event.get("risk"), "id": event.get("id")}
    db.ex("INSERT INTO agent_events(request_id,type,name,risk,ok,duration_ms,payload_json,created_at) "
          "VALUES(?,?,?,?,?,?,?,?)", (request_id, kind, name, event.get("risk"),
                                      event.get("ok"), duration_ms,
                                      json.dumps(payload, ensure_ascii=False), db.now_iso()))


def llm_call(request_id, round_no, metrics):
    usage = metrics.get("usage") or {}
    details = usage.get("prompt_tokens_details") or {}
    db.ex("INSERT INTO agent_llm_calls(request_id,round_no,model,status,input_tokens,output_tokens,"
          "cached_input_tokens,ttft_ms,duration_ms,error,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
          (request_id, round_no, metrics.get("model") or "", metrics.get("status") or "completed",
           usage.get("prompt_tokens"), usage.get("completion_tokens"), details.get("cached_tokens"),
           metrics.get("ttft_ms"), metrics.get("duration_ms"), str(metrics.get("error") or "")[:500],
           db.now_iso()))


def finish(request_id, status="completed", rounds=0, tool_calls=0, error=""):
    db.ex("UPDATE agent_turns SET status=?,rounds=?,tool_calls=?,error=?,updated_at=? WHERE request_id=?",
          (status, rounds, tool_calls, str(error or "")[:1000], db.now_iso(), request_id))


def context_chars(messages, tools=None):
    content = sum(len(str(message.get("content") or "")) for message in messages)
    return {"total": content, "system": len(str(messages[0].get("content") or "")) if messages else 0,
            "conversation": max(0, content - (len(str(messages[0].get("content") or "")) if messages else 0)),
            "tools": len(json.dumps(tools or [], ensure_ascii=False)), "unit": "characters"}


def metrics(request_id):
    calls = db.q("SELECT * FROM agent_llm_calls WHERE request_id=?", (request_id,))
    reported = [call for call in calls if call.get("input_tokens") is not None or call.get("output_tokens") is not None]
    ttft = [call["ttft_ms"] for call in calls if call.get("ttft_ms") is not None]
    return {"usage_reported": bool(reported), "llm_calls": len(calls),
            "input_tokens": sum(call.get("input_tokens") or 0 for call in reported) if reported else None,
            "output_tokens": sum(call.get("output_tokens") or 0 for call in reported) if reported else None,
            "cached_input_tokens": sum(call.get("cached_input_tokens") or 0 for call in reported) if reported else None,
            "avg_ttft_ms": round(sum(ttft) / len(ttft)) if ttft else None}


def turn_detail(request_id):
    rows = db.q("SELECT t.*,s.title session_title FROM agent_turns t "
                "LEFT JOIN chat_sessions s ON s.id=t.session_id WHERE t.request_id=?", (request_id,))
    if not rows:
        return None
    turn = rows[0]
    turn["events"] = db.q("SELECT * FROM agent_events WHERE request_id=? ORDER BY id", (request_id,))
    for item in turn["events"]:
        try:
            item["payload"] = json.loads(item.pop("payload_json") or "{}")
        except (TypeError, ValueError):
            item["payload"] = {}
    turn["llm_calls"] = db.q("SELECT * FROM agent_llm_calls WHERE request_id=? ORDER BY id", (request_id,))
    return turn
