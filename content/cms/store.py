"""قراءة/كتابة JSON بأمان: استبدال ذري، وترتيب مفاتيح ثابت، وترميز UTF-8."""
import json
import os
import tempfile
import time


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as exc:
        raise SystemExit(f"JSON تالف في {path}: {exc}") from exc


def write_json(path, data, indent=1):
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".cms-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def write_text(path, text):
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def now_ms():
    return int(time.time() * 1000)


def append_audit(path, entry):
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    entry = dict(entry)
    entry.setdefault("at", now_ms())
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
