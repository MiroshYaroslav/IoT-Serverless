from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FUNCTIONS = {"ingest": "functions/ingest/handler.py", "processor": "functions/processor/handler.py", "history": "functions/history/handler.py", "upload_url": "functions/upload_url/handler.py"}


def build(name: str, handler_path: str, output_dir: Path) -> None:
    with tempfile.TemporaryDirectory(prefix=f"iot-{name}-") as temporary:
        staging = Path(temporary)
        function_dir = Path(handler_path).parent
        shutil.copytree(ROOT / function_dir, staging / function_dir)
        shutil.copytree(ROOT / "functions/common", staging / "functions/common")
        (staging / "functions" / "__init__.py").touch()
        requirements = ROOT / "functions/requirements.txt"
        uv = shutil.which("uv")
        if uv:
            install_command = [uv, "pip", "install", "--python", sys.executable, "--target", str(staging), "-r", str(requirements)]
        else:
            install_command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--target", str(staging), "-r", str(requirements)]
        subprocess.run(install_command, check=True)
        archive = output_dir / f"{name}.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for file in staging.rglob("*"):
                if file.is_file() and "__pycache__" not in file.parts:
                    bundle.write(file, file.relative_to(staging))
        print(f"Built {archive.relative_to(ROOT)}")


def main() -> None:
    output_dir = ROOT / "build"
    output_dir.mkdir(exist_ok=True)
    for name, handler_path in FUNCTIONS.items():
        build(name, handler_path, output_dir)


if __name__ == "__main__":
    main()
