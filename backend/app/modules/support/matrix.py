"""TMS-06 Automation Matrix for the Teams agent, enforced here in the backend (never by the prompt).

auto            the AI runs the action and replies with the verified result
confirm         the AI asks the client to confirm (yes/no) before running it
staff_approval  a named staff member approves first (AI review queue), then it runs and the client is told
refuse          the AI declines and hands the conversation to a person
Unknown tools are refused.
"""

from app.rules import get, validator

MODES = ("auto", "confirm", "staff_approval", "refuse")
DEFAULT_SUPPORT_MATRIX = {
    "order_status": {"mode": "auto", "label": "Order and delivery status"},
    "quote_status": {"mode": "auto", "label": "Quotation status"},
    "create_ticket": {"mode": "confirm", "label": "Open a service ticket"},
    "technical_query": {"mode": "auto", "label": "Answer technical questions about the client's equipment"},
    "request_reschedule": {"mode": "staff_approval", "label": "Reschedule a delivery or visit"},
    "cancel_order": {"mode": "refuse", "label": "Cancel an order"},
}


@validator("support_matrix")
def _validate(value):
    if not isinstance(value, dict):
        raise ValueError("support_matrix must be an object")
    for tool, cfg in value.items():
        if tool not in DEFAULT_SUPPORT_MATRIX:
            raise ValueError(f"Unknown action {tool}")
        if cfg.get("mode") not in MODES:
            raise ValueError(f"{tool}: mode must be one of {MODES}")


async def mode_for(tool: str | None) -> str:
    if not tool or tool not in DEFAULT_SUPPORT_MATRIX:
        return "refuse"
    matrix = await get("support_matrix", DEFAULT_SUPPORT_MATRIX) or {}
    return (matrix.get(tool) or DEFAULT_SUPPORT_MATRIX[tool])["mode"]
