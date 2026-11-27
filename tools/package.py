"""Bundle the portable folder and inspectable sources without the local venv."""
from pathlib import Path
import zipfile
import argparse
import sys

root = Path(__file__).resolve().parents[1]
dist = root / "dist"
parser = argparse.ArgumentParser()
sys.path.insert(0, str(root))
from cardboarddrive import __version__
parser.add_argument("--app-dir", default=f"dist/{__version__}/CardboardDrive")
args = parser.parse_args()
app_folder = root / args.app_dir
assert (app_folder / "CardboardDrive.exe").is_file()

with zipfile.ZipFile(dist / "CardboardDrive-Windows-x64.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for path in sorted(app_folder.rglob("*")):
        if path.is_file():
            archive.write(path, Path("CardboardDrive") / path.relative_to(app_folder))

source_names = ["cardboarddrive", "tests", "tools", "docs", "profiles", "output/markers", "README.md",
                "LICENSE", "RELEASE.md", "pyproject.toml", "requirements.txt", "requirements-dev.txt", "requirements-lock.txt",
                "Install.cmd", "Install.ps1", "Launch CardboardDrive.cmd", "Launch Demo.cmd", "Build.ps1",
                "CardboardDrive.spec", "run.py", ".gitignore"]
with zipfile.ZipFile(dist / "CardboardDrive-source.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for name in source_names:
        start = root / name
        for path in (sorted(start.rglob("*")) if start.is_dir() else [start]):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, Path("CardboardDrive-source") / path.relative_to(root))

for path in dist.glob("*.zip"):
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
    print(f"{path.name}: {path.stat().st_size / 1024**2:.1f} MiB, verified")

