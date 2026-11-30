import os
import shutil
import string
import subprocess
from pathlib import Path


def _app(key, name, glyph, kind, description, auth, risk, commands=(), web_url="", mcp=None):
    extension = "ico" if key == "figma" else "svg"
    return {"key": key, "name": name, "glyph": glyph, "kind": kind,
            "description": description, "auth": auth, "risk": risk,
            "commands": list(commands), "web_url": web_url, "mcp": mcp,
            "icon_url": f"/app-icons/{key}.{extension}"}


APPS = [
    _app("trae", "Trae", "T", "CLI / MCP",
         "通过本地 Trae 安装或 MCP 配置连接；不读取 Trae 登录凭据，不复用订阅。",
         "本机安装与用户自行登录", "只读连接，不修改 Trae 配置",
         ("Trae CN.exe", "Trae.exe")),
    _app("deepseek-harness", "DeepSeek Harness", "D", "CLI",
         "启动本机 dsh 网页工作台；模型与凭据由 Harness 自己管理。",
         "本机 dsh 安装与用户自行登录", "外部进程独立运行",
         ("dsh.exe", "dsh.cmd", "dsh")),
    _app("figma", "Figma", "F", "MCP",
         "使用 Figma 官方远程 MCP；桌面模式需在 Figma 开启 Dev Mode MCP。",
         "Figma 客户端自行完成 OAuth", "不代登录、不读取网页 Cookie",
         web_url="https://mcp.figma.com/mcp",
         mcp={"remote": {"transport": "streamable-http", "url": "https://mcp.figma.com/mcp"},
              "desktop": {"transport": "streamable-http", "url": "http://127.0.0.1:3845/mcp"}}),
    _app("workbuddy", "WorkBuddy", "W", "桌面应用",
         "检测并启动本机 WorkBuddy；不自动改写模型配置，不读取会话记录。",
         "WorkBuddy 用户自行登录", "启动前请保存工作；不自动重启",
         ("WorkBuddy.exe",)),
    _app("kimi", "Kimi", "K", "CLI",
         "启动本机 Kimi CLI；会话与登录态由 Kimi 管理。",
         "本机 kimi 安装与用户自行登录", "外部进程独立运行",
         ("kimi.exe", "kimi.cmd", "kimi")),
    _app("doubao", "豆包", "豆", "官方 API / 网页",
         "通过火山方舟官方 API 使用 doubao-seed 模型；不接入豆包网页账号或 Cookie。",
         "火山方舟官方 API Key", "模型调用遵循已配置供应商的密钥与计费",
         web_url="https://www.doubao.com/"),
]


def _find(commands):
    roots = [Path(os.environ.get("ProgramFiles", "C:/Program Files")),
             Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")),
             Path(os.environ.get("LOCALAPPDATA", "")),
             Path(os.environ.get("LOCALAPPDATA", "")) / "Programs"]
    if os.name == "nt":
        roots.extend(Path(f"{letter}:/") for letter in string.ascii_uppercase)
    bin_roots = [Path(os.environ.get("APPDATA", "")) / "npm",
                 Path(os.environ.get("USERPROFILE", "")) / ".local" / "bin",
                 Path(os.environ.get("USERPROFILE", "")) / "scoop" / "shims",
                 Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links"]
    roots = [root for root in roots + bin_roots if root.is_absolute()]
    for command in commands:
        found = shutil.which(command)
        if found:
            return found
        for root in roots:
            for path in root.glob("*/" + command):
                if path.is_file():
                    return str(path)
    return ""


def catalog():
    result = []
    for app in APPS:
        item = dict(app)
        item["executable"] = _find(app["commands"])
        item["detected"] = bool(item["executable"] or item["web_url"])
        item["launch_mode"] = "web" if app["web_url"] else "process" if item["executable"] else "manual"
        result.append(item)
    return result


def configuration(key):
    app = next((item for item in APPS if item["key"] == key), None)
    if not app:
        raise ValueError("外部应用不存在")
    return {"app": app, "mcp": app["mcp"],
            "note": "配置片段需由你手动合并；聚光不会改写外部应用配置或保存外部凭据。"}


def launch(key, confirm=False):
    if not confirm:
        raise ValueError("启动外部应用需要明确确认")
    app = next((item for item in APPS if item["key"] == key), None)
    if not app:
        raise ValueError("外部应用不存在")
    executable = _find(app["commands"])
    if executable:
        args = [executable]
        if key == "deepseek-harness":
            args.append("web")
        if os.name == "nt":
            subprocess.Popen(args, creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
        else:
            subprocess.Popen(args, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "mode": "process"}
    if app["web_url"]:
        return {"ok": True, "mode": "web", "url": app["web_url"]}
    raise ValueError(f"未检测到 {app['name']}，请先安装并加入 PATH")
