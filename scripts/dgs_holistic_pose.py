"""MediaPipe Holistic pose extraction for the DGS segmenter worker.

Copied unchanged from the evaluation script `test_assets/continuous_how2sign/evaluate_dgs_continuous.py`
(which is not in the repository) so the worker no longer depends on local test assets. Keep it identical:
the segmenter was evaluated on exactly this landmark selection and coordinate conversion.
"""
from __future__ import annotations

import math
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from pose_anonymization.data import load_mean_and_std_pose
from pose_format import Pose
from pose_format.numpy import NumPyPoseBody
from pose_format.pose_header import PoseHeader, PoseHeaderDimensions
from pose_format.utils.holistic import body_points, component_points


def extract_pose(video_path: Path) -> tuple[Pose, dict]:
    """Dùng cùng kiểu landmark và quy tắc đổi tọa độ của pose-format Holistic."""
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise RuntimeError(f"Không mở được video: {video_path}")
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    declared_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    if not math.isfinite(fps) or fps <= 0 or width <= 0 or height <= 0:
        capture.release()
        raise RuntimeError(f"Metadata video không hợp lệ: fps={fps}, width={width}, height={height}")

    template, _ = load_mean_and_std_pose()
    template_components = {component.name: component for component in template.header.components}
    components = [template_components[name] for name in ("POSE_LANDMARKS", "LEFT_HAND_LANDMARKS", "RIGHT_HAND_LANDMARKS")]
    header = PoseHeader(
        version=template.header.version,
        dimensions=PoseHeaderDimensions(width=width, height=height, depth=0),
        components=components,
    )

    data_frames = []
    confidence_frames = []
    frame_index = 0
    started = time.perf_counter()
    with mp.solutions.holistic.Holistic(
        static_image_mode=False,
        model_complexity=1,
        enable_segmentation=False,
        refine_face_landmarks=False,
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    ) as holistic:
        while True:
            ok, frame_bgr = capture.read()
            if not ok:
                break
            result = holistic.process(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
            body, body_conf = body_points(result.pose_landmarks, width, height, 33)
            left, left_conf = component_points(result.left_hand_landmarks, width, height, 21)
            right, right_conf = component_points(result.right_hand_landmarks, width, height, 21)
            data_frames.append(np.concatenate((body, left, right), axis=0).astype(np.float32, copy=False))
            confidence_frames.append(np.concatenate((body_conf, left_conf, right_conf), axis=0).astype(np.float32, copy=False))
            frame_index += 1
            if frame_index % 1000 == 0:
                elapsed = time.perf_counter() - started
                print(f"{video_path.stem}: {frame_index}/{declared_frames} khung · {frame_index / max(elapsed, 1e-6):.1f} FPS xử lý", flush=True)
    capture.release()
    if not data_frames:
        raise RuntimeError(f"Video không có frame đọc được: {video_path}")

    data = np.expand_dims(np.stack(data_frames), axis=1)
    confidence = np.expand_dims(np.stack(confidence_frames), axis=1)
    body = NumPyPoseBody(fps=fps, data=np.ma.masked_array(data), confidence=confidence)
    pose = Pose(header=header, body=body)
    return pose, {
        "fps": fps,
        "frames": frame_index,
        "declared_frames": declared_frames,
        "width": width,
        "height": height,
        "duration_s": frame_index / fps,
        "holistic_extract_seconds": round(time.perf_counter() - started, 3),
        "hand_detected_frames": int(np.any(confidence[:, 0, 33:] > 0, axis=1).sum()),
    }
