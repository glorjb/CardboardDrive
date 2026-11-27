"""Write THIRD_PARTY_NOTICES.txt for the portable build from the installed runtime packages.

Walks the runtime requirements in pyproject.toml and their dependencies, then copies each
distribution's declared license and bundled license files. Run with the build environment's Python.
"""
from importlib import metadata
from pathlib import Path
import argparse
import re
import tomllib

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--out", type=Path, default=root / "dist" / "THIRD_PARTY_NOTICES.txt")
args = parser.parse_args()

HEADER = """CardboardDrive third-party notices

CardboardDrive itself is MIT licensed (LICENSE.txt). The portable folder also contains the
components below. Their licenses are reproduced from the installed packages used for the build.

Not included: the vJoy driver. Users install it separately from its own release page.

Bundled model: MediaPipe Hand Landmarker (cardboarddrive/assets/hand_landmarker.task),
from Google's MediaPipe model host. Google's model card states it is licensed under the
Apache License, Version 2.0. See cardboarddrive/assets/README.md for the source and checksum.

Qt / PySide6: Qt for Python is used under the GNU Lesser General Public License v3. The Qt
libraries are shipped as separate, replaceable DLLs in _internal/PySide6. Qt source code is
available from https://download.qt.io/official_releases/ and PySide6 source from
https://code.qt.io/cgit/pyside/pyside-setup.git/.

Python runtime: Python Software Foundation License (https://docs.python.org/3/license.html).
Microsoft Visual C++ runtime DLLs are redistributed under Microsoft's redistribution terms.
"""


def name_of(requirement: str) -> str:
    return re.split(r"[\s<>=!~\[;(]", requirement.strip(), maxsplit=1)[0].lower().replace("_", "-")


def runtime_names() -> list[str]:
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    pending = [name_of(r) for r in project["dependencies"]]
    seen: dict[str, metadata.Distribution] = {}
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        seen[name] = dist
        for req in dist.requires or []:
            if "extra ==" not in req:
                pending.append(name_of(req))
    return sorted(seen)


sections = [HEADER]
for name in runtime_names():
    dist = metadata.distribution(name)
    meta = dist.metadata
    declared = meta.get("License-Expression") or meta.get("License") or ""
    if len(declared) > 200 or not declared.strip():
        classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
        declared = ", ".join(classifiers) or "see license files below"
    texts = []
    for file in dist.files or []:
        if re.search(r"(LICEN[CS]E|COPYING|NOTICE|AUTHORS)", file.name, re.I) and ".dist-info" in str(file):
            path = Path(dist.locate_file(file))
            if path.is_file():
                texts.append(f"--- {file.name} ---\n{path.read_text(encoding='utf-8', errors='replace').strip()}")
    sections.append("\n".join([
        "=" * 78,
        f"{meta['Name']} {dist.version}",
        f"License: {declared.strip()}",
        f"Home: {meta.get('Home-page') or meta.get('Project-URL') or 'n/a'}",
        "",
        *(texts or ["(No license file shipped in the package metadata.)"]),
    ]))

args.out.parent.mkdir(parents=True, exist_ok=True)
args.out.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
print(f"{args.out}: {len(sections) - 1} packages")
