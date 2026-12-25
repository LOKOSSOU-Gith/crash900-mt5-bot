import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from adx import compute_adx, detect_entry
from deriv_client import DerivClient, GRANULARITY_MAP

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("deriv-bot")

app = FastAPI(title="Crash 900 Deriv Bot")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Config(BaseModel):
    token: str = "pat_73430369c0e414dda401c632ab6906ef43a9350bddaac96b97b0fb4543b339bc"
    app_id: Any = 1089
    account_mode: str = "demo"
    symbol: str = "CRASH900"
    timeframe: str = "M1"
    stake: float = 1.0
    multiplier: float = 100.0
    take_profit: float = 0.50
    stop_loss: float = 1.00
    adx_period: int = 14
    adx_low: float = 60.0
    adx_high: float = 80.0
    poll_seconds: float = 5.0
    max_positions: int = 1


class StartRequest(BaseModel):
    config: Optional[Config] = None


class BotState:
    def __init__(self):
        self.running = False
        self.task: Optional[asyncio.Task] = None
        self.config = Config()
        self.client: Optional[DerivClient] = None
        self.trades: List[Dict[str, Any]] = []
        self.last_signal: Optional[Dict[str, Any]] = None
        self.last_error: Optional[str] = None
        self.started_at: Optional[str] = None
        self.open_contract_id: Optional[str] = None

    def status(self) -> Dict[str, Any]:
        return {
            "running": self.running,
            "config": self.config.dict(),
            "account_mode": self.config.account_mode,
            "last_signal": self.last_signal,
            "last_error": self.last_error,
            "trades": self.trades[-50:],
            "started_at": self.started_at,
            "open_contract_id": self.open_contract_id,
        }


state = BotState()


async def self_ping_loop() -> None:
    """Ping the service itself periodically to keep Render (free tier) awake."""
    import httpx

    url = os.getenv("RENDER_EXTERNAL_URL") or os.getenv("SELF_URL")
    if not url:
        port = os.getenv("PORT", "8080")
        url = f"http://127.0.0.1:{port}"
    url = url.rstrip("/") + "/health"
    async with httpx.AsyncClient(timeout=10) as client:
        while True:
            await asyncio.sleep(13 * 60)
            try:
                r = await client.get(url)
                log.info("self-ping %s -> %s", url, r.status_code)
            except Exception as e:  # noqa: BLE001
                log.warning("self-ping failed: %s", e)


@app.on_event("startup")
async def _on_startup():
    asyncio.ensure_future(self_ping_loop())


async def run_loop() -> None:
    state.last_error = None
    try:
        client = DerivClient(token=state.config.token, app_id=state.config.app_id)
        await client.connect()
        state.client = client
        log.info("connected to Deriv, account=%s currency=%s", client.account_id, client.currency)
    except Exception as e:  # noqa: BLE001
        state.last_error = f"connect failed: {e}"
        state.running = False
        return

    granularity = GRANULARITY_MAP.get(state.config.timeframe, 60)
    try:
        while state.running:
            try:
                # check open positions
                portfolio = await client.get_portfolio()
                open_contracts = [c for c in portfolio if c.get("underlying_symbol") == state.config.symbol
                                  or c.get("symbol") == state.config.symbol]
                if open_contracts:
                    state.open_contract_id = open_contracts[0].get("contract_id")
                    await asyncio.sleep(state.config.poll_seconds)
                    continue
                state.open_contract_id = None

                candles = await client.get_candles(state.config.symbol, granularity, 100)
                if len(candles) < state.config.adx_period + 5:
                    await asyncio.sleep(state.config.poll_seconds)
                    continue

                closes = [c["close"] for c in candles]
                highs = [c["high"] for c in candles]
                lows = [c["low"] for c in candles]
                pdi, mdi, adx_vals = compute_adx(highs, lows, closes, state.config.adx_period)
                entry = detect_entry(
                    pdi, mdi, adx_vals, len(adx_vals) - 1,
                    level_low=state.config.adx_low,
                    level_high=state.config.adx_high,
                )
                state.last_signal = {
                    "time": datetime.now(timezone.utc).isoformat(),
                    "adx": adx_vals[-1] if adx_vals else None,
                    "pdi": pdi[-1] if pdi else None,
                    "entry": bool(entry),
                }
                if entry:
                    try:
                        buy = await client.buy_multup(
                            symbol=state.config.symbol,
                            stake=state.config.stake,
                            multiplier=state.config.multiplier,
                            take_profit=state.config.take_profit,
                            stop_loss=state.config.stop_loss,
                        )
                        cid = buy.get("contract_id") or buy.get("transaction_id")
                        trade = {
                            "time": datetime.now(timezone.utc).isoformat(),
                            "contract_id": cid,
                            "stake": state.config.stake,
                            "take_profit": state.config.take_profit,
                            "stop_loss": state.config.stop_loss,
                            "adx": state.last_signal["adx"],
                        }
                        state.trades.append(trade)
                        state.open_contract_id = cid
                        log.info("bought contract %s", cid)
                    except Exception as e:  # noqa: BLE001
                        state.last_error = f"buy failed: {e}"
                        log.warning("buy failed: %s", e)
            except Exception as e:  # noqa: BLE001
                state.last_error = str(e)
                log.warning("loop error: %s", e)
            await asyncio.sleep(state.config.poll_seconds)
    finally:
        try:
            await client.close()
        except Exception:  # noqa: BLE001
            pass
        state.client = None
        state.open_contract_id = None


@app.get("/")
async def root():
    return {"status": "ok", "service": "crash900-deriv-bot"}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/status")
async def status():
    return state.status()


@app.post("/config")
async def set_config(cfg: Config):
    if state.running:
        raise HTTPException(400, "stop the bot before changing config")
    state.config = cfg
    return {"ok": True}


@app.post("/start")
async def start(req: StartRequest = StartRequest()):
    if state.running:
        return {"ok": True, "message": "already running"}
    if req.config is not None:
        state.config = req.config
    if not state.config.token:
        raise HTTPException(400, "Deriv API token is required")
    state.running = True
    state.started_at = datetime.now(timezone.utc).isoformat()
    state.task = asyncio.ensure_future(run_loop())
    return {"ok": True}


@app.post("/stop")
async def stop():
    state.running = False
    if state.task is not None:
        try:
            await asyncio.wait_for(state.task, timeout=10)
        except asyncio.TimeoutError:
            state.task.cancel()
        state.task = None
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
