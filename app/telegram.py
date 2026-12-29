"""텔레그램으로 메시지를 보내고, 내가 보낸 메시지와 누른 버튼을 받는다."""
import sys
from dataclasses import dataclass

import httpx
from dotenv import load_dotenv

from config import read_setting


class TelegramError(Exception):
    pass


@dataclass
class Text:
    text: str


@dataclass
class Press:
    data: str
    message_id: int


class Telegram:
    def __init__(self, token, chat_id=None):
        self.token = token
        self.chat_id = str(chat_id)
        self.offset = 0

    def _call(self, method, wait=0, **params):
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        try:
            data = httpx.post(url, json=params, timeout=wait + 10).json()
        except (httpx.HTTPError, ValueError) as e:
            # 요청 주소에 토큰이 들어 있어서, 오류 종류만 남긴다.
            raise TelegramError(f"텔레그램에 연결하지 못했어요. ({type(e).__name__})") from None
        if not data.get("ok"):
            raise TelegramError(f"텔레그램 오류: {data.get('description')}")
        return data["result"]

    def send(self, text, buttons=None):
        """buttons는 [[(글자, 데이터), ...], ...] 모양이다."""
        params = {"chat_id": self.chat_id, "text": text}
        if buttons:
            params["reply_markup"] = to_keyboard(buttons)
        self._call("sendMessage", **params)

    def edit_buttons(self, message_id, buttons):
        self._call("editMessageReplyMarkup", chat_id=self.chat_id, message_id=message_id,
                   reply_markup=to_keyboard(buttons))

    def get_updates(self, wait=0):
        updates = self._call("getUpdates", wait=wait, offset=self.offset, timeout=wait)
        if updates:
            self.offset = updates[-1]["update_id"] + 1
        return updates

    def wait_events(self, seconds):
        """최대 seconds초 동안 기다리고, 내가 보낸 메시지와 누른 버튼을 돌려준다."""
        events = []
        for update in self.get_updates(wait=seconds):
            query = update.get("callback_query")
            message = query.get("message") if query else update.get("message")
            if not message or str(message["chat"]["id"]) != self.chat_id:
                continue
            if query:
                events.append(Press(query.get("data", ""), message["message_id"]))
                self._answer(query["id"])
            elif "text" in message:
                events.append(Text(message["text"]))
        return events

    def _answer(self, query_id):
        try:
            self._call("answerCallbackQuery", callback_query_id=query_id)
        except TelegramError:
            pass  # 버튼의 로딩 표시만 남을 뿐, 눌렀다는 사실은 그대로다.


def to_keyboard(buttons):
    return {"inline_keyboard": [
        [{"text": text, "callback_data": data} for text, data in row] for row in buttons]}


def main():
    """봇에게 메시지를 보낸 사람의 TELEGRAM_CHAT_ID를 출력한다."""
    load_dotenv()
    try:
        updates = Telegram(read_setting("TELEGRAM_TOKEN")).get_updates()
    except TelegramError as e:
        sys.exit(str(e))
    chat_ids = {u["message"]["chat"]["id"] for u in updates if "message" in u}
    if not chat_ids:
        sys.exit("받은 메시지가 없어요. 텔레그램에서 봇에게 아무 말이나 보내고 다시 실행해주세요.")
    for chat_id in chat_ids:
        print(f"TELEGRAM_CHAT_ID={chat_id}")


if __name__ == "__main__":
    main()
