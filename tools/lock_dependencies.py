"""Record only project dependencies and their transitive requirements."""
from importlib.metadata import distribution
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

queue = ["mediapipe", "numpy", "opencv-contrib-python", "PySide6", "reportlab", "Pillow", "pytest", "pyinstaller", "PyMuPDF"]
found = {}
while queue:
    name = queue.pop()
    key = canonicalize_name(name)
    if key in found:
        continue
    package = distribution(name)
    found[key] = f"{package.metadata['Name']}=={package.version}"
    for dependency in package.requires or []:
        req = Requirement(dependency)
        if req.marker is None or req.marker.evaluate({"extra": ""}):
            queue.append(req.name)
path = Path(__file__).resolve().parents[1] / "requirements-lock.txt"
path.write_text("# Validated Windows x64 runtime and development dependencies\n" + "\n".join(found[k] for k in sorted(found)) + "\n", encoding="utf-8")
print(f"Recorded {len(found)} distributions in {path.name}.")

