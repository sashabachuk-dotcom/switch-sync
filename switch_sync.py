"""Приводить стан розумних вимикачів Tuya до потрібного за розкладом:
увімкнено від (захід сонця + 10 хв) до 21:30, решту часу вимкнено.
Працює з одним або кількома пристроями (ID через кому в TUYA_DEVICE_ID).
Запускається періодично, тому після відключень світла сам "наздоганяє" стан.
Якщо Tuya відхиляє запити (наприклад, закінчилась підписка IoT Core),
запуск завершується з помилкою, і GitHub надсилає лист."""
import os
import sys
import datetime as dt
from zoneinfo import ZoneInfo

import tinytuya
from astral import LocationInfo
from astral.sun import sun

TZ = ZoneInfo("Europe/Kyiv")
LOC = LocationInfo("Rivne", "Ukraine", "Europe/Kyiv", 50.62, 26.25)
SUNSET_DELAY_MIN = 25
OFF_HOUR = 21
OFF_MINUTE = 30

DEVICE_IDS = [d.strip() for d in os.environ["TUYA_DEVICE_ID"].split(",") if d.strip()]
SWITCH_CODE = os.environ.get("TUYA_SWITCH_CODE", "")  # якщо порожньо, шукаємо автоматично

cloud = tinytuya.Cloud(
    apiRegion=os.environ.get("TUYA_REGION") or "eu",
    apiKey=os.environ["TUYA_API_KEY"],
    apiSecret=os.environ["TUYA_API_SECRET"],
    apiDeviceID=DEVICE_IDS[0],
)


def should_be_on(now: dt.datetime) -> bool:
    sunset = sun(LOC.observer, date=now.date(), tzinfo=TZ)["sunset"]
    on_at = sunset + dt.timedelta(minutes=SUNSET_DELAY_MIN)
    off_at = now.replace(hour=OFF_HOUR, minute=OFF_MINUTE, second=0, microsecond=0)
    return on_at <= now < off_at


def sync_device(device_id: str, now: dt.datetime, want: bool) -> bool:
    """Повертає False, якщо Tuya відхилила запит (проблема з доступом до API)."""
    tag = f"[{now:%F %T}] {device_id[-6:]}"
    resp = cloud.getstatus(device_id)
    if not resp.get("success"):
        print(f"{tag}: ПОМИЛКА API: {resp}")
        if resp.get("code") == 28841002:
            print(f"{tag}: закінчилась підписка IoT Core. Продовжте її на iot.tuya.com "
                  "(Cloud > Cloud Services > IoT Core > Extend Trial Period)")
        return False

    items = resp["result"]
    if SWITCH_CODE:
        sw = next((i for i in items if i["code"] == SWITCH_CODE), None)
    else:
        sw = next((i for i in items if i["code"].startswith("switch")), None)
    if sw is None:
        print(f"{tag}: не знайдено код перемикача. Доступні: {items}")
        return False

    if sw["value"] == want:
        print(f"{tag}: стан уже правильний ({'ON' if want else 'OFF'})")
        return True

    result = cloud.sendcommand(
        device_id, {"commands": [{"code": sw["code"], "value": want}]}
    )
    print(f"{tag}: потрібно {'ON' if want else 'OFF'}, відповідь: {result}")
    return True


def main() -> None:
    now = dt.datetime.now(TZ)
    want = should_be_on(now)
    all_ok = True
    for device_id in DEVICE_IDS:
        try:
            all_ok = sync_device(device_id, now, want) and all_ok
        except Exception as exc:  # тимчасовий збій мережі не вважаємо аварією
            print(f"[{now:%F %T}] {device_id[-6:]}: збій: {exc}")
    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
