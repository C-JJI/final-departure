"""내 정류장에서 내가 타는 버스들의 도착 정보를 출력한다."""
import os
import sys

import httpx
from dotenv import load_dotenv

URL = "http://ws.bus.go.kr/api/rest/stationinfo/getStationByUid"


def read_setting(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} 값이 없어요. .env 파일을 확인해주세요.")
    return value


def fetch_buses(api_key, ars_id):
    """정류장에 오는 모든 버스의 도착 정보를 가져온다."""
    try:
        res = httpx.get(URL, params={
            "serviceKey": api_key,  # Decoding 키
            "arsId": ars_id,
            "resultType": "json",
        }, timeout=10)
    except httpx.HTTPError as e:
        # 요청 주소에 API 키가 들어 있어서, 오류 종류만 출력한다.
        sys.exit(f"버스 API에 연결하지 못했어요. ({type(e).__name__})")

    # 키가 틀리면 JSON이 아닌 응답이 올 수 있다.
    try:
        data = res.json()
        header = data["msgHeader"]
        code, message = str(header["headerCd"]), header["headerMsg"]
    except (ValueError, KeyError, TypeError):
        body = res.text[:300].replace(api_key, "[API 키]")
        sys.exit(f"예상과 다른 응답이 왔어요. (HTTP {res.status_code})\n{body}")

    if code != "0":
        sys.exit(f"버스 API 오류 {code}: {message}")

    return (data.get("msgBody") or {}).get("itemList") or []


def main():
    load_dotenv()
    api_key = read_setting("BUS_API_KEY")
    ars_id = read_setting("ARS_ID").replace("-", "")
    # "143, 401" -> ["143", "401"]
    routes = [r.strip() for r in read_setting("BUS_ROUTES").split(",") if r.strip()]

    buses = fetch_buses(api_key, ars_id)
    if not buses:
        sys.exit(f"정류장 {ars_id}의 버스 정보가 없어요. ARS_ID를 확인해주세요.")

    names = [bus["rtNm"] for bus in buses]
    missing = [route for route in routes if route not in names]
    if missing:
        print(f"이 정류장에서 찾지 못한 버스: {', '.join(missing)}")
        print(f"있는 버스: {', '.join(names)}")

    my_buses = [bus for bus in buses if bus["rtNm"] in routes]
    if not my_buses:
        sys.exit("출력할 버스가 없어요. BUS_ROUTES를 확인해주세요.")

    for bus in my_buses:
        print(f"{bus['rtNm']}번 ({bus.get('stNm', ars_id)})")
        print("첫 번째:", bus["arrmsg1"])
        print("두 번째:", bus["arrmsg2"])


if __name__ == "__main__":
    main()
