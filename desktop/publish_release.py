import hashlib
import subprocess
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
RELEASE_DIR = ROOT / "release"
TAG = "v0.1.0-desktop"
NAME = "聚光 FocusIn 0.1.0 · Windows 桌面版"
ASSETS = (
    ("FocusIn-0.1.0-windows-x64.exe", "application/octet-stream", "FocusIn Windows x64 桌面端"),
    ("FocusIn-0.1.0-windows-x64.exe.sha256", "text/plain", "SHA256 校验文件"),
    ("FocusIn-desktop-preview.png", "image/png", "桌面端实际运行预览"),
)


def github_token():
    result = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        text=True,
        capture_output=True,
        check=True,
    )
    fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    return fields["password"]


def main():
    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {github_token()}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "FocusIn-Desktop-Release",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    repository = "https://api.github.com/repos/PUP-Skyer/Focusin"
    response = session.get(f"{repository}/releases/tags/{TAG}", timeout=30)
    if response.status_code == 404:
        executable = RELEASE_DIR / ASSETS[0][0]
        digest = hashlib.sha256(executable.read_bytes()).hexdigest()
        body = f"""## 聚光 FocusIn 0.1.0 Windows 桌面版

免安装单文件版本，适用于 Windows 10 / 11 x64。首次运行需要 Microsoft Edge WebView2 运行时，Windows 11 通常已自带。

### 使用方式

1. 下载 `FocusIn-0.1.0-windows-x64.exe`。
2. 双击运行，无需安装 Python 或 Node.js。
3. 首次启动自动创建独立演示数据，可在设置中自行配置模型与渠道。
4. 关闭窗口即退出，本机服务仅监听 `127.0.0.1`。

### 数据与权限

- 用户数据保存在 `%LOCALAPPDATA%\\FocusIn`，不写入程序目录。
- 安装包不包含本地数据库、账号密码、API Key、私人消息、附件、日志或备份。
- 外发消息仅生成草稿；本地工作区默认只读，写入需要逐次授权。

### SHA256

```text
{digest}  {ASSETS[0][0]}
```

### 已验证

- 实际 Windows 桌面窗口启动与正式前端加载。
- 18 个核心接口通过隔离数据环境测试。
- 数据库、上传目录与用户配置隔离。
- 关闭窗口后本地服务正常停止。"""
        response = session.post(
            f"{repository}/releases",
            json={
                "tag_name": TAG,
                "target_commitish": "main",
                "name": NAME,
                "body": body,
                "draft": True,
                "prerelease": False,
            },
            timeout=60,
        )
        response.raise_for_status()
    elif response.status_code != 200:
        response.raise_for_status()

    release = response.json()
    upload_url = release["upload_url"].split("{", 1)[0]
    existing = {asset["name"] for asset in release.get("assets", [])}
    for filename, content_type, label in ASSETS:
        path = RELEASE_DIR / filename
        if not path.is_file():
            raise RuntimeError(f"缺少发布文件：{path}")
        if filename not in existing:
            with path.open("rb") as file:
                upload = session.post(
                    upload_url,
                    params={"name": filename, "label": label},
                    headers={"Content-Type": content_type},
                    data=file,
                    timeout=(30, 600),
                )
            upload.raise_for_status()

    verified = session.get(f"{repository}/releases/{release['id']}", timeout=30)
    verified.raise_for_status()
    release = verified.json()
    uploaded = {asset["name"]: asset for asset in release["assets"]}
    for filename, _, _ in ASSETS:
        asset = uploaded.get(filename)
        local_size = (RELEASE_DIR / filename).stat().st_size
        if not asset or asset["state"] != "uploaded" or asset["size"] != local_size:
            raise RuntimeError(f"发布资产验证失败：{filename}")

    if release.get("draft"):
        published = session.patch(
            f"{repository}/releases/{release['id']}",
            json={"draft": False},
            timeout=30,
        )
        published.raise_for_status()
        release = session.get(f"{repository}/releases/{release['id']}", timeout=30)
        release.raise_for_status()
        release = release.json()
        if release.get("draft"):
            raise RuntimeError("GitHub Release 未进入公开状态")

    for filename, _, _ in ASSETS:
        print(f"{filename}\t{uploaded[filename]['browser_download_url']}")
    print(f"RELEASE\t{release['html_url']}")


if __name__ == "__main__":
    main()
