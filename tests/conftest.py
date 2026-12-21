from pathlib import Path
import shutil
import sys

import pytest

from panels import generate


@pytest.fixture(scope="session")
def panels(tmp_path_factory):
    root = tmp_path_factory.mktemp("review") / "panels"
    generate(root)
    return root


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def fluxpad():
    plate = ROOT / "assets/fluxpad/302_PLATE"
    if not plate.parent.exists():
        pytest.skip("Optional Fluxpad pilot assets absent (see docs/pilot.md)")
    return plate


@pytest.fixture
def scripted_cli(monkeypatch):
    # The frozen runner hashes a binary even when the provider is scripted.
    which = shutil.which
    monkeypatch.chdir(ROOT / "datumbench")
    monkeypatch.setattr(shutil, "which", lambda name: sys.executable if name == "agy" else which(name))
