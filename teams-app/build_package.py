#!/usr/bin/env python3
"""Zip the Teams app package for JB Elite One (P26D).

    python teams-app/build_package.py --host one.yourcompany.com --bot-id <bot app id> --client-id <entra app id>

--host      public host of JB Elite One (no https://)            env TEAMS_APP_HOST
--bot-id    the bot's application (client) id                     env TEAMS_BOT_ID
--client-id the Entra app registration used for tab sign-in       env GRAPH_CLIENT_ID (default: the bot id)
--app-id    the Teams app's own id (a GUID; default: the bot id)  env TEAMS_APP_ID
--version   package version (default 1.0.0)

Writes teams-app/dist/jb-elite-one-teams.zip with manifest.json, color.png (192x192) and outline.png (32x32).
Upload it in the Teams admin center (Teams apps, Manage apps, Upload new app). Standard library only."""

import argparse
import json
import os
import re
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GUID = re.compile(r"^[0-9a-fA-F]{8}-([0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}$")


def build(host: str, bot_id: str, client_id: str, app_id: str, version: str, out: Path) -> Path:
    host = host.replace("https://", "").rstrip("/")
    if not host or "/" in host or " " in host:
        sys.exit("--host must be a bare host name like one.yourcompany.com")
    for name, v in (("--bot-id", bot_id), ("--client-id", client_id), ("--app-id", app_id)):
        if not GUID.match(v):
            sys.exit(f"{name} must be a GUID (got {v!r})")
    text = (HERE / "manifest.template.json").read_text()
    for k, v in {"HOST": host, "BOT_ID": bot_id, "CLIENT_ID": client_id, "APP_ID": app_id, "VERSION": version}.items():
        text = text.replace("{{" + k + "}}", v)
    manifest = json.loads(text)  # valid JSON or we stop here
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, indent=2))
        z.write(HERE / "color.png", "color.png")
        z.write(HERE / "outline.png", "outline.png")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default=os.environ.get("TEAMS_APP_HOST", ""))
    p.add_argument("--bot-id", default=os.environ.get("TEAMS_BOT_ID", ""))
    p.add_argument("--client-id", default=os.environ.get("GRAPH_CLIENT_ID", ""))
    p.add_argument("--app-id", default=os.environ.get("TEAMS_APP_ID", ""))
    p.add_argument("--version", default="1.0.0")
    p.add_argument("--out", default=str(HERE / "dist" / "jb-elite-one-teams.zip"))
    a = p.parse_args()
    bot = a.bot_id
    path = build(a.host, bot, a.client_id or bot, a.app_id or bot, a.version, Path(a.out))
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
