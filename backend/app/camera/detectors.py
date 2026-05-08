"""Fiducial detectors: AprilTag + ArUco.

Both detectors return a uniform :class:`FiducialDetection` so downstream
fusion code does not have to branch on tag family. When the optional libs are
not installed the detectors return empty lists and the rest of the system
keeps working.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Iterable

log = logging.getLogger(__name__)

try:
    import cv2  # type: ignore
    _HAS_CV2 = True
except Exception:
    cv2 = None
    _HAS_CV2 = False

try:
    from pupil_apriltags import Detector as _AprilDetector  # type: ignore
    _HAS_APRILTAG = True
except Exception:
    _AprilDetector = None
    _HAS_APRILTAG = False


@dataclass(frozen=True)
class FiducialDetection:
    family: str
    tag_id: int
    cx: float
    cy: float
    confidence: float


class AprilTagDetector:
    def __init__(self, families: str = "tag36h11") -> None:
        self._detector = None
        if _HAS_APRILTAG and _AprilDetector is not None:
            try:
                self._detector = _AprilDetector(families=families)
            except Exception:
                log.exception("failed to init pupil-apriltags detector")
                self._detector = None

    def detect(self, frame) -> list[FiducialDetection]:
        if self._detector is None or frame is None or not _HAS_CV2:
            return []
        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            results = self._detector.detect(gray)
        except Exception:
            return []
        out: list[FiducialDetection] = []
        for r in results:
            cx, cy = float(r.center[0]), float(r.center[1])
            margin = float(getattr(r, "decision_margin", 30.0))
            conf = max(0.05, min(0.99, margin / 80.0))
            out.append(FiducialDetection("apriltag", int(r.tag_id), cx, cy, conf))
        return out


class ArucoDetector:
    def __init__(self, dict_name: str = "DICT_4X4_50") -> None:
        self._detector = None
        self._params = None
        if not _HAS_CV2:
            return
        try:
            aruco = cv2.aruco
            d = getattr(aruco, dict_name, getattr(aruco, "DICT_4X4_50"))
            adict = aruco.getPredefinedDictionary(d)
            params = aruco.DetectorParameters()
            self._detector = aruco.ArucoDetector(adict, params)
        except Exception:
            try:
                aruco = cv2.aruco
                self._detector = ("legacy", aruco.getPredefinedDictionary(aruco.DICT_4X4_50))
            except Exception:
                self._detector = None

    def detect(self, frame) -> list[FiducialDetection]:
        if self._detector is None or frame is None:
            return []
        try:
            if isinstance(self._detector, tuple) and self._detector[0] == "legacy":
                aruco = cv2.aruco
                corners, ids, _ = aruco.detectMarkers(frame, self._detector[1])
            else:
                corners, ids, _ = self._detector.detectMarkers(frame)
        except Exception:
            return []
        if ids is None:
            return []
        out: list[FiducialDetection] = []
        for i, c in zip(ids.flatten().tolist(), corners):
            pts = c.reshape(-1, 2)
            cx = float(pts[:, 0].mean())
            cy = float(pts[:, 1].mean())
            out.append(FiducialDetection("aruco", int(i), cx, cy, 0.85))
        return out


def detect_all(detectors: Iterable, frame) -> list[FiducialDetection]:
    out: list[FiducialDetection] = []
    for d in detectors:
        out.extend(d.detect(frame))
    return out
