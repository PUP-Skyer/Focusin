import os
import sys
import threading
import time
from pathlib import Path


def data_directory():
    configured = os.environ.get("FOCUSIN_DATA_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return root / "FocusIn"


def main():
    frozen = getattr(sys, "frozen", False)
    root = Path(sys._MEIPASS) if frozen else Path(__file__).resolve().parents[1]
    web_directory = root / "web" if frozen else root / "web" / "dist"
    if not (web_directory / "index.html").is_file():
        raise RuntimeError("缺少桌面端页面文件，请先运行 pnpm build")

    data_dir = data_directory()
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["FOCUSIN_DATA_DIR"] = str(data_dir)
    os.environ.setdefault("FOCUSIN_DB", str(data_dir / "focusin.db"))
    os.environ.setdefault("FOCUSIN_UPLOADS", str(data_dir / "uploads"))
    os.environ.setdefault("FOCUSIN_EMAIL_ATTACHMENTS", str(data_dir / "attachments" / "email"))
    os.environ.setdefault("FOCUSIN_VERSION", "0.1.0-desktop")

    if not frozen:
        sys.path.insert(0, str(root / "backend"))

    import uvicorn
    import webview
    from fastapi.staticfiles import StaticFiles

    import app as backend

    backend.app.mount("/", StaticFiles(directory=str(web_directory), html=True), name="desktop")
    port = int(os.environ.get("FOCUSIN_PORT", "8765"))
    config = uvicorn.Config(backend.app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="focusin-desktop-server", daemon=True)
    thread.start()

    deadline = time.monotonic() + 20
    while not server.started and time.monotonic() < deadline:
        if not thread.is_alive():
            break
        time.sleep(0.1)
    if not server.started:
        server.should_exit = True
        raise RuntimeError("本地服务启动失败，请检查 8765 端口是否被占用")

    webview.settings["ALLOW_DOWNLOADS"] = True
    window = webview.create_window(
        "聚光 FocusIn",
        url=f"http://127.0.0.1:{port}",
        width=1440,
        height=900,
        min_size=(960, 640),
        background_color="#FAF8F3",
        text_select=True,
    )

    def on_closing():
        server.should_exit = True
        return True

    window.events.closing += on_closing
    try:
        webview.start(
            gui="edgechromium",
            debug=False,
            private_mode=False,
            storage_path=str(data_dir / "webview"),
        )
    finally:
        server.should_exit = True
        thread.join(timeout=8)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        message = str(exc).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        try:
            import webview
            webview.create_window(
                "聚光 FocusIn 启动失败",
                html=f"<html><body style='font-family:Microsoft YaHei,sans-serif;padding:40px'><h2>聚光 FocusIn</h2><p>{message}</p></body></html>",
                width=520,
                height=240,
            )
            webview.start(gui="edgechromium")
        except Exception:
            raise
