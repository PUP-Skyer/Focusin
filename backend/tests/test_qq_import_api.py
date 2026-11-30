import asyncio
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException
from starlette.datastructures import UploadFile

import app
import db
import qq_export
from tests.test_qq_export import make_mht


async def asgi_request(method, path, body=b"", headers=()):
    messages = []
    request_sent = False
    response_complete = asyncio.Event()

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await response_complete.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)
        if message["type"] == "http.response.body" and not message.get("more_body", False):
            response_complete.set()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": b"",
        "root_path": "",
        "headers": list(headers),
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    await app.app(scope, receive, send)
    status = next(message["status"] for message in messages
                  if message["type"] == "http.response.start")
    response_headers = {
        key.decode("latin-1").lower(): value.decode("latin-1")
        for message in messages if message["type"] == "http.response.start"
        for key, value in message.get("headers", [])
    }
    response_body = b"".join(message.get("body", b"") for message in messages
                             if message["type"] == "http.response.body")
    return status, response_headers, response_body


class QQImportApiTests(unittest.TestCase):
    def setUp(self):
        repo_root = Path(__file__).resolve().parents[2]
        self.tmp = tempfile.TemporaryDirectory(prefix=".qq-api-test-", dir=repo_root)
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "focusin.db"
        self.assets_dir = Path(self.tmp.name) / "attachments"
        self.db_patch = mock.patch.object(db, "DB_PATH", str(self.db_path))
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.assets_patch = mock.patch.object(qq_export, "ATTACHMENT_DIR", str(self.assets_dir))
        self.assets_patch.start()
        self.addCleanup(self.assets_patch.stop)
        self.app_assets_patch = mock.patch.object(app, "ATTACHMENT_DIR", str(self.assets_dir))
        self.app_assets_patch.start()
        self.addCleanup(self.app_assets_patch.stop)
        db.init()

    def test_rejects_unsupported_suffix(self):
        upload = UploadFile(filename="messages.bak", file=io.BytesIO(b"encrypted"))
        with self.assertRaises(HTTPException) as caught:
            asyncio.run(app.import_qq_export(upload))
        self.assertEqual(caught.exception.status_code, 400)
        self.assertIn("仅支持", caught.exception.detail)

    def test_rejects_empty_file(self):
        upload = UploadFile(filename="messages.txt", file=io.BytesIO(b""))
        with self.assertRaises(HTTPException) as caught:
            asyncio.run(app.import_qq_export(upload))
        self.assertEqual(caught.exception.status_code, 400)
        self.assertIn("请选择", caught.exception.detail)

    def test_rejects_oversized_input_without_allocating_fifty_mib(self):
        self.assertEqual(app.QQ_EXPORT_MAX_BYTES, 50 * 1024 * 1024)
        upload = UploadFile(filename="messages.txt", file=io.BytesIO(b"not an export"))
        upload.read = mock.AsyncMock(return_value=b"not an export")
        with self.assertRaises(HTTPException):
            asyncio.run(app.import_qq_export(upload))
        upload.read.assert_awaited_once_with(50 * 1024 * 1024 + 1)

        upload = UploadFile(filename="messages.txt", file=io.BytesIO(b"12345"))
        upload.read = mock.AsyncMock(return_value=b"12345")
        with mock.patch.object(app, "QQ_EXPORT_MAX_BYTES", 4):
            with self.assertRaises(HTTPException) as caught:
                asyncio.run(app.import_qq_export(upload))
        self.assertEqual(caught.exception.status_code, 400)
        self.assertIn("50 MiB", caught.exception.detail)
        upload.read.assert_awaited_once_with(5)

    def test_accepts_input_exactly_at_patched_size_boundary(self):
        raw = "2026-11-28 09:05:03 小明(10002)\n收到\n".encode("utf-8")
        upload = UploadFile(filename="项目群.txt", file=io.BytesIO(raw))
        with mock.patch.object(app, "QQ_EXPORT_MAX_BYTES", len(raw)):
            result = asyncio.run(app.import_qq_export(upload))
        self.assertEqual(result["new"], 1)

    def test_imports_txt_and_returns_contract_without_subscribing(self):
        raw = "2026-11-28 09:05:03 小明(10002)\n收到\n".encode("utf-8")
        upload = UploadFile(filename="项目群.txt", file=io.BytesIO(raw))

        result = asyncio.run(app.import_qq_export(upload))

        self.assertEqual(result, {
            "ok": True,
            "source": "项目群.txt",
            "total": 1,
            "new": 1,
            "duplicates": 0,
            "attachments": 0,
            "conversation": "项目群",
        })
        self.assertEqual(db.q("SELECT COUNT(*) n FROM messages")[0]["n"], 1)
        self.assertEqual(db.q("SELECT * FROM subscriptions"), [])

    def test_import_runs_off_the_event_loop_thread(self):
        raw = "2026-11-28 09:05:03 小明(10002)\n收到\n".encode("utf-8")
        upload = UploadFile(filename="项目群.txt", file=io.BytesIO(raw))
        real_import = qq_export.import_export
        import_threads = []

        def record_import_thread(*args, **kwargs):
            import_threads.append(threading.get_ident())
            return real_import(*args, **kwargs)

        async def run_import():
            loop_thread = threading.get_ident()
            result = await app.import_qq_export(upload)
            return result, loop_thread

        with mock.patch.object(qq_export, "import_export", side_effect=record_import_thread):
            result, loop_thread = asyncio.run(run_import())

        self.assertEqual(result["new"], 1)
        self.assertEqual(len(import_threads), 1)
        self.assertNotEqual(import_threads[0], loop_thread)

    def test_real_asgi_multipart_upload_and_attachment_download(self):
        fixture = make_mht()
        boundary = "FocusinQQBoundary"
        multipart = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="product.mht"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8") + fixture + f"\r\n--{boundary}--\r\n".encode("ascii")
        headers = [
            (b"content-type", f"multipart/form-data; boundary={boundary}".encode("ascii")),
            (b"content-length", str(len(multipart)).encode("ascii")),
            (b"host", b"testserver"),
        ]
        real_import = qq_export.import_export
        import_threads = []

        def record_import_thread(*args, **kwargs):
            import_threads.append(threading.get_ident())
            return real_import(*args, **kwargs)

        async def exercise_routes():
            loop_thread = threading.get_ident()
            first = await asgi_request("POST", "/api/connectors/qq/import", multipart, headers)
            attachment = db.q("SELECT * FROM attachments")[0]
            download = await asgi_request("GET", f"/api/attachments/{attachment['id']}")
            second = await asgi_request("POST", "/api/connectors/qq/import", multipart, headers)
            return first, attachment, download, second, loop_thread

        with mock.patch.object(qq_export, "import_export", side_effect=record_import_thread):
            first, attachment, download, second, loop_thread = asyncio.run(exercise_routes())

        self.assertEqual(first[0], 200)
        self.assertEqual(json.loads(first[2]), {
            "ok": True,
            "source": "product.mht",
            "total": 1,
            "new": 1,
            "duplicates": 0,
            "attachments": 1,
            "conversation": "产品群",
        })
        messages = db.q("SELECT * FROM messages")
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(db.q("SELECT * FROM attachments")), 1)
        self.assertEqual(attachment["message_id"], messages[0]["id"])
        self.assertEqual(db.q("SELECT * FROM subscriptions"), [])

        self.assertEqual(download[0], 200)
        self.assertEqual(download[1]["content-type"], "image/png")
        self.assertEqual(download[1]["x-content-type-options"], "nosniff")
        self.assertEqual(download[2], b"\x89PNG\r\n\x1a\nfixture")

        self.assertEqual(second[0], 200)
        self.assertEqual(json.loads(second[2]), {
            "ok": True,
            "source": "product.mht",
            "total": 1,
            "new": 0,
            "duplicates": 1,
            "attachments": 0,
            "conversation": "产品群",
        })
        self.assertEqual(len(import_threads), 2)
        self.assertTrue(all(thread_id != loop_thread for thread_id in import_threads))

    def test_maps_parser_errors_to_bad_request(self):
        upload = UploadFile(filename="messages.txt", file=io.BytesIO(b"not a QQ export"))
        with self.assertRaises(HTTPException) as caught:
            asyncio.run(app.import_qq_export(upload))
        self.assertEqual(caught.exception.status_code, 400)
        self.assertIn("未识别到", caught.exception.detail)

    def test_unexpected_import_failure_returns_actionable_server_error(self):
        boundary = "FocusinQQFaultBoundary"
        multipart = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="broken.mht"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8") + make_mht() + f"\r\n--{boundary}--\r\n".encode("ascii")
        headers = [
            (b"content-type", f"multipart/form-data; boundary={boundary}".encode("ascii")),
            (b"content-length", str(len(multipart)).encode("ascii")),
            (b"host", b"testserver"),
        ]

        with mock.patch.object(qq_export, "_store_attachment", side_effect=OSError("disk full")):
            status, _, body = asyncio.run(
                asgi_request("POST", "/api/connectors/qq/import", multipart, headers))

        self.assertEqual(status, 500)
        detail = json.loads(body)["detail"]
        self.assertIn("导入失败", detail)
        self.assertTrue(any("\u4e00" <= char <= "\u9fff" for char in detail))

    def test_unexpected_import_failure_chains_the_original_error(self):
        upload = UploadFile(filename="导出文件.mht", file=io.BytesIO(make_mht()))

        with mock.patch.object(qq_export, "_store_attachment", side_effect=OSError("disk full")):
            with self.assertRaises(HTTPException) as caught:
                asyncio.run(app.import_qq_export(upload))

        self.assertEqual(caught.exception.status_code, 500)
        self.assertIsInstance(caught.exception.__cause__, OSError)


if __name__ == "__main__":
    unittest.main()
