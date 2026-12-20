"""Exercise the real ACP adapter over in-memory streams. No provider process."""
import io
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

import acp_pilot as pilot
from acp_smoke import Client
from episode import read
from policy import construction
from prepare import load_task, prepare


def transcript(cid, texts, effort="high"):
    def result(i, **fields):
        return dict(jsonrpc="2.0", id=i, result=fields)

    def update(kind, **fields):
        return dict(jsonrpc="2.0", method="session/update", params=dict(
            sessionId=cid, update=dict(sessionUpdate=kind, **fields)))

    config = [dict(id=k, currentValue=v) for k, v in
              (("model", "gemini-4-hydrogen"), ("thought_level", effort), ("mode", "default"))]
    yield result(1, agentInfo=dict(version="1.6.1"), agentCapabilities=dict(promptCapabilities=dict(image=True)))
    yield result(2, sessionId=cid, models=dict(availableModels=[dict(modelId=pilot.MODEL)]))
    yield result(3, configOptions=config)
    yield result(4, configOptions=config)
    yield update("config_option_update", configOptions=config)
    for i, text in enumerate(texts):
        yield update("agent_message_chunk", content=dict(type="text", text=text))
        yield result(i+5, stopReason="end_turn", usage=dict(inputTokens=100-i, outputTokens=9,
                     thoughtTokens=4, cachedReadTokens=i*10, cachedWriteTokens=0, totalTokens=109-i))


def fake(messages):
    return SimpleNamespace(stdin=io.StringIO(), stdout=io.StringIO("".join(json.dumps(m)+"\n" for m in messages)),
                           wait=lambda timeout: 0, returncode=0, kill=lambda: None)


@pytest.fixture
def task(tmp_path):
    folder = tmp_path / "fixture"
    drawing = Path("assets/fluxpad/302_PLATE.PDF")
    prepare(drawing, drawing.with_suffix(".DXF"), folder)
    return folder


def test_full_trial_and_replay(task, tmp_path, monkeypatch):
    monkeypatch.setattr(pilot, "TASK", task)
    monkeypatch.setattr(pilot, "ROOT", tmp_path / "runs")
    monkeypatch.setattr(pilot, "FREEZE", tmp_path / "freeze.json")
    pilot.write(pilot.FREEZE, pilot.frozen_settings())
    answers = list(construction(load_task(task)[1]))
    texts = ['{"action":"create","action":"submit"}', '{"action":"render"}',
             json.dumps(dict(actions=answers[:32])), json.dumps(dict(actions=answers[32:]))]
    cid = str(uuid4())
    work = tmp_path / "empty"
    work.mkdir()
    monkeypatch.setattr(pilot, "isolate", lambda *args: (work, {}, ["fake"]))
    buckets = [dict(window=k, remaining_fraction=0.5) for k in ("5h", "weekly")]
    quota = dict(status="SUCCESS", command=dict(data=dict(groups=[dict(name="Gemini Models", buckets=buckets)])))
    monkeypatch.setattr(pilot, "local", lambda *args: json.dumps(quota))
    launches = []

    def start(cmd, **kwargs):
        assert cmd == ["fake"]
        launches.append(cmd)
        return fake(transcript(cid, texts))

    monkeypatch.setattr(pilot.subprocess, "Popen", start)
    pilot.attempt(1)
    run = pilot.ROOT / "1"
    assert pilot.audit(run) == ("submitted", 1.0)
    assert read(run / "episode/score.json")["comparison"]
    assert read(run / "result.json")["usage"]["total_tokens"] == 430
    assert read(run / "episode/manifest.json")["offline"] is False
    assert not list(work.iterdir())
    assert "format_error" in read(run / "wire/request-6.json")["params"]["prompt"][0]["text"]
    assert read(run / "wire/request-7.json")["params"]["prompt"][1]["type"] == "image"
    first = read(run / "wire/request-5.json")["params"]["prompt"]
    assert first[0]["text"] == read(pilot.FREEZE)["prompt"]
    assert all(k not in first[0]["text"] for k in ("302_PLATE", "reference", "tolerance", "reward"))
    with pytest.raises(FileExistsError):
        pilot.attempt(1)
    with pytest.raises(FileExistsError):
        pilot.attempt(2)
    assert len(launches) == 2
    (run / "wire/request-6.json").write_text("{}")
    with pytest.raises(ValueError, match="artifact changed"):
        pilot.audit(run)
    with pytest.raises(ValueError, match="prompt mismatch"):
        pilot.verify_session(task, run)
    pilot.FREEZE.write_text("{}")
    with pytest.raises(ValueError, match="protocol changed"):
        pilot.attempt(3)
    assert len(launches) == 2


@pytest.mark.parametrize("failure", ["model", "session", "tool", "missing_usage", "crash"])
def test_fail_closed(tmp_path, failure):
    msgs = list(transcript(str(uuid4()), ["{}"], "low" if failure == "model" else "high"))
    if failure == "session":
        msgs[-2]["params"]["sessionId"] = "wrong"
    elif failure == "tool":
        msgs[-2]["params"]["update"]["sessionUpdate"] = "tool_call"
    elif failure == "missing_usage":
        msgs[-1]["result"].pop("usage")
    elif failure == "crash":
        msgs.pop()
    work = tmp_path / "empty"
    work.mkdir()
    client = Client(fake(msgs), tmp_path, pilot.MODEL)
    state = client.open(work)
    with pytest.raises(ValueError):
        client.select(state)
        client.call("session/prompt", dict(sessionId=client.session, prompt=[]))
        pilot.advance(dict.fromkeys(pilot.COUNTERS, 0), client.usage)
    assert client.serial <= 5


@pytest.mark.parametrize("msg", ['{}', '{"actions":[]}', '{"action":"submit","actions":[]}',
                                 '{"action":"save"} {"action":"submit"}', '[]', '{"action":"render","x":NaN}',
                                 '{"actions":[{"action":"submit","action":"save"}]}'])
def test_reject_format(msg):
    with pytest.raises(ValueError):
        pilot.action(msg)


def test_fenced_batch():
    assert pilot.action('```json\n{"actions":[{"action":"submit"}],"uncertainties":"radius"}\n```') == [
        {"action": "submit"}]
    with pytest.raises(RuntimeError):
        pilot.action('{"error":"image_unavailable"}')
