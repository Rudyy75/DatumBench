import pytest

from replay import RESULTS, verify


def test_published_trials(panels):
    verify(panels)


def test_helium_trials(panels):
    verify(panels, results=RESULTS / "helium")


def test_changed_drawing_fails(tmp_path):
    folder = tmp_path / "fork/hole/public"
    folder.mkdir(parents=True)
    (folder / "drawing.png").write_bytes(b"wrong")
    with pytest.raises(ValueError, match="Frozen input changed"):
        verify(tmp_path)
