"""CSV exports shared by reports, survey results and case lists."""

import csv
import io

from fastapi.responses import Response


def csv_safe(value) -> str:
    """Neutralise spreadsheet formulas (=, +, -, @, tab, CR at the start)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def csv_response(filename: str, header: list[str], rows) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([csv_safe(h) for h in header])
    for row in rows:
        writer.writerow([csv_safe(v) for v in row])
    # BOM so spreadsheet programs open Arabic text as UTF-8.
    return Response("﻿" + buffer.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "Cache-Control": "no-store"})
