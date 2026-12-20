import pytest
from environment import Environment
from prepare import prepare, contours
from pathlib import Path


@pytest.fixture
def task(tmp_path):
    src = Path("assets/fluxpad/302_PLATE")
    dest = tmp_path / "plate"
    prepare(src.with_suffix(".PDF"), src.with_suffix(".DXF"), dest)
    return dest


def test_actions(task):
    env = Environment()
    env.reset(task)
    actions = [dict(action="circle", center=[0, 0], radius=1),
               dict(action="copy", id="E1", delta=[5, 0]),
               dict(action="move", id="E2", delta=[0, float("nan")]),
               dict(action="get", id="E2"), dict(action="save")]
    obs, reward, done, truncated, info = env.step(actions)
    assert not (reward or done or truncated or info)
    assert not obs["results"][2]["ok"]
    assert obs["results"][3]["center"] == [5, 0]
    assert env.remaining == 295
    assert env.render().startswith(b"\x89PNG")
    env.step(dict(action="erase", id="E1"))
    env.step(dict(action="create"))
    assert not env.entities and env.remaining == 293
    env.reset(task)
    assert [env.step(a)[0]["results"][0] for a in actions] == obs["results"]
    env.remaining = 2
    assert env.step([{}, {}, {}])[3] and env.remaining == 0
    with pytest.raises(RuntimeError):
        env.step({})
    env.reset(task)
    env.turns = 1
    assert env.step([{}]*33)[3] and env.remaining == 267
    env.close()


def test_submission(task):
    from policy import construction
    from grade import grade, published_plate
    env = Environment()
    env.reset(task)
    actions = list(construction(env.reference))
    assert len(actions) == 47
    env.step(actions[:32])
    obs, reward, done, truncated, info = env.step(actions[32:] + [{}])
    assert done and not truncated and reward == 1 and info["pass"]
    assert len(obs["results"]) == 15
    assert published_plate(env.reference, env.path)
    expected = contours(env.path)
    env.reset(task)
    for action in actions:
        transition = env.step(action)
    assert transition[1] == 1 and contours(env.path).equals(expected)
    assert not grade(env.reference, env.reference)["pass"]
    env.close()


def test_feasibility(task):
    import json
    from policy import check_task
    assert check_task(task)["operations"] == 47
    manifest = task / "task.json"
    data = json.loads(manifest.read_text())
    data["public"]["operations"] = 46
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="budget"):
        check_task(task)

def test_bulges_and_replay(tmp_path):
    import ezdxf
    from PIL import Image, ImageDraw
    from policy import construction
    from grade import grade

    source = tmp_path / "round.dxf"
    doc = ezdxf.new(units=4)
    doc.modelspace().add_lwpolyline([(0, 0), (30, 0), (30, 30), (0, 30)], close=True)
    doc.modelspace().add_lwpolyline([(10, 15, 1), (20, 15, 1)], format="xyb", close=True)
    doc.saveas(source)
    drawing = tmp_path / "round.png"
    image = Image.new("RGB", (400, 400), "white")
    pen = ImageDraw.Draw(image)
    pen.rectangle((50, 50, 350, 350), outline="black", width=2)
    pen.ellipse((150, 150, 250, 250), outline="black", width=2)
    pen.text((50, 15), "30 x 30 mm square, centered diameter 10 mm hole", fill="black")
    image.save(drawing)
    folder = tmp_path / "synthetic"
    prepare(drawing, source, folder)
    env = Environment()
    env.reset(folder)
    assert env.step(list(construction(source)))[1] == 1
    env.reset(folder)
    actions = [dict(action="rectangle", lower=[0, 0], upper=[30, 30]),
               dict(action="circle", center=[15, 15], radius=5),
               dict(action="submit")]
    assert env.step(actions)[1] == 1
    assert grade(source, env.path)["pass"]
    history = env.history
    env.reset(folder)
    for batch, expected in history:
        assert env.step(batch)[0]["results"] == expected
    env.close()

def test_progress_cannot_accumulate(task):
    from grade import grade
    env = Environment()
    env.reset(task)
    env.step([dict(action="rectangle", lower=[0, 0], upper=[70, 49]), dict(action="save")])
    before = grade(env.reference, env.path)
    assert 0 <= before["progress"] < 1
    for key in ("E2", "E3"):
        _, reward, _, _, info = env.step([
            dict(action="circle", center=[20, 20], radius=1),
            dict(action="erase", id=key),
            dict(action="move", id="E1", delta=[0, 0]),
            dict(action="save")])
        assert reward == 0 and not info and grade(env.reference, env.path) == before
    env.close()
