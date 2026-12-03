"""Check the WSL controller's HTTPS path, then optionally run one isolated text turn."""
import argparse
import asyncio
import json
import os
import subprocess
import time

from trendflow.app_server import CodexAppServerExecutor, sdk_env
from trendflow.config import ROOT, Settings
from trendflow.agents.technical import prepare_technical_workspace
from trendflow.gateway.config import atomic_json
from trendflow.wsl_runtime import prefix, linux_path
from tools.run_c4_codex_probe import one_turn

MODEL = "gpt-6.1-sol"
MARKER = "C5_TEXT_OK"
PROMPT = "Do not use tools or read or write files. Reply exactly C5_TEXT_OK."
ORIGIN = "https://chatgpt.com/backend-api/codex/responses"


def check_transport(settings, workspace):
    # Unsigned HEAD from the controller, outside the model's command sandbox.
    # HTTP errors still establish a TLS response. No response triggers a stop.
    cmd = [*prefix(settings), "--cd", linux_path(workspace), "--exec", "/usr/bin/curl",
           "--disable", "--head", "--silent", "--output", "/dev/null", "--write-out", "%{http_code}",
           "--max-time", "6", ORIGIN]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=20, env={**os.environ, **sdk_env(wsl=True)})
    except subprocess.TimeoutExpired:
        return {"http_status": None, "reachable": False, "launch_timeout": True}
    status = int(proc.stdout) if proc.stdout.strip().isdigit() else 0
    return {"http_status": status or None, "reachable": proc.returncode == 0 and 100 <= status <= 599,
            "curl_exit": proc.returncode}


async def main(authorize):
    config = json.loads((ROOT / "config/production.json").read_text(encoding="utf-8"))
    settings = Settings(model=config["model"], voice_provider="none")
    if settings.execution_environment != "wsl" or settings.model != MODEL:
        raise SystemExit("Reviewed WSL/model binding changed")
    out = ROOT / "reports/c5/codex-text"
    workspace = prepare_technical_workspace(out / "technical")
    check = check_transport(settings, workspace)
    print(json.dumps(check), flush=True)
    if not check["reachable"] or not authorize:
        return
    settings.verify_auth()
    receipt = {"model": MODEL, "max_turns": 1, "transport": check, "usage": None, "cost": None}
    with (out / "reservation.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream)
    events = []

    def record(payload):
        params = payload.get("params") or {}
        item = params.get("item") or {}
        event = {key: payload[key] for key in ("method","session_id","active_turn_id","interrupt_requested") if key in payload}
        if item.get("type"):
            event["item_type"] = item["type"]
        if payload.get("method") == "error":
            from trendflow.diagnostics import classify
            event["error_category"] = classify(params.get("error"))
        events.append(event)
        atomic_json(out / "events.json", events)

    start = time.monotonic()
    try:
        async with asyncio.timeout(90):
            async with CodexAppServerExecutor(settings, workspace, record).connect() as executor:
                await executor.start()
                reply = await one_turn(executor, PROMPT)
        items = {e["item_type"] for e in events if "item_type" in e}
        passed = reply["text"].strip() == MARKER and not items - {"userMessage","agentMessage","reasoning"}
        receipt.update(status="passed" if passed else "failed_expectation", usage=reply["usage"],
                       marker_matches=reply["text"].strip() == MARKER, item_types=sorted(items))
    except Exception as exc:
        receipt.update(status="failed", error_type=type(exc).__name__, category=getattr(exc,"category","unknown"))
    finally:
        receipt["seconds"] = round(time.monotonic()-start,3)
        atomic_json(out / "receipt.json", receipt)
        print(json.dumps(receipt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--authorize-one-text-turn", action="store_true")
    asyncio.run(main(parser.parse_args().authorize_one_text_turn))
