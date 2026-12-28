from datetime import datetime, timedelta

import pytest

import main
from bus_api import BusApiError
from decide import Bus

START = datetime(2030, 1, 1, 8, 0, tzinfo=main.SEOUL)


def minutes(n):
    return timedelta(minutes=n)


class FakeTelegram:
    """버튼을 기다리는 대신 가짜 시계를 돌린다."""

    def __init__(self, clock, press_at=None):
        self.clock, self.press_at, self.sent = clock, press_at, []

    def send(self, text, button_data=None):
        self.sent.append((int((self.clock["now"] - START).total_seconds() // 60), text))

    def wait_for_press(self, button_data, seconds):
        self.clock["now"] += timedelta(seconds=seconds)
        return self.press_at is not None and self.clock["now"] >= START + minutes(self.press_at)


@pytest.fixture
def clock(monkeypatch):
    clock = {"now": START}
    monkeypatch.setattr(main, "now_in_seoul", lambda: clock["now"])
    return clock


def settings():
    return main.Settings("key", "12345", ["143"], START + minutes(60), minutes(10), minutes(30))


def test_단계가_바뀌며_알리고_목표_시각에_끝난다(monkeypatch, clock):
    # 정류장에 10, 20, 30분 뒤에 오는 버스. 마지막 출발은 20분 뒤.
    buses = [Bus("143", START + minutes(n)) for n in (10, 20, 30)]
    monkeypatch.setattr(main, "fetch_buses", lambda s, now: buses)
    bot = FakeTelegram(clock)
    main.run(settings(), bot)
    assert [(m, t[0]) for m, t in bot.sent] == [
        (0, "🟢"), (1, "🟡"), (6, "🟡"), (11, "🟡"), (16, "🟡"),
        (17, "🔴"), (18, "🔴"), (19, "🔴"), (20, "🔴"), (21, "버"),
    ]


def test_나갔어를_누르면_더_알리지_않는다(monkeypatch, clock):
    monkeypatch.setattr(main, "fetch_buses", lambda s, now: [Bus("143", START + minutes(30))])
    bot = FakeTelegram(clock, press_at=3)
    main.run(settings(), bot)
    assert bot.sent[-1] == (3, "오늘 알림 끝! 다녀오세요 👋")


def test_API가_끊기면_마지막_정보와_받은_시각을_알린다(monkeypatch, clock):
    def fetch(s, now):
        if now > START:
            raise BusApiError("끊김")
        return [Bus("143", START + minutes(30))]

    monkeypatch.setattr(main, "fetch_buses", fetch)
    bot = FakeTelegram(clock, press_at=6)
    main.run(settings(), bot)
    assert "받은 버스 정보" not in bot.sent[0][1]
    assert "08:00에 받은 버스 정보" in bot.sent[1][1]


def test_처음부터_정보가_없으면_한_번만_알린다(monkeypatch, clock):
    def fetch(s, now):
        raise BusApiError("끊김")

    monkeypatch.setattr(main, "fetch_buses", fetch)
    bot = FakeTelegram(clock)
    main.run(settings(), bot)
    assert len(bot.sent) == 1 and "버스 앱" in bot.sent[0][1]
