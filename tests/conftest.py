import os

import pytest

from rtguard.parse import QNX_INC


def pytest_collection_modifyitems(config, items):
    """Skip everything when the QNX 8.0 headers aren't installed."""
    if os.path.isdir(QNX_INC):
        return
    skip = pytest.mark.skip(reason=f"QNX headers not found at {QNX_INC}")
    for item in items:
        item.add_marker(skip)
