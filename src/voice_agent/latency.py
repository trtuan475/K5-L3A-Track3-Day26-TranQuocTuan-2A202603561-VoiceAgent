"""Đo latency tự động (bài nâng cao C).

Latency của một lượt = từ lúc người dùng *thực sự* ngừng nói đến lúc bot bắt đầu phát âm thanh.

- ``VADUserStoppedSpeakingFrame`` được phát sau khi VAD đã chờ ``stop_secs`` giây im lặng, nên
  thời điểm ngừng nói = ``frame.timestamp - frame.stop_secs``. Nhờ vậy latency đo được đã gồm
  cả thời gian chờ VAD, giống như người dùng cảm nhận.
- ``BotStartedSpeakingFrame`` đầu tiên sau đó đánh dấu lúc bot bắt đầu nói.

Phần logic (``LatencyTracker``, ``summarize``, ``load_latencies``) thuần Python để test offline;
``make_latency_observer`` là lớp mỏng nối vào Pipecat.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

LATENCY_ROLE = "latency"


@dataclass(frozen=True)
class TurnLatency:
    latency_s: float  # ngừng nói -> bot phát tiếng đầu tiên
    vad_wait_s: float  # phần trong đó do VAD chờ im lặng (stop_secs)

    @property
    def pipeline_s(self) -> float:
        """Phần còn lại: STT + LLM (+tool) + TTS + mạng."""
        return max(0.0, self.latency_s - self.vad_wait_s)


class LatencyTracker:
    """Ghép cặp "người dùng ngừng nói" với "bot bắt đầu nói" thành một lượt."""

    def __init__(self) -> None:
        self._speech_end: float | None = None
        self._vad_wait = 0.0

    def user_stopped(self, vad_timestamp: float, stop_secs: float) -> None:
        # Người dùng nói tiếp nhiều đoạn trước khi bot trả lời: lấy lần ngừng cuối cùng.
        self._speech_end = vad_timestamp - stop_secs
        self._vad_wait = stop_secs

    def user_started(self) -> None:
        """Người dùng nói lại trước khi bot kịp trả lời: lượt cũ chưa xong, bỏ mốc cũ."""
        self._speech_end = None

    def bot_started(self, at: float) -> TurnLatency | None:
        """Trả về latency nếu đây là lần bot nói đầu tiên sau khi người dùng ngừng nói.

        Câu chào lúc kết nối (không có lượt người dùng trước đó) trả về ``None``.
        """
        if self._speech_end is None:
            return None
        result = TurnLatency(latency_s=max(0.0, at - self._speech_end), vad_wait_s=self._vad_wait)
        self._speech_end = None
        return result


def percentile(values: list[float], q: float) -> float:
    """Percentile kiểu nearest-rank (q trong [0, 100]); danh sách rỗng trả về NaN."""
    if not values:
        return math.nan
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


def summarize(values: Iterable[float]) -> dict[str, float]:
    data = list(values)
    if not data:
        return {"count": 0, "mean": math.nan, "p50": math.nan, "p90": math.nan, "max": math.nan}
    return {
        "count": len(data),
        "mean": sum(data) / len(data),
        "p50": percentile(data, 50),
        "p90": percentile(data, 90),
        "max": max(data),
    }


def load_latencies(path: Path) -> list[float]:
    """Đọc các bản ghi ``role == "latency"`` trong một file transcript JSONL."""
    values = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("role") == LATENCY_ROLE and "latency_s" in record:
            values.append(float(record["latency_s"]))
    return values


def make_latency_observer(on_turn: Callable[[TurnLatency], None]):
    """Observer Pipecat gọi ``on_turn`` cho mỗi lượt đo được."""
    from pipecat.frames.frames import (
        BotStartedSpeakingFrame,
        VADUserStartedSpeakingFrame,
        VADUserStoppedSpeakingFrame,
    )
    from pipecat.observers.base_observer import BaseObserver, FramePushed

    class LatencyObserver(BaseObserver):
        def __init__(self) -> None:
            super().__init__()
            self._tracker = LatencyTracker()
            # Một frame được đẩy qua nhiều processor; chỉ xử lý mỗi frame một lần.
            self._seen: set[int] = set()

        async def on_push_frame(self, data: FramePushed) -> None:
            frame = data.frame
            if frame.id in self._seen:
                return
            if isinstance(frame, VADUserStoppedSpeakingFrame):
                self._seen.add(frame.id)
                self._tracker.user_stopped(frame.timestamp, frame.stop_secs)
            elif isinstance(frame, VADUserStartedSpeakingFrame):
                self._seen.add(frame.id)
                self._tracker.user_started()
            elif isinstance(frame, BotStartedSpeakingFrame):
                self._seen.add(frame.id)
                turn = self._tracker.bot_started(time.time())
                if turn is not None:
                    on_turn(turn)

    return LatencyObserver()
