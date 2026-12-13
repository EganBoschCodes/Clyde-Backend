import json
import os
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ValidationError

from .result import Result, err, ok


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def ensure_dir(path: Path) -> Result[None]:
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return err(e, f"Failed to create {path}")
    return ok(None)


def read_text(path: Path) -> Result[str]:
    try:
        return ok(path.read_text(encoding="utf-8"))
    except OSError as e:
        return err(e, f"Failed to read {path}")


def file_mtime(path: Path) -> Result[datetime]:
    try:
        return ok(datetime.fromtimestamp(path.stat().st_mtime, UTC))
    except OSError as e:
        return err(e, f"Failed to stat {path}")


def write_text_atomic(path: Path, content: str) -> Result[None]:
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, path)
    except OSError as e:
        return err(e, f"Failed to write {path}")
    return ok(None)


def append_line(path: Path, line: str) -> Result[None]:
    try:
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError as e:
        return err(e, f"Failed to append to {path}")
    return ok(None)


def parse_json(raw: str) -> Result[object]:
    try:
        return ok(json.loads(raw))
    except ValueError as e:
        return err(e)


def safe_validate[T: BaseModel](cls: type[T], data: object) -> Result[T]:
    try:
        return ok(cls.model_validate(data))
    except ValidationError as e:
        return err(ValueError(str(e)))


def safe_validate_json[T: BaseModel](cls: type[T], raw: str) -> Result[T]:
    try:
        return ok(cls.model_validate_json(raw))
    except ValidationError as e:
        return err(ValueError(str(e)))
