"""The curation files themselves (etc/*.csv)."""
import csv

import pytest

from conftest import ETC, report


@pytest.mark.parametrize("path", sorted(ETC.glob("*.csv")), ids=lambda p: p.name)
def test_every_row_has_the_columns_of_the_header(path):
    """Every row has as many columns as the header. Ten rows of parts_of_speech.csv had an unquoted comma in
    their Reason ('(owner's notes, 2026-11-10)'), so it was cut off and the Date was wrong (2026-11-30)."""
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        bad = [f"{path.name} line {reader.line_num}: {len(row)} columns, not {len(header)}: {row[:3]}"
               for row in reader if len(row) != len(header)]
    report(bad, "rows with the wrong number of columns")
