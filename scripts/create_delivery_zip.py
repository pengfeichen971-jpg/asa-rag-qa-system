from __future__ import annotations

import shutil
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
OUTPUTS = WORKSPACE / "outputs"
ZIP_PATH = OUTPUTS / "asa-rag-app-deliverable-v3.zip"


EXCLUDE_PARTS = {"__pycache__", ".pytest_cache"}


def should_include(path: Path) -> bool:
    return not any(part in EXCLUDE_PARTS for part in path.parts)


def main() -> None:
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in ROOT.rglob("*"):
            if path.is_file() and should_include(path):
                zf.write(path, path.relative_to(ROOT.parent))
    for name in [
        "data/results/qa_predictions.csv",
        "data/results/experiment_summary.json",
        "data/results/special_test_predictions.csv",
        "data/results/special_test_summary.json",
        "data/indexes/index_summary.json",
        "README.md",
        "DELIVERY_CHECKLIST.md",
    ]:
        src = ROOT / name
        if src.exists():
            dst = OUTPUTS / f"asa-rag-{Path(name).stem}-v3{Path(name).suffix}"
            shutil.copy2(src, dst)
    print(ZIP_PATH)


if __name__ == "__main__":
    main()
