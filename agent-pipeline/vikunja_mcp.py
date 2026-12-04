"""Call the configured Vikunja MCP server over stdio."""

import asyncio
import json
import os
from pathlib import Path
import tomllib

from vikunja import connection


class VikunjaMCP:
    async def __aenter__(self):
        self.request_id = 0
        url, token = connection()
        config_path = Path.home() / ".codex/config.toml"
        config = tomllib.loads(config_path.read_text())["mcp_servers"]["vikunja"]
        command = [config["command"], *config.get("args", [])]
        if command == ["npx", "-y", "@democratize-technology/vikunja-mcp"]:
            installed = sorted(Path.home().glob(".npm/_npx/*/node_modules/.bin/vikunja-mcp"))
            if len(installed) == 1 and installed[0].is_file():
                command = [str(installed[0])]
        env = {**os.environ, **config.get("env", {}),
               "VIKUNJA_URL": url, "VIKUNJA_API_TOKEN": token}
        self.process = await asyncio.create_subprocess_exec(
            *command, env=env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, limit=16 * 1024 * 1024,
        )
        try:
            await self.request("initialize", {
                "protocolVersion": "2024-11-05", "capabilities": {},
                "clientInfo": {"name": "crimeatrip-workspace", "version": "1"},
            })
            await self.send({"method": "notifications/initialized"})
        except BaseException:
            await self.__aexit__(None, None, None)
            raise
        return self

    async def __aexit__(self, *_):
        if self.process.returncode is None:
            self.process.kill()
        await self.process.wait()

    async def send(self, message):
        self.process.stdin.write((json.dumps({"jsonrpc": "2.0", **message}) + "\n").encode())
        await self.process.stdin.drain()

    async def request(self, method, params):
        self.request_id += 1
        request_id = self.request_id
        try:
            async with asyncio.timeout(60):
                await self.send({"id": request_id, "method": method, "params": params})
                while line := await self.process.stdout.readline():
                    response = json.loads(line)
                    if response.get("id") != request_id:
                        continue
                    if "error" in response:
                        raise RuntimeError(f"Vikunja MCP {method}: {response['error']['message']}")
                    return response["result"]
        except TimeoutError as error:
            raise RuntimeError(f"Vikunja MCP timed out during {method}") from error
        raise RuntimeError(f"Vikunja MCP disconnected during {method}")

    async def call(self, tool, **arguments):
        result = await self.request("tools/call", {"name": tool, "arguments": arguments})
        content = result["content"][0]["text"]
        if result.get("isError"):
            raise RuntimeError(f"{tool}: {content}")
        payload = json.loads(content)
        if not payload.get("success"):
            raise RuntimeError(f"{tool}: {payload.get('message', 'unsuccessful response')}")
        return payload

    async def pages(self, tool, collection, **filters):
        page = 1
        seen = set()
        while True:
            payload = await self.call(tool, subcommand="list", page=page, perPage=50, **filters)
            items = payload.get("data", payload)[collection]
            if not items:
                return
            for item in items:
                if item["id"] in seen:
                    raise ValueError(f"Duplicate {collection} across MCP pages. Retry refresh.")
                seen.add(item["id"])
                yield item
            page += 1


async def boards():
    async with VikunjaMCP() as client:
        projects = [p async for p in client.pages("vikunja_projects", "projects")]
        return [
            {
                "project": project,
                "tasks": [t async for t in client.pages(
                    "vikunja_tasks", "tasks", projectId=project["id"]
                )],
            }
            for project in projects
        ]
