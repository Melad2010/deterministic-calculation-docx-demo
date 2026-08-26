from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


BLUE = "2E74B5"
DARK_BLUE = "1F4D78"
INK = "0B2545"
MUTED = "5F6B76"
LIGHT_FILL = "E8EEF5"
CALLOUT_FILL = "F4F6F9"
WARNING_FILL = "FFF4CE"
TABLE_WIDTH_DXA = 9360
TABLE_INDENT_DXA = 120
CELL_MARGIN_DXA = {"top": 80, "bottom": 80, "start": 120, "end": 120}


def _set_run_font(
    run,
    *,
    name: str = "Calibri",
    size: float | None = None,
    color: str | None = None,
    bold: bool | None = None,
    italic: bool | None = None,
) -> None:
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:hAnsi"), name)
    if size is not None:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def _set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def _set_cell_margins(cell) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.find(qn("w:tcMar"))
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for side, value in CELL_MARGIN_DXA.items():
        node = tc_mar.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def _set_table_geometry(table, widths_dxa: Iterable[int], *, indent_dxa: int = TABLE_INDENT_DXA) -> None:
    widths = tuple(int(value) for value in widths_dxa)
    if sum(widths) != TABLE_WIDTH_DXA:
        raise ValueError(f"Table widths must sum to {TABLE_WIDTH_DXA} DXA")
    if any(value <= 0 for value in widths):
        raise ValueError("Table widths must be positive")

    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr

    for tag, value in (("w:tblW", TABLE_WIDTH_DXA), ("w:tblInd", indent_dxa)):
        node = tbl_pr.find(qn(tag))
        if node is None:
            node = OxmlElement(tag)
            tbl_pr.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")

    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")

    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths:
        column = OxmlElement("w:gridCol")
        column.set(qn("w:w"), str(width))
        grid.append(column)

    for row in table.rows:
        for index, cell in enumerate(row.cells):
            width = widths[index]
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            cell.width = Inches(width / 1440)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _set_cell_margins(cell)


def _repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    marker = tr_pr.find(qn("w:tblHeader"))
    if marker is None:
        marker = OxmlElement("w:tblHeader")
        tr_pr.append(marker)
    marker.set(qn("w:val"), "true")


def _style_cell_text(cell, *, bold: bool = False, color: str = INK, size: float = 9.5) -> None:
    for paragraph in cell.paragraphs:
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = 1.15
        for run in paragraph.runs:
            _set_run_font(run, size=size, color=color, bold=bold)


def _add_table(
    document: Document,
    headers: tuple[str, ...],
    rows: Iterable[tuple[str, ...]],
    widths_dxa: tuple[int, ...],
    *,
    warning_rows: set[int] | None = None,
) -> None:
    row_values = tuple(rows)
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.rows[0].cells[0].text = headers[0]
    for index, value in enumerate(headers[1:], start=1):
        table.rows[0].cells[index].text = value
    _repeat_header(table.rows[0])
    for cell in table.rows[0].cells:
        _set_cell_shading(cell, LIGHT_FILL)
        _style_cell_text(cell, bold=True, size=9)

    flagged = warning_rows or set()
    for row_index, values in enumerate(row_values):
        cells = table.add_row().cells
        for column_index, value in enumerate(values):
            cells[column_index].text = str(value)
            if row_index in flagged:
                _set_cell_shading(cells[column_index], WARNING_FILL)
            _style_cell_text(cells[column_index])
    _set_table_geometry(table, widths_dxa)

    spacer = document.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def _configure_styles(document: Document) -> None:
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(11)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25

    settings = {
        "Heading 1": (16, BLUE, 18, 10),
        "Heading 2": (13, BLUE, 14, 7),
        "Heading 3": (12, DARK_BLUE, 10, 5),
    }
    for name, (size, color, before, after) in settings.items():
        style = document.styles[name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True


def _add_labeled_line(document: Document, label: str, value: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(3)
    run = paragraph.add_run(f"{label}: ")
    _set_run_font(run, bold=True, color=INK)
    value_run = paragraph.add_run(value)
    _set_run_font(value_run, color=INK)


def _add_callout(document: Document, label: str, text: str) -> None:
    table = document.add_table(rows=1, cols=1)
    table.style = "Table Grid"
    _repeat_header(table.rows[0])
    cell = table.cell(0, 0)
    _set_cell_shading(cell, CALLOUT_FILL)
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.15
    label_run = paragraph.add_run(f"{label}: ")
    _set_run_font(label_run, size=10, color=INK, bold=True)
    text_run = paragraph.add_run(text)
    _set_run_font(text_run, size=10, color=INK)
    _set_table_geometry(table, (TABLE_WIDTH_DXA,))


def build_report(path: Path, audit: dict[str, Any]) -> None:
    document = Document()
    section = document.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.right_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)
    section.start_type = WD_SECTION.NEW_PAGE

    _configure_styles(document)
    document.core_properties.title = "Synthetic Deterministic Calculation Report"
    document.core_properties.subject = "Tested capability sample"
    document.core_properties.author = "PHIS capability sample"
    document.core_properties.keywords = "synthetic, deterministic, calculation, audit, docx"

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    header.paragraph_format.space_after = Pt(0)
    header_run = header.add_run("DETERMINISTIC CALCULATION CAPABILITY SAMPLE")
    _set_run_font(header_run, size=8.5, color=MUTED, bold=True)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.paragraph_format.space_before = Pt(0)
    footer_run = footer.add_run("Synthetic data | Numeric path: deterministic Decimal")
    _set_run_font(footer_run, size=8, color=MUTED)

    title = document.add_paragraph()
    title.paragraph_format.space_before = Pt(8)
    title.paragraph_format.space_after = Pt(4)
    title_run = title.add_run("Synthetic Deterministic Calculation Report")
    _set_run_font(title_run, size=24, color=INK, bold=True)

    subtitle = document.add_paragraph()
    subtitle.paragraph_format.space_after = Pt(14)
    subtitle_run = subtitle.add_run("Versioned formula execution, worked-example parity, provenance, and review flags")
    _set_run_font(subtitle_run, size=12, color=MUTED)

    _add_labeled_line(document, "Run ID", audit["run_id"])
    _add_labeled_line(document, "Generated", audit["generated_at"])
    _add_labeled_line(document, "Formula", f"{audit['formula']['id']} v{audit['formula']['version']}")

    _add_callout(
        document,
        "Evidence boundary",
        "Owner-created tested capability sample using synthetic values. It is not client work and does not make an environmental or regulatory decision.",
    )

    result = audit["result"]
    document.add_heading("Calculation result", level=1)
    _add_table(
        document,
        ("Field", "Value"),
        (
            ("Combined hazard index", result["total_hazard_index"]),
            ("Classification", result["classification"]),
            ("Formula specification SHA-256", audit["formula"]["spec_sha256"]),
            ("Canonical input SHA-256", audit["input_sha256"]),
        ),
        (2700, 6660),
    )

    document.add_heading("Line-by-line analyte trace", level=1)
    analyte_rows = []
    warning_rows: set[int] = set()
    for row_index, row in enumerate(result["analytes"]):
        analyte_rows.append(
            (
                row["analyte"],
                f"{row['qualifier']} {row['source_value']} {row['source_unit']}",
                row["normalized_mg_per_kg"],
                row["threshold_mg_per_kg"],
                row["weighted_ratio"],
            )
        )
        if any(row["analyte"] in flag for flag in result["technician_review_flags"]):
            warning_rows.add(row_index)
    _add_table(
        document,
        ("Analyte", "Source input", "Normalized mg/kg", "Threshold mg/kg", "Weighted ratio"),
        analyte_rows,
        (1450, 2100, 1850, 1850, 2110),
        warning_rows=warning_rows,
    )

    document.add_page_break()
    document.add_heading("Verification controls", level=1)
    _add_table(
        document,
        ("Control", "Recorded evidence"),
        (
            ("Numeric path", "Pure Python Decimal operations; no LLM runtime in calculations"),
            ("Version control", f"Immutable formula version {audit['formula']['version']} plus specification hash"),
            ("Input traceability", "Canonical normalized input payload plus SHA-256"),
            ("Unknown cases", "Unsupported units, analytes, qualifiers, versions, and invalid values raise explicit errors"),
            ("Human review", "Flags are surfaced; the document never silently converts a review case into an accepted result"),
        ),
        (2300, 7060),
    )

    flags = tuple(result["technician_review_flags"])
    if flags:
        document.add_heading("Annex A - Technician review flags", level=1)
        _add_table(
            document,
            ("Flag", "Required action"),
            tuple((flag, "Review the supplied specification and source evidence before accepting this result.") for flag in flags),
            (4300, 5060),
            warning_rows=set(range(len(flags))),
        )

    document.add_heading("Scope boundary", level=1)
    boundary = document.add_paragraph()
    boundary.paragraph_format.space_after = Pt(0)
    boundary_run = boundary.add_run(
        "This sample demonstrates calculation determinism, explicit validation, traceability, report assembly, and conditional annexing. "
        "A live implementation still requires the buyer's authoritative formulas, raw lab exports, workbook, rounding rules, acceptance cases, document template, hosting, and domain approval."
    )
    _set_run_font(boundary_run, size=10.5, color=INK)

    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)
