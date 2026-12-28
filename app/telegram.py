"""텔레그램으로 알림을 보내고 "나갔어!" 버튼을 확인한다."""
import sys

import httpx
from dotenv import load_dotenv

from config import read_setting


class TelegramError(Exception):
    pass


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

    def send(self, text, button_data=None):
        params = {"chat_id": self.chat_id, "text": text}
        if button_data:
            button = {"text": "나갔어!", "callback_data": button_data}
            params["reply_markup"] = {"inline_keyboard": [[button]]}
        self._call("sendMessage", **params)

    def get_updates(self, wait=0):
        updates = self._call("getUpdates", wait=wait, offset=self.offset, timeout=wait)
        if updates:
            self.offset = updates[-1]["update_id"] + 1
        return updates

    def wait_for_press(self, button_data, seconds):
        """최대 seconds초 동안 기다리고, 내가 그 버튼을 눌렀으면 True를 돌려준다."""
        pressed = False
        for update in self.get_updates(wait=seconds):
            query = update.get("callback_query")
            if not query or str(query["message"]["chat"]["id"]) != self.chat_id:
                continue
            if query.get("data") == button_data:
                pressed = True
            try:
                self._call("answerCallbackQuery", callback_query_id=query["id"])
            except TelegramError:
                pass  # 버튼의 로딩 표시만 남을 뿐, 눌렀다는 사실은 그대로다.
        return pressed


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
