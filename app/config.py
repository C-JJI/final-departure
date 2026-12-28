"""환경 변수(.env)에서 설정을 읽는다."""
import os
import sys
from datetime import time


def read_setting(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} 값이 없어요. .env 파일을 확인해주세요.")
    return value


def read_minutes(name):
    value = read_setting(name)
    if not value.isdecimal():
        sys.exit(f"{name}에는 분을 숫자로만 적어주세요. (예: 10)")
    return int(value)


def read_time(name):
    value = read_setting(name)
    try:
        hour, minute = value.split(":")
        return time(int(hour), int(minute))
    except ValueError:
        sys.exit(f"{name}에는 시각을 24시간제로 적어주세요. (예: 08:30)")


def read_routes():
    """"143, 401" -> ["143", "401"]"""
    return [r.strip() for r in read_setting("BUS_ROUTES").split(",") if r.strip()]
