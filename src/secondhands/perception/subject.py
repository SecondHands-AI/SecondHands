"""Choose the exercising person among several detections, and keep choosing the same one.

Recordings and the demonstration venue have bystanders in the background, so the most
confident or the largest detection is often the wrong person. The selector works on
candidate boxes in normalized image coordinates, independent of the model:

1. An optional region of interest drops candidates whose box centre lies outside it.
2. The remaining candidates are scored by box area (bigger means closer) weighted by the
   proximity of the box centre to the frame centre, or to the ROI centre when one is set:
   `area * (1 - 0.5 * distance)`, with the distance normalized by the half-diagonal.
3. Once a subject is chosen, later frames keep the candidate with the highest IoU above
   `lock_iou` against the previous subject box. Scoring runs again only after
   `lost_frames` consecutive frames without an overlapping candidate.

`select` reports whether the lock was `acquired`, `held`, or `reacquired`, so the
JSON output shows when the subject changed.
"""

from dataclasses import dataclass

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Candidate:
    """One detection: `box` is `(x0, y0, x1, y1)` normalized to the image."""

    box: Box
    confidence: float
    index: int = 0


@dataclass(frozen=True)
class Selection:
    candidate: Candidate
    candidates: int
    lock: str
    score: float


def box_iou(a: Box, b: Box) -> float:
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    overlap = width * height
    union = _area(a) + _area(b) - overlap
    return overlap / union if union > 0 else 0.0


def _area(box: Box) -> float:
    return max(box[2] - box[0], 0.0) * max(box[3] - box[1], 0.0)


def _centre(box: Box) -> tuple[float, float]:
    return ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)


class SubjectSelector:
    def __init__(
        self,
        roi: Box | None = None,
        *,
        lock_iou: float = 0.3,
        lost_frames: int = 10,
    ):
        if roi is not None:
            if len(roi) != 4 or not (0 <= roi[0] < roi[2] <= 1 and 0 <= roi[1] < roi[3] <= 1):
                raise ValueError("roi must be (x0, y0, x1, y1) in [0, 1] with x0 < x1, y0 < y1")
            roi = tuple(float(v) for v in roi)
        if not 0 <= lock_iou <= 1 or lost_frames < 0:
            raise ValueError("lock_iou must lie in [0, 1] and lost_frames be nonnegative")
        self.roi = roi
        self.lock_iou = lock_iou
        self.lost_frames = lost_frames
        self.subject: Box | None = None
        self.missed = 0

    def reset(self) -> None:
        self.subject = None
        self.missed = 0

    def score(self, candidate: Candidate) -> float:
        """Area weighted by proximity to the frame (or ROI) centre."""
        region = self.roi or (0.0, 0.0, 1.0, 1.0)
        cx, cy = _centre(candidate.box)
        rx, ry = _centre(region)
        half_diagonal = ((region[2] - region[0]) ** 2 + (region[3] - region[1]) ** 2) ** 0.5 / 2
        distance = ((cx - rx) ** 2 + (cy - ry) ** 2) ** 0.5 / half_diagonal
        return _area(candidate.box) * (1 - 0.5 * min(distance, 1.0))

    def inside_roi(self, candidate: Candidate) -> bool:
        if self.roi is None:
            return True
        cx, cy = _centre(candidate.box)
        return self.roi[0] <= cx <= self.roi[2] and self.roi[1] <= cy <= self.roi[3]

    def select(self, candidates: list[Candidate]) -> Selection | None:
        """Return the subject for this frame, or `None` while the locked subject is missing."""
        eligible = [candidate for candidate in candidates if self.inside_roi(candidate)]
        if self.subject is not None:
            overlaps = [(box_iou(self.subject, c.box), c) for c in eligible]
            overlaps = [(iou, c) for iou, c in overlaps if iou > self.lock_iou]
            if overlaps:
                iou, chosen = max(overlaps, key=lambda pair: pair[0])
                self.subject = chosen.box
                self.missed = 0
                return Selection(chosen, len(eligible), "held", iou)
            self.missed += 1
            if self.missed <= self.lost_frames:
                return None
            lock = "reacquired"
        else:
            lock = "acquired"
        if not eligible:
            return None
        chosen = max(eligible, key=self.score)
        self.subject = chosen.box
        self.missed = 0
        return Selection(chosen, len(eligible), lock, self.score(chosen))


def parse_roi(text: str | None) -> Box | None:
    """Parse `x0,y0,x1,y1` from the command line."""
    if not text:
        return None
    parts = [float(part) for part in text.split(",")]
    if len(parts) != 4:
        raise ValueError("roi must have four comma-separated numbers: x0,y0,x1,y1")
    return (parts[0], parts[1], parts[2], parts[3])
