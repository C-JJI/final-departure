"""지금 나가면 어떻게 되는지 판단한다. API와 텔레그램은 부르지 않는다."""
from dataclasses import dataclass
from datetime import datetime, timedelta

RELAXED = "여유"
SOON = "슬슬"
LAST_CALL = "찐막"
LATE = "늦음"

RELAXED_FROM = timedelta(minutes=20)
LAST_CALL_FROM = timedelta(minutes=3)

# 같은 단계의 알림을 다시 보내는 간격(분). None이면 한 번만 보낸다.
REPEAT_MINUTES = {RELAXED: None, SOON: 5, LAST_CALL: 1, LATE: None}


@dataclass
class Bus:
    route: str
    arrives_at: datetime
    # 배차간격으로 추정한 버스는 이만큼 빠르거나 늦을 수 있다고 본다.
    margin: timedelta = timedelta(0)


@dataclass
class Decision:
    stage: str
    bus: Bus = None                # 지금 나가면 타는 버스
    early: timedelta = None        # 지금 나가면 얼마나 일찍 도착하는지
    leave_within: timedelta = None  # 마지막 출발 시각까지 남은 시간


def decide(now, arrive_by, buses, walk, after_bus):
    # 걷는 시간을 넉넉히 잡으므로, 딱 맞게 오는 버스도 탈 수 있다고 본다.
    can_ride = [b for b in buses if b.arrives_at - b.margin >= now + walk]
    on_time = [b for b in can_ride if b.arrives_at + b.margin + after_bus <= arrive_by]
    if not on_time:
        return Decision(LATE)

    bus = min(on_time, key=lambda b: b.arrives_at + b.margin)
    early = arrive_by - (bus.arrives_at + bus.margin + after_bus)
    leave_within = max(b.arrives_at - b.margin for b in on_time) - walk - now

    # 배차간격이 길면 지금은 여유여도 다음 버스는 지각일 수 있어서, 찐막을 먼저 본다.
    if leave_within <= LAST_CALL_FROM:
        stage = LAST_CALL
    elif early >= RELAXED_FROM:
        stage = RELAXED
    else:
        stage = SOON
    return Decision(stage, bus, early, leave_within)


def should_notify(stage, now, last_sent):
    """last_sent는 단계별로 마지막에 알린 시각이다."""
    if stage not in last_sent:
        return True
    repeat = REPEAT_MINUTES[stage]
    if repeat is None:
        return False
    # 1분마다 확인할 때 몇 초 모자라서 건너뛰지 않도록 분 단위로 반올림한다.
    return round((now - last_sent[stage]).total_seconds() / 60) >= repeat


def make_message(decision):
    if decision.stage == LATE:
        return "버스로는 어려워요. 택시도 확인해봐요"

    early = int(decision.early.total_seconds() // 60)
    arrival = f"{early}분 일찍 도착" if early else "딱 맞게 도착"
    if decision.stage == RELAXED:
        text = f"🟢 지금 나가면 {arrival}, 아주 여유!"
    elif decision.stage == SOON:
        text = f"🟡 나갔나요? 지금 나가면 {arrival}"
    else:
        left = int(decision.leave_within.total_seconds() // 60)
        text = f"🔴 {left}분 안에 안 나가면 지각!" if left else "🔴 지금 바로 안 나가면 지각!"

    bus = decision.bus
    guess = " (추정)" if bus.margin else ""
    return f"{text}\n🚌 {bus.route} {bus.arrives_at:%H:%M} 도착 예정{guess}"
