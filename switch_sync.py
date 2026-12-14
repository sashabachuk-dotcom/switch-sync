import os
import datetime as dt
from zoneinfo import ZoneInfo

import tinytuya
from astral import LocationInfo
from astral.sun import sun

TZ = ZoneInfo("Europe/Kyiv")
LOC = LocationInfo("Rivne", "Ukraine", "Europe/Kyiv", 50.62, 26.25)
SUNSET_DELAY_MIN = 30
OFF_HOUR = 21:30

DEVICE_ID = os.environ["TUYA_DEVICE_ID"]
SWITCH_CODE = os.environ.get("TUYA_SWITCH_CODE", "")  # якщо порожньо, шукаємо автоматично

cloud = tinytuya.Cloud(
    apiRegion=os.environ.get("TUYA_REGION") or "eu",
    apiKey=os.environ["TUYA_API_KEY"],
    apiSecret=os.environ["TUYA_API_SECRET"],
    apiDeviceID=DEVICE_ID,
)


def should_be_on(now: dt.datetime) -> bool:
    sunset = sun(LOC.observer, date=now.date(), tzinfo=TZ)["sunset"]
    on_at = sunset + dt.timedelta(minutes=SUNSET_DELAY_MIN)
    off_at = now.replace(hour=OFF_HOUR, minute=0, second=0, microsecond=0)
    return on_at <= now < off_at


def main() -> None:
    now = dt.datetime.now(TZ)
    want = should_be_on(now)

    resp = cloud.getstatus(DEVICE_ID)
    if not resp.get("success"):
        print(f"[{now:%F %T}] не вдалося отримати статус: {resp}")
        return

    items = resp["result"]
    if SWITCH_CODE:
        sw = next((i for i in items if i["code"] == SWITCH_CODE), None)
    else:
        sw = next((i for i in items if i["code"].startswith("switch")), None)
    if sw is None:
        print(f"[{now:%F %T}] не знайдено код перемикача. Доступні: {items}")
        return

    if sw["value"] == want:
        print(f"[{now:%F %T}] стан уже правильний ({'ON' if want else 'OFF'})")
        return

    result = cloud.sendcommand(
        DEVICE_ID, {"commands": [{"code": sw["code"], "value": want}]}
    )
    print(f"[{now:%F %T}] потрібно {'ON' if want else 'OFF'}, відповідь: {result}")


if __name__ == "__main__":
    main()
