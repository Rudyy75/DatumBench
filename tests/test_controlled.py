"""Scripted ACP streams only. Never start a provider or write real attempt directories."""
import base64
import json
import shutil
from uuid import uuid4

import pytest

import controlled as study
from episode import read, write
from test_acp_pilot import fake, transcript
from test_panels import REVIEWED, reconstruct


@pytest.fixture
def sandbox(tmp_path, monkeypatch, panels, scripted_cli):
    monkeypatch.setattr(study, "ROOT", tmp_path / "runs")
    monkeypatch.setattr(study, "FREEZE", tmp_path / "freeze.json")
    monkeypatch.setattr(study, "TASKS", panels)
    monkeypatch.setattr(study, "local", lambda *a: pytest.fail("unexpected CLI access"))
    monkeypatch.setattr(study, "isolate", lambda *a: pytest.fail("unexpected launcher"))
    write(study.FREEZE, study.settings())
    return tmp_path


def test_all_pairs(sandbox):
    plan = read(study.FREEZE)
    order = plan["order"]
    assert set(order) == {k+"/"+v for k,v in REVIEWED}
    assert [n.split("/")[0] for n in order[:5]] == [n.split("/")[0] for n in order[5:]]
    assert [n.split("/")[1] for n in order] == ["hole", "edge"]*5
    assert not any(word in plan["prompt"] for word in ("reference", "reward", "private", "tolerance"))
    rows = []
    for i, name in enumerate(order, 1):
        key, variant = name.split("/")
        assert plan["tasks"][name]["png_sha256"] == REVIEWED[key, variant]
        task = study.TASKS / name
        run = sandbox / str(i)
        work, wire = run / "empty", run / "wire"
        work.mkdir(parents=True)
        wire.mkdir()
        write(run / "isolation.json", dict(cwd=str(work)))
        actions = list(reconstruct(key, variant))
        texts = [json.dumps(dict(actions=actions[j:j+32])) for j in range(0, len(actions), 32)]
        client = study.Client(fake(transcript(str(uuid4()), texts)), wire, study.MODEL)
        row = study.session(task, run, client, work)
        assert row == study.replay(task, run)
        assert row["reward"] == row["squares"]["recall"] == 1
        assert row["operations"] == len(actions) and row["turns"] == 2
        prompt = read(wire / "request-5.json")["params"]["prompt"]
        assert prompt[0]["text"] == plan["prompt"]
        assert base64.b64decode(prompt[1]["data"]) == (task/"public/drawing.png").read_bytes()
        assert not list(work.iterdir())
        rows.append(dict(row, task=name))
    assert study.paired_results(rows)["mean_reward_delta"] == 0
    rows[0]["reward"] = 0
    rows[0]["squares"]["recall"] = 0.5
    summary = study.paired_results(rows)
    assert summary["mean_reward_delta"] == -0.2 and summary["mean_recall_delta"] == -0.1
    with pytest.raises(ValueError, match="incomplete"):
        study.paired_results(rows[:-1])


def fake_launcher(monkeypatch, texts):
    calls = []
    cid = str(uuid4())
    def isolate(root, evidence):
        work = root / "empty"
        work.mkdir()
        write(evidence, dict(cwd=str(work)))
        return work, {}, [shutil.which("agy"), "mock"]
    def launch(cmd, **kwargs):
        assert cmd[-1] == "mock"
        calls.append(cmd)
        return fake(transcript(cid, texts))
    buckets = [dict(window=w, remaining_fraction=.5) for w in ("weekly","5h")]
    quota = dict(status="SUCCESS", command=dict(data=dict(groups=[dict(name="Gemini Models", buckets=buckets)])))
    monkeypatch.setattr(study, "isolate", isolate)
    monkeypatch.setattr(study, "local", lambda *a: json.dumps(quota))
    monkeypatch.setattr(study.subprocess, "Popen", launch)
    return calls, buckets


def test_capture_replay_and_stop(sandbox, monkeypatch):
    calls, _ = fake_launcher(monkeypatch, ['{}', '{"action":"render"}', '{"action":"submit"}'])
    result = study.attempt(1)
    assert result["reward"] == 0 and result["status"] == "submitted"
    assert result["malformed"] == result["renders"] == 1
    assert result["usage"]["total_tokens"] == 324
    assert study.audit(1) == result
    with pytest.raises(FileExistsError):
        study.attempt(1)
    with pytest.raises(FileExistsError):
        study.attempt(2)
    assert read(study.ROOT / "2/result.json")["reward"] is None
    with pytest.raises(ValueError, match="incomplete"):
        study.attempt(3)
    (study.ROOT / "1/wire/request-5.json").write_text("{}")
    with pytest.raises(ValueError, match="changed artifacts"):
        study.audit(1)
    with pytest.raises(ValueError, match="replay mismatch"):
        study.replay(study.TASKS / result["task"], study.ROOT / "1")
    assert len(calls) == 2


def test_no_launch_on_drift_or_bad_quota(sandbox, monkeypatch):
    calls, buckets = fake_launcher(monkeypatch, [])
    frozen = study.FREEZE.read_bytes()
    study.FREEZE.write_text("{}")
    with pytest.raises(ValueError, match="drift"):
        study.attempt(1)
    assert not study.ROOT.exists()
    study.FREEZE.write_bytes(frozen)
    buckets[0]["remaining_fraction"] = 0
    with pytest.raises(ValueError, match="quota exhausted"):
        study.attempt(1)
    assert not calls and read(study.ROOT / "1/result.json")["reward"] is None


@pytest.mark.parametrize("value", [-.1, 1.01, None, False, float("nan"), "0.5", "duplicate"])
def test_quota_evidence(value):
    buckets = [dict(window=w, remaining_fraction=.5) for w in ("weekly", "5h")]
    if value == "duplicate":
        buckets.append(buckets[0])
    else:
        buckets[0]["remaining_fraction"] = value
    data = dict(status="SUCCESS", command=dict(data=dict(groups=[dict(name="Gemini Models", buckets=buckets)])))
    with pytest.raises(ValueError, match="quota"):
        study.balances(data)


def test_truncation_and_replay(sandbox, monkeypatch):
    calls, _ = fake_launcher(monkeypatch, [json.dumps(dict(actions=[{"action":"inspect"}]*300))])
    result = study.attempt(1)
    assert result["status"] == "truncated" and result["operations"] == 300
    assert result["reward"] == result["squares"]["recall"] == 0
    assert study.audit(1) == result and len(calls) == 1


def test_image_unavailable_stops(sandbox, monkeypatch):
    calls, _ = fake_launcher(monkeypatch, ['{"error":"image_unavailable"}'])
    with pytest.raises(RuntimeError, match="image_unavailable"):
        study.attempt(1)
    result = read(study.ROOT / "1/result.json")
    assert result["status"] == "infrastructure" and result["reward"] is None
    assert len(calls) == 1


def test_shifted_square(sandbox, monkeypatch):
    actions = list(reconstruct("fork", "hole"))
    square = next(a for a in actions if a["action"] == "rectangle")
    for key in ("lower", "upper"):
        square[key][1] -= 3.25
    fake_launcher(monkeypatch, [json.dumps(dict(actions=actions[i:i+32])) for i in range(0, len(actions), 32)])
    result = study.attempt(1)
    assert result["reward"] == 0 and result["squares"]["recall"] == 20/21
    assert study.audit(1) == result
