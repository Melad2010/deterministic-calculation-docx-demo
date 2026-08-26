# Test receipt

Date: 2026-08-26

Status: PASS. This is an owner-created synthetic capability sample, not a paid client delivery or environmental-regulatory validation.

## Automated behavior

- 9/9 focused `unittest` cases passed.
- The share-ready ZIP was extracted into a clean temporary directory and the same 9/9 tests passed from the archive root.
- Exact worked-example parity was verified with `Decimal` arithmetic.
- Unit normalization, explicit non-detect policy, reverse solving, input hashing, formula hashing, and deterministic report XML were tested.
- Unknown analytes, units, qualifiers, formula versions, negative values, duplicate analytes, and exhausted reverse targets fail loudly.

Command:

```powershell
python -m unittest discover -s tests -v
```

## Document quality

- DOCX accessibility audit: 0 high, 0 medium, 0 low findings.
- Table geometry: 5/5 tables fit the content width with matching table grids and cell widths.
- Section audit: US Letter, portrait, one-inch margins, header and footer present.
- Visual inspection: both rendered pages inspected at original resolution; no clipping, overlap, or unreadable tables.
- PDF render reviewed as a two-page output.

## Boundary

The formulas and data are intentionally synthetic. A production implementation requires the buyer's authoritative schema, exports, formulas, reference tables, rounding rules, worked examples, acceptance cases, report template, and hosting constraints.
