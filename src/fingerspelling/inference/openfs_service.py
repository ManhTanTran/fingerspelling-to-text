"""Optional adapter for the public OpenFS FSBoard recognizer."""

from __future__ import annotations

import importlib
import logging
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import yaml


LOGGER = logging.getLogger(__name__)


def _webm_decoded_metadata(capture: Any, max_duration_seconds: float) -> tuple[int, float, float]:
    """Đếm frame và đo timestamp thực của WebM chưa có metadata kết thúc."""
    import cv2

    count = 0
    first_ms = last_ms = None
    while True:
        ok = capture.grab()
        if not ok:
            break
        count += 1
        timestamp = float(capture.get(cv2.CAP_PROP_POS_MSEC))
        if timestamp >= 0:
            if first_ms is None:
                first_ms = timestamp
            last_ms = timestamp
        if count > 300_000 or (first_ms is not None and timestamp - first_ms > max_duration_seconds * 1000):
            raise ValueError("video exceeds the configured duration limit")
    if count < 2 or first_ms is None or last_ms is None or last_ms <= first_ms:
        raise ValueError("WebM timestamps are missing or invalid")
    fps = (count - 1) * 1000 / (last_ms - first_ms)
    duration = count / fps
    if duration > max_duration_seconds:
        raise ValueError("video exceeds the configured duration limit")
    return count, fps, duration


class OpenFSInferenceService:
    """Run the official OpenFS preprocessing and checkpoint on one video."""

    model_version = "openfs_fsboard_transformer_42d"
    coordinate_adapter = "openfs_fsboard_2d_normalize"

    def __init__(
        self,
        source_path: str | Path,
        checkpoint_path: str | Path,
        *,
        max_duration_seconds: float = 120.0,
        max_upload_bytes: int = 100_000_000,
        max_pixels: int = 16_777_216,
    ) -> None:
        import cv2
        import numpy as np
        import torch

        self.source_path = Path(source_path).resolve()
        self.checkpoint_path = Path(checkpoint_path).resolve()
        self.max_duration_seconds = max_duration_seconds
        self.max_upload_bytes = max_upload_bytes
        self.max_pixels = max_pixels
        if not self.source_path.is_dir():
            raise FileNotFoundError(f"OpenFS source directory missing: {self.source_path}")
        if not self.checkpoint_path.is_file():
            raise FileNotFoundError(f"OpenFS checkpoint missing: {self.checkpoint_path}")

        source_string = str(self.source_path)
        if source_string not in sys.path:
            sys.path.insert(0, source_string)
        preprocessing = importlib.import_module("preprocessing_fsboard")
        dataset_module = importlib.import_module("lib.datasets.fingerspelling_fsboard")
        model_module = importlib.import_module("lib.models.recognizer")
        self._extract_hands = preprocessing.process
        self._dataset_type = dataset_module.MediaPipeDataset
        self._model_type = model_module.EncoderDecoderTransformer

        model_dir = self.checkpoint_path.parent
        config_path = model_dir / ".hydra" / "config.yaml"
        if not config_path.is_file():
            raise FileNotFoundError(f"OpenFS model config missing: {config_path}")
        with config_path.open("r", encoding="utf-8") as stream:
            config = yaml.safe_load(stream)
        model_config = config["recognizer"]
        chars = config["decode"]["chars"]
        if not isinstance(chars, str):
            chars = "".join(chars)
        self.chars = chars
        self.vocabulary = {character: index for index, character in enumerate(chars)}
        self._torch = torch
        self._numpy = np
        self._cv2 = cv2

        self.model = self._model_type(
            char_size=len(chars) + 1,
            input_dim=model_config["input_dim"],
            max_len=model_config["max_len"],
            d_model=model_config["d_model"],
            nhead=model_config["nhead"],
            num_layers=model_config["num_layers"],
            dim_feedforward=model_config["dim_feedforward"],
            dropout=model_config["dropout"],
            activation=model_config["activation"],
            conventional_positional_encoding=model_config[
                "conventional_positional_encoding"
            ],
        )
        state = torch.load(self.checkpoint_path, map_location="cpu", weights_only=True)
        if isinstance(state, dict) and "state_dict" in state:
            state = state["state_dict"]
        self.model.load_state_dict(state, strict=True)
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model.to(self.device).eval()
        self._inference_lock = threading.Lock()
        LOGGER.info(
            "Loaded %s from %s on %s",
            self.model_version,
            self.checkpoint_path,
            self.device,
        )

    def _extract_hands_fallback(self, video_path: Path, pose_dir: Path) -> None:
        """Use MediaPipe Hands only if the checkpoint's Holistic pass found none.

        The resulting coordinates keep the OpenFS training convention: pixel x/y,
        MediaPipe z, 21 joints, and separate left/right pose streams. Dataset
        normalization and 42D projection still run through MediaPipeDataset.
        """
        import mediapipe as mp

        cv2 = self._cv2
        np = self._numpy
        pose_dir.mkdir(parents=True, exist_ok=True)
        capture = cv2.VideoCapture(str(video_path))
        if not capture.isOpened():
            capture.release()
            raise ValueError("video could not be opened by the fallback hand detector")

        rotation = int(capture.get(cv2.CAP_PROP_ORIENTATION_META))
        poses_by_side: dict[str, list[Any]] = {"right": [], "left": []}
        frames_by_side: dict[str, list[int]] = {"right": [], "left": []}
        frame_index = 0
        try:
            with mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=2,
                model_complexity=1,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            ) as hands:
                while True:
                    ok, frame = capture.read()
                    if not ok:
                        break
                    if rotation == 90:
                        frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
                    elif rotation == 180:
                        frame = cv2.rotate(frame, cv2.ROTATE_180)
                    elif rotation == 270:
                        frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)

                    height, width = frame.shape[:2]
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    rgb.flags.writeable = False
                    result = hands.process(rgb)
                    landmark_sets = result.multi_hand_landmarks or []
                    handedness_sets = result.multi_handedness or []
                    frame_candidates: dict[str, tuple[float, Any]] = {}
                    for index, landmarks in enumerate(landmark_sets):
                        category = None
                        if index < len(handedness_sets) and handedness_sets[index].classification:
                            category = handedness_sets[index].classification[0]
                        side = str(
                            getattr(category, "label", "") if category is not None else ""
                        ).lower()
                        if side not in ("left", "right"):
                            side = "right" if index == 0 else "left"
                        score = float(getattr(category, "score", 0.0)) if category is not None else 0.0
                        coordinates = np.asarray(
                            [
                                [point.x * width, point.y * height, point.z]
                                for point in landmarks.landmark
                            ],
                            dtype=np.float32,
                        )
                        if coordinates.shape != (21, 3) or not np.isfinite(coordinates).all():
                            continue
                        if side not in frame_candidates or score > frame_candidates[side][0]:
                            frame_candidates[side] = (score, coordinates)

                    for side, (_, coordinates) in frame_candidates.items():
                        poses_by_side[side].append(coordinates)
                        frames_by_side[side].append(frame_index)
                    frame_index += 1
        finally:
            capture.release()

        for side in ("right", "left"):
            np.save(
                pose_dir / f"{side}_hand_poses.npy",
                np.asarray(poses_by_side[side], dtype=np.float32).reshape(-1, 21, 3),
            )
            np.save(
                pose_dir / f"{side}_frame_indices.npy",
                np.asarray(frames_by_side[side], dtype=np.int64),
            )

    def predict_path(self, path: str | Path, *, forced_side: str | None = None) -> dict[str, Any]:
        np = self._numpy
        cv2 = self._cv2
        torch = self._torch
        video_path = Path(path)
        if not video_path.is_file():
            raise FileNotFoundError(f"video file missing: {video_path}")
        if video_path.stat().st_size > self.max_upload_bytes:
            raise ValueError("video exceeds the configured upload limit")
        if forced_side not in (None, "left", "right"):
            raise ValueError("hand must be 'left', 'right', or omitted")

        capture = cv2.VideoCapture(str(video_path))
        try:
            if not capture.isOpened():
                raise ValueError("video could not be opened")
            input_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = float(capture.get(cv2.CAP_PROP_FPS))
            width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            decoded_metadata = None
            if video_path.suffix.lower() == ".webm":
                decoded_metadata = _webm_decoded_metadata(capture, self.max_duration_seconds)
        finally:
            capture.release()
        if decoded_metadata is not None:
            input_frames, fps, duration = decoded_metadata
        else:
            if input_frames <= 0 or fps <= 0:
                raise ValueError("video metadata is incomplete or unsupported")
            duration = input_frames / fps
        if width <= 0 or height <= 0:
            raise ValueError("video metadata is incomplete or unsupported")
        if duration > self.max_duration_seconds:
            raise ValueError("video exceeds the configured duration limit")
        if width * height > self.max_pixels:
            raise ValueError("video frame dimensions exceed the configured pixel limit")

        started = time.perf_counter()
        fallback_ms = 0.0
        with tempfile.TemporaryDirectory(prefix="fsboard-openfs-") as temp_dir:
            pose_dir = Path(temp_dir) / "poses"
            extraction_started = time.perf_counter()
            self._extract_hands(str(video_path), "", str(pose_dir), debug=False)
            extraction_ms = (time.perf_counter() - extraction_started) * 1000

            right_poses = np.load(pose_dir / "right_hand_poses.npy").astype(np.float32)
            left_poses = np.load(pose_dir / "left_hand_poses.npy").astype(np.float32)
            right_indices = np.load(pose_dir / "right_frame_indices.npy").astype(np.int64)
            left_indices = np.load(pose_dir / "left_frame_indices.npy").astype(np.int64)
            used_hand_fallback = not len(right_poses) and not len(left_poses)
            if used_hand_fallback:
                fallback_started = time.perf_counter()
                self._extract_hands_fallback(video_path, pose_dir)
                fallback_ms = (time.perf_counter() - fallback_started) * 1000
                right_poses = np.load(pose_dir / "right_hand_poses.npy").astype(np.float32)
                left_poses = np.load(pose_dir / "left_hand_poses.npy").astype(np.float32)
                right_indices = np.load(pose_dir / "right_frame_indices.npy").astype(np.int64)
                left_indices = np.load(pose_dir / "left_frame_indices.npy").astype(np.int64)
            if forced_side == "right":
                left_poses = np.empty((0, 21, 3), dtype=np.float32)
                left_indices = np.empty((0,), dtype=np.int64)
            elif forced_side == "left":
                right_poses = np.empty((0, 21, 3), dtype=np.float32)
                right_indices = np.empty((0,), dtype=np.int64)
            if not len(right_poses) and not len(left_poses):
                raise ValueError("MediaPipe found no hand landmarks in the video")

            covered_frames = len(set(right_indices.tolist()) | set(left_indices.tolist()))
            npz_path = Path(temp_dir) / "openfs_input.npz"
            np.savez(
                npz_path,
                vidnames=np.array([video_path.stem], dtype=object),
                right_hand_poses=np.array([{0: right_poses}], dtype=object),
                left_hand_poses=np.array([{0: left_poses}], dtype=object),
                words=np.array([""], dtype=object),
            )
            feature_started = time.perf_counter()
            dataset = self._dataset_type(
                data_path=str(npz_path),
                vocab=self.vocabulary,
                representation="2d",
                return_video_name=False,
                do_augm=False,
                do_reverse=False,
            )
            item = dataset[0]
            poses = torch.from_numpy(item["poses"]).unsqueeze(0).to(self.device)
            rlh_seg = torch.from_numpy(item["rlh_seg"]).unsqueeze(0).long().to(self.device)
            frame_idx = torch.from_numpy(item["frame_idx"]).unsqueeze(0).long().to(self.device)
            feature_ms = (time.perf_counter() - feature_started) * 1000

            if self.device.type == "cuda":
                torch.cuda.synchronize(self.device)
            inference_started = time.perf_counter()
            with self._inference_lock, torch.inference_mode():
                output = self.model.generate(
                    poses,
                    rlh_seg,
                    frame_idx,
                    max_len=32,
                    bos_token_id=len(self.chars),
                    eos_token_id=0,
                )
            if self.device.type == "cuda":
                torch.cuda.synchronize(self.device)
            inference_ms = (time.perf_counter() - inference_started) * 1000
            tokens = output["output_ids"][0, 1:].tolist()
            prediction = ""
            for token in tokens:
                if token == 0:
                    break
                if 0 <= token < len(self.chars):
                    prediction += self.chars[token]

        processing_ms = (time.perf_counter() - started) * 1000
        selected_hand = forced_side or "both"
        device_name = str(self.device)
        if self.device.type == "cuda":
            device_name = f"cuda:0 ({torch.cuda.get_device_name(0)})"
        return {
            "status": "success",
            "prediction": prediction,
            "needs_review": None,
            "processing_time_ms": round(processing_ms, 3),
            "latency_ms": round(processing_ms, 3),
            "model_version": self.model_version,
            "device": device_name,
            "input_duration_seconds": round(duration, 3),
            "input_fps": fps,
            "input_width": width,
            "input_height": height,
            "input_frames": input_frames,
            "landmark_frames": covered_frames,
            "hand_detection_rate": round(covered_frames / input_frames, 6),
            "selected_hand": selected_hand,
            "feature_dim": int(poses.shape[-2] * poses.shape[-1]),
            "feature_shape": [
                int(poses.shape[1]),
                int(poses.shape[-2] * poses.shape[-1]),
            ],
            "preprocessing_pipeline": (
                "openfs_hands_fallback_normalized_xy_42d"
                if used_hand_fallback
                else "openfs_holistic_normalized_xy_42d"
            ),
            "coordinate_adapter": self.coordinate_adapter,
            "coordinate_compatibility_verified": False,
            "stage_timings_ms": {
                "hand_landmark_extraction": round(extraction_ms, 3),
                "fallback_hand_tracking": round(fallback_ms, 3),
                "feature_preparation": round(feature_ms, 3),
                "model_inference": round(inference_ms, 3),
                "backend_processing_total": round(processing_ms, 3),
            },
            "note": (
                (
                    "Holistic found no hands; MediaPipe Hands fallback supplied the 2D pose. "
                    "This fallback has not been validated against FSBoard training features. "
                    "Review the decoded text."
                    if used_hand_fallback
                    else "Experimental OpenFS output. Compatibility with the installed FSBoard "
                    "training features is not verified; review the decoded text."
                )
            ),
        }
