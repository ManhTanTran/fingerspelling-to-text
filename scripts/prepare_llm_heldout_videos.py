"""Tải một nhóm validation How2Sign giữ riêng cho đánh giá LLM."""
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r'D:\how2sign_dgs_finetune_100_data')
BASE = ROOT / 'test_assets/continuous_how2sign/llm_selective_experiment'
sys.path.insert(0, str(DATA / 'scripts'))
import prepare_and_download as downloader

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if not (BASE / 'locked_policy.json').is_file():
    raise SystemExit('Cần khóa cấu hình LLM trước khi chọn tập giữ riêng.')
with (DATA / 'annotations/validation/how2sign_realigned_val.csv').open(encoding='utf-8-sig', newline='') as f:
    rows = list(csv.DictReader(f, delimiter='\t'))
groups = defaultdict(list)
for row in rows:
    groups[row['VIDEO_NAME']].append(row)
excluded = {x.name.split('-rgb_front')[0].rsplit('-', 1)[0] for x in (DATA / 'videos/validation').glob('*.mp4')}
print('Đọc danh mục video từ ZIP validation...', flush=True)
index = downloader.index_zip(downloader.VALIDATION_PARTS)
choices = []
for video_name, items in groups.items():
    video_id = items[0]['VIDEO_ID']
    if video_id in excluded or len(items) < 8:
        continue
    entry = index.get('raw_videos/' + video_name + '.mp4')
    if entry:
        choices.append((video_name, video_id, len(items), entry))
random.Random(20261127).shuffle(choices)
selected = []
seen = set()
for item in choices:
    if item[1] not in seen:
        selected.append(item)
        seen.add(item[1])
    if len(selected) == 5:
        break
if len(selected) != 5:
    raise SystemExit(f'Chỉ tìm thấy {len(selected)} video nguồn độc lập.')
manifest = [{'video_name': n, 'video_id': v, 'sentence_count': count} for n, v, count, _ in selected]
(BASE / 'heldout_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
for i, (name, _, count, entry) in enumerate(selected, 1):
    destination = BASE / 'heldout_videos' / (name + '.mp4')
    print(f'{i}/5 Đang tải {name}, {count} câu', flush=True)
    downloader.extract_member(downloader.VALIDATION_PARTS, entry, destination)
    print(f'Đã xác minh {destination.name}', flush=True)
