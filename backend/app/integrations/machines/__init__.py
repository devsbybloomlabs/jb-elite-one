"""Machine data parsers (MAI-01, INT-08): one parser per handler model, picked from the machine's model.

    parse(model, filename, data) -> [{at, units, uph, jams, alarms, ppj, temp_c}]

Unknown models raise `UnsupportedModel` (the API answers 422 naming the supported models). Column layouts are
PLACEHOLDER until JB Elite sends real machine exports (client input 6); see each parser's docstring."""

from app.integrations.machines.base import ALARMS, ParseError, UnsupportedModel, model_key, supported
from app.integrations.machines import th_series  # noqa: F401  registers the TH parsers

__all__ = ["ALARMS", "ParseError", "UnsupportedModel", "model_key", "parse", "supported"]


def parse(model: str | None, filename: str, data: bytes) -> list[dict]:
    from app.integrations.machines.base import PARSERS
    key = model_key(model)
    if key not in PARSERS:
        raise UnsupportedModel(model, supported())
    return PARSERS[key](filename, data)
