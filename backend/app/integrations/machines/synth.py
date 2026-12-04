"""Deterministic synthetic machine exports in each model's CSV layout (seed data, samples and tests).

profile: "healthy" | "deteriorating" (PPJ falls about 60% over the window, belt and pad alarms creep in) |
"recurring" (alarm E-114 repeats every day)."""

import random
from datetime import datetime, timedelta, timezone

SHIFT_HOURS = 4


def _points(start: datetime, days: int, profile: str, seed: str):
    rng = random.Random(f"{seed}:{profile}")
    n = days * 24 // SHIFT_HOURS
    for i in range(n):
        at = start + timedelta(hours=i * SHIFT_HOURS)
        frac = i / max(n - 1, 1)
        uph = rng.uniform(1900, 2300)
        units = int(uph * SHIFT_HOURS)
        ppj = rng.uniform(3200, 4200)
        alarms = []
        if profile == "deteriorating":
            ppj *= 1 - 0.6 * frac
            if frac > 0.5 and rng.random() < 0.35:
                alarms.append("E-620")
            if frac > 0.7 and rng.random() < 0.3:
                alarms.append("E-114")
        elif profile == "recurring":
            if i % 6 == 2:
                alarms.append("E-114")
            ppj *= 0.85
        if rng.random() < 0.012:
            alarms.append(rng.choice(["E-201", "E-410", "E-512"]))
        jams = max(1, round(units / ppj))
        temp = round(rng.uniform(24.5, 25.5) if profile != "recurring" else rng.uniform(124.5, 126.0), 1)
        yield at, units, uph, jams, alarms, temp


def csv_for(model_key: str, start: datetime, days: int = 30, profile: str = "healthy", seed: str = "x") -> bytes:
    start = start.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    if model_key == "TH-5800":
        lines = ["timestamp,units,uph,jams,alarm_codes,temp_c"]
        for at, units, uph, jams, alarms, temp in _points(start, days, profile, seed):
            lines.append(f"{at.strftime('%Y-%m-%dT%H:%M:%SZ')},{units},{uph:.0f},{jams},{'|'.join(alarms)},{temp}")
    elif model_key == "TH-3200":
        lines = ["date,time,tested,jam_count,alarms"]
        for at, units, _uph, jams, alarms, _temp in _points(start, days, profile, seed):
            lines.append(f"{at.date().isoformat()},{at.strftime('%H:%M')},{units},{jams},{';'.join(alarms)}")
    elif model_key == "TH-9100":
        lines = ["ts_epoch,uph,run_minutes,jams,alarm,soak_temp"]
        for at, units, uph, jams, alarms, temp in _points(start, days, profile, seed):
            uph9 = uph * 4.5
            lines.append(f"{int(at.timestamp())},{uph9:.0f},{SHIFT_HOURS * 60},{round(jams * 4.5)},"
                         f"{alarms[0] if alarms else ''},{temp}")
    else:
        raise ValueError(f"no synthetic layout for {model_key}")
    return ("\n".join(lines) + "\n").encode()
