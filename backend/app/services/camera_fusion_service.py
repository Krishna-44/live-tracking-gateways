from dataclasses import dataclass


@dataclass
class CameraObservation:
    source: str
    zone: str
    confidence: float


class CameraFusionService:
    """Placeholder for future RTSP/OpenCV/AprilTag/ArUco fusion pipeline."""

    def fuse(
        self,
        ble_zone: str,
        ble_confidence: float,
        observation: CameraObservation | None = None,
    ) -> tuple[str, float]:
        if observation and observation.confidence > ble_confidence:
            return observation.zone, observation.confidence
        return ble_zone, ble_confidence

