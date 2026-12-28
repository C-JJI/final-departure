import httpx
import pytest

import telegram
from telegram import Telegram, TelegramError

TOKEN = "123:SECRET"


def press(update_id, chat_id, data):
    return {"update_id": update_id, "callback_query": {
        "id": "q", "data": data, "message": {"chat": {"id": chat_id}}}}


def fake_post(monkeypatch, updates):
    calls = []

    def post(url, json, timeout):
        method = url.rsplit("/", 1)[1]
        calls.append((method, json))
        return httpx.Response(200, json={"ok": True, "result": updates if method == "getUpdates" else {}})

    monkeypatch.setattr(telegram.httpx, "post", post)
    return calls


@pytest.mark.parametrize("update, expected", [
    (press(7, 1, "left:today"), True),
    (press(7, 1, "left:yesterday"), False),
    (press(7, 2, "left:today"), False),
    ({"update_id": 7, "message": {"chat": {"id": 1}, "text": "hi"}}, False),
])
def test_내가_오늘_버튼을_눌렀을_때만_True(monkeypatch, update, expected):
    fake_post(monkeypatch, [update])
    bot = Telegram(TOKEN, "1")
    assert bot.wait_for_press("left:today", 0) is expected
    assert bot.offset == 8


def test_알림에_버튼을_붙인다(monkeypatch):
    calls = fake_post(monkeypatch, [])
    Telegram(TOKEN, "1").send("안녕", "left:today")
    button = calls[0][1]["reply_markup"]["inline_keyboard"][0][0]
    assert button == {"text": "나갔어!", "callback_data": "left:today"}


def test_오류에_토큰이_나오지_않는다(monkeypatch):
    def post(*args, **kwargs):
        raise httpx.ConnectError(TOKEN)

    monkeypatch.setattr(telegram.httpx, "post", post)
    with pytest.raises(TelegramError) as error:
        Telegram(TOKEN, "1").send("안녕")
    assert TOKEN not in str(error.value)
