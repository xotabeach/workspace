"""Connect CrimeaTrip to a local checkout of the shared Studio Console."""

import argparse
import asyncio
from datetime import datetime, timezone
from http import HTTPStatus
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

from vikunja import Vikunja
from vikunja_mcp import boards as fetch_boards


ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / ".local"
STATE = LOCAL / "tracker.json"
STATES = ("working", "idle", "verifying", "awaiting_review", "error", "offline")
BUCKETS = {
    "в работе": "in_progress", "на ревью": "review", "на проверке": "qa",
    "готово": "done", "к работе": "ready", "заблокировано": "blocked",
    "отменено": "cancelled", "на доработке": "changes_requested",
    "to-do": "backlog", "doing": "in_progress", "done": "done",
    "⏰ agreement": "review",
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as out:
        temp = Path(out.name)
        try:
            json.dump(data, out, ensure_ascii=False, indent=2)
            out.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def refresh(args):
    while True:
        try:
            fetch_snapshot(args.kanban)
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            if not args.every:
                raise
            print(f"Снимок Vikunja не обновился: {error}", flush=True)
        if not args.every:
            return
        time.sleep(args.every)


def fetch_snapshot(kanban):
    boards = asyncio.run(fetch_boards())
    ids = [task["id"] for board in boards for task in board["tasks"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate tasks across tracker pages. Retry the refresh.")
    if kanban:
        client = Vikunja()
        for board in boards:
            client.annotate_kanban(board)
    write_json(STATE, {"fetchedAt": now(), "boards": boards})
    print(f"Vikunja: {len(boards)} досок, {len(ids)} задач.", flush=True)


def task_rows(boards):
    keys = {}
    for board in boards:
        project = board["project"]
        prefix = (project.get("identifier") or project["title"]).upper()
        for task in board["tasks"]:
            keys[task["id"]] = f"{prefix}-{task['index']}" if task.get("index") else f"TASK-{task['id']}"
    for board in boards:
        for task in board["tasks"]:
            related = task.get("related_tasks") or {}
            dependency_ids = [item["id"] for item in related.get("blockedby") or []]
            bucket = task.get("bucket") or {}
            bucket_title = " ".join(bucket.get("title", "").casefold().split())
            status = "done" if task["done"] else BUCKETS.get(bucket_title, "backlog")
            owners = [u.get("name") or u["username"] for u in (task.get("assignees") or [])]
            yield {
                "id": keys[task["id"]], "title": task["title"], "status": status,
                "department": board["project"]["title"].casefold(),
                "owner": ", ".join(owners) or None,
                "dependencies": sorted({keys[i] for i in dependency_ids if i in keys}),
                "reports": {
                    "Vikunja ID": str(task["id"]), "Приоритет": str(task.get("priority", 0)),
                    "Обновлена": task.get("updated"),
                    "Статус": bucket.get("title") or ("Готово" if task["done"] else "Открыта, колонка неизвестна"),
                },
            }


def agent_id(value):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", value):
        raise argparse.ArgumentTypeError("Agent ID must contain 1–100 letters, digits, hyphens or underscores.")
    return value


def heartbeat(args, state=None):
    write_json(LOCAL / "agents" / f"{args.id}.json", {
        "id": args.id, "name": args.name or args.id, "department": args.department.casefold(),
        "model": args.model, "state": state or args.state, "taskId": args.task, "lastSeen": now(),
    })


def run_agent(args):
    command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
    if not command:
        raise ValueError("Provide the agent command after --.")
    with subprocess.Popen(command) as process:
        try:
            while True:
                heartbeat(args, "working")
                try:
                    code = process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    continue
                return code if code >= 0 else 128 - code
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
            heartbeat(args, "offline")


def serve(args):
    console = args.console.expanduser().resolve()
    spec = importlib.util.spec_from_file_location("studio_console_server", console / "server.py")
    upstream = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(upstream)
    project = {
        "id": "crimeatrip", "name": "CrimeaTrip", "engine": "Flutter / FastAPI",
        "root": str(ROOT.parent), "knowledgeDirs": ["docs", "agent-pipeline"],
        "taskDir": "agent-pipeline/.local/unused",
    }

    class TravelAdapter(upstream.ProjectAdapter):
        def get_snapshot(self):
            snapshot = super().get_snapshot()
            snapshot["warnings"] = []
            departments = set()
            if STATE.is_file():
                data = json.loads(STATE.read_text())
                snapshot["tasks"] = list(task_rows(data["boards"]))
                departments = {board["project"]["title"].casefold() for board in data["boards"]}
                snapshot["warnings"].append(f"Снимок Vikunja от {data['fetchedAt']}. Открытые задачи без колонки показаны в backlog.")
            else:
                snapshot["warnings"].append("Снимок Vikunja ещё не загружен. Выполните workspace.py refresh.")
            for path in sorted((LOCAL / "agents").glob("*.json")):
                agent = json.loads(path.read_text())
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(agent["lastSeen"])).total_seconds()
                if agent["state"] != "offline" and not 0 <= age <= 120:
                    agent["state"] = "stale"
                snapshot["agents"].append(agent)
                departments.add(agent["department"])
            snapshot["departments"] = [{"id": name, "name": name.title()} for name in sorted(departments)]
            return snapshot

    class Handler(upstream.DashboardRequestHandler):
        adapters = {"crimeatrip": TravelAdapter(project)}
        web_dir = console / "web"

        def end_headers(self):
            if urlsplit(self.path).path.startswith("/api/"):
                self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def do_GET(self):
            try:
                super().do_GET()
            except (OSError, ValueError, TypeError, KeyError):
                if urlsplit(self.path).path == "/api/snapshot":
                    self.send_error_json("Не удалось прочитать локальный снимок.", HTTPStatus.INTERNAL_SERVER_ERROR)
                else:
                    raise

    with upstream.ThreadedHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Studio Console: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def agent_arguments(parser):
    parser.add_argument("--department", required=True)
    parser.add_argument("--name")
    parser.add_argument("--model")
    parser.add_argument("--task")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sync = commands.add_parser("refresh")
    sync.add_argument("--every", type=int, default=0, metavar="SECONDS")
    sync.add_argument("--kanban", action="store_true", help="also read columns via Vikunja REST")
    sync.set_defaults(run=refresh)
    server = commands.add_parser("serve")
    default_console = Path.home() / "Documents/roblox-games/studio-console"
    server.add_argument("--console", type=Path, default=default_console)
    server.add_argument("--port", type=int, default=8766)
    server.set_defaults(run=serve)
    pulse = commands.add_parser("heartbeat")
    pulse.add_argument("id", type=agent_id)
    pulse.add_argument("state", choices=STATES)
    agent_arguments(pulse)
    pulse.set_defaults(run=heartbeat)
    runner = commands.add_parser("run-agent", usage="%(prog)s --department DEPT [options] ID -- COMMAND [ARGS...]")
    agent_arguments(runner)
    runner.add_argument("id", type=agent_id)
    runner.add_argument("argv", nargs=argparse.REMAINDER)
    runner.set_defaults(run=run_agent)
    args = parser.parse_args()
    if getattr(args, "every", 0) < 0:
        parser.error("--every must be non-negative")
    try:
        return args.run(args)
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
