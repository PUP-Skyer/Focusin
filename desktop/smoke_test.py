import ctypes
import json
import os
import socket
import sqlite3
import subprocess
import tempfile
import time
import urllib.request
from contextlib import closing
from ctypes import wintypes
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXECUTABLE = ROOT / "release" / "FocusIn-0.1.0-windows-x64.exe"
API_PATHS = (
    "/api/health",
    "/api/overview",
    "/api/conversations",
    "/api/messages",
    "/api/todos",
    "/api/schedule",
    "/api/models",
    "/api/providers",
    "/api/chat/sessions",
    "/api/work/tasks",
    "/api/skills",
    "/api/workbench",
    "/api/workbench/employees",
    "/api/external-apps",
    "/api/workflows",
    "/api/workflow-builder/templates",
    "/api/knowledge/tree",
    "/api/workspaces",
)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def request_json(base_url, path):
    with urllib.request.urlopen(base_url + path, timeout=10) as response:
        if response.status != 200:
            raise RuntimeError(f"{path} returned HTTP {response.status}")
        return json.load(response)


def close_app_windows():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @callback_type
    def callback(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, len(buffer))
            if buffer.value.startswith("聚光 FocusIn"):
                user32.PostMessageW(hwnd, 0x0010, 0, 0)
        return True

    user32.EnumWindows(callback, 0)


def capture_app_window(path):
    from PIL import ImageGrab

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    windows = []

    @callback_type
    def callback(hwnd, _):
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, len(buffer))
        if user32.IsWindowVisible(hwnd) and buffer.value == "聚光 FocusIn":
            windows.append(hwnd)
        return True

    user32.EnumWindows(callback, 0)
    if not windows:
        raise RuntimeError("未找到可见的聚光桌面窗口")
    hwnd = windows[0]
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    user32.ShowWindow(hwnd, 9)
    user32.SetForegroundWindow(hwnd)
    ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom), all_screens=True).save(path)
    print(f"PASS screenshot={path}")


def port_closed(port):
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def main():
    if not EXECUTABLE.is_file():
        raise RuntimeError(f"未找到桌面端程序：{EXECUTABLE}")

    port = free_port()
    with tempfile.TemporaryDirectory(prefix="focusin-desktop-smoke-") as temporary:
        data_dir = Path(temporary) / "data"
        env = os.environ.copy()
        env.update({
            "FOCUSIN_DATA_DIR": str(data_dir),
            "FOCUSIN_DB": str(data_dir / "focusin.db"),
            "FOCUSIN_UPLOADS": str(data_dir / "uploads"),
            "FOCUSIN_EMAIL_ATTACHMENTS": str(data_dir / "attachments" / "email"),
            "FOCUSIN_PORT": str(port),
        })
        process = subprocess.Popen(
            [str(EXECUTABLE)], cwd=temporary, env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            base_url = f"http://127.0.0.1:{port}"
            deadline = time.monotonic() + 45
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"桌面端提前退出，退出码 {process.returncode}")
                try:
                    health = request_json(base_url, "/api/health")
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError("桌面端本地服务在 45 秒内未启动")
                    time.sleep(0.25)

            if health.get("version") != "0.1.0-desktop":
                raise RuntimeError(f"桌面端版本标识异常：{health}")

            with urllib.request.urlopen(base_url + "/", timeout=10) as response:
                html = response.read().decode("utf-8")
            if response.status != 200 or "聚光 FocusIn" not in html or "/assets/" not in html:
                raise RuntimeError("桌面端未加载正式前端页面")

            results = {}
            for path in API_PATHS[1:]:
                results[path] = request_json(base_url, path)

            database = data_dir / "focusin.db"
            if not database.is_file():
                raise RuntimeError("未在独立用户数据目录创建数据库")
            with closing(sqlite3.connect(database)) as connection:
                message_count = connection.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
                provider_count = connection.execute("SELECT COUNT(*) FROM llm_providers").fetchone()[0]
            if message_count <= 0 or provider_count != 0:
                raise RuntimeError("首次启动数据异常：缺少演示消息或包含外部模型配置")

            screenshot = os.environ.get("FOCUSIN_SMOKE_SCREENSHOT")
            if screenshot:
                time.sleep(4)
                capture_app_window(Path(screenshot))

            print(f"PASS health={health['version']} endpoints={len(results) + 1} messages={message_count}")
            print(f"PASS data_dir={data_dir}")
        finally:
            close_app_windows()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True, check=False,
                )
                process.wait(timeout=10)
            deadline = time.monotonic() + 10
            while not port_closed(port) and time.monotonic() < deadline:
                time.sleep(0.2)

        if not port_closed(port):
            raise RuntimeError("关闭窗口后本地服务仍在监听")
        print(f"PASS shutdown=clean port={port}")


if __name__ == "__main__":
    main()
