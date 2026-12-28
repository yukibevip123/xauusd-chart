import os
import time
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI(title="XAUUSD Nến Thường Realtime Chart", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

API_SECRET = os.getenv("CHART_SECRET", "").strip()
MT5_FEED_STALE_SEC = 90

_MT5_CANDLES: dict[str, dict] = {}
_LATEST_SIGNAL: Optional[dict] = None


class CandleBar(BaseModel):
    time: int
    open: float
    high: float
    low: float
    close: float


class CandleUploadPayload(BaseModel):
    secret: Optional[str] = None
    symbol: str = "XAUUSD"
    tf: str = "3"
    candles: list[CandleBar]


class SignalLevelPayload(BaseModel):
    secret: Optional[str] = None
    event: str = "BUY"
    symbol: str = "XAUUSD"
    timeframe: str = "3"
    entry: float
    sl: Optional[float] = None
    tp1: Optional[float] = None
    tp2: Optional[float] = None
    tp3: Optional[float] = None
    note: str = ""


def _check_secret(secret: Optional[str]) -> None:
    if API_SECRET and secret != API_SECRET:
        raise HTTPException(status_code=401, detail="Invalid secret")


@app.get("/health")
def health():
    return {"ok": True, "mt5_tfs": list(_MT5_CANDLES.keys()), "has_signal": _LATEST_SIGNAL is not None}


@app.post("/api/candles")
def upload_candles(payload: CandleUploadPayload):
    _check_secret(payload.secret)
    tf = str(payload.tf).strip()
    bars = sorted(
        [{"time": int(c.time), "open": float(c.open), "high": float(c.high), "low": float(c.low), "close": float(c.close)} for c in payload.candles],
        key=lambda x: x["time"],
    )
    dedup = []
    for b in bars:
        if dedup and dedup[-1]["time"] == b["time"]:
            dedup[-1] = b
        else:
            dedup.append(b)
    _MT5_CANDLES[tf] = {
        "updated_at": time.time(),
        "symbol": payload.symbol,
        "candles": dedup[-300:],
    }
    return {"ok": True, "tf": tf, "count": len(_MT5_CANDLES[tf]["candles"])}


@app.get("/api/candles")
def get_candles(tf: str = "3"):
    entry = _MT5_CANDLES.get(str(tf).strip())
    if entry and (time.time() - entry["updated_at"]) <= MT5_FEED_STALE_SEC and entry["candles"]:
        return {
            "source": "mt5",
            "symbol": entry["symbol"],
            "age_sec": round(time.time() - entry["updated_at"], 1),
            "candles": entry["candles"],
        }
    return {"source": "none", "symbol": "PAXGUSDT", "age_sec": None, "candles": []}


@app.post("/api/signal")
def post_signal(payload: SignalLevelPayload):
    global _LATEST_SIGNAL
    _check_secret(payload.secret)
    _LATEST_SIGNAL = {
        "event": payload.event.upper(),
        "symbol": payload.symbol,
        "timeframe": payload.timeframe,
        "entry": payload.entry,
        "sl": payload.sl,
        "tp1": payload.tp1,
        "tp2": payload.tp2,
        "tp3": payload.tp3,
        "note": payload.note,
        "ts": int(time.time()),
    }
    return {"ok": True, "signal": _LATEST_SIGNAL}


@app.get("/api/signal")
def get_signal():
    return {"signal": _LATEST_SIGNAL}


CHART_HTML = r"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1"/>
<title>XAUUSD · Biểu đồ Nến Thường Realtime</title>
<style>
  :root{--bg:#0b0d12;--panel:#0e121a;--line:#262d3d;--txt:#f1f5f9;--muted:#94a3b8;--gold:#f5c542;--green:#22c55e;--red:#ef4444;--blue:#38bdf8}
  *{box-sizing:border-box}
  html,body{margin:0;height:100%;background:var(--bg);color:var(--txt);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
  .app{display:flex;flex-direction:column;height:100vh}
  .topbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;padding:10px 14px;background:var(--panel);border-bottom:1px solid var(--line)}
  .sym{display:flex;align-items:center;gap:10px}
  .coin{width:30px;height:30px;border-radius:50%;border:1.5px solid var(--gold);color:var(--gold);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:12px;background:#1a170c}
  .price{font-size:21px;font-weight:800;font-variant-numeric:tabular-nums}
  .src{font-size:11px;padding:3px 9px;border-radius:999px;font-weight:700;border:1px solid var(--line)}
  .src.mt5{color:#4ade80;border-color:#22c55e66;background:#22c55e18}
  .src.paxg{color:var(--gold);border-color:#f5c54266;background:#f5c54218}
  .ohlc{font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums;margin-top:2px}
  .tbar{display:flex;gap:6px;flex-wrap:wrap;padding:8px 14px;background:#0c0f16;border-bottom:1px solid var(--line);align-items:center}
  .btn{background:#151a24;border:1px solid #2b3345;color:#cbd5e1;padding:6px 12px;border-radius:8px;font-size:12px;font-weight:700;cursor:pointer}
  .btn.tf.active{background:linear-gradient(180deg,#ffd55c,#d99e14);color:#111;border-color:#ffd55c}
  .btn.tog.on{border-color:#f5c54299;color:#ffd55c;background:#f5c54216}
  .spacer{flex:1}
  #chartWrap{position:relative;flex:1;min-height:360px;width:100%}
  #chart{position:absolute;inset:0}
  .sigbar{padding:10px 14px;background:var(--panel);border-top:1px solid var(--line);display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between}
  .lvls{display:flex;gap:6px;flex-wrap:wrap;font-size:12px;font-variant-numeric:tabular-nums}
  .chip{padding:4px 9px;border-radius:6px;font-weight:700;background:#151a24;border:1px solid var(--line)}
  .chip.entry{color:var(--blue);border-color:#38bdf855}
  .chip.sl{color:#f87171;border-color:#ef444455}
  .chip.tp{color:#4ade80;border-color:#22c55e55}
  .muted{font-size:11px;color:var(--muted)}
</style>
</head>
<body>
<div class="app">
  <div class="topbar">
    <div class="sym">
      <div class="coin">Au</div>
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <b id="symName" style="font-size:15px">XAUUSD</b>
          <span class="price" id="livePrice">--</span>
          <span class="src paxg" id="srcBadge">● Đang tải...</span>
        </div>
        <div class="ohlc" id="ohlcBar">O: --  H: --  L: --  C: --</div>
      </div>
    </div>
    <button class="btn" onclick="resetZoom()">Căn giữa biểu đồ</button>
  </div>

  <div class="tbar">
    <button class="btn tf" data-tf="1" onclick="switchTF('1')">M1</button>
    <button class="btn tf active" data-tf="3" onclick="switchTF('3')">M3</button>
    <button class="btn tf" data-tf="5" onclick="switchTF('5')">M5</button>
    <button class="btn tf" data-tf="15" onclick="switchTF('15')">M15</button>
    <button class="btn tf" data-tf="60" onclick="switchTF('60')">H1</button>
    <div class="spacer"></div>
    <button class="btn tog on" id="btnEma" onclick="toggleEMA()">✓ EMA 9/21</button>
    <button class="btn tog on" id="btnInd" onclick="toggleInd()">✓ AUTOBOT PRIME</button>
    <button class="btn tog on" id="btnLvl" onclick="toggleLevels()">✓ ENTRY / SL / TP</button>
  </div>

  <div id="chartWrap"><div id="chart"></div></div>

  <div class="sigbar" id="sigBar">
    <span class="muted">Đang chờ tín hiệu Entry / SL / TP (có thể gửi qua POST /api/signal)...</span>
  </div>
</div>

<script src="https://unpkg.com/lightweight-charts@4.1.3/dist/lightweight-charts.standalone.production.js"></script>
<script>
const TF_MAP = {'1':'1m','3':'3m','5':'5m','15':'15m','60':'1h'};
let curTF = '3';
let curSource = 'none';
let showEMA = true;
let showInd = true;
let showLevels = true;
let ws = null;
let mt5Timer = null;
let lastCandles = [];
let priceLines = [];
let latestSignal = null;
let extSignal = null;

const chart = LightweightCharts.createChart(document.getElementById('chart'), {
  layout: { background: { color: '#0b0d12' }, textColor: '#cbd5e1', fontSize: 11 },
  grid: { vertLines: { color: '#181e2a' }, horzLines: { color: '#181e2a' } },
  crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
  rightPriceScale: { borderColor: '#262d3d' },
  timeScale: { borderColor: '#262d3d', timeVisible: true, secondsVisible: false },
  localization: { locale: 'vi-VN' }
});
const candleSeries = chart.addCandlestickSeries({
  upColor: '#22c55e', downColor: '#ef4444',
  borderUpColor: '#22c55e', borderDownColor: '#ef4444',
  wickUpColor: '#22c55e', wickDownColor: '#ef4444',
  priceFormat: { type: 'price', precision: 2, minMove: 0.01 }
});
const emaFast = chart.addLineSeries({ color: '#38bdf8', lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false });
const emaSlow = chart.addLineSeries({ color: '#f5c542', lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false });

function resize(){
  const w = document.getElementById('chartWrap');
  chart.applyOptions({ width: w.clientWidth, height: w.clientHeight });
}
window.addEventListener('resize', resize);
setTimeout(resize, 50);
function resetZoom(){ chart.timeScale().fitContent(); }

function calcEMA(bars, p){
  if(!bars.length) return [];
  const k = 2 / (p + 1);
  let e = bars[0].close;
  return bars.map((b, i) => {
    e = i === 0 ? b.close : (b.close * k + e * (1 - k));
    return { time: b.time, value: Number(e.toFixed(2)) };
  });
}
function calcDMI(bars, len, sm){
  const aL = 1 / Math.max(len, 1);
  const aS = 1 / Math.max(sm, 1);
  let rTr = 0, rP = 0, rM = 0, rDx = 0;
  const out = bars.map(() => ({ pI: 0, mI: 0, adx: 0 }));
  for(let i = 1; i < bars.length; i++){
    const upM = bars[i].high - bars[i-1].high;
    const dnM = bars[i-1].low - bars[i].low;
    const pdm = (upM > dnM && upM > 0) ? upM : 0;
    const mdm = (dnM > upM && dnM > 0) ? dnM : 0;
    const tr = Math.max(bars[i].high - bars[i].low, Math.abs(bars[i].high - bars[i-1].close), Math.abs(bars[i].low - bars[i-1].close));
    if(i === 1){ rTr = tr; rP = pdm; rM = mdm; }
    else { rTr = aL*tr + (1-aL)*rTr; rP = aL*pdm + (1-aL)*rP; rM = aL*mdm + (1-aL)*rM; }
    const pI = rTr > 0 ? 100 * rP / rTr : 0;
    const mI = rTr > 0 ? 100 * rM / rTr : 0;
    const dx = 100 * Math.abs(pI - mI) / ((pI + mI) === 0 ? 1 : (pI + mI));
    rDx = (i === 1) ? dx : (aS*dx + (1-aS)*rDx);
    out[i] = { pI, mI, adx: rDx };
  }
  return out;
}

function calcAutobotSignals(bars){
  if(bars.length < 30) return [];
  const eF = calcEMA(bars, 9);
  const eS = calcEMA(bars, 21);
  const dmi = calcDMI(bars, 12, 4);
  const sens = 20;
  const sigs = [];
  let lastIdx = -99;
  for(let i = sens + 2; i < bars.length; i++){
    if(i - lastIdx < 3) continue;
    let hh = bars[i-1].high, ll = bars[i-1].low;
    let hhP = bars[i-2].high, llP = bars[i-2].low;
    for(let k = 1; k <= sens; k++){
      if(bars[i-k].high > hh) hh = bars[i-k].high;
      if(bars[i-k].low  < ll) ll = bars[i-k].low;
      if(bars[i-1-k].high > hhP) hhP = bars[i-1-k].high;
      if(bars[i-1-k].low  < llP) llP = bars[i-1-k].low;
    }
    const rawBuy  = (eF[i].value > eS[i].value) && (bars[i].close > hh) && !(bars[i-1].close > hhP);
    const rawSell = (eF[i].value < eS[i].value) && (bars[i].close < ll) && !(bars[i-1].close < llP);
    const okBuy  = rawBuy  && dmi[i].adx >= 20 && dmi[i].pI > dmi[i].mI;
    const okSell = rawSell && dmi[i].adx >= 20 && dmi[i].mI > dmi[i].pI;
    if(okBuy || okSell){
      const ev = okBuy ? 'BUY' : 'SELL';
      const c = bars[i].close;
      const sgn = okBuy ? 1 : -1;
      sigs.push({
        time: bars[i].time,
        event: ev,
        symbol: curSource === 'mt5' ? 'XAUUSD' : 'PAXGUSDT',
        timeframe: curTF,
        entry: Number(c.toFixed(2)),
        sl: Number((c - sgn * 10).toFixed(2)),
        tp1: Number((c + sgn * 5).toFixed(2)),
        tp2: Number((c + sgn * 10).toFixed(2)),
        tp3: Number((c + sgn * 15).toFixed(2)),
        adx: Number(dmi[i].adx.toFixed(1)),
        note: 'Nến thường · ADX ' + dmi[i].adx.toFixed(1)
      });
      lastIdx = i;
    }
  }
  return sigs;
}

function renderSigBar(s){
  if(!s) return;
  document.getElementById('sigBar').innerHTML =
    '<div><b>' + (s.event==='BUY'?'🟢 MUA ':'🔴 BÁN ') + (s.symbol||'XAUUSD') + ' M' + (s.timeframe||curTF) + '</b> <span class="muted">' + (s.note||'') + '</span></div>' +
    '<div class="lvls">' +
      '<span class="chip entry">Entry: ' + s.entry + '</span>' +
      '<span class="chip sl">SL: ' + (s.sl??'—') + '</span>' +
      '<span class="chip tp">TP1: ' + (s.tp1??'—') + '</span>' +
      '<span class="chip tp">TP2: ' + (s.tp2??'—') + '</span>' +
      '<span class="chip tp">TP3: ' + (s.tp3??'—') + '</span>' +
    '</div>';
}

function updateOverlays(){
  if(showEMA && lastCandles.length){
    emaFast.setData(calcEMA(lastCandles, 9));
    emaSlow.setData(calcEMA(lastCandles, 21));
  } else {
    emaFast.setData([]); emaSlow.setData([]);
  }
  if(showInd && lastCandles.length){
    const sigs = calcAutobotSignals(lastCandles);
    candleSeries.setMarkers(sigs.map(s => ({
      time: s.time,
      position: s.event === 'BUY' ? 'belowBar' : 'aboveBar',
      color: s.event === 'BUY' ? '#22c55e' : '#ef4444',
      shape: s.event === 'BUY' ? 'arrowUp' : 'arrowDown',
      text: s.event === 'BUY' ? 'MUA' : 'BÁN'
    })));
    const active = extSignal || (sigs.length ? sigs[sigs.length - 1] : null);
    if(active){
      latestSignal = active;
      drawLevels(active);
      renderSigBar(active);
    }
  } else {
    candleSeries.setMarkers([]);
    if(extSignal){ latestSignal = extSignal; drawLevels(extSignal); renderSigBar(extSignal); }
  }
}
function updateHeader(b){
  if(!b) return;
  const el = document.getElementById('livePrice');
  el.textContent = Number(b.close).toFixed(2);
  el.style.color = b.close >= b.open ? '#4ade80' : '#f87171';
  document.getElementById('ohlcBar').textContent =
    'O: ' + b.open.toFixed(2) + '  H: ' + b.high.toFixed(2) + '  L: ' + b.low.toFixed(2) + '  C: ' + b.close.toFixed(2);
}
function setSrc(src, sym){
  curSource = src;
  const b = document.getElementById('srcBadge');
  const s = document.getElementById('symName');
  if(src === 'mt5'){
    b.className = 'src mt5';
    b.textContent = '● MT5 LIVE (Giá thật)';
    s.textContent = sym || 'XAUUSD';
  } else {
    b.className = 'src paxg';
    b.textContent = '● PAXGUSDT (Dự phòng 24/7)';
    s.textContent = 'XAUUSD ≈ PAXG';
  }
}
function clearLines(){
  priceLines.forEach(p => { try{ candleSeries.removePriceLine(p); }catch(e){} });
  priceLines = [];
}
function drawLevels(sig){
  clearLines();
  if(!showLevels || !sig) return;
  const defs = [
    { p: sig.sl,    t: 'SL',                       c: '#ef4444', st: LightweightCharts.LineStyle.Solid,  w: 2 },
    { p: sig.entry, t: 'ENTRY ' + (sig.event||''), c: '#38bdf8', st: LightweightCharts.LineStyle.Solid,  w: 2 },
    { p: sig.tp1,   t: 'TP1',                      c: '#22c55e', st: LightweightCharts.LineStyle.Dashed, w: 1 },
    { p: sig.tp2,   t: 'TP2',                      c: '#10b981', st: LightweightCharts.LineStyle.Dashed, w: 1 },
    { p: sig.tp3,   t: 'TP3',                      c: '#4ade80', st: LightweightCharts.LineStyle.Solid,  w: 2 },
  ];
  defs.forEach(d => {
    if(d.p == null || isNaN(Number(d.p))) return;
    priceLines.push(candleSeries.createPriceLine({
      price: Number(d.p), color: d.c, lineWidth: d.w, lineStyle: d.st,
      axisLabelVisible: true, title: d.t
    }));
  });
}
function stopFeeds(){
  if(ws){ try{ ws.close(); }catch(e){} ws = null; }
  if(mt5Timer){ clearInterval(mt5Timer); mt5Timer = null; }
}
async function startBinance(tf){
  const iv = TF_MAP[tf] || '3m';
  try{
    const r = await fetch('https://api.binance.com/api/v3/klines?symbol=PAXGUSDT&interval=' + iv + '&limit=200');
    const raw = await r.json();
    const bars = raw.map(k => ({
      time: Math.floor(k[0]/1000) + 7*3600,
      open: parseFloat(k[1]), high: parseFloat(k[2]),
      low: parseFloat(k[3]),  close: parseFloat(k[4])
    }));
    lastCandles = bars;
    candleSeries.setData(bars);
    updateOverlays();
    updateHeader(bars[bars.length-1]);
    setSrc('paxg', 'PAXGUSDT');
    chart.timeScale().fitContent();
  }catch(e){}
  try{
    ws = new WebSocket('wss://stream.binance.com:9443/ws/paxgusdt@kline_' + iv);
    ws.onmessage = (ev) => {
      if(curSource !== 'paxg') return;
      const k = JSON.parse(ev.data).k;
      if(!k) return;
      const bar = {
        time: Math.floor(k.t/1000) + 7*3600,
        open: parseFloat(k.o), high: parseFloat(k.h),
        low: parseFloat(k.l),  close: parseFloat(k.c)
      };
      candleSeries.update(bar);
      if(lastCandles.length && lastCandles[lastCandles.length-1].time === bar.time) lastCandles[lastCandles.length-1] = bar;
      else lastCandles.push(bar);
      updateOverlays();
      updateHeader(bar);
    };
  }catch(e){}
}
async function tryMT5(tf, initial){
  try{
    const r = await fetch('/api/candles?tf=' + encodeURIComponent(tf));
    const d = await r.json();
    if(d.source === 'mt5' && d.candles && d.candles.length){
      if(ws){ try{ ws.close(); }catch(e){} ws = null; }
      const bars = d.candles.map(b => ({ time: b.time + 7*3600, open: b.open, high: b.high, low: b.low, close: b.close }));
      lastCandles = bars;
      candleSeries.setData(bars);
      updateOverlays();
      updateHeader(bars[bars.length-1]);
      setSrc('mt5', d.symbol);
      if(initial) chart.timeScale().fitContent();
      return true;
    }
  }catch(e){}
  return false;
}
async function loadFeed(tf){
  stopFeeds();
  const hasMT5 = await tryMT5(tf, true);
  if(!hasMT5) await startBinance(tf);
  mt5Timer = setInterval(async () => {
    const ok = await tryMT5(curTF, false);
    if(!ok && curSource === 'mt5') await startBinance(curTF);
  }, 10000);
}
function switchTF(tf){
  curTF = tf;
  document.querySelectorAll('.btn.tf').forEach(b => b.classList.toggle('active', b.dataset.tf === tf));
  loadFeed(tf);
}
function toggleEMA(){
  showEMA = !showEMA;
  const b = document.getElementById('btnEma');
  b.classList.toggle('on', showEMA);
  b.textContent = (showEMA ? '✓ ' : '') + 'EMA 9/21';
  updateOverlays();
}
function toggleInd(){
  showInd = !showInd;
  const b = document.getElementById('btnInd');
  b.classList.toggle('on', showInd);
  b.textContent = (showInd ? '✓ ' : '') + 'AUTOBOT PRIME';
  updateOverlays();
}
function toggleLevels(){
  showLevels = !showLevels;
  const b = document.getElementById('btnLvl');
  b.classList.toggle('on', showLevels);
  b.textContent = (showLevels ? '✓ ' : '') + 'ENTRY / SL / TP';
  drawLevels(latestSignal);
}
async function loadSig(){
  try{
    const r = await fetch('/api/signal');
    const d = await r.json();
    const s = d.signal;
    if(!s) return;
    extSignal = s;
    latestSignal = s;
    drawLevels(s);
    renderSigBar(s);
  }catch(e){}
}
loadFeed(curTF);
loadSig();
setInterval(loadSig, 8000);
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    return CHART_HTML
