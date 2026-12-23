import shutil
from pathlib import Path

from app.core.config import get_settings


def upload_root() -> Path:
    root = Path(get_settings().upload_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root


def absolute_path(file_key: str) -> Path:
    root = upload_root().resolve()
    path = (root / file_key).resolve()
    if root not in path.parents and path != root:
        raise ValueError("非法文件路径")
    return path


def delete_file(file_key: str | None) -> None:
    if not file_key:
        return
    path = absolute_path(file_key)
    if path.is_file():
        path.unlink(missing_ok=True)


def move_file(source: Path, file_key: str) -> Path:
    target = absolute_path(file_key)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(target))
    return target
