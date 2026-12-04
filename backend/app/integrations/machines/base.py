"""Shared pieces for the machine data parsers: registry, row shape, model keys and the alarm catalogue.

The alarm catalogue is PLACEHOLDER (codes and meanings invented for the demo) until the handler manuals and real
exports arrive. Each code carries a likely cause, a remote fix and whether a site visit is usually needed; the
diagnosis facts block copies these so the model (and the mock) never invent them."""

import csv
import io
import re
from datetime import datetime, timezone

PARSERS: dict = {}
MODEL_RX = re.compile(r"\b([A-Z]{2}-\d{4})\b")

ALARMS = {  # code -> meaning, likely cause, remote fix, corrective action, onsite usually needed, related wear part
    "E-114": {"meaning": "Pick head vacuum low", "cause": "Worn vacuum pick-up pads or a leaking suction cup",
              "remote_fix": "Run the vacuum leak test from the service menu and raise the vacuum threshold by 5 kPa",
              "corrective": "Replace the vacuum pads and suction cups on the pick head", "onsite": False,
              "part": "SPR-VAC-PAD"},
    "E-201": {"meaning": "Jam at input track", "cause": "Dirty or misaligned jam sensor on the input track",
              "remote_fix": "Clean the input track sensor window and re-teach the jam sensor level",
              "corrective": "Replace the optical jam sensor", "onsite": False, "part": "SPR-SENS-OPT"},
    "E-305": {"meaning": "Thermal plate overshoot", "cause": "Heater element ageing or a drifting thermocouple",
              "remote_fix": "Lower the PID gain one step and run a soak calibration",
              "corrective": "Replace the thermal plate heater", "onsite": True, "part": "SPR-HEATER"},
    "E-410": {"meaning": "Tester handshake timeout", "cause": "Loose GPIB cable or tester interface settings",
              "remote_fix": "Increase the handshake timeout to 500 ms and reseat the interface cable",
              "corrective": "Replace the tester interface cable", "onsite": False, "part": None},
    "E-512": {"meaning": "Vision alignment offset", "cause": "Camera calibration drift",
              "remote_fix": "Run the vision auto-calibration with the golden unit",
              "corrective": "Recalibrate the vision camera on site", "onsite": False, "part": None},
    "E-620": {"meaning": "Drive belt slip on input shuttle", "cause": "Stretched or worn drive belt",
              "remote_fix": "Reduce shuttle speed to 80% until the belt is replaced",
              "corrective": "Replace the TH series drive belt", "onsite": True, "part": "SPR-BELT-TH"},
    "E-733": {"meaning": "Contact resistance high", "cause": "Worn pogo pins in the contactor",
              "remote_fix": "Run the contactor clean cycle and check contact resistance per site",
              "corrective": "Replace the pogo pins", "onsite": True, "part": "PIN-POGO-38"},
}


class ParseError(ValueError):
    pass


class UnsupportedModel(ValueError):
    def __init__(self, model, models):
        self.model, self.models = model, models
        super().__init__(f"No data parser for model {model or 'unknown'}. Supported models: {', '.join(models)}")


def register(key: str):
    def wrap(fn):
        PARSERS[key] = fn
        return fn
    return wrap


def supported() -> list[str]:
    return sorted(PARSERS)


def model_key(model: str | None) -> str | None:
    """'Test handler TH-5800' -> 'TH-5800'."""
    m = MODEL_RX.search((model or "").upper())
    return m.group(1) if m else None


def reader(data: bytes) -> csv.DictReader:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ParseError("The file is not a text (CSV) export")
    rows = csv.DictReader(io.StringIO(text))
    rows.fieldnames = [(f or "").strip().lower() for f in (rows.fieldnames or [])]
    return rows


def need(fields: list[str], cols: list[str], model: str):
    missing = [c for c in cols if c not in fields]
    if missing:
        raise ParseError(f"{model} export is missing column(s): {', '.join(missing)}. Expected: {', '.join(cols)}")


def num(v, field: str, line: int, kind=float):
    try:
        return kind(str(v).strip() or 0)
    except ValueError:
        raise ParseError(f"Line {line}: {field} must be a number (got {v!r})")


def utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def row(at: datetime, units: int, uph: float | None, jams: int, alarms: list[str], temp_c: float | None) -> dict:
    alarms = [a.strip().upper() for a in alarms if a and a.strip()]
    return {"at": utc(at), "units": int(units), "uph": round(uph, 1) if uph is not None else None, "jams": int(jams),
            "alarms": alarms, "ppj": round(units / jams, 1) if jams else None,
            "temp_c": round(temp_c, 1) if temp_c is not None else None}


def finish(rows: list[dict], model: str) -> list[dict]:
    if not rows:
        raise ParseError(f"No data rows found in the {model} export")
    return sorted(rows, key=lambda r: r["at"])
