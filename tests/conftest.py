import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.di import reset_container


@pytest.fixture(autouse=True)
def reset_app_container():
    reset_container()
    yield
    reset_container()
