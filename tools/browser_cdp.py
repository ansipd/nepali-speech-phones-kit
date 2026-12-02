# -*- coding: utf-8 -*-
"""Human-paced browser helper for the dedicated Gemini Chrome instance.

Permanent profile : C:\\Users\\Sandip Ghimire\\AppData\\Local\\GeminiAutomationProfile
Debugging port    : 9222 (local only)

Safety / behaviour:
  * Real Chrome, real logged-in profile, never headless.
  * Random 1.5-4 s pauses between actions; paced chunked typing.
  * One tab, one action at a time, no parallel bursts, no direct API calls.
  * Only drives the UI when explicitly asked; never auto-browses.
"""
import asyncio
import json
import os
import random
import subprocess
import sys
import time
import urllib.request

import websockets

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILE = os.path.join(os.path.expanduser("~"), "AppData", "Local",
                       "GeminiAutomationProfile")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
CDP = "http://127.0.0.1:9222"


def pause(lo=1.5, hi=4.0):
    t = random.uniform(lo, hi)
    time.sleep(t)
    return t


def ensure_browser():
    try:
        json.load(urllib.request.urlopen(CDP + "/json/version", timeout=3))
        return "already running"
    except Exception:
        subprocess.Popen([
            CHROME, "--remote-debugging-port=9222",
            "--user-data-dir=" + PROFILE, "--no-first-run",
            "--no-default-browser-check", "--new-window",
            "https://gemini.google.com/",
        ])
        for _ in range(20):
            time.sleep(1)
            try:
                json.load(urllib.request.urlopen(CDP + "/json/version", timeout=2))
                return "started"
            except Exception:
                continue
        raise RuntimeError("Chrome debugging port did not come up")


async def _page():
    targets = json.load(urllib.request.urlopen(CDP + "/json"))
    pages = [t for t in targets if t.get("type") == "page"
             and "gemini.google.com" in t.get("url", "")]
    if not pages:
        raise RuntimeError("Gemini tab not open")
    return pages[0]


async def evaluate(ws, expr, ident):
    await ws.send(json.dumps({
        "id": ident, "method": "Runtime.evaluate",
        "params": {"expression": expr, "returnByValue": True,
                   "awaitPromise": True},
    }))
    while True:
        msg = json.loads(await ws.recv())
        if msg.get("id") == ident:
            return msg.get("result", {}).get("result", {}).get("value")


async def new_chat():
    """Navigate the existing Gemini tab to a fresh chat (avoids new tabs)."""
    ensure_browser()
    async with websockets.connect((await _page())["webSocketDebuggerUrl"]) as ws:
        await ws.send(json.dumps({
            "id": 3, "method": "Page.navigate",
            "params": {"url": "https://gemini.google.com/app"},
        }))
        while True:
            m = json.loads(await ws.recv())
            if m.get("id") == 3:
                break
    for _ in range(25):
        time.sleep(1)
        try:
            if await response_count() == 0:
                break
        except Exception:
            continue
    pause(2.0, 4.0)


async def type_and_send(text):
    ensure_browser()
    async with websockets.connect((await _page())["webSocketDebuggerUrl"]) as ws:
        await evaluate(ws, """(()=>{const e=document.querySelector('[contenteditable][role=textbox]');
            if(e) e.focus(); return !!e})()""", 1)
        pause(0.8, 1.6)
        # paste-style insertion (one action), then pause before sending
        await ws.send(json.dumps({
            "id": 10, "method": "Input.insertText", "params": {"text": text},
        }))
        while True:
            m = json.loads(await ws.recv())
            if m.get("id") == 10:
                break
        pause(2.0, 4.0)
        ok = await evaluate(ws, """(()=>{const b=[...document.querySelectorAll('button')]
            .find(x=>(x.getAttribute('aria-label')||'').toLowerCase().includes('send'));
            if(b){b.click(); return 'button'} return null})()""", 99)
        if not ok:
            await ws.send(json.dumps({
                "id": 100, "method": "Input.dispatchKeyEvent",
                "params": {"type": "keyDown", "key": "Enter",
                           "code": "Enter", "windowsVirtualKeyCode": 13},
            }))
            await ws.recv()
            ok = "enter"
        return ok


async def response_count():
    async with websockets.connect((await _page())["webSocketDebuggerUrl"]) as ws:
        n = await evaluate(ws, "document.querySelectorAll('.model-response-text').length", 5)
        return int(n or 0)


async def read_response(wait_seconds=90, before_count=0):
    async with websockets.connect((await _page())["webSocketDebuggerUrl"]) as ws:
        # Deliberate 15-second pause after sending, as requested.
        time.sleep(15)
        deadline = time.time() + wait_seconds
        last = ""
        while time.time() < deadline:
            text = await evaluate(ws, """(()=>{const all=[...document.querySelectorAll(
                '.model-response-text')];
                const fresh=all.slice(%d).map(e=>e.innerText||'')
                    .filter(x=>x.trim().length>200);
                return fresh.length?fresh[fresh.length-1]:''})()""" % before_count, 7)
            if text and text == last and len(text) > 200:
                return text
            last = text or last
            pause(6, 10)
        return last


if __name__ == "__main__":
    print("browser:", ensure_browser())
