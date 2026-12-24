const BOT_URL = "http://localhost:8080";

const fields = ["bridgeUrl","bridgeKey","mt5Login","mt5Password","mt5Server","symbol","timeframe","lot","tpUsd","slUsd","adxPeriod"];
const els = {};
fields.forEach(f => { els[f] = document.getElementById(f); });

function load() {
  try {
    const saved = JSON.parse(localStorage.getItem("crash900_config") || "{}");
    Object.keys(saved).forEach(k => { if (els[k]) els[k].value = saved[k]; });
  } catch (e) {}
}
function save() {
  const cfg = {};
  fields.forEach(f => { cfg[f] = els[f].value; });
  localStorage.setItem("crash900_config", JSON.stringify(cfg));
  return cfg;
}
load();

function cfgPayload() {
  const c = save();
  return {
    bridge_url: c.bridgeUrl,
    bridge_key: c.bridgeKey,
    symbol: c.symbol,
    timeframe: c.timeframe,
    lot: parseFloat(c.lot),
    tp_usd: parseFloat(c.tpUsd),
    sl_usd: parseFloat(c.slUsd),
    adx_period: parseInt(c.adxPeriod, 10),
  };
}

function logLine(msg) {
  const log = document.getElementById("log");
  const d = document.createElement("div");
  d.textContent = msg;
  log.appendChild(d);
  log.scrollTop = log.scrollHeight;
}

document.getElementById("testConn").addEventListener("click", async () => {
  save();
  const url = els.bridgeUrl.value.replace(/\/$/, "");
  const key = els.bridgeKey.value;
  const badge = document.getElementById("connStatus");
  try {
    const r = await fetch(url + "/health");
    const j = await r.json();
    if (j.connected) {
      badge.textContent = "connecte (session " + j.session + ")";
      badge.style.color = "#2dd4bf";
    } else {
      badge.textContent = "bridge up, terminal non connecte";
      badge.style.color = "#fbbf24";
    }
    // try account
    try {
      const ar = await fetch(url + "/account", { headers: { "X-API-Key": key } });
      if (ar.ok) {
        const a = await ar.json();
        logLine("Compte: " + a.login + " " + a.server + " balance=" + a.balance);
      }
    } catch (e) {}
  } catch (e) {
    badge.textContent = "erreur: " + e.message;
    badge.style.color = "#f87171";
  }
});

document.getElementById("play").addEventListener("click", async () => {
  const payload = cfgPayload();
  logLine("Demarrage du robot...");
  try {
    // save config to bot
    await fetch(BOT_URL + "/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const r = await fetch(BOT_URL + "/start", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const j = await r.json();
    logLine(j.message || JSON.stringify(j));
    if (j.ok) {
      document.getElementById("botStatus").textContent = "en marche";
      document.getElementById("botStatus").style.color = "#2dd4bf";
    }
  } catch (e) {
    logLine("Erreur bot: " + e.message + " (le service bot tourne-t-il sur " + BOT_URL + " ?)");
  }
});

document.getElementById("stop").addEventListener("click", async () => {
  try {
    const r = await fetch(BOT_URL + "/stop", { method: "POST" });
    const j = await r.json();
    logLine(j.message || JSON.stringify(j));
    document.getElementById("botStatus").textContent = "arrete";
    document.getElementById("botStatus").style.color = "#8a93a6";
  } catch (e) {
    logLine("Erreur stop: " + e.message);
  }
});

document.getElementById("clearLog").addEventListener("click", () => {
  document.getElementById("log").innerHTML = "";
});

// poll status
async function poll() {
  try {
    const r = await fetch(BOT_URL + "/status");
    if (r.ok) {
      const j = await r.json();
      document.getElementById("botStatus").textContent = j.status || (j.running ? "en marche" : "arrete");
      const s = j.stats || {};
      document.getElementById("statTrades").textContent = s.trades ?? 0;
      document.getElementById("statWins").textContent = s.wins ?? 0;
      document.getElementById("statLosses").textContent = s.losses ?? 0;
      document.getElementById("statPnl").textContent = (s.pnl ?? 0).toFixed(2);
      if (Array.isArray(j.log)) {
        const logEl = document.getElementById("log");
        // only append new lines
        // simple: rebuild tail
      }
    }
  } catch (e) {}
}
setInterval(poll, 3000);
