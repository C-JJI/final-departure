from datetime import time

import pytest

from bus_api import BusApiError
from setup_chat import DONE, SetupChat, parse_minutes, parse_time
from storage import Settings


def fetch(ars_id):
    if ars_id == "99999":
        raise BusApiError("그 정류장의 버스 정보가 없어요.")
    return [{"rtNm": r, "stNm": "테스트"} for r in ("143", "401", "마포01", "143")]


def test_처음부터_끝까지_답하면_설정이_만들어진다():
    chat = SetupChat(fetch)
    assert "테스트" in chat.answer("12-345")
    for data in ("route:143", "route:401", "route:마포01", "route:401"):
        assert chat.press(data) is None
    assert [b[0] for row in chat.buttons() for b in row] == ["✅ 143", "401", "✅ 마포01", "완료"]
    chat.press(DONE)
    for text in ("10분", "45", "9시"):
        chat.answer(text)
    assert chat.result is None
    assert "저장했어요" in chat.answer("07:30")
    assert chat.result == Settings("12345", ["143", "마포01"], 10, 45, time(9), time(7, 30))


def test_잘못된_답이면_같은_질문에_머문다():
    chat = SetupChat(fetch)
    assert "5자리" in chat.answer("강남역")
    assert "다시" in chat.answer("99999")
    chat.answer("12345")
    assert "버튼" in chat.answer("143")
    assert "하나 이상" in chat.press(DONE)
    chat.press("route:없는버스")
    assert chat.chosen == []
    chat.press("route:143")
    chat.press(DONE)
    assert "숫자" in chat.answer("금방")
    chat.answer("10")
    chat.answer("45")
    assert "24시간제" in chat.answer("25:00")
    chat.answer("09:00")
    assert "늦어요" in chat.answer("08:05")
    assert chat.result is None
    chat.answer("08:04")
    assert chat.result.start_at == time(8, 4)


@pytest.mark.parametrize("text, expected", [
    ("9:00", time(9)), ("18:30", time(18, 30)), ("9시", time(9)), ("9시 5분", time(9, 5)),
    ("24:00", None), ("9", None), ("오후 2시", None), ("9:5", None),
])
def test_시각_읽기(text, expected):
    assert parse_time(text) == expected


@pytest.mark.parametrize("text, expected", [("10", 10), ("10 분", 10), ("-5", None), ("십", None)])
def test_분_읽기(text, expected):
    assert parse_minutes(text) == expected
