from __future__ import annotations

import math

import pytest

from voice_agent.cli import main
from voice_agent.config import load_config
from voice_agent.latency import (
    LatencyTracker,
    load_latencies,
    make_latency_observer,
    percentile,
    summarize,
)
from voice_agent.transcript import TranscriptLogger


def test_tracker_measures_from_real_end_of_speech():
    tracker = LatencyTracker()
    # VAD báo "ngừng nói" ở t=10.8 sau khi chờ 0.8s im lặng -> người dùng ngừng thật ở t=10.0.
    tracker.user_stopped(vad_timestamp=10.8, stop_secs=0.8)
    turn = tracker.bot_started(at=11.5)
    assert turn is not None
    assert turn.latency_s == pytest.approx(1.5)
    assert turn.vad_wait_s == pytest.approx(0.8)
    assert turn.pipeline_s == pytest.approx(0.7)


def test_greeting_without_user_turn_is_ignored():
    assert LatencyTracker().bot_started(at=5.0) is None


def test_each_user_turn_counted_once():
    tracker = LatencyTracker()
    tracker.user_stopped(10.2, 0.2)
    assert tracker.bot_started(11.0) is not None
    # Bot nói tiếp câu thứ hai trong cùng lượt -> không tính thêm.
    assert tracker.bot_started(12.0) is None


def test_user_continues_speaking_uses_last_stop():
    tracker = LatencyTracker()
    tracker.user_stopped(10.2, 0.2)
    tracker.user_started()  # ngập ngừng rồi nói tiếp
    tracker.user_stopped(13.2, 0.2)
    turn = tracker.bot_started(14.0)
    assert turn is not None and turn.latency_s == pytest.approx(1.0)


def test_percentile_and_summary():
    values = [1.0, 2.0, 3.0, 4.0, 10.0]
    assert percentile(values, 50) == 3.0
    assert percentile(values, 90) == 10.0
    s = summarize(values)
    assert s["count"] == 5 and s["mean"] == pytest.approx(4.0) and s["max"] == 10.0
    assert math.isnan(summarize([])["mean"])


def test_load_latencies_reads_only_latency_rows(tmp_path):
    log = TranscriptLogger("s1", log_dir=tmp_path)
    log.write("user", "xin chào")
    log.write("latency", "1.20s", latency_s=1.2)
    log.write("assistant", "chào bạn")
    log.write("latency", "0.80s", latency_s=0.8)
    assert load_latencies(log.path) == [1.2, 0.8]


def test_latency_cli(tmp_path, capsys):
    log = TranscriptLogger("s2", log_dir=tmp_path)
    for v in (1.0, 2.0, 3.0):
        log.write("latency", f"{v}s", latency_s=v)
    assert main(["latency", str(log.path)]) == 0
    out = capsys.readouterr().out
    assert "transcript-s2.jsonl" in out and "2.00" in out


def test_latency_cli_fails_without_records(tmp_path):
    log = TranscriptLogger("s3", log_dir=tmp_path)
    log.write("user", "xin chào")
    assert main(["latency", str(log.path)]) == 1


async def test_observer_reports_turn_from_pipecat_frames():
    from pipecat.frames.frames import BotStartedSpeakingFrame, VADUserStoppedSpeakingFrame
    from pipecat.observers.base_observer import FramePushed
    from pipecat.processors.frame_processor import FrameDirection

    turns = []
    observer = make_latency_observer(turns.append)

    async def push(frame):
        await observer.on_push_frame(
            FramePushed(
                source=None,
                destination=None,
                frame=frame,
                direction=FrameDirection.DOWNSTREAM,
                timestamp=0,
            )
        )

    stop = VADUserStoppedSpeakingFrame(stop_secs=0.5)
    await push(stop)
    await push(stop)  # cùng frame đi qua processor tiếp theo -> bỏ qua
    await push(BotStartedSpeakingFrame())
    await push(BotStartedSpeakingFrame())  # frame anh em upstream -> không tính lại
    assert len(turns) == 1
    assert turns[0].vad_wait_s == pytest.approx(0.5)
    assert 0.5 <= turns[0].latency_s < 5


def test_public_summary_hides_keys(base_env):
    cfg = load_config(base_env)
    public = cfg.public_summary()
    assert "OPENAI_API_KEY" not in public
    assert "sk-test" not in " ".join(public.values()) + cfg.label()
    assert "vad_stop=" in cfg.label()
