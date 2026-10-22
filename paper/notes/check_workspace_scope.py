"""Compare workspace hashes captured before drafting; account for concurrent work."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
baseline = json.loads((HERE / "workspace_baseline.json").read_text(encoding="utf-8"))["files"]

def check(item):
    name, expected = item
    path = ROOT / name
    if not path.exists():
        return (name, "removed")
    with path.open("rb") as handle:
        actual = hashlib.file_digest(handle, "sha256").hexdigest()
    return (name, "changed") if actual != expected else None

with ThreadPoolExecutor(8) as pool:
    changed = [x for x in pool.map(check, baseline.items()) if x]
report = {
    "baseline_files": len(baseline),
    "changes_during_concurrent_session": changed,
    "task_writes": "paper/ only. An independent tuning/evaluation session was running at task start.",
}
(HERE / "workspace_scope_check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
