import ezdxf
import pytest

from development import grade


@pytest.mark.parametrize("circles", [False, True])
def test_zero_web(tmp_path, circles):
    ref, sub = tmp_path / "ref.dxf", tmp_path / "sub.dxf"
    doc = ezdxf.new(units=4)
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (20, 0), (20, 20), (0, 20)], close=True)
    if circles:
        m.add_circle((6, 10), 3)
        moving = m.add_circle((12.02, 10), 3)
    else:
        moving = m.add_lwpolyline([(0.02, 10), (5, 5), (10, 10), (5, 15)], close=True)
    doc.saveas(ref)
    assert grade(ref, ref)["pass"]
    moving.translate(-0.02, 0, 0)
    doc.saveas(sub)
    assert not grade(ref, sub)["pass"]


@pytest.fixture
def plate(tmp_path):
    doc = ezdxf.new(units=4)
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (20, 0), (20, 20), (0, 20)], close=True)
    return doc, m, tmp_path / "ref.dxf", tmp_path / "sub.dxf"


@pytest.mark.parametrize("dy, ok", [(0.03999, True), (0.04, True), (0.04001, False)])
def test_diagonal_limit(plate, dy, ok):
    doc, m, ref, sub = plate
    square = m.add_lwpolyline([(5, 5), (15, 5), (15, 15), (5, 15)], close=True)
    doc.saveas(ref)
    square.translate(0.03, dy, 0)
    doc.saveas(sub)
    assert grade(ref, sub)["pass"] == ok


@pytest.mark.parametrize("reverse", [False, True])
def test_return_cut(plate, reverse):
    doc, m, ref, sub = plate
    corners = [(5, 5), (15, 5), (15, 15), (5, 15)]
    square = m.add_lwpolyline(corners, close=True)
    doc.saveas(ref)
    path = corners + [(5, 6), (5.02, 14), (5.04, 14), (5.04, 6)]
    path = path[5:]+path[:5]
    square.set_points(path[::-1] if reverse else path)
    doc.saveas(sub)
    assert not grade(ref, sub)["pass"]


@pytest.mark.parametrize("gap, ok", [(0, False), (0.001, True)])
def test_circle_at_straight_edge(plate, gap, ok):
    doc, m, ref, sub = plate
    hole = m.add_circle((10, 3.02), 3)
    doc.saveas(ref)
    hole.translate(0, gap-0.02, 0)
    doc.saveas(sub)
    assert grade(ref, sub)["pass"] == ok


@pytest.mark.parametrize("gap", [0, 0.5])
def test_split_arc_or_short_chord(plate, gap):
    doc, m, ref, sub = plate
    arc = m.add_arc((10, 10), 4, 0, 180)
    m.add_line((6, 10), (14, 10))
    doc.saveas(ref)
    arc.dxf.end_angle = 90
    other = m.add_arc((10, 10), 4, 90+gap, 180)
    if gap:
        m.add_line(arc.end_point, other.start_point)
    doc.saveas(sub)
    assert grade(ref, sub)["pass"] == (gap == 0)


@pytest.mark.parametrize("dr, ok", [(0.02, True), (0.02001, False)])
def test_combined_drill_error(plate, dr, ok):
    doc, m, ref, sub = plate
    hole = m.add_circle((10, 10), 2)
    doc.saveas(ref)
    hole.translate(0.03, 0, 0)
    hole.dxf.radius += dr
    doc.saveas(sub)
    assert grade(ref, sub)["pass"] == ok


def test_development_terminal_reward(plate):
    from development import Environment
    from prepare import OPERATIONS

    doc, m, ref, _ = plate
    m.add_circle((10, 3.02), 3)
    doc.saveas(ref)
    env = Environment()
    try:
        env.start(dict(turns=2, operations=3, batch=2, allowed=OPERATIONS))
        env.reference, env.tolerance = ref, 0.05
        _, reward, done, _, info = env.step([
            dict(action="rectangle", lower=[0, 0], upper=[20, 20]),
            dict(action="circle", center=[10, 3], radius=3)])
        assert not done and reward == 0 and not info
        _, reward, done, _, info = env.step(dict(action="submit"))
        assert done and reward == 0 and not info["pass"]
        assert info["progress"] == 0
    finally:
        env.close()
