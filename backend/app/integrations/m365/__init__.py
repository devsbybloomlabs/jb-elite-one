"""Microsoft 365 through Microsoft Graph (COM-01, INT-01, TMS-02, TMS-07).

M365_MODE=mock (default) keeps mail and Teams in Mongo collections so the whole flow runs without a tenant.
M365_MODE=graph uses app-only Graph calls (client credentials). The Graph path is written against the Graph
v1.0 API but is UNPROVEN until it runs on the Bloom M365 developer tenant, then on JB Elite's tenant once
admin consent is granted (client input 4, docs/CLIENT-BLOCKERS.md).
"""

from app.core.settings_store import get_setting


def mode() -> str:
    """mock | graph, read at call time so the Integrations page can switch it without a restart."""
    return "graph" if get_setting("M365_MODE", "mock") == "graph" else "mock"


def __getattr__(name):  # M365_MODE stays readable for older callers
    if name == "M365_MODE":
        return mode()
    raise AttributeError(name)


def mail():
    if mode() == "graph":
        from app.integrations.m365.graph import GraphMail
        return GraphMail()
    from app.integrations.m365.mock import MockMail
    return MockMail()


def teams():
    if mode() == "graph":
        from app.integrations.m365.graph import GraphTeams
        return GraphTeams()
    from app.integrations.m365.mock import MockTeams
    return MockTeams()
