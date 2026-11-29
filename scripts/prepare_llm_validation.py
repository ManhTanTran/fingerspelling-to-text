"""Chạy DGS và Uni-Sign trên video validation, lưu kết quả để thử LLM."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from fingerspelling.inference.continuous_asl_service import ContinuousAslService

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
mode = sys.argv[1] if len(sys.argv) > 1 else 'validation'
if mode not in ('validation', 'heldout'):
    raise SystemExit('Chọn validation hoặc heldout.')
base = ROOT / 'test_assets/continuous_how2sign/llm_selective_experiment'
source = Path(r'D:\how2sign_dgs_finetune_100_data\videos\validation') if mode == 'validation' else base / 'heldout_videos'
output = base / mode
output.mkdir(parents=True, exist_ok=True)
service = ContinuousAslService(max_duration_seconds=600, timeout_seconds=7200)
health = service.health_info()
if not health['configured']:
    raise SystemExit('Thiếu thành phần: ' + '; '.join(health['blockers']))
videos = sorted(source.glob('*.mp4'))
if (mode == 'validation' and len(videos) != 5) or not videos:
    raise SystemExit(f'Kỳ vọng 5 video {mode}, tìm thấy {len(videos)}')
for index, video in enumerate(videos, 1):
    destination = output / (video.stem + '.json')
    if destination.exists():
        print(f'{index}/5 Đã có {video.name}', flush=True)
        continue
    print(f'{index}/5 Đang xử lý {video.name}', flush=True)
    try:
        result = service.predict_path(video).to_dict()
        destination.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"Hoàn tất {video.name}: {len(result['segments'])} đoạn", flush=True)
    except Exception as exc:
        print(f'Lỗi {video.name}: {type(exc).__name__}: {exc}', flush=True)
