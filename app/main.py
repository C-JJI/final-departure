"""1분마다 버스를 확인해서 언제 나가야 하는지 알린다.

python app/main.py          텔레그램으로 알림
python app/main.py --check  지금 판단을 한 번만 화면에 출력
"""
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from bus_api import BusApiError, fetch_station, to_buses
from config import read_minutes, read_routes, read_setting, read_time
from decide import decide, make_message, should_notify
from telegram import Telegram, TelegramError

SEOUL = ZoneInfo("Asia/Seoul")
CHECK_SECONDS = 60


@dataclass
class Settings:
    api_key: str
    ars_id: str
    routes: list
    arrive_by: datetime
    walk: timedelta
    after_bus: timedelta


def now_in_seoul():
    return datetime.now(SEOUL)


def load_settings(today):
    return Settings(
        api_key=read_setting("BUS_API_KEY"),
        ars_id=read_setting("ARS_ID"),
        routes=read_routes(),
        arrive_by=datetime.combine(today, read_time("ARRIVE_BY"), SEOUL),
        walk=timedelta(minutes=read_minutes("WALK_MIN")),
        after_bus=timedelta(minutes=read_minutes("AFTER_BUS_MIN")),
    )


def fetch_buses(settings, now):
    items = fetch_station(settings.api_key, settings.ars_id)
    buses = to_buses(items, settings.routes, now, until=settings.arrive_by)
    if not buses:
        raise BusApiError("내 버스의 도착 정보가 없어요.")
    return buses


def judge(settings, now, buses):
    return decide(now, settings.arrive_by, buses, settings.walk, settings.after_bus)


def wait_for_press(telegram, button_data, until):
    """다음 확인 시각까지 버튼을 기다린다."""
    while (left := (until - now_in_seoul()).total_seconds()) > 0:
        try:
            if telegram.wait_for_press(button_data, seconds=max(1, int(left))):
                return True
        except TelegramError as e:
            print(e)
            time.sleep(min(5, left))
    return False


def run(settings, telegram):
    # 어제 알림의 버튼을 눌러도 오늘 알림이 꺼지지 않도록 날짜를 넣는다.
    button_data = f"left:{settings.arrive_by:%Y-%m-%d}"
    buses, fetched_at = None, None
    last_sent = {}
    warned = False

    while (now := now_in_seoul()) < settings.arrive_by:
        try:
            buses, fetched_at = fetch_buses(settings, now), now
        except BusApiError as e:
            print(f"{now:%H:%M} {e}")

        try:
            if buses:
                decision = judge(settings, now, buses)
                if should_notify(decision.stage, now, last_sent):
                    text = make_message(decision)
                    if fetched_at != now:
                        text += f"\n⚠️ {fetched_at:%H:%M}에 받은 버스 정보예요"
                    telegram.send(text, button_data)
                    last_sent[decision.stage] = now
                    print(f"{now:%H:%M} {decision.stage} 알림")
            elif not warned:
                telegram.send("⚠️ 버스 정보를 못 가져왔어요. 버스 앱을 확인해주세요", button_data)
                warned = True
        except TelegramError as e:
            print(f"{now:%H:%M} {e}")

        if wait_for_press(telegram, button_data, now + timedelta(seconds=CHECK_SECONDS)):
            print("나갔어! 오늘 알림을 끝냅니다.")
            try:
                telegram.send("오늘 알림 끝! 다녀오세요 👋")
            except TelegramError as e:
                print(e)
            return
    print("도착 목표 시각이 지나서 끝냅니다.")


def main():
    load_dotenv()
    now = now_in_seoul()
    settings = load_settings(now.date())
    if now >= settings.arrive_by:
        sys.exit("오늘 도착 목표 시각(ARRIVE_BY)이 이미 지났어요.")

    if "--check" in sys.argv:
        try:
            print(make_message(judge(settings, now, fetch_buses(settings, now))))
        except BusApiError as e:
            sys.exit(str(e))
        return

    telegram = Telegram(read_setting("TELEGRAM_TOKEN"), read_setting("TELEGRAM_CHAT_ID"))
    start_at = datetime.combine(now.date(), read_time("START_AT"), SEOUL)
    if now < start_at:
        print(f"{start_at:%H:%M}부터 알림을 시작합니다. 이 창을 닫지 마세요.")
        # 노트북이 잠들었다 깨어나도 늦지 않도록 짧게 나눠 기다린다.
        while now_in_seoul() < start_at:
            time.sleep(5)
    run(settings, telegram)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n종료합니다.")
