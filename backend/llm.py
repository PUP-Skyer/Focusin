# -*- coding: utf-8 -*-
"""LLM 网关：OpenAI 兼容 API，流式输出；未配置 Key 时返回不可用，Agent 走规则兜底。"""
import json
import re
import time

import requests

import db
import providers


def config(model=None):
    return providers.resolve_config(model or "")


def custom_models():
    return [model for provider in providers.catalog() for model in provider["models"]]


def available(model=None):
    if model == "local":
        return False
    c = config(model)
    return bool(c["base_url"] and c["api_key"] and c["model"])


def list_models():
    return providers.list_models()


def test_connection(model=None, base_url=None, api_key=None, provider_id=None):
    if model == "local":
        return {"ok": True, "model": "local", "mode": "rules", "latency_ms": 0}
    try:
        c = providers.provider_config(model or "", provider_id)
    except ValueError as exc:
        return {"ok": False, "model": model or "", "error": str(exc)}
    if base_url is not None:
        c["base_url"] = str(base_url).strip()
    if api_key is not None:
        c["api_key"] = str(api_key).strip()
    if not (c["base_url"] and c["api_key"] and c["model"]):
        return {"ok": False, "model": c["model"], "error": "请先完整填写 Base URL、API Key 和模型名称"}
    started = time.monotonic()
    try:
        resp = requests.post(
            c["base_url"].rstrip("/") + "/chat/completions",
            headers={"Authorization": f"Bearer {c['api_key']}"},
            json={"model": c["model"], "messages": [
                {"role": "user", "content": "Reply with OK only."}],
                "stream": False, "max_tokens": 8},
            timeout=(5, 25))
        resp.raise_for_status()
        reply = resp.json()["choices"][0]["message"].get("content", "")
        return {"ok": True, "model": c["model"], "latency_ms": round((time.monotonic() - started) * 1000),
                "reply": str(reply)[:40]}
    except (requests.RequestException, ValueError, KeyError) as exc:
        if isinstance(exc, requests.HTTPError):
            status = getattr(exc.response, "status_code", None)
            if status == 401:
                error = "认证失败（HTTP 401），请检查 API Key。"
            elif status == 404:
                error = "接口或模型不存在（HTTP 404），请检查 Base URL 和模型名称。"
            else:
                error = f"服务返回 HTTP {status or '错误'}，请检查 Base URL、模型名称和 API Key。"
        elif isinstance(exc, requests.Timeout):
            error = "连接超时，请检查网络、代理或服务商状态后重试。"
        elif isinstance(exc, requests.ConnectionError):
            error = "无法连接服务，请检查 Base URL、网络或代理设置。"
        elif isinstance(exc, (ValueError, KeyError)):
            error = "服务响应格式不完整，请确认接口兼容 OpenAI Chat Completions。"
        else:
            error = "请求失败，请检查 Base URL、网络或代理设置。"
        return {"ok": False, "model": c["model"],
                "latency_ms": round((time.monotonic() - started) * 1000), "error": error}


def run(messages, tools=None, on_delta=None, model=None, reasoning_effort="", on_reasoning=None,
        on_metrics=None):
    """一次对话调用，流式转发文本与推理增量，返回 (最终文本, 工具调用列表)。"""
    c = config(model)
    payload = {"model": c["model"], "messages": messages, "stream": True,
               "stream_options": {"include_usage": True}}
    if tools:
        payload["tools"] = tools
    if reasoning_effort in ("low", "medium", "high"):
        payload["reasoning_effort"] = reasoning_effort
    started = time.monotonic()
    metrics = {"model": c["model"], "status": "completed", "usage": None,
               "ttft_ms": None, "duration_ms": None, "error": ""}
    try:
        try:
            resp = requests.post(
                c["base_url"].rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {c['api_key']}"},
                json=payload, stream=True, timeout=(15, 300))
            resp.raise_for_status()
        except requests.HTTPError as exc:
            response = exc.response
            if (response is None or response.status_code != 400 or "stream_options" not in payload
                    or "stream_options" not in str(response.text).lower()):
                raise
            payload.pop("stream_options", None)
            resp = requests.post(
                c["base_url"].rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {c['api_key']}"},
                json=payload, stream=True, timeout=(15, 300))
            resp.raise_for_status()
        resp.encoding = "utf-8"

        text_parts, tool_acc = [], {}

        for raw in resp.iter_lines(decode_unicode=True):
            if not raw or not raw.startswith("data:"):
                continue
            data = raw[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except json.JSONDecodeError:
                continue
            usage = chunk.get("usage")
            if isinstance(usage, dict):
                metrics["usage"] = {
                    "prompt_tokens": usage.get("prompt_tokens"),
                    "completion_tokens": usage.get("completion_tokens"),
                    "prompt_tokens_details": usage.get("prompt_tokens_details") or {},
                }
            delta = chunk["choices"][0].get("delta", {}) if chunk.get("choices") else {}
            if delta.get("content"):
                if metrics["ttft_ms"] is None:
                    metrics["ttft_ms"] = max(0, round((time.monotonic() - started) * 1000))
                text_parts.append(delta["content"])
                if on_delta:
                    on_delta(delta["content"])
            reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
            if reasoning and on_reasoning:
                on_reasoning(reasoning)
            for tc in delta.get("tool_calls") or []:
                idx = tc.get("index", 0)
                slot = tool_acc.setdefault(idx, {"id": None, "name": "", "args": ""})
                if tc.get("id"):
                    slot["id"] = tc["id"]
                if tc.get("function", {}).get("name"):
                    slot["name"] += tc["function"]["name"]
                if tc.get("function", {}).get("arguments"):
                    slot["args"] += tc["function"]["arguments"]

        tool_calls = [t for t in tool_acc.values() if t["name"]]
        return "".join(text_parts), tool_calls
    except Exception as exc:
        metrics["status"] = "failed"
        metrics["error"] = str(exc)[:500]
        raise
    finally:
        metrics["duration_ms"] = max(0, round((time.monotonic() - started) * 1000))
        if on_metrics:
            on_metrics(metrics)


def _extract_json_object(text):
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("LLM 返回内容为空")
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw, flags=re.I)
    if fenced:
        raw = fenced.group(1).strip()
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        parsed = json.loads(raw[start:end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("无法从 LLM 响应中解析 JSON 对象")


def complete_json(messages, model=None, temperature=0.1, max_tokens=800, timeout=(8, 35)):
    """非流式结构化 JSON 对话调用；自动兼容不支持 response_format 的 OpenAI 兼容接口。"""
    c = config(model)
    if not (c["base_url"] and c["api_key"] and c["model"]):
        raise RuntimeError("未配置可用的 LLM 服务")
    url = c["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {c['api_key']}"}
    payload = {
        "model": c["model"],
        "messages": messages,
        "stream": False,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        resp.raise_for_status()
    except requests.HTTPError as exc:
        response = exc.response
        if response is not None and response.status_code == 400 and "response_format" in payload:
            payload.pop("response_format", None)
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            resp.raise_for_status()
        else:
            raise
    data = resp.json()
    content = data["choices"][0]["message"].get("content", "")
    return _extract_json_object(content)


def embedding_config(model=None):
    """解析向量模型配置：优先读取显式设置的 embedding_model，未设置则默认不强制远端调用。"""
    c = config()
    emb_model = (model or db.get_setting("embedding_model", "") or "").strip()
    emb_base_url = (db.get_setting("embedding_base_url", "") or c["base_url"] or "").strip()
    emb_api_key = (db.get_setting("embedding_api_key", "") or c["api_key"] or "").strip()
    return {"base_url": emb_base_url, "api_key": emb_api_key, "model": emb_model}


def embedding_available(model=None):
    c = embedding_config(model)
    return bool(c["base_url"] and c["api_key"] and c["model"])


def embed(texts, model=None, timeout=(8, 25)):
    """调用 OpenAI 兼容 /embeddings 接口，返回 float 向量列表。"""
    items = [str(t or "")[:6000] for t in texts]
    if not items:
        return []
    c = embedding_config(model)
    if not (c["base_url"] and c["api_key"] and c["model"]):
        raise RuntimeError("未配置远端 Embedding 模型")
    resp = requests.post(
        c["base_url"].rstrip("/") + "/embeddings",
        headers={"Authorization": f"Bearer {c['api_key']}"},
        json={"model": c["model"], "input": items},
        timeout=timeout,
    )
    resp.raise_for_status()
    payload = resp.json()
    rows = sorted(payload.get("data") or [], key=lambda item: item.get("index", 0))
    vectors = [row.get("embedding") for row in rows if isinstance(row.get("embedding"), list)]
    if len(vectors) != len(items):
        raise ValueError("Embedding 接口返回的向量数量不匹配")
    return vectors
