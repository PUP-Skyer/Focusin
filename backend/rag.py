# -*- coding: utf-8 -*-
"""FTS5 + 向量混合 RAG 检索引擎（支持中英文分词、增量索引、RRF 融合排序）。"""
import array
import hashlib
import json
import math
import re
import sqlite3
from contextlib import closing

import db
import doc_parser
import llm

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

LOCAL_EMBEDDING_MODEL = "local-hash-v1"
LOCAL_EMBEDDING_DIM = 256
CHUNK_SIZE = 500
CHUNK_OVERLAP = 80
MAX_CHUNKS_PER_DOC = 160

_STOP_PHRASES = (
    "帮我", "请问", "一下", "什么", "怎么", "哪里", "哪些", "有没有",
    "到底", "关于", "说了", "说啥", "查一下", "找一下", "看看",
)
_EN_WORD_RE = re.compile(r"[a-z0-9_+#.-]{2,}", re.I)
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")


def tokenize_for_fts(text, max_tokens=1600):
    """生成面向 SQLite FTS5 的中英文混合词元串（中文 2/3-gram + 英文数字词元）。"""
    raw = str(text or "").strip().lower()
    if not raw:
        return ""
    tokens = []
    for word in _EN_WORD_RE.findall(raw):
        cleaned = word.strip(".-_")
        if len(cleaned) >= 2:
            tokens.append(cleaned)
    for run in _CJK_RUN_RE.findall(raw):
        length = len(run)
        if length == 1:
            tokens.append(run)
        else:
            for i in range(length - 1):
                tokens.append(run[i:i + 2])
            for i in range(length - 2):
                tokens.append(run[i:i + 3])
        if len(tokens) >= max_tokens:
            break
    if not tokens:
        return raw[:400]
    return " ".join(tokens[:max_tokens])


def _query_terms(query):
    raw = str(query or "").strip().lower()
    if not raw:
        return []
    cleaned = raw
    for phrase in _STOP_PHRASES:
        cleaned = cleaned.replace(phrase, " ")
    cleaned = re.sub(r"[，。,.！!？?、；;：:\"'()（）\[\]【】]+", " ", cleaned).strip()
    if not cleaned:
        cleaned = raw
    terms = []
    for word in _EN_WORD_RE.findall(cleaned):
        item = word.strip(".-_")
        if len(item) >= 2:
            terms.append(item)
    for run in _CJK_RUN_RE.findall(cleaned):
        if len(run) <= 2:
            terms.append(run)
        else:
            for i in range(len(run) - 1):
                terms.append(run[i:i + 2])
            if len(run) <= 6:
                for i in range(len(run) - 2):
                    terms.append(run[i:i + 3])
    return list(dict.fromkeys(t for t in terms if t))[:24]


def _build_fts_query(query):
    terms = _query_terms(query)
    if not terms:
        return ""
    escaped = ['"' + term.replace('"', '""') + '"' for term in terms]
    return " OR ".join(escaped)


def _local_hash_embedding(text):
    """本地确定性特征哈希向量（256 维 L2 归一化），在无远端 Embedding API 时兜底。"""
    vec = [0.0] * LOCAL_EMBEDDING_DIM
    raw = str(text or "").strip().lower()
    if not raw:
        return vec

    features = []
    for word in _EN_WORD_RE.findall(raw):
        cleaned = word.strip(".-_")
        if len(cleaned) >= 2:
            features.append(("w:" + cleaned, 2.0))
            if len(cleaned) >= 4:
                for i in range(len(cleaned) - 2):
                    features.append(("c:" + cleaned[i:i + 3], 0.6))
    for run in _CJK_RUN_RE.findall(raw):
        length = len(run)
        for ch in run:
            features.append(("u:" + ch, 0.5))
        for i in range(length - 1):
            features.append(("b:" + run[i:i + 2], 1.6))
        for i in range(length - 2):
            features.append(("t:" + run[i:i + 3], 2.0))

    if not features:
        return vec

    for feat, weight in features[:2400]:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % LOCAL_EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[bucket] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 1e-9:
        inv = 1.0 / norm
        vec = [v * inv for v in vec]
    return vec


def _normalize_vector(values):
    floats = [float(v) for v in values]
    norm = math.sqrt(sum(v * v for v in floats))
    if norm > 1e-9:
        inv = 1.0 / norm
        floats = [v * inv for v in floats]
    return floats


def _pack_vector(values):
    arr = array.array("f", values)
    return arr.tobytes()


def _unpack_vector(blob):
    arr = array.array("f")
    arr.frombytes(blob)
    return arr


def embed_texts(texts):
    """生成向量列表，返回 (model_name, dim, list_of_normalized_vectors)。"""
    items = [str(t or "") for t in texts]
    if not items:
        return LOCAL_EMBEDDING_MODEL, LOCAL_EMBEDDING_DIM, []
    if llm.embedding_available():
        try:
            cfg = llm.embedding_config()
            raw_vectors = llm.embed(items, model=cfg["model"])
            normed = [_normalize_vector(v) for v in raw_vectors]
            if normed and normed[0]:
                return cfg["model"], len(normed[0]), normed
        except Exception:  # noqa: BLE001
            pass
    vectors = [_local_hash_embedding(item) for item in items]
    return LOCAL_EMBEDDING_MODEL, LOCAL_EMBEDDING_DIM, vectors


def chunk_text(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """按段落与句子边界切分长文本，保留滑动窗口重叠。"""
    cleaned = str(text or "").replace("\r\n", "\n").strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", cleaned) if p.strip()]
    chunks = []
    current = ""

    def flush_long(block):
        start = 0
        step = max(80, chunk_size - overlap)
        while start < len(block) and len(chunks) < MAX_CHUNKS_PER_DOC:
            end = min(len(block), start + chunk_size)
            if end < len(block):
                for sep in ("。", "！", "？", "\n", ". ", "; ", "；"):
                    pos = block.rfind(sep, start + chunk_size // 2, end)
                    if pos > start:
                        end = pos + len(sep)
                        break
            piece = block[start:end].strip()
            if piece:
                chunks.append(piece)
            if end >= len(block):
                break
            start = max(start + 1, end - overlap)

    for para in paragraphs:
        if len(chunks) >= MAX_CHUNKS_PER_DOC:
            break
        if len(para) > chunk_size:
            if current:
                chunks.append(current)
                current = ""
            flush_long(para)
        elif not current:
            current = para
        elif len(current) + 2 + len(para) <= chunk_size:
            current = current + "\n\n" + para
        else:
            chunks.append(current)
            tail = current[-overlap:].strip() if overlap > 0 and len(current) > overlap else ""
            current = (tail + "\n" + para).strip() if tail and len(tail) + len(para) + 1 <= chunk_size else para
    if current and len(chunks) < MAX_CHUNKS_PER_DOC:
        chunks.append(current)
    return chunks


def _content_hash(title, content, meta):
    payload = json.dumps({"title": title, "content": content, "meta": meta},
                         ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def delete_source(source_type, source_id):
    source_id = str(source_id)
    with closing(db.get_conn()) as conn:
        ids = [row["id"] for row in conn.execute(
            "SELECT id FROM rag_chunks WHERE source_type=? AND source_id=?",
            (source_type, source_id))]
        if ids:
            marks = ",".join("?" for _ in ids)
            conn.execute(f"DELETE FROM rag_chunks_fts WHERE rowid IN ({marks})", ids)
            conn.execute(f"DELETE FROM rag_chunks WHERE id IN ({marks})", ids)
            conn.commit()
    return len(ids)


def index_document(source_type, source_id, title, content, meta=None, force=False):
    """将单条文档/消息/附件切分并写入 rag_chunks + rag_chunks_fts。"""
    source_id = str(source_id)
    title = str(title or "").strip()[:240]
    content = str(content or "").strip()
    meta = meta or {}
    if not content and not title:
        delete_source(source_type, source_id)
        return 0

    digest = _content_hash(title, content, meta)
    target_model = llm.embedding_config()["model"] if llm.embedding_available() else LOCAL_EMBEDDING_MODEL
    if not force:
        existing = db.q(
            "SELECT content_hash, embedding_model FROM rag_chunks "
            "WHERE source_type=? AND source_id=? ORDER BY chunk_index LIMIT 1",
            (source_type, source_id),
        )
        if existing and existing[0]["content_hash"] == digest and existing[0]["embedding_model"] == target_model:
            return 0

    pieces = chunk_text(content) if content else [title]
    embed_inputs = [f"{title}\n{piece}" if title else piece for piece in pieces]
    model_name, dim, vectors = embed_texts(embed_inputs)
    meta_json = json.dumps(meta, ensure_ascii=False)
    now = db.now_iso()

    with closing(db.get_conn()) as conn:
        old_ids = [row["id"] for row in conn.execute(
            "SELECT id FROM rag_chunks WHERE source_type=? AND source_id=?",
            (source_type, source_id))]
        if old_ids:
            marks = ",".join("?" for _ in old_ids)
            conn.execute(f"DELETE FROM rag_chunks_fts WHERE rowid IN ({marks})", old_ids)
            conn.execute(f"DELETE FROM rag_chunks WHERE id IN ({marks})", old_ids)

        for idx, (piece, vector) in enumerate(zip(pieces, vectors)):
            tokens = tokenize_for_fts(f"{title} {piece}")
            blob = _pack_vector(vector)
            cur = conn.execute(
                "INSERT INTO rag_chunks(source_type, source_id, chunk_index, title, content, tokens, "
                "meta_json, content_hash, embedding_model, embedding_dim, embedding_blob, updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (source_type, source_id, idx, title, piece, tokens, meta_json, digest,
                 model_name, dim, blob, now),
            )
            rowid = cur.lastrowid
            conn.execute(
                "INSERT INTO rag_chunks_fts(rowid, title, content, tokens) VALUES(?,?,?,?)",
                (rowid, title, piece, tokens),
            )
        conn.commit()
    return len(pieces)


def index_message(msg, force=False):
    if not msg:
        return 0
    title = f"{msg.get('conv_title') or ''} {msg.get('sender') or ''}".strip()
    meta = {
        "channel_key": msg.get("channel_key") or "",
        "account_key": msg.get("account_key") or "",
        "conv_key": msg.get("conv_key") or "",
        "conv_title": msg.get("conv_title") or "",
        "sender": msg.get("sender") or "",
        "ts": msg.get("ts") or "",
        "grp": msg.get("grp") or "",
    }
    return index_document("message", msg["id"], title, msg.get("text") or "", meta=meta, force=force)


def index_knowledge_doc(doc, force=False):
    if not doc:
        return 0
    meta = {
        "source": doc.get("source") or "本地知识库",
        "created_at": doc.get("created_at") or "",
        "kind": "document",
    }
    return index_document("knowledge_doc", doc["id"], doc.get("title") or "", doc.get("content") or "",
                          meta=meta, force=force)


def index_knowledge_item(item, source_name="", force=False):
    if not item or item.get("kind") not in ("markdown", "text", "ima-document"):
        return 0
    meta = {
        "source_id": item.get("source_id"),
        "source": source_name or item.get("source_name") or "外部知识库",
        "path": item.get("path") or "",
        "kind": item.get("kind") or "document",
        "updated_at": item.get("updated_at") or "",
    }
    return index_document("knowledge_item", item["id"], item.get("title") or "", item.get("content") or "",
                          meta=meta, force=force)


def index_chat_attachment(row, path, force=False):
    if not row or not doc_parser.is_supported(path):
        return 0
    parsed = doc_parser.extract_text(path, max_chars=120000)
    if not parsed["ok"] or not parsed["text"]:
        return 0
    meta = {
        "session_id": row.get("session_id") or "",
        "name": row.get("name") or "",
        "relative_path": row.get("relative_path") or row.get("name") or "",
        "mime": row.get("mime") or "",
        "size": row.get("size") or 0,
        "kind": parsed["kind"],
    }
    return index_document("chat_attachment", row["id"], row.get("relative_path") or row.get("name") or "",
                          parsed["text"], meta=meta, force=force)


def sync_all(force=False, uploads_base=None):
    """增量同步全库消息、知识库文档、知识库条目与聊天附件到混合索引。"""
    indexed = {"messages": 0, "knowledge_docs": 0, "knowledge_items": 0, "chat_attachments": 0}
    for msg in db.q("SELECT * FROM messages"):
        if index_message(msg, force=force):
            indexed["messages"] += 1
    for doc in db.q("SELECT * FROM knowledge_docs"):
        if index_knowledge_doc(doc, force=force):
            indexed["knowledge_docs"] += 1
    for item in db.q(
        "SELECT i.*, s.name AS source_name FROM knowledge_items i "
        "JOIN knowledge_sources s ON s.id = i.source_id WHERE s.active = 1 "
        "AND i.kind IN ('markdown','text','ima-document')"
    ):
        if index_knowledge_item(item, source_name=item.get("source_name") or "", force=force):
            indexed["knowledge_items"] += 1
    if uploads_base is not None:
        from pathlib import Path
        base = Path(uploads_base)
        for row in db.q("SELECT * FROM chat_attachments"):
            target = base / row["storage_key"]
            if target.is_file() and index_chat_attachment(row, target, force=force):
                indexed["chat_attachments"] += 1
    return indexed


def _active_subscriptions():
    rows = db.q("SELECT channel_key, account_key, conv_key FROM subscriptions WHERE active=1")
    return {(r["channel_key"], r["account_key"] or "", r["conv_key"]) for r in rows}


def _passes_filters(row, meta, channel="", session_id="", subscribed_set=None, exclude_chatter=False):
    st = row["source_type"]
    if st == "message":
        if channel and meta.get("channel_key") != channel:
            return False
        if exclude_chatter and meta.get("grp") == "chatter":
            return False
        if subscribed_set is not None:
            key = (meta.get("channel_key") or "", meta.get("account_key") or "", meta.get("conv_key") or "")
            if key not in subscribed_set:
                return False
    elif st == "chat_attachment":
        if session_id and meta.get("session_id") != session_id:
            return False
    return True


def _make_excerpt(content, terms, limit=320):
    text = str(content or "").strip()
    if len(text) <= limit:
        return text
    lower = text.lower()
    pos = -1
    for term in terms:
        idx = lower.find(term.lower())
        if idx >= 0 and (pos < 0 or idx < pos):
            pos = idx
    if pos < 0:
        return text[:limit] + "…"
    start = max(0, pos - 60)
    end = min(len(text), start + limit)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    return prefix + text[start:end].strip() + suffix


def hybrid_search(query, source_types=None, limit=10, channel="", session_id="",
                  subscribed_only=False, exclude_chatter=False,
                  fts_weight=1.0, vec_weight=1.0, rrf_k=60):
    """执行 FTS5 BM25 + 向量余弦相似度混合检索，通过 RRF 融合排序。"""
    query = str(query or "").strip()
    if not query:
        return []
    limit = max(1, min(int(limit or 10), 50))
    source_types = list(source_types) if source_types else None
    subscribed_set = _active_subscriptions() if subscribed_only else None
    terms = _query_terms(query)

    type_clause = ""
    type_params = []
    if source_types:
        marks = ",".join("?" for _ in source_types)
        type_clause = f" AND c.source_type IN ({marks})"
        type_params = list(source_types)

    # 1) FTS5 BM25 召回
    fts_ranks = {}
    fts_raw_scores = {}
    fts_query = _build_fts_query(query)
    if fts_query:
        try:
            fts_rows = db.q(
                "SELECT c.id, c.source_type, c.source_id, c.chunk_index, c.title, c.content, c.meta_json, "
                "bm25(rag_chunks_fts, 2.0, 1.0, 1.5) AS bm25_score "
                "FROM rag_chunks_fts "
                "JOIN rag_chunks c ON c.id = rag_chunks_fts.rowid "
                f"WHERE rag_chunks_fts MATCH ?{type_clause} "
                "ORDER BY bm25_score ASC LIMIT ?",
                [fts_query, *type_params, max(limit * 8, 60)],
            )
        except sqlite3.OperationalError:
            fts_rows = []
        rank = 0
        for row in fts_rows:
            try:
                meta = json.loads(row.get("meta_json") or "{}")
            except (TypeError, ValueError):
                meta = {}
            if not _passes_filters(row, meta, channel=channel, session_id=session_id,
                                   subscribed_set=subscribed_set, exclude_chatter=exclude_chatter):
                continue
            rank += 1
            fts_ranks[row["id"]] = rank
            fts_raw_scores[row["id"]] = -float(row["bm25_score"] or 0.0)

    # 2) 向量余弦相似度召回
    vec_ranks = {}
    vec_raw_scores = {}
    q_model, q_dim, q_vecs = embed_texts([query])
    q_vec = q_vecs[0] if q_vecs else None
    if q_vec:
        where_vec = "WHERE c.embedding_blob IS NOT NULL AND c.embedding_model=? AND c.embedding_dim=?"
        vec_params = [q_model, q_dim]
        if source_types:
            marks = ",".join("?" for _ in source_types)
            where_vec += f" AND c.source_type IN ({marks})"
            vec_params.extend(source_types)
        cand_rows = db.q(
            f"SELECT c.id, c.source_type, c.source_id, c.meta_json, c.embedding_blob "
            f"FROM rag_chunks c {where_vec}",
            vec_params,
        )
        filtered_ids = []
        filtered_blobs = []
        for row in cand_rows:
            try:
                meta = json.loads(row.get("meta_json") or "{}")
            except (TypeError, ValueError):
                meta = {}
            if not _passes_filters(row, meta, channel=channel, session_id=session_id,
                                   subscribed_set=subscribed_set, exclude_chatter=exclude_chatter):
                continue
            blob = row.get("embedding_blob")
            if blob and len(blob) == q_dim * 4:
                filtered_ids.append(row["id"])
                filtered_blobs.append(blob)

        if filtered_ids:
            scored = []
            if np is not None:
                mat = np.frombuffer(b"".join(filtered_blobs), dtype=np.float32).reshape(len(filtered_ids), q_dim)
                qv = np.asarray(q_vec, dtype=np.float32)
                sims = mat @ qv
                top_k = min(len(filtered_ids), max(limit * 8, 60))
                order = np.argsort(-sims)[:top_k]
                for idx in order:
                    sim = float(sims[int(idx)])
                    if sim >= 0.08:
                        scored.append((filtered_ids[int(idx)], sim))
            else:
                for cid, blob in zip(filtered_ids, filtered_blobs):
                    vec = _unpack_vector(blob)
                    sim = sum(a * b for a, b in zip(q_vec, vec))
                    if sim >= 0.08:
                        scored.append((cid, float(sim)))
                scored.sort(key=lambda item: item[1], reverse=True)
                scored = scored[:max(limit * 8, 60)]

            for rank_idx, (cid, sim) in enumerate(scored, 1):
                vec_ranks[cid] = rank_idx
                vec_raw_scores[cid] = sim

    # 3) RRF 融合排序
    candidate_ids = list(set(fts_ranks) | set(vec_ranks))
    if not candidate_ids:
        return []

    marks = ",".join("?" for _ in candidate_ids)
    chunk_map = {
        row["id"]: row
        for row in db.q(
            f"SELECT id, source_type, source_id, chunk_index, title, content, meta_json, updated_at "
            f"FROM rag_chunks WHERE id IN ({marks})",
            candidate_ids,
        )
    }

    fused = []
    for cid in candidate_ids:
        row = chunk_map.get(cid)
        if not row:
            continue
        f_rank = fts_ranks.get(cid)
        v_rank = vec_ranks.get(cid)
        score = 0.0
        if f_rank is not None:
            score += fts_weight / (rrf_k + f_rank)
        if v_rank is not None:
            score += vec_weight / (rrf_k + v_rank)
        if f_rank is not None and v_rank is not None:
            mode = "hybrid"
        elif f_rank is not None:
            mode = "fts"
        else:
            mode = "vector"
        try:
            meta = json.loads(row.get("meta_json") or "{}")
        except (TypeError, ValueError):
            meta = {}
        fused.append({
            "chunk_id": cid,
            "source_type": row["source_type"],
            "source_id": row["source_id"],
            "chunk_index": row["chunk_index"],
            "title": row["title"],
            "content": row["content"],
            "excerpt": _make_excerpt(row["content"], terms),
            "meta": meta,
            "score": round(score, 6),
            "fts_score": round(fts_raw_scores.get(cid, 0.0), 4),
            "vector_score": round(vec_raw_scores.get(cid, 0.0), 4),
            "match_mode": mode,
            "updated_at": row["updated_at"],
        })

    fused.sort(key=lambda item: (item["score"], item["vector_score"], item["fts_score"]), reverse=True)

    # 按 (source_type, source_id) 去重，保留最高分 chunk
    deduped = []
    seen = set()
    for item in fused:
        key = (item["source_type"], item["source_id"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
        if len(deduped) >= limit:
            break
    return deduped


def search_messages(query, channel="", limit=8, subscribed_only=True, exclude_chatter=True):
    """混合 RAG 检索消息，返回消息行列表（附带 rag_score 与 match_mode）。"""
    hits = hybrid_search(
        query,
        source_types=["message"],
        limit=limit,
        channel=channel,
        subscribed_only=subscribed_only,
        exclude_chatter=exclude_chatter,
    )
    if not hits:
        return []
    msg_ids = [int(h["source_id"]) for h in hits if str(h["source_id"]).isdigit()]
    if not msg_ids:
        return []
    marks = ",".join("?" for _ in msg_ids)
    rows_by_id = {row["id"]: row for row in db.q(f"SELECT * FROM messages WHERE id IN ({marks})", msg_ids)}
    ordered = []
    for hit in hits:
        if not str(hit["source_id"]).isdigit():
            continue
        msg = rows_by_id.get(int(hit["source_id"]))
        if not msg:
            continue
        ordered.append({
            **msg,
            "rag_score": hit["score"],
            "match_mode": hit["match_mode"],
        })
    return ordered


def search_knowledge(query, limit=20):
    """混合 RAG 检索知识库（knowledge_docs + knowledge_items）。"""
    hits = hybrid_search(
        query,
        source_types=["knowledge_doc", "knowledge_item"],
        limit=limit,
    )
    results = []
    for hit in hits:
        meta = hit["meta"]
        doc_id = int(hit["source_id"]) if str(hit["source_id"]).isdigit() else hit["source_id"]
        results.append({
            "id": doc_id,
            "title": hit["title"],
            "source": meta.get("source") or "本地知识库",
            "created_at": meta.get("created_at") or meta.get("updated_at") or hit["updated_at"] or "",
            "excerpt": hit["excerpt"],
            "kind": meta.get("kind") or "document",
            "score": hit["score"],
            "match_mode": hit["match_mode"],
        })
    return results


def search_attachments(query, session_id="", limit=8):
    """混合 RAG 检索聊天上传的附件（支持 PDF/Word/Excel/文本）。"""
    return hybrid_search(
        query,
        source_types=["chat_attachment"],
        limit=limit,
        session_id=session_id,
    )


def stats():
    rows = db.q(
        "SELECT source_type, embedding_model, COUNT(*) AS chunks, COUNT(DISTINCT source_id) AS docs "
        "FROM rag_chunks GROUP BY source_type, embedding_model ORDER BY source_type"
    )
    total_chunks = sum(r["chunks"] for r in rows)
    return {
        "total_chunks": total_chunks,
        "embedding_mode": "remote" if llm.embedding_available() else "local",
        "embedding_model": llm.embedding_config()["model"] if llm.embedding_available() else LOCAL_EMBEDDING_MODEL,
        "breakdown": rows,
    }
