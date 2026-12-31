"""Local-only runner for the published Knolo CLIs and read-only MCP server."""
import json
import os
import shutil
import subprocess
import threading
from contextlib import contextmanager

from settlement import ROOT, require


def command(tool, *args):
    package = {"knolo": "cli", "knolo-box": "box", "knolo-mcp": "mcp"}[tool]
    binary = ROOT / "node_modules" / "@knolo" / package / "bin" / (tool + ".mjs")
    require(binary.is_file(), "run npm ci --ignore-scripts --no-audit --no-fund first")
    return [shutil.which("node") or "node", str(binary), *map(str, args)]


def environment(tmp):
    return dict(HOME=str(tmp), TMPDIR=str(tmp), PATH=os.environ["PATH"], TZ="UTC")


def run(tmp, *args):
    return subprocess.run(command(*args), cwd=tmp, env=environment(tmp), timeout=60,
                          check=True, stdout=subprocess.PIPE).stdout


@contextmanager
def mounted(tmp, image, policy, pin):
    """Mount a single pinned image and run one sequential JSON-RPC client."""
    config = tmp / "mcp.json"
    mounted_info = json.loads(run(
        tmp, "knolo", "mount", "add", "sha256:" + pin["sha256"], "--path", image,
        "--policy", policy, "--config", config, "--agent", "inspector",
        "--id", "nightloop", "--audit-dir", tmp / "audit"))
    require(mounted_info["ok"] and mounted_info["stateRoot"] == pin["stateRoot"], "mount pin")
    argv = command("knolo-mcp", "--config", config)
    with subprocess.Popen(argv, cwd=tmp, env=environment(tmp), text=True, encoding="utf-8",
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as server:
        stop = threading.Timer(60, server.kill)
        stop.start()
        seq = 0

        def send(message):
            server.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            server.stdin.flush()

        def request(method, params):
            nonlocal seq
            seq += 1
            send(dict(method=method, params=params, id=seq))
            for line in server.stdout:
                reply = json.loads(line)
                if "id" not in reply:
                    continue
                require(reply["id"] == seq and "result" in reply, "failed MCP " + method)
                return reply["result"]
            raise RuntimeError("MCP ended before " + method)

        def call(name, **args):
            result = request("tools/call", dict(name=name, arguments=args))
            require(not result.get("isError"), "failed tool " + name)
            return json.loads(result["content"][0]["text"])

        try:
            request("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                    clientInfo=dict(name="nightloop-reader", version="1.0.0")))
            send(dict(method="notifications/initialized"))
            yield call
        finally:
            stop.cancel()
            server.stdin.close()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()
