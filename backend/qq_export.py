import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from pathlib import PurePosixPath

import db
import ingest


ATTACHMENT_DIR = os.path.join(os.path.dirname(__file__), "connectors", "data", "attachments")


class QQExportError(ValueError):
    pass


@dataclass(frozen=True)
class QQAttachment:
    filename: str
    mime: str
    data: bytes


@dataclass(frozen=True)
class QQMessage:
    ts: str
    sender: str
    sender_id: str
    text: str
    attachments: tuple[QQAttachment, ...] = ()


_HEADER = re.compile(r"^(\d{4}-\d{2}-\d{2})\s+(\d{1,2}:\d{2}:\d{2})\s+(.+?)\s*$")
_IDENTITY = re.compile(r"^(.*?)\s*(?:\(([^()]*)\)|<([^<>]*)>)?$")


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise QQExportError("TXT 编码无法识别，请使用 QQ 官方导出的 UTF-8 或 GBK 文件")


def _record_prefix(source_name: str, record: int | None) -> str:
    if record is None:
        return f"{source_name}: "
    return f"{source_name}: 第 {record} 条记录: "


def _normalize_timestamp(date: str, clock: str, source_name: str, record: int | None = None) -> str:
    try:
        parsed = datetime.strptime(f"{date} {clock}", "%Y-%m-%d %H:%M:%S")
    except ValueError as exc:
        raise QQExportError(
            f"{_record_prefix(source_name, record)}无效的日期或时间 {date} {clock}") from exc
    return parsed.strftime("%Y-%m-%d %H:%M:%S")


def parse_txt(data: bytes, source_name: str) -> list[QQMessage]:
    text = _decode_text(data)
    messages = []
    current = None
    content = []
    header_count = 0

    def finish():
        nonlocal current, content
        if current is not None:
            ts, sender, sender_id = current
            body = "\n".join(content).strip("\r\n")
            if body:
                messages.append(QQMessage(ts, sender, sender_id, body))

    for line in text.splitlines():
        match = _HEADER.match(line)
        if match:
            finish()
            header_count += 1
            date, clock, identity = match.groups()
            parsed = _IDENTITY.match(identity)
            sender = (parsed.group(1) or identity).strip()
            sender_id = (parsed.group(2) or parsed.group(3) or "").strip()
            current = (
                _normalize_timestamp(date, clock, source_name, header_count),
                sender,
                sender_id,
            )
            content = []
        elif current is not None:
            content.append(line)
    finish()
    if not messages:
        raise QQExportError("未识别到 QQ TXT 消息，文件格式可能不受支持")
    return messages


@dataclass
class _HtmlNode:
    tag: str
    attrs: dict[str, str]
    children: list[object] = field(default_factory=list)


class _MhtHtmlParser(HTMLParser):
    _VOID_TAGS = {"br", "hr", "img", "input", "link", "meta", "source", "wbr"}
    _IGNORED_TAGS = {"script", "style"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _HtmlNode("", {})
        self._stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = _HtmlNode(tag.lower(), {key.lower(): value or "" for key, value in attrs})
        self._stack[-1].children.append(node)
        if node.tag not in self._VOID_TAGS:
            self._stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag.lower() not in self._VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag = tag.lower()
        for index in range(len(self._stack) - 1, 0, -1):
            if self._stack[index].tag == tag:
                del self._stack[index:]
                return

    def handle_data(self, data):
        if not any(node.tag in self._IGNORED_TAGS for node in self._stack):
            self._stack[-1].children.append(data)


def _decode_mht_html(part) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        raise QQExportError("MHT 中的 HTML 正文无法解码")
    encodings = []
    if part.get_content_charset():
        encodings.append(part.get_content_charset())
    encodings.extend(("utf-8-sig", "gb18030"))
    for encoding in dict.fromkeys(encodings):
        try:
            return payload.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    raise QQExportError("MHT HTML 编码无法识别，请使用 QQ 官方导出文件")


def _normalize_asset_key(value: str) -> str:
    value = value.strip().strip("\"'")
    value = re.sub(r"^cid:", "", value, flags=re.IGNORECASE).strip()
    value = value.strip("{}<>\"'").strip()
    value = re.sub(r"\.dat$", "", value, flags=re.IGNORECASE)
    value = value.strip("{}<>\"'").strip()
    return value.strip().casefold()


def _asset_filename(part, index: int) -> str:
    filename = part.get_filename()
    if not filename:
        location = part.get("Content-Location", "")
        filename = location.replace("\\", "/").rsplit("/", 1)[-1]
    if not filename:
        content_id = re.sub(r"^cid:", "", str(part.get("Content-ID", "")),
                            flags=re.IGNORECASE).strip("<>{} ")
        subtype = re.sub(r"[^a-z0-9]", "", part.get_content_subtype().lower())
        filename = f"{content_id or f'image_{index}'}.{subtype or 'bin'}"
    return filename.replace("\\", "/").rsplit("/", 1)[-1].strip() or f"image_{index}.bin"


def _iter_nodes(node: _HtmlNode):
    for child in node.children:
        if isinstance(child, _HtmlNode):
            yield child
            yield from _iter_nodes(child)


def _node_text(node: _HtmlNode, excluded: frozenset[int] = frozenset()) -> str:
    if id(node) in excluded or node.tag in _MhtHtmlParser._IGNORED_TAGS:
        return ""
    return "".join(
        child if isinstance(child, str) else _node_text(child, excluded)
        for child in node.children
    )


def _has_style(node: _HtmlNode, declaration: str) -> bool:
    return declaration in re.sub(r"\s+", "", node.attrs.get("style", "").lower())


def _iter_export_rows(node: _HtmlNode):
    for child in node.children:
        if not isinstance(child, _HtmlNode):
            continue
        if child.tag != "tr":
            yield from _iter_export_rows(child)
            continue
        yield child
        if any(_has_style(div, "float:left") for div in _iter_nodes(child) if div.tag == "div"):
            continue
        yield from _iter_export_rows(child)


def _render_message_content(node: _HtmlNode, assets: dict[str, QQAttachment]) -> tuple[str, list[QQAttachment]]:
    attachments = []
    stored_digests = set()

    def render(current: _HtmlNode) -> str:
        if current.tag in _MhtHtmlParser._IGNORED_TAGS:
            return ""
        if current.tag == "br":
            return "\n"
        if current.tag == "img":
            source = current.attrs.get("src", "").strip()
            key = _normalize_asset_key(source)
            attachment = assets.get(key)
            filename = attachment.filename if attachment else source.replace("\\", "/").rsplit("/", 1)[-1]
            if attachment:
                # 同一条消息重复引用同一张图只落一份附件，占位符仍逐次保留
                digest = hashlib.sha256(attachment.data).hexdigest()
                if digest not in stored_digests:
                    stored_digests.add(digest)
                    attachments.append(attachment)
            return f"[图片: {filename or '未命名'}]"
        text = "".join(child if isinstance(child, str) else render(child)
                       for child in current.children)
        if current.tag in {"div", "p", "li", "tr"}:
            return f"\n{text}\n"
        return text

    return render(node).replace("\r\n", "\n").strip(), attachments


def _row_clock(row: _HtmlNode, sender: _HtmlNode, content: _HtmlNode, source_name: str,
               record: int | None = None) -> str:
    envelope = _node_text(row, frozenset({id(sender), id(content)})).strip()
    match = re.fullmatch(r"(上午|下午)\s*(\d{1,2}:\d{2}:\d{2})", envelope)
    if not match:
        raise QQExportError(f"{_record_prefix(source_name, record)}MHT 消息缺少有效的上午/下午时间")
    period, clock = match.groups()
    hour, minute, second = (int(value) for value in clock.split(":"))
    if not 1 <= hour <= 12:
        raise QQExportError(f"{_record_prefix(source_name, record)}无效的日期或时间 {clock}")
    if period == "下午" and hour != 12:
        hour += 12
    elif period == "上午" and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute:02d}:{second:02d}"


def _parse_mht(data: bytes, source_name: str) -> tuple[str, list[QQMessage]]:
    try:
        return _read_mht_records(data, source_name)
    except RecursionError as exc:
        raise QQExportError(f"{source_name}: MHT HTML 嵌套层级过深，无法解析该导出文件") from exc


def _read_mht_records(data: bytes, source_name: str) -> tuple[str, list[QQMessage]]:
    try:
        message = BytesParser(policy=policy.default).parsebytes(data)
    except (TypeError, ValueError) as exc:
        raise QQExportError(f"{source_name}: MHT MIME 内容无法解析") from exc

    html_parts = []
    image_parts = []
    for part in message.walk():
        content_type = part.get_content_type().lower()
        if content_type == "text/html":
            html_parts.append(part)
        elif content_type.startswith("image/"):
            image_parts.append(part)
            if len(image_parts) > 200:
                raise QQExportError(f"{source_name}: MHT 内嵌图片超过 200 个")
    if len(html_parts) != 1:
        raise QQExportError(f"{source_name}: MHT 必须包含且仅包含一个 HTML 正文")

    assets = {}
    for index, part in enumerate(image_parts, 1):
        payload = part.get_payload(decode=True)
        if payload is None:
            raise QQExportError(f"{source_name}: MHT 内嵌图片无法解码")
        attachment = QQAttachment(_asset_filename(part, index), part.get_content_type().lower(), payload)
        aliases = [str(part.get("Content-ID", "")), str(part.get("Content-Location", "")),
                   part.get_filename() or "", attachment.filename]
        for alias in aliases:
            key = _normalize_asset_key(alias)
            if key:
                assets.setdefault(key, attachment)
                basename = _normalize_asset_key(alias.replace("\\", "/").rsplit("/", 1)[-1])
                if basename:
                    assets.setdefault(basename, attachment)
        filename_stem = re.sub(r"\.[^.]+$", "", attachment.filename)
        stem_key = _normalize_asset_key(filename_stem)
        if stem_key:
            assets.setdefault(stem_key, attachment)

    parser = _MhtHtmlParser()
    parser.feed(_decode_mht_html(html_parts[0]))
    parser.close()

    title = None
    current_date = None
    messages = []
    # 记录序号取解析器逐行读到的行号，报错时用它把用户指回导出文件的那一行
    for record, row in enumerate(_iter_export_rows(parser.root), 1):
        divs = [node for node in _iter_nodes(row) if node.tag == "div"]
        sender_index = next((index for index, node in enumerate(divs)
                             if _has_style(node, "float:left")), None)
        if sender_index is not None:
            sender_node = divs[sender_index]
            content_node = next((node for node in divs[sender_index + 1:]
                                 if _has_style(node, "padding-left")), None)
            if content_node is None:
                continue
            sender_text = _node_text(sender_node).strip()
            identity = _IDENTITY.fullmatch(sender_text)
            sender = (identity.group(1) if identity else sender_text).strip()
            sender_id = ((identity.group(2) or identity.group(3) or "")
                         if identity else "").strip()
            if not sender:
                continue
            if current_date is None:
                raise QQExportError(f"{source_name}: MHT 消息缺少日期行")
            clock = _row_clock(row, sender_node, content_node, source_name, record)
            text, attachments = _render_message_content(content_node, assets)
            messages.append(QQMessage(
                _normalize_timestamp(current_date, clock, source_name, record),
                sender,
                sender_id,
                text,
                tuple(attachments),
            ))
            continue

        row_text = _node_text(row)
        object_match = re.search(r"消息对象\s*[:：]\s*(\S.*)", row_text)
        if object_match:
            title = object_match.group(1).strip()
        date_marker = re.search(r"日期\s*[:：]", row_text)
        if date_marker:
            date_text = row_text[date_marker.end():].strip()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_text):
                raise QQExportError(
                    f"{_record_prefix(source_name, record)}无效的日期 {date_text or '(空)'}")
            current_date = _normalize_timestamp(date_text, "00:00:00", source_name, record)[:10]

    if not messages:
        raise QQExportError(f"{source_name}: 未识别到 QQ MHT 消息，文件格式可能不受支持")
    fallback_title = PurePosixPath(source_name.replace("\\", "/")).stem or source_name
    return title or fallback_title, messages


def parse_mht(data: bytes, source_name: str) -> list[QQMessage]:
    return _parse_mht(data, source_name)[1]


_MIME_EXTENSIONS = {
    "image/avif": ".avif",
    "image/bmp": ".bmp",
    "image/gif": ".gif",
    "image/heic": ".heic",
    "image/heif": ".heic",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/tiff": ".tiff",
    "image/webp": ".webp",
    "image/x-icon": ".ico",
    "image/x-png": ".png",
}


def _safe_extension(mime: str) -> str:
    return _MIME_EXTENSIONS.get(mime.split(";", 1)[0].strip().lower(), ".bin")


def _store_attachment(attachment: QQAttachment, created_paths: list[str] | None = None) -> dict:
    digest = hashlib.sha256(attachment.data).hexdigest()
    storage_key = f"qq/{digest}{_safe_extension(attachment.mime)}"
    directory = os.path.join(ATTACHMENT_DIR, "qq")
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, os.path.basename(storage_key))
    if not os.path.exists(path):
        with open(path, "wb") as handle:
            handle.write(attachment.data)
        if created_paths is not None:
            created_paths.append(path)
    return {
        "filename": attachment.filename,
        "mime": attachment.mime,
        "size": len(attachment.data),
        "storage_key": storage_key,
    }


def _discard_created_attachments(created_paths: list[str]) -> None:
    for path in created_paths:
        try:
            os.unlink(path)
        except OSError:
            # 清理只是补救：文件已不在或删不掉，都不该顶替本次导入真正的失败原因
            continue


def _dedup_base(conv_key: str, message: QQMessage, attachment_hashes: list[str]) -> str:
    payload = json.dumps(
        [conv_key, message.sender_id, message.sender, message.ts, message.text, attachment_hashes],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def import_export(source_name: str, data: bytes) -> dict:
    suffix = PurePosixPath(source_name.replace("\\", "/")).suffix.lower()
    if suffix not in {".txt", ".mht"}:
        raise QQExportError("仅支持 QQ 官方导出的 .txt 或 .mht 文件")

    if suffix == ".txt":
        title = PurePosixPath(source_name.replace("\\", "/")).stem or source_name
        messages = parse_txt(data, source_name)
    else:
        title, messages = _parse_mht(data, source_name)

    conv_key = "qq-export:" + hashlib.sha256(title.encode("utf-8")).hexdigest()[:16]
    occurrences = {}
    new = 0
    duplicates = 0
    attachment_count = 0
    created_paths: list[str] = []
    conn = db.get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        for message in messages:
            attachment_hashes = [hashlib.sha256(item.data).hexdigest() for item in message.attachments]
            base = _dedup_base(conv_key, message, attachment_hashes)
            occurrence = occurrences.get(base, 0) + 1
            occurrences[base] = occurrence
            dedup_key = f"qq-export:{base}:{occurrence}"

            if conn.execute("SELECT 1 FROM messages WHERE dedup_key=?", (dedup_key,)).fetchone():
                duplicates += 1
                continue

            stored_attachments = [
                _store_attachment(item, created_paths) for item in message.attachments]
            ingest.ingest(
                "qq",
                conv_key,
                title,
                message.sender,
                message.ts,
                message.text,
                dedup_key,
                account_key="official-export",
                attachments=stored_attachments,
                sender_id=message.sender_id,
                conn=conn,
            )
            new += 1
            attachment_count += len(stored_attachments)
        conn.commit()
    except Exception:
        conn.rollback()
        _discard_created_attachments(created_paths)
        raise
    finally:
        conn.close()

    return {
        "ok": True,
        "source": source_name,
        "total": len(messages),
        "new": new,
        "duplicates": duplicates,
        "attachments": attachment_count,
        "conversation": title,
    }
