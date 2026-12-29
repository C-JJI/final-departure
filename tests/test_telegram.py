import httpx
import pytest

import telegram
from telegram import Press, Telegram, TelegramError, Text

TOKEN = "123:SECRET"


def press(chat_id, data="left:today"):
    return {"update_id": 7, "callback_query": {
        "id": "q", "data": data, "message": {"message_id": 5, "chat": {"id": chat_id}}}}


def message(chat_id, **content):
    return {"update_id": 7, "message": {"message_id": 6, "chat": {"id": chat_id}, **content}}


def fake_post(monkeypatch, updates):
    calls = []

    def post(url, json, timeout):
        method = url.rsplit("/", 1)[1]
        calls.append((method, json))
        return httpx.Response(200, json={"ok": True, "result": updates if method == "getUpdates" else {}})

    monkeypatch.setattr(telegram.httpx, "post", post)
    return calls


@pytest.mark.parametrize("update, expected", [
    (press(1), [Press("left:today", 5)]),
    (message(1, text="/set"), [Text("/set")]),
    (message(1, sticker={}), []),
    (press(2), []),
    (message(2, text="/set"), []),
])
def test_내가_보낸_글과_버튼만_받는다(monkeypatch, update, expected):
    fake_post(monkeypatch, [update])
    bot = Telegram(TOKEN, "1")
    assert bot.wait_events(0) == expected
    assert bot.offset == 8


def test_버튼을_붙여_보낸다(monkeypatch):
    calls = fake_post(monkeypatch, [])
    Telegram(TOKEN, "1").send("안녕", [[("나갔어!", "left:today")]])
    assert calls[0][1]["reply_markup"] == {
        "inline_keyboard": [[{"text": "나갔어!", "callback_data": "left:today"}]]}


def test_오류에_토큰이_나오지_않는다(monkeypatch):
    def post(*args, **kwargs):
        raise httpx.ConnectError(TOKEN)

    monkeypatch.setattr(telegram.httpx, "post", post)
    with pytest.raises(TelegramError) as error:
        Telegram(TOKEN, "1").send("안녕")
    assert TOKEN not in str(error.value)
