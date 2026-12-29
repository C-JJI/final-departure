from datetime import date, time

from storage import Settings, Storage

SETTINGS = Settings("01234", ["143", "마포01"], 10, 45, time(9, 0), time(7, 30))
TODAY = date(2030, 1, 1)


def test_저장한_설정을_다시_켜도_읽는다(tmp_path):
    path = tmp_path / "test.db"
    assert Storage(path).load() is None
    Storage(path).save(SETTINGS)
    assert Storage(path).load() == SETTINGS


def test_나갔어_기록은_그날만_남고_설정을_바꾸면_지워진다(tmp_path):
    storage = Storage(tmp_path / "test.db")
    assert not storage.has_left(TODAY)
    storage.save(SETTINGS)
    storage.mark_left(TODAY)
    assert storage.has_left(TODAY)
    assert not storage.has_left(date(2030, 1, 2))
    storage.save(SETTINGS)
    assert not storage.has_left(TODAY)
