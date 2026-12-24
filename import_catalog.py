"""Import the approved Excel vocabulary into a loss-aware JSON catalogue."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import openpyxl
from openpyxl.cell.rich_text import CellRichText


def is_red(font) -> bool:
    colour = getattr(font, "color", None)
    return bool(
        colour
        and colour.type == "rgb"
        and colour.rgb[-6:].upper() in {"FF0000", "DE3C36", "C00000"}
    )


def import_catalog(source: Path, destination: Path) -> list[dict]:
    workbook = openpyxl.load_workbook(source, read_only=True, rich_text=True, data_only=True)
    sheet = workbook["定名定义要求"]
    fields = [
        ("name", 5), ("english", 8), ("aliases", 9),
        ("definition", 10), ("references", 11),
    ]
    entries = []
    for row_number, cells in enumerate(sheet.iter_rows(min_row=4, max_col=17), 4):
        values = [str(cell.value or "").strip() for cell in cells]
        if not any(values):
            continue
        if not values[0].isdigit() or not values[5]:
            raise ValueError(f"Unexpected non-term row at Excel row {row_number}")
        marks = {}
        for field_index, column in enumerate(column for _, column in fields):
            cell = cells[column]
            if isinstance(cell.value, CellRichText):
                fragments = [
                    {"text": str(part), "red": is_red(getattr(part, "font", cell.font))}
                    for part in cell.value
                ]
                if any(part["red"] for part in fragments):
                    marks[field_index] = fragments
            elif cell.value and is_red(cell.font):
                marks[field_index] = [{"text": values[column], "red": True}]
        entries.append({
            "id": int(values[0]),
            "source_row": row_number,
            "branch": values[3],
            "category": values[4],
            **{name: values[col] for name, col in fields},
            "type": values[12],
            "author": values[13],
            "revision_note": values[14],
            "reviewer": values[15],
            "review_note": values[16],
            "red_marks": marks,
        })
    workbook.close()
    counts = Counter(entry["name"] for entry in entries)
    if (
        len(entries) != 1682
        or len({entry["id"] for entry in entries}) != len(entries)
        or len(counts) != 1681
        or counts["数据目录"] != 2
        or sum(not entry["definition"] for entry in entries) != 172
    ):
        raise ValueError("The workbook structure differs from the reviewed 20261018 catalogue")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(entries, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Imported {len(entries)} entries, {len(counts)} distinct names, "
        f"{sum(not x['definition'] for x in entries)} empty definitions, "
        f"{sum(bool(x['red_marks']) for x in entries)} red-marked records."
    )
    return entries


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python import_catalog.py SOURCE.xlsx OUTPUT.json")
    import_catalog(Path(sys.argv[1]), Path(sys.argv[2]))
