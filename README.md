# Deterministic calculation and DOCX capability sample

Status: owner-created, synthetic, tested capability sample. It is not a paid client delivery and does not prove environmental-domain or regulatory approval.

## What it demonstrates

- a versioned JSON formula specification with a stable SHA-256;
- pure deterministic calculations using Python `Decimal` and explicit `ROUND_HALF_UP` display rounding;
- strict analyte, unit, qualifier, duplicate, range, and formula-version validation;
- unit normalization from `ug/kg` to `mg/kg`;
- an explicit non-detect substitution policy that always raises a technician-review flag;
- forward calculation and exact reverse solving against a frozen target;
- worked-example parity, boundary tests, negative tests, and reproducible report XML;
- a canonical JSON audit trail containing formula and input hashes;
- a professional DOCX report with a line-by-line calculation trace and conditional review annex.

## What it does not prove

- correctness of any real environmental formula, threshold, regulatory rule, or laboratory interpretation;
- compatibility with a buyer's nine lab formats or thirteen-sheet workbook;
- production hosting, access control, object-storage versioning, PDF parity, or cross-version Microsoft Word behavior;
- acceptance of an unknown buyer's formulas, examples, templates, or review process.

The formula names and values are intentionally synthetic. A live implementation begins only after the authoritative data model, raw exports, formula specification, worked examples, rounding rules, acceptance criteria, document template, and hosting constraints are frozen.

## Run the sample

Install the only runtime dependency and run the sample:

```powershell
python -m pip install -r requirements.txt
python demo.py
```

## Run the focused tests

```powershell
python -m unittest discover -s tests -v
```

## Output

- `output/calculation_audit.json`
- `output/synthetic_calculation_report.docx`
- `output/synthetic_calculation_report.pdf` (rendered review artifact)

The share-ready archive is built only after the tests and rendered DOCX inspection pass. See `TEST_RECEIPT.md` for the exact validation evidence.
