"""PLACEHOLDER parsers for the three seeded handler models. Real export layouts arrive with client input 6; until
then each model has its own invented CSV layout so the per-model registry is exercised. Samples live in `samples/`.

TH-5800 (pick-and-place, tri-temp), one row per shift summary:
    timestamp,units,uph,jams,alarm_codes,temp_c
    2026-11-01T06:00:00Z,8400,2100,3,E-114|E-201,125.2
TH-3200 (gravity, ambient), date and time in separate columns, alarms separated by ';', no temperature:
    date,time,tested,jam_count,alarms
    2026-11-01,06:00,6200,2,E-201;E-410
TH-9100 (turret, high UPH), epoch seconds, units derived from UPH x run minutes, one alarm per row:
    ts_epoch,uph,run_minutes,jams,alarm,soak_temp
    1761976800,9800,240,4,E-620,25.0
"""

from datetime import datetime, timezone

from app.integrations.machines.base import ParseError, finish, need, num, reader, register, row


def _iso(v: str, line: int) -> datetime:
    try:
        return datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ParseError(f"Line {line}: timestamp must look like 2026-11-01T06:00:00Z (got {v!r})")


@register("TH-5800")
def th5800(filename: str, data: bytes) -> list[dict]:
    rows = reader(data)
    need(rows.fieldnames, ["timestamp", "units", "uph", "jams", "alarm_codes", "temp_c"], "TH-5800")
    out = []
    for i, r in enumerate(rows, start=2):
        if not any((v or "").strip() for v in r.values() if isinstance(v, str)):
            continue
        temp = (r.get("temp_c") or "").strip()
        out.append(row(_iso(r["timestamp"], i), num(r["units"], "units", i, int), num(r["uph"], "uph", i),
                       num(r["jams"], "jams", i, int), (r.get("alarm_codes") or "").split("|"),
                       num(temp, "temp_c", i, negative=True) if temp else None, line=i))
    return finish(out, "TH-5800")


@register("TH-3200")
def th3200(filename: str, data: bytes) -> list[dict]:
    rows = reader(data)
    need(rows.fieldnames, ["date", "time", "tested", "jam_count", "alarms"], "TH-3200")
    out = []
    for i, r in enumerate(rows, start=2):
        if not (r.get("date") or "").strip():
            continue
        try:
            at = datetime.fromisoformat(f"{r['date'].strip()}T{(r.get('time') or '00:00').strip()}")
        except ValueError:
            raise ParseError(f"Line {i}: date/time must look like 2026-11-01 and 06:00")
        out.append(row(at, num(r["tested"], "tested", i, int), None, num(r["jam_count"], "jam_count", i, int),
                       (r.get("alarms") or "").split(";"), None, line=i))
    return finish(out, "TH-3200")


@register("TH-9100")
def th9100(filename: str, data: bytes) -> list[dict]:
    rows = reader(data)
    need(rows.fieldnames, ["ts_epoch", "uph", "run_minutes", "jams", "alarm", "soak_temp"], "TH-9100")
    out = []
    for i, r in enumerate(rows, start=2):
        if not (r.get("ts_epoch") or "").strip():
            continue
        epoch = num(r["ts_epoch"], "ts_epoch", i, int, limit=None)
        try:
            at = datetime.fromtimestamp(epoch, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            raise ParseError(f"Line {i}: ts_epoch {epoch} is not a valid time in epoch seconds")
        uph, mins = num(r["uph"], "uph", i), num(r["run_minutes"], "run_minutes", i)
        temp = (r.get("soak_temp") or "").strip()
        out.append(row(at, round(uph * mins / 60), uph, num(r["jams"], "jams", i, int), [r.get("alarm") or ""],
                       num(temp, "soak_temp", i, negative=True) if temp else None, line=i))
    return finish(out, "TH-9100")
