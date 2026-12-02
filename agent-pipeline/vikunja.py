"""Read Kanban columns that the configured Vikunja MCP server does not expose."""

import json
import os
from pathlib import Path
import subprocess
import tomllib
from urllib.parse import urlsplit


def connection():
    url = os.environ.get("VIKUNJA_URL")
    token = os.environ.get("VIKUNJA_API_TOKEN")
    local = Path(__file__).resolve().parent / ".local/vikunja-token"
    if not token and local.is_file():
        if local.stat().st_mode & 0o077:
            raise ValueError("Local Vikunja token must have mode 600.")
        token = local.read_text().strip()
    if not url or not token:
        config = Path.home() / ".codex/config.toml"
        settings = tomllib.loads(config.read_text())["mcp_servers"]["vikunja"]["env"]
        url = url or settings["VIKUNJA_URL"]
        token = token or settings["VIKUNJA_API_TOKEN"]
    if not url or not token:
        raise ValueError("Set both VIKUNJA_URL and VIKUNJA_API_TOKEN.")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
        raise ValueError("VIKUNJA_URL must be an HTTPS API base URL.")
    return url.rstrip("/"), token


class Vikunja:
    def __init__(self):
        self.url, self.token = connection()

    def get(self, path):
        # curl uses the system trust store. Pass credentials over stdin.
        config = f"url = {json.dumps(self.url + '/' + path)}\n"
        config += f"header = {json.dumps('Authorization: Bearer ' + self.token)}\n"
        result = subprocess.run(
            ["curl", "-q", "-fsS", "--max-time", "25", "-i", "--config", "-"],
            input=config, capture_output=True, text=True, check=False,
        )
        if result.returncode:
            raise RuntimeError(f"Vikunja GET {path}: {result.stderr.strip()}")
        body = result.stdout
        while body.startswith("HTTP/"):
            headers, body = body.split("\n\n", 1)
        pages = next(
            (int(line.split(":", 1)[1]) for line in headers.splitlines()
             if line.lower().startswith("x-pagination-total-pages:")), 1
        )
        return json.loads(body), pages

    def annotate_kanban(self, board):
        project = board["project"]
        view = next((v for v in project.get("views", []) if v["view_kind"] == "kanban"), None)
        if view is None:
            return
        tasks = {t["id"]: t for t in board["tasks"] if not t["done"]}
        if not tasks:
            return
        by_id = {}
        page = 1
        while True:
            path = f"projects/{project['id']}/views/{view['id']}/tasks"
            columns, total = self.get(f"{path}?per_page=100&page={page}")
            for column in columns:
                for task in column.get("tasks") or []:
                    by_id[task["id"]] = {"id": column["id"], "title": column["title"]}
            if page >= total:
                break
            page += 1
        for task_id, bucket in by_id.items():
            if task_id in tasks:
                tasks[task_id]["bucket"] = bucket
