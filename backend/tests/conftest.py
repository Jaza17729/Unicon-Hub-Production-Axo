from pathlib import Path
from tempfile import TemporaryDirectory
import pytest


@pytest.fixture
def tmp_path():
    # Keep test artifacts inside the writable workspace, not another user's TEMP.
    root=Path(__file__).resolve().parents[1]/".test-temp"
    root.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=root) as folder:
        yield Path(folder)
