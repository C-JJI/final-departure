"""질문을 하나씩 하면서 설정을 받는다. 텔레그램은 부르지 않고, 보낼 말만 돌려준다."""
import re
from datetime import datetime, time, timedelta

from bus_api import BusApiError
from storage import Settings

DONE = "routes_done"
ROUTE = "route:"


def parse_minutes(text):
    """"10" 또는 "10분" -> 10"""
    found = re.fullmatch(r"(\d{1,3})\s*분?", text)
    return int(found[1]) if found else None


def parse_time(text):
    """"9:00", "09:00", "9시", "9시 30분" -> time. 잘못 적으면 None."""
    found = re.fullmatch(r"(\d{1,2})(?::(\d{2})|시(?:\s*(\d{1,2})분)?)", text)
    if not found:
        return None
    try:
        return time(int(found[1]), int(found[2] or found[3] or 0))
    except ValueError:
        return None


class SetupChat:
    """지금 몇 번째 질문인지 기억한다. 끝나면 result에 설정이 담긴다."""

    def __init__(self, fetch_station):
        self.fetch_station = fetch_station
        self.step = self._stop
        self.candidates = []  # 그 정류장에 오는 버스
        self.chosen = []
        self.result = None

    def start(self):
        return "버스 타는 정류장 번호 5자리를 알려주세요.\n정류장 표지판이나 지도 앱에 있어요."

    def answer(self, text):
        """메시지로 온 답을 처리하고, 봇이 할 말을 돌려준다."""
        return self.step(text.strip())

    def press(self, data):
        """버스 버튼을 처리한다. 완료를 눌러 넘어가면 다음 질문을, 아니면 None을 돌려준다."""
        if self.step != self._routes:
            return None
        if data == DONE:
            if not self.chosen:
                return "버스를 하나 이상 골라주세요."
            self.step = self._walk
            return "정류장까지 걸어서 몇 분 걸려요? (예: 10)"
        route = data.removeprefix(ROUTE)
        if route in self.chosen:
            self.chosen.remove(route)
        elif route in self.candidates:
            self.chosen.append(route)
        return None

    def buttons(self):
        """버스를 고르는 중이면 버튼 목록 [[(글자, 데이터), ...], ...]을 돌려준다."""
        if self.step != self._routes:
            return None
        items = [(f"✅ {r}" if r in self.chosen else r, ROUTE + r) for r in self.candidates]
        return [items[i:i + 3] for i in range(0, len(items), 3)] + [[("완료", DONE)]]

    def _stop(self, text):
        ars_id = text.replace("-", "")
        if not re.fullmatch(r"[0-9]{5}", ars_id):
            return "숫자 5자리로 보내주세요. (예: 12345)"
        try:
            stops = self.fetch_station(ars_id)
        except BusApiError as e:
            return f"{e}\n번호를 확인하고 다시 보내주세요."
        self.ars_id = ars_id
        self.candidates = list(dict.fromkeys(item["rtNm"] for item in stops))
        self.step = self._routes
        name = stops[0].get("stNm") or ars_id
        return f"[{name}] 정류장이네요.\n타는 버스를 모두 고르고 완료를 눌러주세요. 내리는 곳이 같은 버스만 골라주세요."

    def _routes(self, text):
        return "위에 있는 버튼으로 골라주세요."

    def _walk(self, text):
        self.walk_min = parse_minutes(text)
        if self.walk_min is None:
            return "몇 분인지 숫자로 보내주세요. (예: 10)"
        self.step = self._after_bus
        return "버스를 탄 뒤 도착할 때까지 몇 분 걸려요?\n지하철과 걷는 시간도 더해주세요. (예: 45)"

    def _after_bus(self, text):
        self.after_bus_min = parse_minutes(text)
        if self.after_bus_min is None:
            return "몇 분인지 숫자로 보내주세요. (예: 45)"
        self.step = self._arrive_by
        return "몇 시까지 도착해야 해요? (예: 09:00)"

    def _arrive_by(self, text):
        self.arrive_by = parse_time(text)
        if self.arrive_by is None:
            return "24시간제로 보내주세요. (예: 09:00, 18:30)"
        self.step = self._start_at
        return "몇 시부터 알려드릴까요? (예: 07:30)"

    def _start_at(self, text):
        start_at = parse_time(text)
        if start_at is None:
            return "24시간제로 보내주세요. (예: 07:30)"
        # 이 시각이 지나서 시작하면 첫 알림부터 지각이다.
        travel = timedelta(minutes=self.walk_min + self.after_bus_min)
        day = datetime(2000, 1, 1)
        if datetime.combine(day, start_at) + travel >= datetime.combine(day, self.arrive_by):
            minutes = self.walk_min + self.after_bus_min
            return (f"가는 데 {minutes}분이 걸려서 {start_at:%H:%M}에 시작하면 늦어요.\n"
                    "더 이른 시각을 보내주세요. 처음부터 다시 하려면 /set을 보내주세요.")
        self.result = Settings(self.ars_id, self.chosen, self.walk_min, self.after_bus_min,
                               self.arrive_by, start_at)
        return "저장했어요! 👍\n" + describe(self.result)


def describe(s):
    return (f"🚌 {', '.join(s.routes)}\n"
            f"🚶 걷기 {s.walk_min}분, 버스 탄 뒤 {s.after_bus_min}분\n"
            f"⏰ 매일 {s.start_at:%H:%M}부터 알림, {s.arrive_by:%H:%M}까지 도착")
