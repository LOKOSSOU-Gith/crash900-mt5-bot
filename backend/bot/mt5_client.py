"""Client for the meta-docker MT5 bridge REST API."""
import requests


class MT5Client:
    def __init__(self, base_url, api_key):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({"X-API-Key": api_key})

    def _get(self, path, params=None):
        r = self.session.get(self.base_url + path, params=params, timeout=15)
        r.raise_for_status()
        return r.json()

    def _post(self, path, json=None, params=None):
        r = self.session.post(self.base_url + path, json=json, params=params, timeout=15)
        r.raise_for_status()
        return r.json()

    def health(self):
        # health endpoint does not require auth
        r = requests.get(self.base_url + "/health", timeout=10)
        r.raise_for_status()
        return r.json()

    def account(self):
        return self._get("/account")

    def select_symbol(self, symbol, enable=True):
        return self._post(f"/symbols/{symbol}/select", params={"enable": str(enable).lower()})

    def rates(self, symbol, timeframe="M1", count=100):
        return self._get(f"/rates/{symbol}", params={"timeframe": timeframe, "count": count})

    def positions(self, symbol=None):
        params = {"symbol": symbol} if symbol else None
        return self._get("/positions", params=params)

    def market_order(self, symbol, side, volume, sl=None, tp=None, deviation=20, comment="crash900-bot"):
        body = {"symbol": symbol, "side": side, "volume": volume, "deviation": deviation, "comment": comment}
        if sl is not None:
            body["sl"] = sl
        if tp is not None:
            body["tp"] = tp
        return self._post("/orders/market", json=body)

    def close_position(self, ticket, deviation=20):
        return self._post(f"/positions/{ticket}/close", params={"deviation": deviation})
