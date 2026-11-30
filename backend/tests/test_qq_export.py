import ast
import hashlib
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from pathlib import Path
from unittest import mock
from unittest.mock import patch

import db
import qq_export
from qq_export import QQExportError, _parse_mht, parse_mht, parse_txt


def imported_module_roots(module) -> set[str]:
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            names.add(node.module)
    return {".".join(name.split(".")[:1]) for name in names}


class TxtParserTests(unittest.TestCase):
    def test_parses_headers_multiline_content_and_sender_ids(self):
        raw = (
            "===\nQQ 自动生成的文件头\n===\n\n"
            "2026-11-28 09:05:03 产品群(10001)\n"
            "周五下午 3 点开会\n第二行\n\n"
            "2026-11-28 09:06:00 小明(10002)\n收到\n"
        ).encode("utf-8")

        messages = parse_txt(raw, "产品群.txt")

        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0].ts, "2026-11-28 09:05:03")
        self.assertEqual(messages[0].sender, "产品群")
        self.assertEqual(messages[0].sender_id, "10001")
        self.assertEqual(messages[0].text, "周五下午 3 点开会\n第二行")
        self.assertEqual(messages[1].sender_id, "10002")

    def test_rejects_text_without_message_headers(self):
        with self.assertRaises(QQExportError):
            parse_txt("这不是 QQ 消息记录".encode("utf-8"), "empty.txt")

    def test_normalizes_single_digit_hour(self):
        raw = "2026-11-28 9:05:03 小明(10002)\n收到\n".encode("utf-8")

        messages = parse_txt(raw, "产品群.txt")

        self.assertEqual(messages[0].ts, "2026-11-28 09:05:03")

    def test_rejects_invalid_timestamp_even_without_message_body(self):
        raw = (
            "2026-02-30 09:05:03 小明(10002)\n"
            "2026-11-28 09:06:00 小明(10002)\n收到\n"
        ).encode("utf-8")

        with self.assertRaises(QQExportError):
            parse_txt(raw, "产品群.txt")

    def test_rejects_invalid_dates_and_clocks(self):
        timestamps = (
            "2026-02-30 09:05:03",
            "2026-11-28 24:05:03",
            "2026-11-28 09:60:03",
            "2026-11-28 09:05:60",
        )
        for timestamp in timestamps:
            with self.subTest(timestamp=timestamp):
                raw = f"{timestamp} 小明(10002)\n收到\n".encode("utf-8")
                with self.assertRaises(QQExportError):
                    parse_txt(raw, "产品群.txt")

    def test_rejected_header_reports_which_record_it_was(self):
        raw = (
            "2026-11-28 09:05:03 小明(10002)\n收到\n"
            "2026-11-28 09:06:00 小明(10002)\n好的\n"
            "2026-02-30 09:07:00 小明(10002)\n坏日期\n"
        ).encode("utf-8")

        with self.assertRaises(QQExportError) as caught:
            parse_txt(raw, "产品群.txt")

        message = str(caught.exception)
        self.assertIn("产品群.txt: 第 3 条记录: ", message)
        self.assertIn("无效的日期或时间 2026-02-30 09:07:00", message)

    def test_first_record_ordinal_starts_at_one(self):
        raw = "2026-11-28 25:05:03 小明(10002)\n收到\n".encode("utf-8")

        with self.assertRaises(QQExportError) as caught:
            parse_txt(raw, "产品群.txt")

        self.assertIn("产品群.txt: 第 1 条记录: ", str(caught.exception))


def make_mht() -> bytes:
    html = """<html><head><title>QQ Message</title></head><body>
    <table><tr><td><div>消息对象: 产品群</div></td></tr>
    <tr><td><div style="color:#3568BB">日期: 2026-11-28</div></td></tr>
    <tr><td><div style="float:left;margin-right:6px;">小明(10002)</div>下午3:05:03</div>
    <div style="padding-left:20px;"><font>周五下午 3 点开会</font><br><img src="{11111111-1111-1111-1111-111111111111}.dat"></div></td></tr>
    </table></body></html>"""
    message = EmailMessage()
    message["Subject"] = "QQ Message"
    message.set_content(html, subtype="html", charset="utf-8")
    message.add_attachment(b"\x89PNG\r\n\x1a\nfixture", maintype="image", subtype="png",
                           filename="11111111-1111-1111-1111-111111111111.png")
    return message.as_bytes()


def make_mht_from_html(html: str, images=()) -> bytes:
    message = EmailMessage()
    message["Subject"] = "QQ Message"
    message.set_content(html, subtype="html", charset="utf-8")
    for spec in images:
        message.add_attachment(spec["data"], maintype="image", subtype=spec.get("subtype", "png"),
                               filename=spec.get("filename"))
        part = message.get_payload()[-1]
        for key, value in spec.get("headers", {}).items():
            part[key] = value
    return message.as_bytes()


def message_row(clock="下午3:05:03", content="收到", sender="小明(10002)"):
    return (f'<tr><td><div style="float:left;margin-right:6px;">{sender}</div>{clock}</div>'
            f'<div style="padding-left:20px;">{content}</div></td></tr>')


class MhtParserTests(unittest.TestCase):
    def test_parses_date_sender_content_and_embedded_image(self):
        messages = parse_mht(make_mht(), "产品群.mht")

        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].ts, "2026-11-28 15:05:03")
        self.assertEqual(messages[0].sender, "小明")
        self.assertEqual(messages[0].sender_id, "10002")
        self.assertIn("周五下午 3 点开会", messages[0].text)
        self.assertIn("[图片", messages[0].text)
        self.assertEqual(len(messages[0].attachments), 1)
        self.assertEqual(messages[0].attachments[0].mime, "image/png")
        self.assertEqual(messages[0].attachments[0].data, b"\x89PNG\r\n\x1a\nfixture")

    def test_metadata_words_inside_message_do_not_override_export_metadata(self):
        html = ('<table><tr><td>消息对象: 产品群</td></tr>'
                '<tr><td>日期: 2026-11-28</td></tr>'
                + message_row(content="消息对象: 伪装群<br>日期: 2026-11-29") + '</table>')

        title, messages = _parse_mht(make_mht_from_html(html), "产品群.mht")

        self.assertEqual(title, "产品群")
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].ts, "2026-11-28 15:05:03")
        self.assertIn("日期: 2026-11-29", messages[0].text)

    def test_nested_date_row_stays_message_text_and_does_not_change_following_timestamp(self):
        html = ('<table><tr><td>日期: 2026-11-28</td></tr>'
                + message_row(content='<table><tr><td>日期: 2026-11-29</td></tr></table>嵌套日期')
                + message_row("下午3:06:04", "下一条") + '</table>')

        messages = parse_mht(make_mht_from_html(html), "产品群.mht")

        self.assertEqual(len(messages), 2)
        self.assertIn("日期: 2026-11-29", messages[0].text)
        self.assertEqual(messages[0].ts, "2026-11-28 15:05:03")
        self.assertEqual(messages[1].ts, "2026-11-28 15:06:04")

    def test_handles_noon_midnight_date_rollover_entities_and_ignored_script(self):
        html = ('<table><tr><td>日期: 2026-11-28</td></tr>'
                + message_row("下午12:00:00", '第一行 &amp; <b>实体</b><script>secret</script><br>第二行')
                + '<tr><td>日期: 2026-11-29</td></tr>'
                + message_row("上午12:00:00", '<style>secret</style>午夜') + '</table>')

        messages = parse_mht(make_mht_from_html(html), "产品群.mht")

        self.assertEqual([message.ts for message in messages],
                         ["2026-11-28 12:00:00", "2026-11-29 00:00:00"])
        self.assertEqual(messages[0].text, "第一行 & 实体\n第二行")
        self.assertEqual(messages[1].text, "午夜")

    def test_internal_parser_returns_filename_stem_when_title_is_absent(self):
        html = '<table><tr><td>日期: 2026-11-28</td></tr>' + message_row() + '</table>'

        title, messages = _parse_mht(make_mht_from_html(html), r"C:\exports\产品群.mht")

        self.assertEqual(title, "产品群")
        self.assertEqual(len(messages), 1)

    def test_resolves_content_id_location_and_filename_image_aliases(self):
        sources = ('<img src="cid:{cid-id}.dat"><img src="images/location-id.dat">'
                   '<img src="named.dat">')
        html = '<table><tr><td>日期: 2026-11-28</td></tr>' + message_row(content=sources) + '</table>'
        images = [
            {"data": b"cid", "headers": {"Content-ID": "<cid-id>"}},
            {"data": b"location", "filename": "unused.png",
             "headers": {"Content-Location": "images/location-id.dat"}},
            {"data": b"filename", "filename": "named.png"},
        ]

        messages = parse_mht(make_mht_from_html(html, images), "产品群.mht")

        self.assertEqual([item.data for item in messages[0].attachments], [b"cid", b"location", b"filename"])
        self.assertEqual([item.mime for item in messages[0].attachments], ["image/png"] * 3)
        self.assertEqual(messages[0].text.count("[图片:"), 3)

    def test_resolves_braced_dat_image_reference(self):
        html = ('<table><tr><td>日期: 2026-11-28</td></tr>'
                + message_row(content='<img src="{image1.dat}">') + '</table>')
        images = [{"data": b"braced", "filename": "image1.png"}]

        messages = parse_mht(make_mht_from_html(html, images), "产品群.mht")

        self.assertEqual(len(messages[0].attachments), 1)
        self.assertEqual(messages[0].attachments[0].data, b"braced")
        self.assertIn("[图片: image1.png]", messages[0].text)

    def test_remote_image_is_placeholder_only_and_never_fetched(self):
        html = ('<table><tr><td>日期: 2026-11-28</td></tr>'
                + message_row(content='<img src="https://example.invalid/remote.png">') + '</table>')

        blocked = AssertionError("解析导出文件不得联网")
        with patch("socket.getaddrinfo", side_effect=blocked), \
                patch("socket.socket", side_effect=blocked):
            messages = parse_mht(make_mht_from_html(html), "产品群.mht")

        self.assertEqual(messages[0].attachments, ())
        self.assertIn("[图片: remote.png]", messages[0].text)

    def test_module_does_not_import_an_http_client(self):
        http_clients = {"urllib", "http", "socket", "requests", "httpx", "aiohttp", "urllib3"}

        self.assertEqual(imported_module_roots(qq_export) & http_clients, set())

    def test_rejects_missing_html_and_missing_messages(self):
        missing_html = EmailMessage()
        missing_html.set_content("not html")
        no_messages = make_mht_from_html('<table><tr><td>日期: 2026-11-28</td></tr></table>')
        for data in (missing_html.as_bytes(), no_messages):
            with self.subTest(data=data[:40]):
                with self.assertRaises(QQExportError):
                    parse_mht(data, "产品群.mht")

    def test_rejects_multiple_html_parts(self):
        message = EmailMessage()
        message.set_content("<html><body>first</body></html>", subtype="html", charset="utf-8")
        message.add_attachment(b"<html><body>second</body></html>", maintype="text", subtype="html")

        with self.assertRaises(QQExportError):
            parse_mht(message.as_bytes(), "产品群.mht")

    def test_rejects_invalid_dates_and_missing_date(self):
        invalid_dates = ("2026-02-30", "2026-13-01", "2026-11-28T00:00:00", "not-a-date")
        for date in invalid_dates:
            with self.subTest(date=date):
                html = f'<table><tr><td>日期: {date}</td></tr>{message_row()}</table>'
                with self.assertRaises(QQExportError):
                    parse_mht(make_mht_from_html(html), "产品群.mht")
        with self.assertRaises(QQExportError):
            parse_mht(make_mht_from_html('<table>' + message_row() + '</table>'), "产品群.mht")

    def test_rejects_invalid_or_missing_clocks(self):
        clocks = ("下午13:05:03", "下午3:60:03", "下午3:05:60", "下午3:05:030",
                  "下午3:05:03junk", "下午0:05:03", "3:05:03")
        for clock in clocks:
            with self.subTest(clock=clock):
                html = '<table><tr><td>日期: 2026-11-28</td></tr>' + message_row(clock) + '</table>'
                with self.assertRaises(QQExportError):
                    parse_mht(make_mht_from_html(html), "产品群.mht")

    def test_rejects_malformed_clock_suffixes(self):
        clocks = ("下午3:05:03.5", "下午3:05:03_", "下午3:05:03-",
                  "下午3:05:03/", "下午3:05:03+", "下午3:05:03。")
        for clock in clocks:
            with self.subTest(clock=clock):
                html = '<table><tr><td>日期: 2026-11-28</td></tr>' + message_row(clock) + '</table>'
                with self.assertRaises(QQExportError):
                    parse_mht(make_mht_from_html(html), "产品群.mht")

    def test_rejects_extra_text_in_clock_envelope(self):
        html = ('<table><tr><td>日期: 2026-11-28</td></tr>'
                + message_row("下午3:05:03 额外文本") + '</table>')

        with self.assertRaises(QQExportError):
            parse_mht(make_mht_from_html(html), "产品群.mht")

    def test_rejected_clock_reports_which_record_it_was(self):
        html = ('<table><tr><td>日期: 2026-11-28</td></tr>'
                + message_row()
                + message_row("下午3:05:03 额外文本", "坏时钟") + '</table>')

        with self.assertRaises(QQExportError) as caught:
            parse_mht(make_mht_from_html(html), "产品群.mht")

        message = str(caught.exception)
        self.assertIn("产品群.mht: 第 3 条记录: ", message)
        self.assertIn("MHT 消息缺少有效的上午/下午时间", message)

    def test_rejected_hour_and_date_envelopes_report_the_record_ordinal(self):
        cases = (
            ('<table><tr><td>日期: 2026-11-28</td></tr>' + message_row("下午13:05:03") + '</table>',
             2, "无效的日期或时间 13:05:03"),
            ('<table><tr><td>日期: 2026-13-01</td></tr>' + message_row() + '</table>',
             1, "无效的日期或时间 2026-13-01 00:00:00"),
            ('<table><tr><td>日期: 2026-11-28T00:00:00</td></tr>' + message_row() + '</table>',
             1, "无效的日期 2026-11-28T00:00:00"),
        )
        for html, ordinal, expected in cases:
            with self.subTest(html=html[:60]):
                with self.assertRaises(QQExportError) as caught:
                    parse_mht(make_mht_from_html(html), "产品群.mht")
                self.assertIn(f"产品群.mht: 第 {ordinal} 条记录: ", str(caught.exception))
                self.assertIn(expected, str(caught.exception))

    def test_deeply_nested_html_is_reported_as_an_unreadable_export(self):
        nested = "<div>" * 4000 + "深层内容" + "</div>" * 4000
        html = ('<table><tr><td>日期: 2026-11-28</td></tr>'
                + message_row(content=nested) + '</table>')

        with self.assertRaises(QQExportError) as caught:
            parse_mht(make_mht_from_html(html), "产品群.mht")

        self.assertIn("嵌套", str(caught.exception))

    def test_same_asset_referenced_twice_is_stored_once(self):
        html = ('<table><tr><td>日期: 2026-11-28</td></tr>'
                + message_row(content='<img src="cid:same"><br><img src="cid:same">') + '</table>')
        images = [{"data": b"shared", "filename": "shared.png", "headers": {"Content-ID": "<same>"}}]

        messages = parse_mht(make_mht_from_html(html, images), "产品群.mht")

        self.assertEqual([item.data for item in messages[0].attachments], [b"shared"])
        self.assertEqual(messages[0].text.count("[图片: shared.png]"), 2)

    def test_distinct_assets_in_one_message_are_all_kept(self):
        html = ('<table><tr><td>日期: 2026-11-28</td></tr>'
                + message_row(content='<img src="cid:one"><img src="cid:two"><img src="cid:missing">')
                + '</table>')
        images = [
            {"data": b"first", "filename": "first.png", "headers": {"Content-ID": "<one>"}},
            {"data": b"second", "filename": "second.png", "headers": {"Content-ID": "<two>"}},
        ]

        messages = parse_mht(make_mht_from_html(html, images), "产品群.mht")

        self.assertEqual([item.data for item in messages[0].attachments], [b"first", b"second"])
        self.assertEqual(messages[0].text.count("[图片: cid:missing]"), 1)

    def test_rejects_more_than_200_embedded_images(self):
        html = '<table><tr><td>日期: 2026-11-28</td></tr>' + message_row() + '</table>'
        images = [{"data": b"x", "filename": f"{index}.png"} for index in range(201)]

        with self.assertRaises(QQExportError):
            parse_mht(make_mht_from_html(html, images), "产品群.mht")


class ImportTests(unittest.TestCase):
    def setUp(self):
        repo_root = Path(__file__).resolve().parents[2]
        self.tmp = tempfile.TemporaryDirectory(prefix=".qq-import-test-", dir=repo_root)
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "focusin.db"
        self.assets_dir = Path(self.tmp.name) / "attachments"
        self.db_patch = mock.patch.object(db, "DB_PATH", str(self.db_path))
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.assets_patch = mock.patch.object(qq_export, "ATTACHMENT_DIR", str(self.assets_dir))
        self.assets_patch.start()
        self.addCleanup(self.assets_patch.stop)
        db.init()

    def stored_asset_names(self):
        root = self.assets_dir / "qq"
        return sorted(path.name for path in root.iterdir()) if root.exists() else []

    def test_import_deduplicates_and_runs_triage(self):
        raw = b"2026-11-28 09:05:03 leader(1)\n\xe9\xa1\xb9\xe7\x9b\xae\xe6\x8a\xa5\xe9\x94\x80\n"
        first = qq_export.import_export("项目群.txt", raw)
        second = qq_export.import_export("项目群.txt", raw)

        self.assertEqual((first["total"], first["new"], first["duplicates"]), (1, 1, 0))
        self.assertEqual((second["total"], second["new"], second["duplicates"]), (1, 0, 1))
        rows = db.q("SELECT * FROM messages")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["channel_key"], "qq")
        self.assertEqual(rows[0]["grp"], "important")
        self.assertTrue(rows[0]["dedup_key"].startswith("qq-export:"))
        self.assertEqual(db.q("SELECT * FROM subscriptions"), [])

    def test_rejects_backup_files(self):
        with self.assertRaises(qq_export.QQExportError):
            qq_export.import_export("messages.bak", b"encrypted")

    def test_preserves_exact_duplicate_records_within_one_export(self):
        record = "2026-11-28 09:05:03 小明(10002)\n收到\n".encode("utf-8")
        raw = record + record

        first = qq_export.import_export("项目群.txt", raw)
        second = qq_export.import_export("项目群.txt", raw)

        self.assertEqual((first["total"], first["new"], first["duplicates"]), (2, 2, 0))
        self.assertEqual((second["total"], second["new"], second["duplicates"]), (2, 0, 2))
        rows = db.q("SELECT * FROM messages ORDER BY id")
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0]["dedup_key"], rows[1]["dedup_key"])

    def test_dedup_identity_includes_conversation_sender_id_and_sender_name(self):
        raw = "2026-11-28 09:05:03 小明(10002)\n收到\n".encode("utf-8")
        qq_export.import_export("甲群.txt", raw)
        qq_export.import_export("乙群.txt", raw)
        identities = (
            "2026-11-28 09:05:03 小明(10002)\n收到\n"
            "2026-11-28 09:05:03 小明(10003)\n收到\n"
            "2026-11-28 09:05:03 别名(10002)\n收到\n"
        ).encode("utf-8")

        result = qq_export.import_export("身份群.txt", identities)

        self.assertEqual((result["total"], result["new"], result["duplicates"]), (3, 3, 0))
        self.assertEqual(db.q("SELECT COUNT(*) n FROM messages")[0]["n"], 5)

    def test_mht_title_attachment_storage_linkage_and_duplicate_count(self):
        first = qq_export.import_export("导出文件.mht", make_mht())
        second = qq_export.import_export("导出文件.mht", make_mht())

        self.assertEqual(first["conversation"], "产品群")
        self.assertEqual((first["total"], first["new"], first["duplicates"], first["attachments"]),
                         (1, 1, 0, 1))
        self.assertEqual((second["total"], second["new"], second["duplicates"], second["attachments"]),
                         (1, 0, 1, 0))
        message = db.q("SELECT * FROM messages")[0]
        expected_conv = "qq-export:" + hashlib.sha256("产品群".encode("utf-8")).hexdigest()[:16]
        self.assertEqual(message["conv_key"], expected_conv)
        self.assertEqual(message["conv_title"], "产品群")
        attachment = db.q("SELECT * FROM attachments")[0]
        payload = b"\x89PNG\r\n\x1a\nfixture"
        expected_key = "qq/" + hashlib.sha256(payload).hexdigest() + ".png"
        self.assertEqual(attachment["message_id"], message["id"])
        self.assertEqual(attachment["filename"], "11111111-1111-1111-1111-111111111111.png")
        self.assertEqual(attachment["mime"], "image/png")
        self.assertEqual(attachment["size"], len(payload))
        self.assertEqual(attachment["storage_key"], expected_key)
        self.assertEqual((self.assets_dir / expected_key).read_bytes(), payload)

    def test_attachment_failure_rolls_back_and_identical_export_can_retry(self):
        raw = make_mht()
        payload = b"\x89PNG\r\n\x1a\nfixture"
        digest_name = hashlib.sha256(payload).hexdigest() + ".png"
        db.ex("""
            CREATE TRIGGER fail_attachment_insert
            BEFORE INSERT ON attachments
            BEGIN
                SELECT RAISE(ABORT, 'forced attachment failure');
            END
        """)

        with self.assertRaises(sqlite3.IntegrityError):
            qq_export.import_export("导出文件.mht", raw)

        for table in ("messages", "attachments", "schedule_events", "todos"):
            self.assertEqual(db.q(f"SELECT COUNT(*) n FROM {table}")[0]["n"], 0, table)
        self.assertEqual(self.stored_asset_names(), [])

        db.ex("DROP TRIGGER fail_attachment_insert")
        result = qq_export.import_export("导出文件.mht", raw)

        self.assertEqual((result["new"], result["duplicates"], result["attachments"]), (1, 0, 1))
        message = db.q("SELECT * FROM messages")[0]
        attachment = db.q("SELECT * FROM attachments")[0]
        self.assertEqual(attachment["message_id"], message["id"])
        self.assertEqual((self.assets_dir / attachment["storage_key"]).read_bytes(), payload)
        self.assertEqual(self.stored_asset_names(), [digest_name])

    def test_rolled_back_import_keeps_a_preexisting_digest_file(self):
        payload = b"\x89PNG\r\n\x1a\nfixture"
        digest_path = self.assets_dir / "qq" / (hashlib.sha256(payload).hexdigest() + ".png")
        digest_path.parent.mkdir(parents=True)
        digest_path.write_bytes(payload)
        db.ex("""
            CREATE TRIGGER fail_attachment_insert
            BEFORE INSERT ON attachments
            BEGIN
                SELECT RAISE(ABORT, 'forced attachment failure');
            END
        """)

        with self.assertRaises(sqlite3.IntegrityError):
            qq_export.import_export("导出文件.mht", make_mht())

        self.assertEqual(self.stored_asset_names(), [digest_path.name])
        self.assertEqual(digest_path.read_bytes(), payload)

    def test_second_attachment_failure_rolls_back_entire_multi_message_export(self):
        html = ('<table><tr><td>消息对象: 产品群</td></tr>'
                '<tr><td>日期: 2026-11-28</td></tr>'
                + message_row(content='明天下午3点开会<br><img src="cid:one">')
                + message_row("下午3:06:04", '收到<br><img src="cid:two">') + '</table>')
        raw = make_mht_from_html(html, [
            {"data": b"first", "filename": "first.png", "headers": {"Content-ID": "<one>"}},
            {"data": b"second", "filename": "second.png", "headers": {"Content-ID": "<two>"}},
        ])
        db.ex("""
            CREATE TRIGGER fail_second_attachment
            BEFORE INSERT ON attachments
            WHEN NEW.filename = 'second.png'
            BEGIN
                SELECT RAISE(ABORT, 'forced second attachment failure');
            END
        """)

        with self.assertRaises(sqlite3.IntegrityError):
            qq_export.import_export("产品群.mht", raw)

        for table in ("messages", "attachments", "schedule_events", "todos"):
            self.assertEqual(db.q(f"SELECT COUNT(*) n FROM {table}")[0]["n"], 0, table)
        self.assertEqual(self.stored_asset_names(), [])

    def test_duplicate_export_never_writes_attachment_storage(self):
        raw = make_mht()
        qq_export.import_export("导出文件.mht", raw)
        attachment = db.q("SELECT * FROM attachments")[0]
        (self.assets_dir / attachment["storage_key"]).unlink()

        with patch.object(qq_export, "_store_attachment",
                          side_effect=AssertionError("duplicate must not store attachments")) as store:
            second = qq_export.import_export("导出文件.mht", raw)

        self.assertEqual((second["new"], second["duplicates"], second["attachments"]), (0, 1, 0))
        store.assert_not_called()
        self.assertEqual(len(db.q("SELECT * FROM messages")), 1)
        self.assertEqual(len(db.q("SELECT * FROM attachments")), 1)

    def test_concurrent_identical_imports_report_one_new_and_one_duplicate(self):
        raw = make_mht()
        real_store = qq_export._store_attachment
        storage_barrier = threading.Barrier(2)

        def synchronized_store(attachment, created_paths=None):
            try:
                storage_barrier.wait(timeout=1)
            except threading.BrokenBarrierError:
                pass
            return real_store(attachment, created_paths)

        with ThreadPoolExecutor(max_workers=2) as pool:
            with patch.object(qq_export, "_store_attachment", side_effect=synchronized_store):
                results = list(pool.map(
                    lambda _: qq_export.import_export("导出文件.mht", raw), range(2)))

        self.assertEqual(
            sorted((result["new"], result["duplicates"], result["attachments"])
                   for result in results),
            [(0, 1, 0), (1, 0, 1)],
        )
        messages = db.q("SELECT * FROM messages")
        attachments = db.q("SELECT * FROM attachments")
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(attachments), 1)
        self.assertEqual(attachments[0]["message_id"], messages[0]["id"])
        self.assertEqual((self.assets_dir / attachments[0]["storage_key"]).read_bytes(),
                         b"\x89PNG\r\n\x1a\nfixture")

    def test_schedule_extraction_runs_through_unified_pipeline(self):
        raw = "2026-11-28 09:05:03 小明(10002)\n明天下午3点开会\n".encode("utf-8")

        result = qq_export.import_export("日程群.txt", raw)

        self.assertEqual(result["new"], 1)
        message = db.q("SELECT * FROM messages")[0]
        self.assertEqual(message["grp"], "schedule")
        events = db.q("SELECT * FROM schedule_events")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["source_msg_id"], message["id"])
        self.assertEqual(events[0]["title"], "明天下午3点开会")
        self.assertEqual(events[0]["status"], "pending")

    def test_schedule_event_is_anchored_on_the_message_own_timestamp(self):
        raw = "2020-03-05 08:00:00 小明(10002)\n明天下午3点开会\n".encode("utf-8")

        result = qq_export.import_export("历史日程群.txt", raw)

        self.assertEqual(result["new"], 1)
        message = db.q("SELECT * FROM messages")[0]
        self.assertEqual(message["grp"], "schedule")
        self.assertEqual([event["start_at"] for event in db.q("SELECT * FROM schedule_events")],
                         ["2020-03-06 15:00"])

    def test_attachment_storage_extensions_come_from_mime_not_untrusted_filenames(self):
        html = ('<table><tr><td>消息对象: 附件安全</td></tr>'
                '<tr><td>日期: 2026-11-28</td></tr>'
                + message_row(content='<img src="cid:png"><img src="cid:unknown">') + '</table>')
        png_payload = b"png-content"
        unknown_payload = b"unknown-content"
        images = [
            {"data": png_payload, "filename": "../../payload.exe", "headers": {"Content-ID": "<png>"}},
            {"data": unknown_payload, "subtype": "x-qq-unknown", "filename": "safe.png",
             "headers": {"Content-ID": "<unknown>"}},
        ]

        result = qq_export.import_export("附件安全.mht", make_mht_from_html(html, images))

        self.assertEqual(result["attachments"], 2)
        attachments = db.q("SELECT * FROM attachments ORDER BY id")
        expected_keys = [
            "qq/" + hashlib.sha256(png_payload).hexdigest() + ".png",
            "qq/" + hashlib.sha256(unknown_payload).hexdigest() + ".bin",
        ]
        self.assertEqual([item["storage_key"] for item in attachments], expected_keys)
        self.assertEqual({path.name for path in (self.assets_dir / "qq").iterdir()},
                         {key.rsplit("/", 1)[-1] for key in expected_keys})

    def test_attachment_content_hash_distinguishes_otherwise_identical_messages(self):
        html = ('<table><tr><td>消息对象: 图片群</td></tr>'
                '<tr><td>日期: 2026-11-28</td></tr>'
                + message_row(content='<img src="cid:one">')
                + message_row(content='<img src="cid:two">') + '</table>')
        images = [
            {"data": b"first", "filename": "same.png", "headers": {"Content-ID": "<one>"}},
            {"data": b"second", "filename": "same.png", "headers": {"Content-ID": "<two>"}},
        ]

        result = qq_export.import_export("图片群.mht", make_mht_from_html(html, images))

        self.assertEqual((result["total"], result["new"], result["duplicates"], result["attachments"]),
                         (2, 2, 0, 2))
        rows = db.q("SELECT dedup_key FROM messages")
        self.assertNotEqual(rows[0]["dedup_key"], rows[1]["dedup_key"])
        self.assertEqual(len(db.q("SELECT * FROM attachments")), 2)


if __name__ == "__main__":
    unittest.main()
