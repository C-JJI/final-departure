from datetime import datetime, timedelta

import httpx
import pytest

import bus_api
from bus_api import BusApiError, fetch_station, parse_wait, to_buses

NOW = datetime(2030, 1, 1, 8, 0)
KEY = "SECRET/KEY+=="


@pytest.mark.parametrize("message, seconds", [
    ("3분후[1번째 전]", 180), ("3분12초후[2번째 전]", 192), ("45초후[0번째 전]", 45),
    ("곧 도착", 0), ("운행종료", None), ("출발대기", None), ("", None),
])
def test_도착_문구를_시간으로_바꾼다(message, seconds):
    expected = None if seconds is None else timedelta(seconds=seconds)
    assert parse_wait(message) == expected


def item(route, first, second, term="10"):
    return {"rtNm": route, "arrmsg1": first, "arrmsg2": second, "term": term}


def summary(items, until=40):
    buses = to_buses(items, ["143", "마포01"], NOW, NOW + timedelta(minutes=until))
    return [(b.route, (b.arrives_at - NOW).seconds // 60, bool(b.margin)) for b in buses]


def test_내_버스만_고르고_뒤는_배차간격으로_추정한다():
    items = [item("143", "3분후[1번째 전]", "12분후[7번째 전]"), item("999", "1분후[1번째 전]", "2분후[1번째 전]")]
    assert summary(items) == [("143", 3, False), ("143", 12, False), ("143", 22, True), ("143", 32, True)]


def test_운행이_끝난_버스는_추정하지_않는다():
    assert summary([item("143", "운행종료", "운행종료")]) == []
    assert summary([item("마포01", "5분후[2번째 전]", "운행종료")]) == [("마포01", 5, False)]


@pytest.mark.parametrize("term", ["", "0", None])
def test_배차간격이_없으면_기본값을_쓴다(term):
    assert summary([item("143", "5분후", "10분후", term)], until=30)[-1] == ("143", 25, True)


@pytest.mark.parametrize("response", [
    httpx.ConnectTimeout(KEY),
    httpx.Response(200, text=f"<e>KEY_ERROR {KEY}</e>"),
    httpx.Response(200, json=[1]),
    httpx.Response(200, json={"msgHeader": {"headerCd": "4", "headerMsg": "결과가 없습니다."}}),
    httpx.Response(200, json={"msgHeader": {"headerCd": "0", "headerMsg": "ok"}, "msgBody": {"itemList": None}}),
])
def test_실패하면_키를_숨기고_BusApiError를_낸다(monkeypatch, response):
    def fake_get(*args, **kwargs):
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(bus_api.httpx, "get", fake_get)
    with pytest.raises(BusApiError) as error:
        fetch_station(KEY, "12-345")
    assert KEY not in str(error.value)
