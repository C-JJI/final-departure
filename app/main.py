"""텔레그램으로 설정을 받고, 매일 정해진 시각부터 언제 나가야 하는지 알린다.

python app/main.py          봇 켜기 (끄려면 Ctrl + C)
python app/main.py --check  지금 판단을 한 번만 화면에 출력
"""
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from bus_api import BusApiError, fetch_station, to_buses
from config import read_setting
from decide import decide, make_message, should_notify
from setup_chat import SetupChat, describe
from storage import Storage
from telegram import Press, Telegram, TelegramError

SEOUL = ZoneInfo("Asia/Seoul")
CHECK_EVERY = timedelta(minutes=1)
LONGEST_WAIT = 30  # 텔레그램 답을 한 번에 기다리는 최대 시간(초)


def now_in_seoul():
    return datetime.now(SEOUL)


def on_day(now, at):
    return datetime.combine(now.date(), at, SEOUL)


def fetch_buses(api_key, settings, now):
    items = fetch_station(api_key, settings.ars_id)
    buses = to_buses(items, settings.routes, now, until=on_day(now, settings.arrive_by))
    if not buses:
        raise BusApiError("내 버스의 도착 정보가 없어요.")
    return buses


def judge(settings, now, buses):
    return decide(now, on_day(now, settings.arrive_by), buses,
                  timedelta(minutes=settings.walk_min), timedelta(minutes=settings.after_bus_min))


class Bot:
    def __init__(self, api_key, storage, telegram):
        self.api_key = api_key
        self.storage = storage
        self.telegram = telegram
        self.settings = storage.load()
        self.setup = None
        self.day = None
        self.start_day(None)

    def start_day(self, day):
        """알림 기록을 비운다. 날짜나 설정이 바뀌면 부른다."""
        self.day = day
        self.buses, self.fetched_at = None, None
        self.last_sent = {}
        self.warned = False
        self.next_check = None

    def run(self):
        self.telegram.send(self.greeting())
        while True:
            self.step()

    def step(self):
        """버스를 확인할 때가 됐으면 확인하고, 다음 확인 때까지 텔레그램 답을 기다린다."""
        now = now_in_seoul()
        if self.day != now.date():
            self.start_day(now.date())
        try:
            if self.is_alert_time(now) and (not self.next_check or now >= self.next_check):
                self.next_check = now + CHECK_EVERY
                self.check(now)
            for event in self.telegram.wait_events(self.seconds_to_wait()):
                self.handle(event)
        except TelegramError as e:
            print(f"{now:%H:%M} {e}")
            time.sleep(5)

    def is_alert_time(self, now):
        s = self.settings
        return (s is not None and s.start_at <= now.time() < s.arrive_by
                and not self.storage.has_left(now.date()))

    def seconds_to_wait(self):
        now = now_in_seoul()
        if self.is_alert_time(now):
            until = self.next_check or now
        elif self.settings and now < on_day(now, self.settings.start_at):
            until = on_day(now, self.settings.start_at)
        else:
            return LONGEST_WAIT
        return min(LONGEST_WAIT, max(1, int((until - now).total_seconds())))

    def check(self, now):
        try:
            self.buses = fetch_buses(self.api_key, self.settings, now)
            self.fetched_at = now
        except BusApiError as e:
            print(f"{now:%H:%M} {e}")

        # 어제 알림의 버튼을 눌러도 오늘 알림이 꺼지지 않도록 날짜를 넣는다.
        button = [[("나갔어!", f"left:{now.date()}")]]
        if not self.buses:
            if not self.warned:
                self.telegram.send("⚠️ 버스 정보를 못 가져왔어요. 버스 앱을 확인해주세요", button)
                self.warned = True
            return

        decision = judge(self.settings, now, self.buses)
        print(f"{now:%H:%M} {decision.stage}")
        if should_notify(decision.stage, now, self.last_sent):
            text = make_message(decision)
            if self.fetched_at != now:
                text += f"\n⚠️ {self.fetched_at:%H:%M}에 받은 버스 정보예요"
            self.telegram.send(text, button)
            self.last_sent[decision.stage] = now

    def handle(self, event):
        if isinstance(event, Press):
            self.handle_press(event)
        elif event.text.strip() == "/set":
            self.setup = SetupChat(lambda ars_id: fetch_station(self.api_key, ars_id))
            self.telegram.send(self.setup.start())
        elif self.setup:
            self.telegram.send(self.setup.answer(event.text), self.setup.buttons())
            if self.setup.result:
                self.finish_setup()
        else:
            self.telegram.send(self.greeting())

    def handle_press(self, press):
        today = now_in_seoul().date()
        if press.data == f"left:{today}":
            if not self.storage.has_left(today):
                self.storage.mark_left(today)
                self.telegram.send("오늘 알림 끝! 다녀오세요 👋")
        elif self.setup and self.setup.buttons():
            before = self.setup.buttons()
            reply = self.setup.press(press.data)
            if reply:
                self.telegram.send(reply)
            elif self.setup.buttons() != before:
                self.telegram.edit_buttons(press.message_id, self.setup.buttons())

    def finish_setup(self):
        self.settings = self.setup.result
        self.storage.save(self.settings)
        self.setup = None
        self.start_day(now_in_seoul().date())

    def greeting(self):
        if not self.settings:
            return "안녕하세요! 언제 나가야 하는지 알려드릴게요.\n/set을 보내서 설정을 시작해주세요."
        return f"지금 설정이에요.\n{describe(self.settings)}\n\n바꾸려면 /set을 보내주세요."


def print_check(api_key, settings):
    now = now_in_seoul()
    if not settings:
        sys.exit("설정이 없어요. 봇을 켜고 텔레그램에서 /set을 보내주세요.")
    if now >= on_day(now, settings.arrive_by):
        sys.exit("오늘 도착 목표 시각이 이미 지났어요.")
    try:
        print(make_message(judge(settings, now, fetch_buses(api_key, settings, now))))
    except BusApiError as e:
        sys.exit(str(e))


def main():
    load_dotenv()
    api_key = read_setting("BUS_API_KEY")
    storage = Storage()
    if "--check" in sys.argv:
        print_check(api_key, storage.load())
        return

    telegram = Telegram(read_setting("TELEGRAM_TOKEN"), read_setting("TELEGRAM_CHAT_ID"))
    print("봇을 켰어요. 텔레그램을 확인해주세요. 이 창을 닫으면 알림이 멈춰요.")
    try:
        Bot(api_key, storage, telegram).run()
    except TelegramError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{now_in_seoul():%H:%M} 봇을 껐어요.")
