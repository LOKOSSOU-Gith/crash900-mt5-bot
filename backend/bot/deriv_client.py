import asyncio
import json
import logging
from typing import Any, Dict, List, Optional

import websockets

logger = logging.getLogger(__name__)

DEFAULT_APP_ID = 1089
DEFAULT_WS_URL = "wss://ws.derivws.com/websockets/v3"

GRANULARITY_MAP = {
    "M1": 60,
    "M2": 120,
    "M3": 180,
    "M5": 300,
    "M10": 600,
    "M15": 900,
    "M30": 1800,
    "H1": 3600,
    "H2": 7200,
    "H4": 14400,
    "D1": 86400,
}


class DerivClient:
    """Minimal async WebSocket client for the Deriv API."""

    def __init__(self, token: str, app_id: Any = DEFAULT_APP_ID, ws_url: str = DEFAULT_WS_URL):
        self.token = token
        self.app_id = app_id
        self.ws_url = f"{ws_url}?app_id={app_id}"
        self.ws = None
        self._req_id = 0
        self._pending: Dict[int, asyncio.Future] = {}
        self._recv_task: Optional[asyncio.Task] = None
        self._keepalive_task: Optional[asyncio.Task] = None
        self.currency = "USD"
        self.account_id: Optional[str] = None

    async def connect(self) -> None:
        self.ws = await websockets.connect(self.ws_url, ping_interval=20, ping_timeout=20)
        self._recv_task = asyncio.ensure_future(self._recv_loop())
        self._keepalive_task = asyncio.ensure_future(self._keepalive_loop())
        auth = await self.authorize()
        if not auth.get("authorize"):
            raise RuntimeError(f"Deriv authorize failed: {auth}")
        info = auth["authorize"]
        self.account_id = info.get("loginid")
        # fetch currency
        bal = await self.get_balance()
        self.currency = bal.get("currency", self.currency)

    async def _recv_loop(self) -> None:
        try:
            async for raw in self.ws:
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                rid = data.get("req_id")
                if rid is not None and rid in self._pending:
                    fut = self._pending.pop(rid)
                    if not fut.done():
                        fut.set_result(data)
        except Exception as e:  # noqa: BLE001
            logger.warning("recv loop ended: %s", e)
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(e)

    async def _send(self, payload: Dict[str, Any], timeout: float = 15.0) -> Dict[str, Any]:
        if self.ws is None:
            raise RuntimeError("not connected")
        self._req_id += 1
        payload = dict(payload)
        payload["req_id"] = self._req_id
        loop = asyncio.get_event_loop()
        fut = loop.create_future()
        self._pending[self._req_id] = fut
        await self.ws.send(json.dumps(payload))
        try:
            return await asyncio.wait_for(fut, timeout=timeout)
        except asyncio.TimeoutError:
            self._pending.pop(self._req_id, None)
            raise

    async def authorize(self) -> Dict[str, Any]:
        return await self._send({"authorize": self.token})

    async def get_balance(self) -> Dict[str, Any]:
        r = await self._send({"balance": 1})
        return r.get("balance", {}) or {}

    async def get_candles(self, symbol: str, granularity: int, count: int = 100) -> List[Dict[str, Any]]:
        r = await self._send({
            "ticks_history": symbol,
            "adjust_start_time": 1,
            "count": count,
            "end": "latest",
            "style": "candles",
            "granularity": granularity,
        })
        candles = r.get("candles") or []
        out = []
        for c in candles:
            out.append({
                "open": float(c["open"]),
                "high": float(c["high"]),
                "low": float(c["low"]),
                "close": float(c["close"]),
                "epoch": int(c["epoch"]),
            })
        return out

    async def buy_multup(self, symbol: str, stake: float, multiplier: float,
                        take_profit: float, stop_loss: float) -> Dict[str, Any]:
        params = {
            "contract_type": "MULTUP",
            "currency": self.currency,
            "underlying_symbol": symbol,
            "amount": stake,
            "basis": "stake",
            "multiplier": multiplier,
            "limit_order": {"take_profit": take_profit, "stop_loss": stop_loss},
        }
        r = await self._send({"buy": 1, "price": stake, "parameters": params})
        if "error" in r:
            raise RuntimeError(r["error"].get("message", str(r["error"])))
        return r.get("buy", {}) or {}

    async def get_portfolio(self) -> List[Dict[str, Any]]:
        r = await self._send({"portfolio": 1})
        if "error" in r:
            return []
        return (r.get("portfolio") or {}).get("contracts", []) or []

    async def get_profit_table(self, limit: int = 20) -> List[Dict[str, Any]]:
        r = await self._send({"profit_table": 1, "description": 1, "limit": limit})
        if "error" in r:
            return []
        return (r.get("profit_table") or {}).get("transactions", []) or []

    async def _keepalive_loop(self) -> None:
        """Send an application-level ping to Deriv every 30s to keep the WS alive."""
        try:
            while self.ws is not None:
                await asyncio.sleep(30)
                if self.ws is None:
                    break
                try:
                    await self._send({"ping": 1}, timeout=10)
                except Exception as e:  # noqa: BLE001
                    logger.warning("deriv keepalive ping failed: %s", e)
        except asyncio.CancelledError:
            pass

    async def ping(self) -> Dict[str, Any]:
        return await self._send({"ping": 1})

    async def close(self) -> None:
        if self._keepalive_task and not self._keepalive_task.done():
            self._keepalive_task.cancel()
        if self._recv_task and not self._recv_task.done():
            self._recv_task.cancel()
        if self.ws is not None:
            try:
                await self.ws.close()
            except Exception:  # noqa: BLE001
                pass
        self.ws = None
