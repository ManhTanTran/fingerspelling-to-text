"""Pilot ROI bàn tay cho OpenFS; thời gian gồm đọc frame, tìm lại tay và inference."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fingerspelling.inference.openfs_service import OpenFSInferenceService
from benchmark_openfs_cached_landmarks import decode


def distance(reference, prediction):
    previous = list(range(len(prediction) + 1))
    for i, a in enumerate(reference, 1):
        current = [i]
        for j, b in enumerate(prediction, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (a != b)))
        previous = current
    return previous[-1]


def run(service, path, mode, reference):
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"Không mở được: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        cap.release()
        raise ValueError("Video không có FPS hợp lệ")
    if cap.get(cv2.CAP_PROP_ORIENTATION_META):
        raise ValueError("Video phải được xoay đúng hướng trước khi thử")
    start = time.perf_counter()
    if mode == "holistic":
        tracker = mp.solutions.holistic.Holistic(min_detection_confidence=.5, min_tracking_confidence=.5,
            static_image_mode=False, model_complexity=2, enable_segmentation=False, refine_face_landmarks=True)
    else:
        # Hai instance độc lập: khi tìm lại toàn khung không lẫn state theo tọa độ ROI.
        tracker = mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=2, model_complexity=1,
            min_detection_confidence=.5)
        full_tracker = mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=2, model_complexity=1,
            min_detection_confidence=.5)
    poses = {"right": [], "left": []}
    by_frame = {"right": {}, "left": {}}
    box = None
    n = hits = reacquires = edge_fallbacks = 0
    extraction = 0.0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            h, w = frame.shape[:2]
            t = time.perf_counter()
            if mode == "holistic":
                result = tracker.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                found = [(side, getattr(result, f"{side}_hand_landmarks"), 0, 0, w, h)
                         for side in ("right", "left")]
            else:
                # ROI chỉ theo một tay; nếu mất tay hoặc landmarks sát mép, tìm lại toàn ảnh.
                def detect(full):
                    x0, y0, x1, y1 = (0, 0, w, h) if full else box
                    image = cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2RGB)
                    output = (full_tracker if full else tracker).process(image)
                    return [(entry.classification[0].label.lower(), hand, x0, y0, x1-x0, y1-y0)
                            for entry, hand in zip(output.multi_handedness or [], output.multi_hand_landmarks or [])]
                if mode == "hands_full" or box is None:
                    reacquires += 1
                    found = detect(True)
                else:
                    found = detect(False)
                    edge = any(any(p.x < .08 or p.x > .92 or p.y < .08 or p.y > .92 for p in hand.landmark)
                               for _, hand, *_ in found)
                    if not found or edge:
                        reacquires += 1
                        edge_fallbacks += int(edge)
                        found = detect(True)
                # Không ghép nhầm nhiều tay: chỉ thử nghiệm clip một tay, chọn bàn tay lớn nhất.
                if len(found) > 1:
                    found.sort(key=lambda a: (max(p.x for p in a[1].landmark)-min(p.x for p in a[1].landmark))*a[4]
                               * (max(p.y for p in a[1].landmark)-min(p.y for p in a[1].landmark))*a[5], reverse=True)
                    found = found[:1]
            any_hand = False
            for side, hand, x0, y0, rw, rh in found:
                if hand is None or side not in poses:
                    continue
                # Hands giả định ảnh selfie. Đảo nhãn để phù hợp quy ước Holistic trên ảnh gốc.
                if mode != "holistic":
                    side = "left" if side == "right" else "right"
                xyz = np.asarray([[x0+p.x*rw, y0+p.y*rh, p.z*rw/w] for p in hand.landmark], dtype=np.float32)
                poses[side].append(xyz)
                by_frame[side][n] = xyz[:, :2].tolist()
                any_hand = True
                if mode.startswith("roi_"):
                    padding = 1.5 if mode == "roi_1_5" else 2.5
                    lo, hi = xyz[:, :2].min(axis=0), xyz[:, :2].max(axis=0)
                    cx, cy = (lo + hi) / 2
                    size = max(hi[0]-lo[0], hi[1]-lo[1], 32) * padding
                    x0b, y0b = max(0, int(cx-size/2)), max(0, int(cy-size/2))
                    x1b, y1b = min(w, int(cx+size/2)+1), min(h, int(cy+size/2)+1)
                    box = (x0b, y0b, x1b, y1b) if x1b>x0b and y1b>y0b else None
            if mode != "holistic" and not any_hand:
                box = None
            hits += int(any_hand)
            extraction += time.perf_counter() - t
            n += 1
    finally:
        tracker.close()
        if mode != "holistic":
            full_tracker.close()
        cap.release()
    decode_start = time.perf_counter()
    prediction, shape = decode(service, poses['right'], poses['left']) if hits else ("", [0, 21, 2])
    decode_ms = (time.perf_counter()-decode_start)*1000
    return {"mode":mode, "reference":reference, "prediction":prediction, "cer":distance(reference, prediction)/len(reference),
            "frames":n, "fps":fps, "video_s":n/fps, "detected":hits, "hand_rate":hits/n,
            "right_count":len(poses['right']), "left_count":len(poses['left']), "feature_shape":shape,
            "reacquires":reacquires, "edge_fallbacks":edge_fallbacks,
            "extract_ms":extraction*1000, "decode_ms":decode_ms, "total_ms":(time.perf_counter()-start)*1000,
            "landmarks":by_frame}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--video',action='append',nargs=2,metavar=('PATH','LABEL'),required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--modes', nargs='+', choices=['holistic','hands_full','roi_1_5','roi_2_5'],
                   default=['holistic','hands_full','roi_1_5','roi_2_5'])
    args=p.parse_args()
    base=ROOT/'test_assets/model_tests/openfs'
    service=OpenFSInferenceService(base/'source',base/'weights/recognizer_fsboard/best_model.pth')
    result=[]
    for path, label in args.video:
        for mode in args.modes:
            print(f'Đang chạy {Path(path).name}: {mode}',flush=True)
            row=run(service,Path(path),mode,label.lower().strip())
            result.append(row)
            args.output.parent.mkdir(parents=True,exist_ok=True)
            args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print(f"{mode}: {row['prediction']!r}, {row['total_ms']/1000:.2f}s, {row['detected']}/{row['frames']} frame",flush=True)


if __name__=='__main__':
    main()
