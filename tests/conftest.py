import csv
import io

import pytest

from limitdesk.demo import DEMO_DATES, GOLDEN, read_folder
from limitdesk.engine import calculate


@pytest.fixture
def raw_files():
    return read_folder(GOLDEN)


@pytest.fixture
def clean_files(raw_files):
    return {**raw_files, **read_folder(GOLDEN / "correction")}


@pytest.fixture
def clean_result(clean_files):
    return calculate(clean_files, DEMO_DATES)


def edit(files, slot, transform):
    rows = list(csv.reader(io.StringIO(files[slot].decode())))
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows([rows[0], *transform(rows[1:])])
    return {**files, slot: buffer.getvalue().encode()}
