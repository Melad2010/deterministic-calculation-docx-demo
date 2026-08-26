from __future__ import annotations

import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
WORKTREE = ROOT.parents[4]
DESTINATION = (
    WORKTREE
    / "docs"
    / "platforms"
    / "upwork"
    / "assets"
    / "capability_samples"
    / "deterministic_calc_docx_demo"
    / "Deterministic_Calculation_DOCX_Capability_Sample.zip"
)

INCLUDED = (
    ".gitignore",
    "README.md",
    "TEST_RECEIPT.md",
    "requirements.txt",
    "__init__.py",
    "engine.py",
    "report.py",
    "demo.py",
    "build_package.py",
    "specs/formula_spec_v1.json",
    "tests/test_engine_and_report.py",
    "output/calculation_audit.json",
    "output/synthetic_calculation_report.docx",
    "output/synthetic_calculation_report.pdf",
)


def build_archive() -> Path:
    missing = [relative for relative in INCLUDED if not (ROOT / relative).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing package files: {missing}")

    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(DESTINATION, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for relative in INCLUDED:
            archive.write(ROOT / relative, arcname=relative)
    return DESTINATION


if __name__ == "__main__":
    print(build_archive())
