import pytest
from acp_smoke import exercise, verify, verify_model, parse


def test_fake_session(tmp_path):
    calls = []

    def scripted(question, png):
        index = len(calls)
        calls.append(question)
        assert png == (tmp_path / ("drawing.png" if not index else "render.png")).read_bytes()
        return (tmp_path / f"key-{index}.json").read_text()

    exercise(tmp_path, scripted)
    assert len(calls) == 2
    verify(tmp_path)
    (tmp_path / "response-1.json").write_text('"{}"')
    with pytest.raises(ValueError, match="incorrect response"):
        verify(tmp_path)


def test_fail_closed():
    with pytest.raises(ValueError):
        parse('{"code":"123","code":"456"}')
    options = [dict(id=k, currentValue=v) for k, v in
               [("model", "gemini-4-hydrogen"), ("thought_level", "low"), ("mode", "default")]]
    verify_model(dict(configOptions=options))
    options[1]["currentValue"] = "high"
    with pytest.raises(ValueError, match="mismatch"):
        verify_model(dict(configOptions=options))
