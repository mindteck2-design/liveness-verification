from backend.app.inference.geometry.ear import average_ear, update_blink
from backend.app.inference.geometry.mouth import update_mouth_open, update_smile
from backend.app.inference.geometry.pitch_yaw import (
    reset_motion_state,
    update_head_turn,
    update_nod,
)


def test_blink_close_open():
    state = reset_motion_state()
    assert update_blink(state, 0.1) is False
    assert state["eyes_closed"] is True
    assert update_blink(state, 0.3) is True


def test_nod_down_return():
    state = reset_motion_state()
    assert update_nod(state, 0.1) is False
    # Force baseline and down phase
    state["baseline"] = 0.1
    state["phase"] = "idle"
    assert update_nod(state, 0.16, down_delta=0.03, min_down_ms=0) is False
    assert state["phase"] == "down"
    assert update_nod(state, 0.105, down_delta=0.03, return_slack=0.02, min_down_ms=0) is True


def test_turn_left():
    state = reset_motion_state()
    state["baseline"] = 0.0
    state["phase"] = "idle"
    assert update_head_turn(state, 0.05, "left", turn_delta=0.02, min_turn_ms=0) is False
    assert state["phase"] == "turned"
    assert (
        update_head_turn(state, 0.005, "left", turn_delta=0.02, return_slack=0.02, min_turn_ms=0)
        is True
    )


def test_average_ear_shape():
    pts = [(0, 0), (0, 1), (0, 1), (2, 0), (0, 1), (0, 1)]
    ear = average_ear(pts, pts)
    assert ear > 0


def test_smile_relative():
    state = reset_motion_state()
    assert update_smile(state, 0.5, smile_delta=0.04, hold_frames=2) is False
    assert update_smile(state, 0.5, smile_delta=0.04, hold_frames=2) is False
    assert update_smile(state, 0.58, smile_delta=0.04, hold_frames=2) is False
    assert update_smile(state, 0.58, smile_delta=0.04, hold_frames=2) is True


def test_mouth_open_relative():
    state = reset_motion_state()
    assert update_mouth_open(state, 0.2, open_delta=0.08, min_open_frames=1) is False
    assert update_mouth_open(state, 0.2, open_delta=0.08, min_open_frames=1) is False
    assert update_mouth_open(state, 0.35, open_delta=0.08, min_open_frames=1) is False
    assert update_mouth_open(state, 0.22, open_delta=0.08, return_slack=0.05, min_open_frames=1) is True
