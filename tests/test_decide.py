from datetime import datetime, timedelta

import pytest

from decide import LAST_CALL, LATE, RELAXED, SOON, Bus, decide, make_message, should_notify

NOW = datetime(2030, 1, 1, 8, 0)


def minutes(n):
    return timedelta(minutes=n)


def judge(arrivals, arrive_in, margin=0):
    """걷기 10분, 버스 탄 뒤 30분인 날. 시간은 모두 지금부터 몇 분 뒤인지로 적는다."""
    buses = [Bus("143", NOW + minutes(a), minutes(margin)) for a in arrivals]
    return decide(NOW, NOW + minutes(arrive_in), buses, minutes(10), minutes(30))


def test_걷는_동안_지나가는_버스는_빼고_먼저_오는_버스를_탄다():
    result = judge([25, 3, 16, 12], arrive_in=60)
    assert result.bus.arrives_at == NOW + minutes(12)
    assert result.early == minutes(18)


def test_정류장에_도착하는_순간_오는_버스도_탄다():
    assert judge([10, 30], arrive_in=60).bus.arrives_at == NOW + minutes(10)


@pytest.mark.parametrize("arrive_in, stage", [(62, RELAXED), (61, SOON)])
def test_20분_이상_일찍_도착하면_여유(arrive_in, stage):
    assert judge([12, 25], arrive_in).stage == stage


@pytest.mark.parametrize("last_bus, stage", [(13, LAST_CALL), (14, SOON)])
def test_마지막_출발까지_3분_이하면_찐막(last_bus, stage):
    assert judge([last_bus], arrive_in=50).stage == stage


def test_일찍_도착해도_다음_버스가_지각이면_찐막():
    result = judge([12, 50], arrive_in=65)
    assert result.early == minutes(23)
    assert result.stage == LAST_CALL


@pytest.mark.parametrize("arrivals", [[], [3, 5], [40]])
def test_제시간에_도착하는_버스가_없으면_늦음(arrivals):
    assert judge(arrivals, arrive_in=60).stage == LATE


def test_추정한_버스는_오차만큼_불리하게_본다():
    assert judge([12], arrive_in=60, margin=3).stage == LATE       # 9분 뒤에 올 수도 있다
    assert judge([28], arrive_in=60, margin=3).stage == LATE       # 31분 뒤에 올 수도 있다
    result = judge([20], arrive_in=60, margin=3)
    assert (result.early, result.leave_within) == (minutes(7), minutes(7))


@pytest.mark.parametrize("stage, after, expected", [
    (RELAXED, 30, False), (LATE, 30, False),
    (SOON, 4, False), (SOON, 5, True),
    (LAST_CALL, 1, True), (LAST_CALL, 0.98, True),
])
def test_단계별_다시_알리는_간격(stage, after, expected):
    assert should_notify(stage, NOW, {})
    assert should_notify(stage, NOW + minutes(after), {stage: NOW}) is expected


def test_문구():
    assert make_message(judge([12, 30], 64)).startswith("🟢 지금 나가면 22분 일찍 도착, 아주 여유!\n🚌 143 08:12")
    assert "10분 일찍 도착" in make_message(judge([12, 20], 52))
    assert "딱 맞게 도착" in make_message(judge([20], 50))
    assert "3분 안에 안 나가면 지각!" in make_message(judge([13], 50))
    assert "지금 바로" in make_message(judge([10], 50))
    assert "택시" in make_message(judge([], 50))
    assert "(추정)" in make_message(judge([20], 60, margin=3))
