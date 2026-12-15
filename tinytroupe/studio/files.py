"""Small, project-confined UTF-8 file operations shared by all surfaces."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

ASSETS = Path(__file__).parent / "assets"


def inside(root: Path, name: str) -> Path:
    path = root / name
    if root.resolve() not in path.resolve().parents or path.resolve() != root.resolve() / name:
        raise ValueError(f"Not a plain path in this project: {name}")
    return path


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data)
    os.replace(temp.name, path)


def save(path: Path, value: object) -> None:
    write(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def project() -> Path:
    for root in (Path.cwd(), *Path.cwd().parents):
        if inside(root, ".tinytroupe/kit.json").is_file():
            return root
    raise ValueError("No simulation project here. Use 'tinytroupe project init PATH'.")
