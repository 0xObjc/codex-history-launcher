#!/usr/bin/env python3
"""Runtime-fix Codex App history visibility via Chromium DevTools Protocol."""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request


APP = "/Applications/Codex.app"
APP_BIN = "/Applications/Codex.app/Contents/MacOS/Codex"
APP_SERVER_PATTERN = "/Applications/Codex.app/Contents/Resources/codex app-server"
DEBUG_PORT = 9222

PATCH_AND_VERIFY_JS = r"""
(async () => {
  const mod = await import('app://-/assets/app-server-manager-hooks-CmyJdQIE.js');
  const Manager = mod.p;

  if (!Manager || !Manager.prototype) {
    return { error: 'manager_class_not_found' };
  }

  if (!window.__codexManagerFinder) {
    window.__codexManagerFinder = () => {
      const root = window.__codexRoot?._internalRoot?.current;
      const seenFibers = new Set();
      const seenObjects = new Set();

      function looksLikeManager(obj) {
        if (!obj || typeof obj !== 'object' || seenObjects.has(obj)) {
          return null;
        }
        seenObjects.add(obj);
        const proto = Object.getPrototypeOf(obj);
        const protoKeys = Object.getOwnPropertyNames(proto || {}).filter((key) => key !== 'constructor');
        return protoKeys.includes('refreshRecentConversations') && protoKeys.includes('sendRequest') ? obj : null;
      }

      function walkHooks(hook) {
        let current = hook;
        let index = 0;
        while (current && index < 120) {
          const candidates = [current.memoizedState, current.baseState, current.queue];
          for (const candidate of candidates) {
            const found = looksLikeManager(candidate);
            if (found) {
              return found;
            }
          }
          current = current.next;
          index += 1;
        }
        return null;
      }

      function walkFiber(fiber) {
        if (!fiber || seenFibers.has(fiber)) {
          return null;
        }
        seenFibers.add(fiber);
        const fromHooks = walkHooks(fiber.memoizedState);
        if (fromHooks) {
          return fromHooks;
        }
        return walkFiber(fiber.child) || walkFiber(fiber.sibling);
      }

      return walkFiber(root);
    };
  }

  if (!window.__codexHistoryPatch) {
    const original = Manager.prototype.sendRequest;
    Manager.prototype.sendRequest = function patchedSendRequest(method, params) {
      if (method === 'thread/list' && params && params.modelProviders === null) {
        params = { ...params, modelProviders: [] };
      }
      return original.call(this, method, params);
    };
    window.__codexHistoryPatch = {
      installedAt: new Date().toISOString(),
      patchedClass: Manager.name || 'unknown',
    };
  }

  const manager = window.__codexManagerFinder();
  if (!manager) {
    return {
      error: 'manager_instance_not_found',
      patch: window.__codexHistoryPatch,
      body: document.body ? document.body.innerText : '',
    };
  }

  await manager.refreshRecentConversations({ sortKey: 'updated_at' });
  const recents = manager.getRecentConversations();
  const first = recents[0] ?? null;
  const body = document.body ? document.body.innerText : '';

  return {
    patched: true,
    patch: window.__codexHistoryPatch,
    recentCount: recents.length,
    firstTitle: first?.title ?? first?.name ?? null,
    firstId: first?.id ?? null,
    bodyIncludesFirstTitle: Boolean(first?.title && body.includes(first.title)),
    bodySample: body.slice(0, 5000),
  };
})()
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fix Codex App sidebar history for the current session.")
    parser.add_argument("--timeout", type=int, default=30, help="Seconds to wait for CDP page and verification.")
    parser.add_argument(
        "--debug-port",
        type=int,
        default=DEBUG_PORT,
        help="Chromium remote debugging port.",
    )
    return parser.parse_args()


def run(command: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, text=True, **kwargs)


def close_app() -> None:
    run(["osascript", "-e", 'tell application "Codex" to quit'])
    time.sleep(1)
    run(["pkill", "-f", APP_BIN])
    run(["pkill", "-f", APP_SERVER_PATTERN])
    time.sleep(1)


def open_app(debug_port: int) -> None:
    run(["open", "-na", APP, "--args", f"--remote-debugging-port={debug_port}"])


def fetch_json(url: str) -> object | None:
    try:
        with urllib.request.urlopen(url, timeout=1.5) as response:
            return json.loads(response.read().decode("utf-8"))
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return None


def wait_for_page(debug_port: int, timeout_seconds: int) -> str | None:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        pages = fetch_json(f"http://127.0.0.1:{debug_port}/json/list")
        if isinstance(pages, list):
            for page in pages:
                if (
                    isinstance(page, dict)
                    and page.get("type") == "page"
                    and str(page.get("url", "")).startswith("app://-/index.html")
                ):
                    socket_url = page.get("webSocketDebuggerUrl")
                    if isinstance(socket_url, str):
                        return socket_url
        time.sleep(0.25)
    return None


async def cdp_call(websocket, message_id: int, method: str, params: dict | None = None) -> object:
    payload: dict[str, object] = {"id": message_id, "method": method}
    if params is not None:
        payload["params"] = params
    await websocket.send(json.dumps(payload))
    while True:
        raw = await websocket.recv()
        message = json.loads(raw)
        if message.get("id") != message_id:
            continue
        if "error" in message:
            raise RuntimeError(json.dumps(message["error"], ensure_ascii=False))
        return message.get("result")


async def evaluate(websocket, message_id: int, expression: str) -> object:
    result = await cdp_call(
        websocket,
        message_id,
        "Runtime.evaluate",
        {
            "expression": expression,
            "awaitPromise": True,
            "returnByValue": True,
        },
    )
    if not isinstance(result, dict):
        return None
    inner = result.get("result")
    if not isinstance(inner, dict):
        return None
    return inner.get("value")


async def patch_and_verify(socket_url: str, timeout_seconds: int) -> dict:
    try:
        import websockets
    except ImportError as exc:
        raise RuntimeError("python package 'websockets' is required") from exc

    async with websockets.connect(socket_url, max_size=8_000_000) as websocket:
        await cdp_call(websocket, 1, "Runtime.enable")
        await cdp_call(websocket, 2, "Page.enable")

        deadline = time.time() + timeout_seconds
        attempt = 0
        last_result: dict[str, object] = {}

        while time.time() < deadline:
            await asyncio.sleep(0.6)
            attempt += 1
            result = await evaluate(websocket, 1000 + attempt, PATCH_AND_VERIFY_JS)
            if isinstance(result, dict):
                last_result = result
                if result.get("recentCount") and result.get("bodyIncludesFirstTitle"):
                    return result
        return last_result


async def async_main(timeout_seconds: int, debug_port: int) -> int:
    close_app()
    open_app(debug_port)

    socket_url = wait_for_page(debug_port, timeout_seconds)
    if socket_url is None:
        print("cdp_page_not_found")
        return 2

    result = await patch_and_verify(socket_url, timeout_seconds)
    print(json.dumps(result, ensure_ascii=False, indent=2))

    if result.get("error"):
        return 3
    if not result.get("patched"):
        return 4
    if not result.get("recentCount"):
        return 5
    if not result.get("firstTitle"):
        return 6
    if not result.get("bodyIncludesFirstTitle"):
        return 7
    return 0


def main() -> int:
    args = parse_args()
    try:
        return asyncio.run(async_main(args.timeout, args.debug_port))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"error={exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
