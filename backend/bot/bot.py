"""Crash 900 Index scalping bot (buy only) controlled over HTTP."""
import json
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from adx import compute_adx, detect_entry
from mt5_client import MT5Client

CONFIG_FILE = Path(os.environ.get("BOT_CONFIG", "/data/bot_config.json"))
TP_USD = 0.50
LOT = 0.20

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

state = {
    "running": False,
    "status": "stopped",
    "config": None,
    "thread": None,
    "stop_event": None,
    "last_error": None,
    "stats": {"trades": 0, "wins": 0, "losses": 0, "pnl": 0.0},
    "log": [],
}


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    state["log"].append(line)
    if len(state["log"]) > 500:
        state["log"] = state["log"][-500:]
    print(line)


def load_config():
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text())
        except Exception:
            return None
    return None


def save_config(cfg):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))


def run_loop(cfg, stop_event):
    client = MT5Client(cfg["bridge_url"], cfg["bridge_key"])
    symbol = cfg.get("symbol", "Crash 900 Index")
    timeframe = cfg.get("timeframe", "M1")
    lot = float(cfg.get("lot", LOT))
    tp_usd = float(cfg.get("tp_usd", TP_USD))
    sl_usd = float(cfg.get("sl_usd", 1.0))
    period = int(cfg.get("adx_period", 14))
    poll = int(cfg.get("poll_seconds", 5))

    state["status"] = "connecting"
    # wait for bridge
    for _ in range(60):
        if stop_event.is_set():
            return
        try:
            h = client.health()
            if h.get("connected"):
                break
        except Exception as e:
            state["last_error"] = str(e)
        time.sleep(2)
    else:
        state["status"] = "error: bridge not connected"
        state["running"] = False
        return

    try:
        client.select_symbol(symbol, True)
    except Exception as e:
        log(f"select symbol failed: {e}")

    last_entry_bar_time = None
    state["status"] = "running"
    log(f"started: {symbol} {timeframe} lot={lot} tp={tp_usd}")

    while not stop_event.is_set():
        try:
            # manage open positions
            pos_resp = client.positions(symbol=symbol)
            positions = pos_resp.get("positions", []) if isinstance(pos_resp, dict) else []
            open_pos = positions[0] if positions else None

            if open_pos is not None:
                profit = float(open_pos.get("profit", 0.0))
                ticket = open_pos.get("ticket")
                if profit >= tp_usd:
                    log(f"TP hit profit={profit:.2f} closing {ticket}")
                    try:
                        client.close_position(ticket)
                        state["stats"]["trades"] += 1
                        state["stats"]["wins"] += 1
                        state["stats"]["pnl"] += profit
                    except Exception as e:
                        log(f"close failed: {e}")
                elif profit <= -abs(sl_usd):
                    log(f"SL hit profit={profit:.2f} closing {ticket}")
                    try:
                        client.close_position(ticket)
                        state["stats"]["trades"] += 1
                        state["stats"]["losses"] += 1
                        state["stats"]["pnl"] += profit
                    except Exception as e:
                        log(f"close failed: {e}")
                time.sleep(poll)
                continue

            # no position: look for entry
            rates_resp = client.rates(symbol, timeframe=timeframe, count=80)
            bars = rates_resp.get("rates", []) if isinstance(rates_resp, dict) else []
            if len(bars) < period * 2 + 2:
                time.sleep(poll)
                continue

            # normalize keys
            norm = []
            for b in bars:
                norm.append({
                    "time": b.get("time"),
                    "open": b.get("open"),
                    "high": b.get("high"),
                    "low": b.get("low"),
                    "close": b.get("close"),
                })

            plus_di, minus_di, adx = compute_adx(norm, period=period)
            i = len(norm) - 2  # last closed bar (last bar may be forming)
            # use last fully closed bar
            if i < 1:
                time.sleep(poll)
                continue

            bar_time = norm[i].get("time")
            if last_entry_bar_time == bar_time:
                time.sleep(poll)
                continue

            if detect_entry(plus_di, minus_di, adx, i):
                level = (adx[i] + plus_di[i]) / 2.0
                log(f"ENTRY signal bar={bar_time} level={level:.1f} ADX={adx[i]:.1f} +DI={plus_di[i]:.1f}")
                try:
                    res = client.market_order(symbol, "buy", lot, comment="crash900-adx")
                    log(f"order result: {res}")
                    last_entry_bar_time = bar_time
                except Exception as e:
                    log(f"order failed: {e}")
                    state["last_error"] = str(e)
            time.sleep(poll)
        except Exception as e:
            state["last_error"] = str(e)
            log(f"loop error: {e}")
            time.sleep(poll)

    state["status"] = "stopped"
    state["running"] = False
    log("stopped")


@app.get("/status")
def status():
    return {
        "running": state["running"],
        "status": state["status"],
        "last_error": state["last_error"],
        "stats": state["stats"],
        "log": state["log"][-50:],
        "config": state["config"],
    }


@app.post("/start")
def start(cfg: dict):
    if state["running"]:
        return {"ok": False, "message": "already running"}
    # merge with saved config
    saved = load_config() or {}
    merged = {**saved, **(cfg or {})}
    state["config"] = merged
    save_config(merged)
    # validate required
    if not merged.get("bridge_url") or not merged.get("bridge_key"):
        return {"ok": False, "message": "bridge_url and bridge_key required"}
    se = threading.Event()
    state["stop_event"] = se
    state["running"] = True
    t = threading.Thread(target=run_loop, args=(merged, se), daemon=True)
    state["thread"] = t
    t.start()
    return {"ok": True, "message": "started"}


@app.post("/stop")
def stop():
    if state["stop_event"] is not None:
        state["stop_event"].set()
    state["running"] = False
    state["status"] = "stopping"
    return {"ok": True, "message": "stopping"}


@app.post("/config")
def set_config(cfg: dict):
    saved = load_config() or {}
    merged = {**saved, **(cfg or {})}
    save_config(merged)
    state["config"] = merged
    return {"ok": True, "config": merged}


@app.get("/config")
def get_config():
    cfg = load_config()
    state["config"] = cfg
    return {"config": cfg}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)
