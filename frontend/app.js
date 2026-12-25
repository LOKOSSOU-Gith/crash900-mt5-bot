const fields = ["derivToken","derivAppId","botUrl","accountMode","symbol","timeframe","stake","multiplier","tpUsd","slUsd","adxPeriod","adxLow","adxHigh"];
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

function botUrl() { return (els.botUrl.value || "https://crash900-mt5-bot-1.onrender.com").replace(/\/$/, ""); }

function cfgPayload() {
  const c = save();
  return {
    token: c.derivToken,
    app_id: c.derivAppId || "1089",
    account_mode: c.accountMode || "demo",
    symbol: c.symbol,
    timeframe: c.timeframe,
    stake: parseFloat(c.stake),
    multiplier: parseFloat(c.multiplier),
    take_profit: parseFloat(c.tpUsd),
    stop_loss: parseFloat(c.slUsd),
    adx_period: parseInt(c.adxPeriod, 10),
    adx_low: parseFloat(c.adxLow),
    adx_high: parseFloat(c.adxHigh),
  };
}

function logLine(msg) {
  const log = document.getElementById("log");
  const d = document.createElement("div");
  d.textContent = msg;
  log.appendChild(d);
  log.scrollTop = log.scrollHeight;
}

document.getElementById("clearLog").addEventListener("click", () => {
  document.getElementById("log").innerHTML = "";
});

document.getElementById("play").addEventListener("click", async () => {
  const payload = cfgPayload();
  logLine("Demarrage du robot en mode " + (payload.account_mode || "demo") + "...");
  try {
    await fetch(botUrl() + "/config", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const r = await fetch(botUrl() + "/start", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ config: payload }),
    });
    const j = await r.json();
    logLine(j.message || JSON.stringify(j));
    if (j.ok) {
      document.getElementById("botStatus").textContent = "en marche";
      document.getElementById("botStatus").style.color = "#2dd4bf";
    }
  } catch (e) {
    logLine("Erreur bot: " + e.message + " (le service bot tourne-t-il sur " + botUrl() + " ?)");
  }
});

document.getElementById("stop").addEventListener("click", async () => {
  try {
    const r = await fetch(botUrl() + "/stop", { method: "POST" });
    const j = await r.json();
    logLine(j.message || JSON.stringify(j));
    document.getElementById("botStatus").textContent = "arrete";
    document.getElementById("botStatus").style.color = "#8a93a6";
  } catch (e) {
    logLine("Erreur stop: " + e.message);
  }
});

async function poll() {
  try {
    const r = await fetch(botUrl() + "/status");
    if (r.ok) {
      const j = await r.json();
      document.getElementById("botStatus").textContent = j.running ? "en marche" : "arrete";
      document.getElementById("botStatus").style.color = j.running ? "#2dd4bf" : "#8a93a6";
      document.getElementById("statTrades").textContent = (j.trades || []).length;
      document.getElementById("statOpen").textContent = j.open_contract_id || "-";
      if (j.last_error) {
        // show once
      }
    }
  } catch (e) {}
}
setInterval(poll, 3000);
