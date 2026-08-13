from __future__ import annotations

import csv
import io

from .models import REQUIRED_COLUMNS, WbsTask


def to_csv(tasks: list[WbsTask]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(REQUIRED_COLUMNS), lineterminator="\n")
    writer.writeheader()
    for task in tasks:
        data = task.model_dump()
        writer.writerow(
            {column: "" if data[column] is None else data[column] for column in REQUIRED_COLUMNS}
        )
    return output.getvalue()


def to_xlsx(tasks: list[WbsTask]) -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "WBS"
    sheet.append(list(REQUIRED_COLUMNS))
    for task in tasks:
        data = task.model_dump()
        sheet.append([data[column] for column in REQUIRED_COLUMNS])
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column_cells in sheet.columns:
        width = min(max(len(str(cell.value or "")) for cell in column_cells) + 2, 40)
        sheet.column_dimensions[column_cells[0].column_letter].width = width
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()
