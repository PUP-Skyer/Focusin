import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.1.0"


def run(command, cwd):
    print("+", " ".join(map(str, command)), flush=True)
    subprocess.run(command, cwd=cwd, check=True)


def main():
    pnpm = shutil.which("pnpm.cmd") or shutil.which("pnpm")
    if not pnpm:
        raise RuntimeError("未找到 pnpm，请先安装 Node.js 与 pnpm")
    run([pnpm, "build"], ROOT / "web")

    icon_path = ROOT / "desktop" / "focusin.ico"
    with Image.open(ROOT / "web" / "public" / "brand" / "xiaoju.jpg") as image:
        image.save(icon_path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

    run([sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", str(ROOT / "desktop" / "focusin.spec")], ROOT)

    release_dir = ROOT / "release"
    release_dir.mkdir(parents=True, exist_ok=True)
    executable = release_dir / f"FocusIn-{VERSION}-windows-x64.exe"
    shutil.copy2(ROOT / "dist" / "FocusIn.exe", executable)
    digest = hashlib.sha256(executable.read_bytes()).hexdigest()
    executable.with_suffix(".exe.sha256").write_text(f"{digest}  {executable.name}\n", encoding="ascii")
    print(f"Built {executable} ({executable.stat().st_size / 1024 / 1024:.1f} MiB)")
    print(f"SHA256 {digest}")


if __name__ == "__main__":
    main()
