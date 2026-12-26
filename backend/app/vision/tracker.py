"""Worker track lifecycle helper handling temporary track IDs and occlusions.

Note: Temporary track IDs assigned by ByteTrack represent short-lived visual
tracks within a single video stream — they are NOT verified employee identities.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.vision.detector import PERSON_LABELS, _label_matches
from app.vision.schemas import DetectedObject


@dataclass(slots=True)
class TrackState:
    """State of a single temporarily tracked worker."""

    track_id: int
    first_frame: int
    last_frame: int
    hits: int = 1
    missed_frames: int = 0


class TrackStateManager:
    """Tracks active/occluded temporary worker tracks and prunes stale IDs."""

    def __init__(self, *, max_missing_frames: int = 15) -> None:
        self._max_missing_frames = max(1, max_missing_frames)
        self._tracks: dict[int, TrackState] = {}
        self._next_fallback_id = -1

    @property
    def active_tracks(self) -> dict[int, TrackState]:
        return dict(self._tracks)

    def update(
        self,
        frame_index: int,
        detections: list[DetectedObject],
    ) -> list[DetectedObject]:
        """Update track states from frame detections and prune occluded stale tracks.

        When an upstream tracker (e.g. ByteTrack) provides ``track_id``, it is preserved.
        If a detection lacks a ``track_id``, it stays ``None`` rather than pretending
        cross-frame identity exists.
        """
        seen_ids: set[int] = set()
        for det in detections:
            if not _label_matches(det.class_name, PERSON_LABELS):
                continue
            if det.track_id is None:
                continue
            seen_ids.add(det.track_id)
            state = self._tracks.get(det.track_id)
            if state is None:
                self._tracks[det.track_id] = TrackState(
                    track_id=det.track_id,
                    first_frame=frame_index,
                    last_frame=frame_index,
                    hits=1,
                    missed_frames=0,
                )
            else:
                state.last_frame = frame_index
                state.hits += 1
                state.missed_frames = 0

        stale_ids: list[int] = []
        for track_id, state in self._tracks.items():
            if track_id not in seen_ids:
                state.missed_frames += 1
                if state.missed_frames > self._max_missing_frames:
                    stale_ids.append(track_id)

        for track_id in stale_ids:
            self._tracks.pop(track_id, None)

        return detections
