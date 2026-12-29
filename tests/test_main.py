from datetime import datetime, time, timedelta

import pytest

import main
from bus_api import BusApiError
from decide import Bus
from storage import Settings, Storage
from telegram import Press, TelegramError, Text

START = datetime(2030, 1, 1, 8, 0, tzinfo=main.SEOUL)
SETTINGS = Settings("12345", ["143"], 10, 30, arrive_by=time(9), start_at=time(8))
LEFT = Press("left:2030-01-01", 1)


def minutes(n):
    return timedelta(minutes=n)


class FakeTelegram:
    """답을 기다리는 대신 가짜 시계를 돌린다. events는 {몇 분 뒤: [이벤트]}."""

    def __init__(self, clock, events):
        self.clock, self.events, self.sent, self.edited = clock, dict(events), [], []

    def elapsed(self):
        return int((self.clock["now"] - START).total_seconds() // 60)

    def send(self, text, buttons=None):
        self.sent.append((self.elapsed(), text))

    def edit_buttons(self, message_id, buttons):
        self.edited.append(buttons)

    def wait_events(self, seconds):
        self.clock["now"] += timedelta(seconds=seconds)
        due = [m for m in self.events if m <= self.elapsed()]
        return [event for m in due for event in self.events.pop(m)]


@pytest.fixture
def run(monkeypatch, tmp_path):
    clock = {"now": START}
    monkeypatch.setattr(main, "now_in_seoul", lambda: clock["now"])
    monkeypatch.setattr(main.time, "sleep", lambda s: clock.update(now=clock["now"] + timedelta(seconds=s)))

    def run(fetch, until, events={}, start=0, settings=SETTINGS):
        monkeypatch.setattr(main, "fetch_buses", lambda key, s, now: fetch(now))
        clock["now"] = START + minutes(start)
        storage = Storage(tmp_path / "test.db")
        if settings:
            storage.save(settings)
        telegram = FakeTelegram(clock, events)
        bot = main.Bot("key", storage, telegram)
        while clock["now"] < START + minutes(until):
            bot.step()
        return telegram, bot

    return run


def buses_after(*waits):
    return lambda now: [Bus("143", START + minutes(n)) for n in waits]


def broken(now):
    raise BusApiError("끊김")


def test_단계가_바뀌며_알리고_목표_시각에_멈춘다(run):
    # 10, 20, 30분 뒤에 오는 버스. 마지막 출발은 20분 뒤.
    telegram, _ = run(buses_after(10, 20, 30), until=90)
    assert [(m, t[0]) for m, t in telegram.sent] == [
        (0, "🟢"), (1, "🟡"), (6, "🟡"), (11, "🟡"), (16, "🟡"),
        (17, "🔴"), (18, "🔴"), (19, "🔴"), (20, "🔴"), (21, "버"),
    ]


def test_나갔어를_누르면_그날은_조용하고_다음_날_다시_알린다(run):
    def fetch(now):
        return [Bus("143", now + minutes(12))]

    day = 24 * 60
    telegram, _ = run(fetch, until=day + 1, events={3: [LEFT], 4: [LEFT]})
    after = [(m, t) for m, t in telegram.sent if m >= 3]
    assert after[0] == (3, "오늘 알림 끝! 다녀오세요 👋")
    assert after[1][0] == day
    assert len(after) == 2


def test_시작_시각_전에는_알리지_않는다(run):
    telegram, _ = run(buses_after(30), until=1, start=-120)
    assert telegram.sent[0][0] == 0


def test_API가_끊기면_마지막_정보와_받은_시각을_알린다(run):
    def fetch(now):
        return buses_after(30)(now) if now == START else broken(now)

    telegram, _ = run(fetch, until=6)
    assert "받은 버스 정보" not in telegram.sent[0][1]
    assert "08:00에 받은 버스 정보" in telegram.sent[1][1]


def test_처음부터_정보가_없으면_한_번만_알린다(run):
    telegram, _ = run(broken, until=30)
    assert len(telegram.sent) == 1 and "버스 앱" in telegram.sent[0][1]


def test_텔레그램이_끊겨도_다시_이어간다(run, monkeypatch):
    original = FakeTelegram.send

    def send(self, text, buttons=None):
        if self.elapsed() < 2:
            raise TelegramError("끊김")
        original(self, text, buttons)

    monkeypatch.setattr(FakeTelegram, "send", send)
    telegram, _ = run(buses_after(30), until=10)
    assert telegram.sent[0][0] == 2


def test_텔레그램으로_설정하면_바로_알림을_시작한다(run, monkeypatch):
    monkeypatch.setattr(main, "fetch_station", lambda key, ars_id: [{"rtNm": "143", "stNm": "테스트"}, {"rtNm": "401"}])
    events = [Text("안녕"), Text("/set"), Text("12345"), Press("route:143", 9), Press("routes_done", 9),
              Text("10"), Text("30"), Text("09:00"), Text("08:00")]
    telegram, bot = run(buses_after(30), until=4, events={1: events}, settings=None)
    texts = [t for _, t in telegram.sent]
    assert "/set" in texts[0]
    assert telegram.edited == [[[("✅ 143", "route:143"), ("401", "route:401")], [("완료", "routes_done")]]]
    assert "저장했어요" in texts[-2]
    assert texts[-1].startswith("🟡")
    assert bot.storage.load() == SETTINGS


def test_나간_뒤_설정을_바꾸면_오늘_알림을_다시_받는다(run):
    telegram, bot = run(buses_after(30), until=5, events={1: [LEFT]})
    assert not bot.is_alert_time(main.now_in_seoul())
    bot.setup = type("Done", (), {"result": SETTINGS})()
    bot.finish_setup()
    assert bot.is_alert_time(main.now_in_seoul())
