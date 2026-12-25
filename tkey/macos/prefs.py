import json
import os
from pathlib import Path
import tempfile
import sys


PREFS_PATH = Path.home() / "Library/Application Support/tkey/prefs.json"


def load(path=PREFS_PATH):
    try:
        with open(path, encoding="utf-8") as source:
            value = json.load(source)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def save(prefs, path=PREFS_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         delete=False) as target:
            temporary = target.name
            json.dump(obj=prefs, fp=target)
        os.replace(src=temporary, dst=path)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


if __name__ == "__main__":
    values = load()
    values["method"] = sys.argv[1]
    values["new_style"] = sys.argv[2] == "true"
    save(values)
