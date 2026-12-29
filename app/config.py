"""환경 변수(.env)에서 비밀 값을 읽는다."""
import os
import sys


def read_setting(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} 값이 없어요. .env 파일을 확인해주세요.")
    return value
