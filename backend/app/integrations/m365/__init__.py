"""Microsoft 365 through Microsoft Graph (COM-01, INT-01, TMS-02, TMS-07).

M365_MODE=mock (default) keeps mail and Teams in Mongo collections so the whole flow runs without a tenant.
M365_MODE=graph uses app-only Graph calls (client credentials). The Graph path is written against the Graph
v1.0 API but is UNPROVEN until it runs on the Bloom M365 developer tenant, then on JB Elite's tenant once
admin consent is granted (client input 4, docs/CLIENT-BLOCKERS.md).
"""

import os

M365_MODE = os.environ.get("M365_MODE", "mock")  # mock | graph


def mail():
    if M365_MODE == "graph":
        from app.integrations.m365.graph import GraphMail
        return GraphMail()
    from app.integrations.m365.mock import MockMail
    return MockMail()


def teams():
    if M365_MODE == "graph":
        from app.integrations.m365.graph import GraphTeams
        return GraphTeams()
    from app.integrations.m365.mock import MockTeams
    return MockTeams()
