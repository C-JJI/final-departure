"""내 정류장에서 내가 타는 버스들의 도착 정보를 가져온다."""
import re
import sys
from datetime import datetime, timedelta

import httpx
from dotenv import load_dotenv

from config import read_routes, read_setting
from decide import Bus

URL = "http://ws.bus.go.kr/api/rest/stationinfo/getStationByUid"

GUESS_MARGIN = timedelta(minutes=3)
DEFAULT_INTERVAL = 15  # API가 배차간격을 주지 않을 때 쓰는 값(분)


class BusApiError(Exception):
    pass


def fetch_station(api_key, ars_id):
    """정류장에 오는 모든 버스의 도착 정보를 가져온다."""
    try:
        res = httpx.get(URL, params={
            "serviceKey": api_key,  # Decoding 키
            "arsId": ars_id.replace("-", ""),
            "resultType": "json",
        }, timeout=10)
    except httpx.HTTPError as e:
        # 요청 주소에 API 키가 들어 있어서, 오류 종류만 남긴다.
        raise BusApiError(f"버스 API에 연결하지 못했어요. ({type(e).__name__})") from None

    # 키가 틀리면 JSON이 아닌 응답이 올 수 있다.
    try:
        data = res.json()
        header = data["msgHeader"]
        code, message = str(header["headerCd"]), header["headerMsg"]
    except (ValueError, KeyError, TypeError):
        body = res.text[:300].replace(api_key, "[API 키]")
        raise BusApiError(f"예상과 다른 응답이 왔어요. (HTTP {res.status_code})\n{body}") from None

    if code != "0":
        raise BusApiError(f"버스 API 오류 {code}: {message}")

    items = (data.get("msgBody") or {}).get("itemList") or []
    if not items:
        raise BusApiError("정류장의 버스 정보가 없어요. ARS_ID를 확인해주세요.")
    return items


def parse_wait(message):
    """"3분12초후[2번째 전]" 같은 문구를 남은 시간으로 바꾼다. 시간이 없으면 None."""
    if message.startswith("곧 도착"):
        return timedelta(0)
    found = re.match(r"(?:(\d+)분)?(?:(\d+)초)?후", message)
    if not found or not any(found.groups()):
        return None  # 운행종료, 출발대기 등
    return timedelta(minutes=int(found[1] or 0), seconds=int(found[2] or 0))


def read_interval(item):
    value = str(item.get("term") or "").strip()
    return int(value) if value.isdecimal() and int(value) > 0 else DEFAULT_INTERVAL


def to_buses(items, routes, now, until):
    """실시간 도착 정보와, 그 뒤 until까지 배차간격으로 추정한 버스를 만든다."""
    buses = []
    for item in items:
        if item["rtNm"] not in routes:
            continue
        messages = [item["arrmsg1"], item["arrmsg2"]]
        waits = [w for w in map(parse_wait, messages) if w is not None]
        times = [now + w for w in waits]
        buses += [Bus(item["rtNm"], t) for t in times]

        # 운행이 끝나가면 다음 버스가 없으므로 추정하지 않는다.
        if not times or any("운행종료" in m for m in messages):
            continue
        interval = timedelta(minutes=read_interval(item))
        guess = max(times) + interval
        while guess <= until:
            buses.append(Bus(item["rtNm"], guess, GUESS_MARGIN))
            guess += interval
    return buses


def main():
    load_dotenv()
    routes = read_routes()
    try:
        items = fetch_station(read_setting("BUS_API_KEY"), read_setting("ARS_ID"))
    except BusApiError as e:
        sys.exit(str(e))

    names = [item["rtNm"] for item in items]
    missing = [route for route in routes if route not in names]
    if missing:
        print(f"이 정류장에서 찾지 못한 버스: {', '.join(missing)}")
        print(f"있는 버스: {', '.join(names)}")

    print(f"{datetime.now():%H:%M} 기준")
    for item in items:
        if item["rtNm"] in routes:
            print(f"{item['rtNm']}번 (배차간격: {item.get('term') or '정보 없음'}분)")
            print("첫 번째:", item["arrmsg1"])
            print("두 번째:", item["arrmsg2"])


if __name__ == "__main__":
    main()
