from __future__ import annotations

import logging
import os
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from time import monotonic
from typing import Optional

import numpy as np

try:
    import cv2
except Exception:  # pragma: no cover - optional dependency runtime issue
    cv2 = None

try:
    from ultralytics import YOLO
except Exception:  # pragma: no cover - optional dependency runtime issue
    YOLO = None

from config import Settings


@dataclass
class PerceptionSample:
    timestamp: datetime
    people_count: int
    density_level: str
    motion_intensity: float


class PerceptionEngine:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.logger = logging.getLogger("perception.engine")

        self._explicit_simulation_mode = settings.simulation_mode
        self._allow_simulation_fallback = settings.perception_allow_simulation_fallback
        self.simulation_mode = settings.simulation_mode or cv2 is None

        self.capture = None
        self.prev_gray = None
        self.last_frame = None
        self.rng = random.Random(42)
        self.sim_people = 18
        self.sim_motion = 0.5

        self._consecutive_capture_failures = 0
        self._last_reconnect_at = 0.0
        self._source_label = settings.video_source
        self._runtime_mode = "simulation" if self.simulation_mode else "live-camera-unavailable"
        self._manual_mode_override: str | None = None

        self.yolo_model = None
        self.hog_detector = None
        self._yolo_load_attempted = False
        self._hog_load_attempted = False

        if self.simulation_mode:
            if not self._explicit_simulation_mode and cv2 is None:
                self.logger.warning("OpenCV unavailable; running in simulation mode")
            else:
                self.logger.info("Perception engine running in simulation mode")
            return

        self.yolo_model = self._load_yolo_model()
        self._yolo_load_attempted = True
        self.hog_detector = self._load_hog_detector()
        self._hog_load_attempted = True
        self._initialize_capture()

    @property
    def runtime_mode(self) -> str:
        return self._runtime_mode

    @property
    def requested_mode(self) -> str:
        if self._manual_mode_override is not None:
            return self._manual_mode_override
        if self._explicit_simulation_mode:
            return "simulation"
        return "auto"

    def mode_state(self) -> dict[str, str | bool]:
        return {
            "runtime_mode": self.runtime_mode,
            "requested_mode": self.requested_mode,
            "source": str(self._source_label),
            "simulation_fallback_enabled": self._allow_simulation_fallback,
        }

    def set_requested_mode(self, mode: str) -> dict[str, str | bool]:
        requested = mode.strip().lower()
        if requested not in {"auto", "simulation", "live"}:
            raise ValueError("Unsupported perception mode")

        self._manual_mode_override = None if requested == "auto" else requested
        self._consecutive_capture_failures = 0
        self.prev_gray = None

        if requested == "simulation":
            self._release_capture()
            self._runtime_mode = "simulation"
            return self.mode_state()

        if requested == "live" and self.capture is None:
            self._runtime_mode = "live-camera-unavailable"
            return self.mode_state()

        # auto mode
        if self.simulation_mode:
            self._release_capture()
            self._runtime_mode = "simulation"
            return self.mode_state()
        if self.capture is None:
            self._runtime_mode = "live-camera-unavailable"
        return self.mode_state()

    def _ensure_live_components(self) -> None:
        if cv2 is None:
            return

        if not self._yolo_load_attempted:
            self.yolo_model = self._load_yolo_model()
            self._yolo_load_attempted = True
        if not self._hog_load_attempted:
            self.hog_detector = self._load_hog_detector()
            self._hog_load_attempted = True
        if self.capture is None:
            self._initialize_capture()

    def _load_yolo_model(self):
        if YOLO is None:
            self.logger.info("Ultralytics not available; using fallback detector")
            return None

        try:
            model = YOLO(self.settings.yolo_model_path)
            self.logger.info("YOLO model loaded from %s", self.settings.yolo_model_path)
            return model
        except Exception as exc:  # pragma: no cover - hardware/model dependent
            self.logger.warning("Failed to load YOLO model, fallback detector enabled: %s", exc)
            return None

    def _load_hog_detector(self):
        if cv2 is None:
            return None

        hog = cv2.HOGDescriptor()
        hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
        return hog

    def _initialize_capture(self) -> None:
        if cv2 is None:
            self.capture = None
            self._runtime_mode = "live-camera-unavailable"
            return

        source = self._resolve_video_source()
        if isinstance(source, str) and source.lower().startswith("rtsp") and self.settings.perception_rtsp_transport_tcp:
            os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

        capture = cv2.VideoCapture(source)
        if not capture.isOpened():
            self.capture = None
            self._runtime_mode = "live-camera-unavailable"
            self.logger.error("Unable to open video source '%s'", self._source_label)
            capture.release()
            return

        self._apply_capture_options(capture)
        self.capture = capture
        self._runtime_mode = "live-camera"
        self.logger.info("Video capture initialized from source: %s", self._source_label)

    def _apply_capture_options(self, capture) -> None:  # type: ignore[no-untyped-def]
        if cv2 is None:
            return

        try:
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, float(self.settings.perception_capture_width))
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, float(self.settings.perception_capture_height))
            capture.set(cv2.CAP_PROP_BUFFERSIZE, float(self.settings.perception_capture_buffer_size))
        except Exception:
            # Backend support varies by platform; these options are best effort.
            pass

    def _resolve_video_source(self) -> str | int:
        source: str | int = self.settings.video_source
        if isinstance(source, str):
            trimmed = source.strip()
            self._source_label = trimmed
            if trimmed.isdigit():
                return int(trimmed)
            return trimmed
        self._source_label = str(source)
        return source

    def sample(self) -> PerceptionSample:
        timestamp = datetime.now(timezone.utc)

        requested_mode = self.requested_mode
        if requested_mode == "simulation":
            self._runtime_mode = "simulation"
            return self._sample_simulation(timestamp)

        if requested_mode == "live":
            self._ensure_live_components()
            return self._sample_live(timestamp)

        if self.simulation_mode:
            self._runtime_mode = "simulation"
            return self._sample_simulation(timestamp)

        self._ensure_live_components()
        return self._sample_live(timestamp)

    def _sample_live(self, timestamp: datetime) -> PerceptionSample:
        if self.capture is None:
            self._attempt_reconnect()
            if self.capture is None:
                return self._fallback_or_raise(timestamp, "Video source unavailable")

        ok, frame = self.capture.read()
        if not ok or frame is None:
            self._consecutive_capture_failures += 1
            self.logger.warning(
                "Frame capture failed source=%s consecutive_failures=%s",
                self._source_label,
                self._consecutive_capture_failures,
            )
            if self._consecutive_capture_failures >= self.settings.perception_max_consecutive_failures:
                self._attempt_reconnect(force=True)
                self._consecutive_capture_failures = 0
            return self._fallback_or_raise(timestamp, "Frame capture failed")

        self._consecutive_capture_failures = 0
        self._runtime_mode = "live-camera"

        people_count = self._detect_people(frame)
        motion_intensity = self._compute_motion(frame)
        density_level = self._density_from_count(people_count)
        self.last_frame = frame

        return PerceptionSample(
            timestamp=timestamp,
            people_count=people_count,
            density_level=density_level,
            motion_intensity=motion_intensity,
        )

    def _attempt_reconnect(self, force: bool = False) -> None:
        if cv2 is None:
            return

        now = monotonic()
        if not force and (now - self._last_reconnect_at) < self.settings.perception_reconnect_interval_seconds:
            return

        self._last_reconnect_at = now
        self._release_capture()
        self.logger.warning("Attempting video source reconnect source=%s", self._source_label)
        self._initialize_capture()

    def _fallback_or_raise(self, timestamp: datetime, reason: str) -> PerceptionSample:
        if not self._allow_simulation_fallback:
            raise RuntimeError(f"{reason}; simulation fallback disabled")

        if self._runtime_mode != "live-camera-fallback":
            self.logger.warning("Switching to live fallback simulation: %s", reason)
        self._runtime_mode = "live-camera-fallback"
        return self._sample_simulation(timestamp)

    def _sample_simulation(self, timestamp: datetime) -> PerceptionSample:
        people_delta = self.rng.randint(-3, 4)
        motion_delta = self.rng.uniform(-0.12, 0.12)

        self.sim_people = int(np.clip(self.sim_people + people_delta, 0, 80))
        self.sim_motion = float(np.clip(self.sim_motion + motion_delta, 0, 1))

        if cv2 is not None:
            self.last_frame = self._generate_simulated_frame(self.sim_people, self.sim_motion)

        return PerceptionSample(
            timestamp=timestamp,
            people_count=self.sim_people,
            density_level=self._density_from_count(self.sim_people),
            motion_intensity=self.sim_motion,
        )

    def _detect_people(self, frame: np.ndarray) -> int:
        if self.yolo_model is not None:
            try:
                results = self.yolo_model.predict(
                    source=frame,
                    classes=[0],
                    conf=self.settings.yolo_confidence,
                    verbose=False,
                )
                boxes = results[0].boxes
                return int(len(boxes))
            except Exception as exc:  # pragma: no cover - model runtime behavior
                self.logger.warning("YOLO inference failed, fallback detector used: %s", exc)

        if self.hog_detector is not None:
            rects, _ = self.hog_detector.detectMultiScale(
                frame,
                winStride=(8, 8),
                padding=(8, 8),
                scale=1.05,
            )
            return int(len(rects))

        return int(np.clip(self.sim_people + self.rng.randint(-2, 2), 0, 80))

    def _compute_motion(self, frame: np.ndarray) -> float:
        if cv2 is None:
            return self.sim_motion

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (9, 9), 0)

        if self.prev_gray is None:
            self.prev_gray = gray
            return 0.0

        delta = cv2.absdiff(self.prev_gray, gray)
        self.prev_gray = gray
        motion_score = float(np.mean(delta) / 255.0)
        return float(np.clip(motion_score, 0.0, 1.0))

    def _density_from_count(self, people_count: int) -> str:
        if people_count >= self.settings.density_high_threshold:
            return "HIGH"
        if people_count >= self.settings.density_medium_threshold:
            return "MEDIUM"
        return "LOW"

    def _generate_simulated_frame(self, people_count: int, motion_intensity: float) -> np.ndarray:
        height, width = 720, 1280
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        frame[:, :] = (12, 14, 24)

        if cv2 is None:
            return frame

        for idx in range(min(people_count, 120)):
            x = 40 + (idx * 29) % (width - 80)
            y = 120 + ((idx * 53) % (height - 180))
            radius = int(6 + (motion_intensity * 10))
            color = (30, 180, 220) if idx % 4 else (70, 140, 255)
            cv2.circle(frame, (x, y), radius, color, -1)

        cv2.putText(
            frame,
            f"Simulation | People: {people_count} | Motion: {motion_intensity:.2f}",
            (30, 42),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (230, 230, 230),
            2,
            cv2.LINE_AA,
        )
        return frame

    def get_latest_frame_jpeg(self) -> Optional[bytes]:
        if cv2 is None:
            return None

        frame = self.last_frame
        if frame is None:
            frame = self._generate_simulated_frame(self.sim_people, self.sim_motion)

        ok, encoded = cv2.imencode(".jpg", frame)
        if not ok:
            return None

        return encoded.tobytes()

    def _release_capture(self) -> None:
        if self.capture is not None:
            self.capture.release()
            self.capture = None

    def close(self) -> None:
        self._release_capture()
