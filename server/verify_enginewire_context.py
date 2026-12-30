#!/usr/bin/env python3
"""Verify that EngineWire picked up the project's context-budget instructions.

Run this after restarting the Unreal Editor with the EngineWire native MCP on:
    py -3 server/verify_enginewire_context.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ue_context_monitor as core  # noqa: E402


BUDGET_MARKER = "UE Context Monitor budget for the unreal gateway"


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify EngineWire NativeMCPInstructions context budget")
    ap.add_argument("--url", default="http://127.0.0.1:3000/mcp")
    ap.add_argument("--project", default=r"D:\Project\UE5\MCP")
    ap.add_argument("--no-search", action="store_true", help="skip the one small search test call")
    args = ap.parse_args()
    project = core.canonical_project(args.project)
    cfg = Path(project) / "Config" / "DefaultGame.ini"
    cfg_text = cfg.read_text(encoding="utf-8", errors="replace") if cfg.is_file() else ""
    print("Config:", cfg)
    print("  NativeMCPInstructions present:", "NativeMCPInstructions=" in cfg_text)
    print("  budget marker inside the config line:", BUDGET_MARKER in cfg_text)
    if cfg.is_file() and "NativeMCPInstructions=" in cfg_text:
        line = next(x for x in cfg_text.splitlines() if x.startswith("NativeMCPInstructions="))
        print("  config line length:", len(line))
    if core.requests is None:
        print("FAIL: Python requests is not installed (pip install requests)")
        return 2
    token = core._enginewire_token(project)
    session = core.requests.Session()
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if token:
        headers["X-MCP-Capability-Token"] = token
    url = args.url
    try:
        r = core._mcp_post(session, url, headers, {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                       "clientInfo": {"name": "ue-context-monitor-verify", "version": "1.0"}},
        }, (1.5, 5.0))
    except Exception as exc:
        print(f"FAIL: cannot reach {url}: {exc}")
        print("  Open Unreal Editor for this project and wait until EngineWire's native MCP is on (port 3000).")
        return 2
    print("initialize HTTP:", r.status_code)
    if r.status_code >= 400:
        print("FAIL: HTTP error", r.status_code, r.text[:300])
        return 1
    msgs = core._extract_json_messages(r.text)
    init = core._pick_response(msgs, 1)
    if not init or not isinstance(init.get("result"), dict):
        print("FAIL: initialize returned no result:", r.text[:400])
        return 1
    result = init["result"]
    instructions = str(result.get("instructions") or "")
    pos = instructions.find(BUDGET_MARKER)
    print("server:", (result.get("serverInfo") or {}).get("name"), (result.get("serverInfo") or {}).get("version"))
    print("instructions chars:", len(instructions))
    print("  context-budget marker present:", pos >= 0)
    if pos >= 0:
        print("  appended budget chars:", len(instructions) - pos)
    info = result.get("serverInfo") or {}
    print("serverInfo:", info.get("name"), info.get("version"))
    sid = r.headers.get("Mcp-Session-Id") or r.headers.get("mcp-session-id")
    if sid:
        headers["Mcp-Session-Id"] = sid
    headers["MCP-Protocol-Version"] = result.get("protocolVersion") or "2025-06-18"
    try:
        session.post(url, headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, timeout=(0.8, 5.0))
    except Exception:
        pass
    r2 = core._mcp_post(session, url, headers, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, (1.5, 5.0))
    msg2 = core._pick_response(core._extract_json_messages(r2.text), 2) or {}
    tools = ((msg2.get("result") or {}).get("tools") or []) if isinstance(msg2, dict) else []
    names = [str(t.get("name")) for t in tools if isinstance(t, dict)]
    print("gateway tools:", names)
    if not args.no_search:
        try:
            r3 = core._mcp_post(session, url, headers, {
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": "unreal", "arguments": {
                    "operation": "search", "query": "get current level", "limit": 4, "maxBytes": 4096,
                }},
            }, (1.5, 10.0))
            msgs3 = core._extract_json_messages(r3.text)
            m3 = core._pick_response(msgs3, 3) or {}
            content = ((m3.get("result") or {}).get("content") or [])
            text = "".join(c.get("text", "") for c in content if isinstance(c, dict))
            print("small search: HTTP", r3.status_code, "· response chars", len(text), "· has results", '"results"' in text)
        except Exception as exc:
            print("small search failed:", exc)
    ok = pos >= 0 and "unreal" in names
    print("RESULT:", "PASS - budget instructions are live" if ok else "FAIL - budget markers missing; restart UE after saving DefaultGame.ini")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
