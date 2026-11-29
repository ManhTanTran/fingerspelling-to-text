import pytest

from fingerspelling.inference.openfs_service import _webm_decoded_metadata


class VideoTimestamps:
    def __init__(self, timestamps):
        self.timestamps = iter(timestamps)
        self.current = 0

    def grab(self):
        try:
            self.current = next(self.timestamps)
            return True
        except StopIteration:
            return False

    def get(self, _prop):
        return self.current


def test_webm_uses_decoded_frame_timestamps():
    count, fps, duration = _webm_decoded_metadata(VideoTimestamps([0, 40, 80, 120]), 1)
    assert count == 4
    assert fps == pytest.approx(25)
    assert duration == pytest.approx(0.16)


def test_webm_rejects_missing_time_and_excessive_duration():
    with pytest.raises(ValueError, match="timestamps"):
        _webm_decoded_metadata(VideoTimestamps([0, 0, 0]), 1)
    with pytest.raises(ValueError, match="duration"):
        _webm_decoded_metadata(VideoTimestamps([0, 600, 1200]), 1)
