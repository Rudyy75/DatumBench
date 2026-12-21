import pytest

from panels import generate


@pytest.fixture(scope="session")
def panels(tmp_path_factory):
    root = tmp_path_factory.mktemp("review") / "panels"
    generate(root)
    return root
