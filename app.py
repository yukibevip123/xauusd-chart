import os
import time
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI(title="AUTOBOT KING · XAUUSD Nến Thường Realtime", version="2.0.0")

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
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no"/>
<title>AUTOBOT KING · XAUUSD Nến Thường Realtime</title>
<style>
  :root{
    --bg:#090b10;--panel:#0e1118;--panel2:#141822;--line:#262d3d;
    --txt:#f8fafc;--muted:#94a3b8;--gold:#f5c542;--gold2:#d99e14;
    --green:#22c55e;--red:#ef4444;--blue:#38bdf8;--cyan:#22d3ee;
  }
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
  html,body{margin:0;height:100%;background:var(--bg);color:var(--txt);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;overflow:hidden}
  .app{display:flex;flex-direction:column;height:100dvh;max-width:1400px;margin:0 auto}

  /* Topbar */
  .topbar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 12px;background:var(--panel);border-bottom:1px solid var(--line);flex-shrink:0}
  .sym{display:flex;align-items:center;gap:9px;min-width:0}
  .coin{width:30px;height:30px;border-radius:50%;border:1.5px solid var(--gold);color:var(--gold);display:flex;align-items:center;justify-content:center;font-weight:900;font-size:11px;background:radial-gradient(circle,#2b230d,#12100a);flex-shrink:0}
  .price-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
  .price{font-size:20px;font-weight:900;font-variant-numeric:tabular-nums;letter-spacing:.2px}
  .src{font-size:10px;padding:2px 8px;border-radius:999px;font-weight:800;border:1px solid var(--line);white-space:nowrap}
  .src.mt5{color:#4ade80;border-color:#22c55e66;background:#22c55e1a}
  .src.paxg{color:var(--gold);border-color:#f5c54266;background:#f5c5421a}
  .ohlc{font-size:10.5px;color:var(--muted);font-variant-numeric:tabular-nums;margin-top:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .cdown{font-size:11px;font-weight:800;color:#fda4af;background:#ef44441f;border:1px solid #ef444455;padding:3px 8px;border-radius:7px;font-variant-numeric:tabular-nums;white-space:nowrap}

  /* Timeframe & Toggle rows */
  .tbar{display:flex;gap:6px;padding:7px 12px;background:#0c0f16;border-bottom:1px solid var(--line);align-items:center;flex-shrink:0;overflow-x:auto}
  .tf-grid{display:flex;gap:6px;flex:1}
  .btn-tf{flex:1;min-width:46px;background:var(--panel2);border:1px solid #30374a;color:#cbd5e1;padding:7px 8px;border-radius:9px;font-size:12px;font-weight:800;cursor:pointer;transition:.15s}
  .btn-tf.active{background:linear-gradient(180deg,#ffe066,#d99e14);color:#111;border-color:#ffe066;box-shadow:0 0 12px #f5c54244}

  .togbar{display:flex;gap:6px;padding:6px 12px;background:#0a0d14;border-bottom:1px solid var(--line);align-items:center;flex-shrink:0;overflow-x:auto}
  .btn-tog{display:flex;align-items:center;gap:6px;background:var(--panel2);border:1px solid #30374a;color:#94a3b8;padding:6px 11px;border-radius:9px;font-size:11.5px;font-weight:800;cursor:pointer;white-space:nowrap;flex:1;justify-content:center}
  .btn-tog.on{border-color:#f5c54299;color:#ffe082;background:#f5c54216}
  .btn-tog .chk{display:inline-flex;width:15px;height:15px;border-radius:4px;border:1.5px solid #475569;align-items:center;justify-content:center;font-size:10px}
  .btn-tog.on .chk{background:#d4a359;border-color:#ffd55c;color:#111}
  .btn-ico{background:var(--panel2);border:1px solid #30374a;color:var(--gold);padding:6px 10px;border-radius:9px;font-size:12px;font-weight:800;cursor:pointer;flex-shrink:0}

  /* Views */
  .view{display:none;flex:1;min-height:0;position:relative;overflow-y:auto}
  .view.active{display:flex;flex-direction:column}
  #chartWrap{position:relative;flex:1;min-height:280px;width:100%}
  #chart{position:absolute;inset:0}
  .watermark{position:absolute;left:50%;top:48%;transform:translate(-50%,-50%);font-size:38px;font-weight:900;letter-spacing:3px;color:rgba(245,197,66,0.05);pointer-events:none;user-select:none;z-index:1;white-space:nowrap}

  /* Cards for Overview / Strategy tabs */
  .pad{padding:12px;display:flex;flex-direction:column;gap:10px}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px}
  .card h3{margin:0 0 8px;font-size:13px;color:var(--gold);display:flex;align-items:center;justify-content:space-between}
  .kgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}
  .kpi{background:var(--panel2);border:1px solid #242b3b;border-radius:10px;padding:10px}
  .kpi .lbl{font-size:10.5px;color:var(--muted)}
  .kpi .val{font-size:18px;font-weight:900;margin-top:3px;font-variant-numeric:tabular-nums}
  .lvls{display:grid;grid-template-columns:repeat(5,1fr);gap:6px;text-align:center}
  .lchip{padding:7px 4px;border-radius:8px;font-size:11px;font-weight:800;font-variant-numeric:tabular-nums;background:var(--panel2);border:1px solid var(--line)}
  .lchip.e{color:var(--blue);border-color:#38bdf855}
  .lchip.s{color:#f87171;border-color:#ef444455}
  .lchip.t{color:#4ade80;border-color:#22c55e55}
  .row{display:flex;justify-content:space-between;font-size:12px;padding:5px 0;border-bottom:1px solid #1d2331}
  .row:last-child{border-bottom:none}

  /* Mini signal bar under chart */
  .sigstrip{padding:6px 12px;background:#0c0f16;border-top:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:11px;flex-shrink:0;overflow-x:auto;white-space:nowrap}
  .badge{padding:2px 8px;border-radius:6px;font-weight:800}
  .badge.buy{background:#22c55e22;color:#4ade80;border:1px solid #22c55e55}
  .badge.sell{background:#ef444422;color:#f87171;border:1px solid #ef444455}

  /* Bottom navigation (Horizon King style) */
  .bnav{display:flex;gap:8px;padding:8px 12px 10px;background:#0b0e15;border-top:1px solid var(--line);flex-shrink:0}
  .btab{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;padding:8px 6px;border-radius:12px;background:transparent;border:1px solid transparent;color:#94a3b8;font-size:11px;font-weight:700;cursor:pointer}
  .btab .ic{font-size:16px}
  .btab.active{background:linear-gradient(180deg,#ffe066,#d99e14);color:#111;border-color:#ffe066;box-shadow:0 4px 14px #f5c54244}
  @media(max-width:560px){
    .lvls{grid-template-columns:repeat(3,1fr)}
    .price{font-size:18px}
    .watermark{font-size:26px}
  }
</style>
</head>
<body>
<div class="app">
  <!-- TOPBAR -->
  <div class="topbar">
    <div class="sym">
      <div class="coin">Au</div>
      <div style="min-width:0">
        <div class="price-row">
          <b id="symName" style="font-size:14px">XAUUSD</b>
          <span class="price" id="livePrice">--</span>
          <span class="src paxg" id="srcBadge">● Đang tải...</span>
        </div>
        <div class="ohlc" id="ohlcBar">O: --  H: --  L: --  C: --</div>
      </div>
    </div>
    <div class="cdown" id="countdown">--:--</div>
  </div>

  <!-- TIMEFRAME ROW -->
  <div class="tbar">
    <div class="tf-grid">
      <button class="btn-tf" data-tf="1" onclick="switchTF('1')">M1</button>
      <button class="btn-tf active" data-tf="3" onclick="switchTF('3')">M3</button>
      <button class="btn-tf" data-tf="5" onclick="switchTF('5')">M5</button>
      <button class="btn-tf" data-tf="15" onclick="switchTF('15')">M15</button>
      <button class="btn-tf" data-tf="60" onclick="switchTF('60')">H1</button>
    </div>
  </div>

  <!-- INDICATOR TOGGLES ROW -->
  <div class="togbar">
    <button class="btn-tog on" id="btnInd" onclick="toggleInd()"><span class="chk">✓</span> AUTOBOT</button>
    <button class="btn-tog on" id="btnKtr" onclick="toggleKtr()"><span class="chk">✓</span> PIVOT / KTR</button>
    <button class="btn-tog on" id="btnLvl" onclick="toggleLevels()"><span class="chk">✓</span> ENTRY / SL / TP</button>
    <button class="btn-ico" title="Căn giữa biểu đồ" onclick="resetZoom()">⛶</button>
  </div>

  <!-- VIEW 1: BIỂU ĐỒ -->
  <div class="view active" id="view-chart">
    <div id="chartWrap">
      <div class="watermark">AUTOBOT KING</div>
      <div id="chart"></div>
    </div>
    <div class="sigstrip" id="sigStrip">
      <span style="color:var(--muted)">Đang tính chỉ báo AUTOBOT PRIME trên nến thường...</span>
    </div>
  </div>

  <!-- VIEW 2: TỔNG QUAN -->
  <div class="view" id="view-overview">
    <div class="pad">
      <div class="card">
        <h3><span>📊 TỔNG QUAN THỊ TRƯỜNG</span><span id="ovSession" style="color:#4ade80;font-size:11px">--</span></h3>
        <div class="kgrid">
          <div class="kpi"><div class="lbl">Giá hiện tại</div><div class="val" id="ovPrice" style="color:var(--gold)">--</div></div>
          <div class="kpi"><div class="lbl">Xu hướng EMA 9/21</div><div class="val" id="ovTrend">--</div></div>
          <div class="kpi"><div class="lbl">ADX (12/4)</div><div class="val" id="ovAdx">--</div></div>
          <div class="kpi"><div class="lbl">ATR (14)</div><div class="val" id="ovAtr">--</div></div>
        </div>
      </div>
      <div class="card">
        <h3><span>🧭 MỐC HỖ TRỢ / KHÁNG CỰ (KTR &amp; PIVOT)</span></h3>
        <div id="ovLevels"><div class="row"><span>Đang tải...</span><span>--</span></div></div>
      </div>
      <div class="card">
        <h3><span>📡 THỐNG KÊ TÍN HIỆU TRÊN CHART</span></h3>
        <div id="ovStats"><div class="row"><span>Đang tính...</span><span>--</span></div></div>
      </div>
    </div>
  </div>

  <!-- VIEW 3: CHIẾN LƯỢC -->
  <div class="view" id="view-strategy">
    <div class="pad">
      <div class="card">
        <h3><span>🎯 KẾ HOẠCH LỆNH GẦN NHẤT</span><span id="stBadge" class="badge buy">--</span></h3>
        <div class="lvls" id="stLvls">
          <div class="lchip e">ENTRY<br/>--</div>
          <div class="lchip s">SL<br/>--</div>
          <div class="lchip t">TP1<br/>--</div>
          <div class="lchip t">TP2<br/>--</div>
          <div class="lchip t">TP3<br/>--</div>
        </div>
        <div id="stMeta" style="margin-top:10px;font-size:12px;color:var(--muted)">Chưa có tín hiệu mới.</div>
      </div>
      <div class="card">
        <h3><span>🛡️ BỘ LỌC KỶ LUẬT ĐANG CHẠY</span></h3>
        <div class="row"><span>Loại nến</span><b style="color:#4ade80">Nến thường Realtime (0 trễ HA)</b></div>
        <div class="row"><span>Tín hiệu</span><b>Breakout 20 nến + EMA 9/21</b></div>
        <div class="row"><span>Bộ lọc sức căng</span><b>ADX(12,4) ≥ 20 &amp; thuận DI+/DI-</b></div>
        <div class="row"><span>Mốc KTR</span><b>EMA21 ± 1.5×ATR / ± 2.8×ATR</b></div>
        <div class="row"><span>Tỷ lệ mặc định</span><b>SL $10 | TP1 $5 | TP2 $10 | TP3 $15</b></div>
        <div class="row"><span>Nguồn giá</span><b id="stSrc">--</b></div>
      </div>
    </div>
  </div>

  <!-- BOTTOM NAV -->
  <div class="bnav">
    <button class="btab" data-tab="overview" onclick="switchTab('overview')"><span class="ic">🏠</span>Tổng quan</button>
    <button class="btab active" data-tab="chart" onclick="switchTab('chart')"><span class="ic">📊</span>Biểu đồ</button>
    <button class="btab" data-tab="strategy" onclick="switchTab('strategy')"><span class="ic">🎯</span>Chiến lược</button>
  </div>
</div>

<script src="https://unpkg.com/lightweight-charts@4.1.3/dist/lightweight-charts.standalone.production.js"></script>
<script>
const TF_MAP = {'1':'1m','3':'3m','5':'5m','15':'15m','60':'1h'};
const TF_SEC = {'1':60,'3':180,'5':300,'15':900,'60':3600};
let curTF = '3', curSource = 'none';
let showInd = true, showKtr = true, showLevels = true;
let ws = null, mt5Timer = null;
let lastCandles = [], sigLines = [], ktrLines = [], allSigs = [];
let latestSignal = null, extSignal = null;

const chart = LightweightCharts.createChart(document.getElementById('chart'), {
  layout: { background: { color: '#090b10' }, textColor: '#cbd5e1', fontSize: 11 },
  grid: { vertLines: { color: '#151a24' }, horzLines: { color: '#151a24' } },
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

// Glowing 5-line EMA ribbon (Horizon King style)
const ribbonPeriods = [9, 12, 15, 18, 21];
const ribbonUp = ['#f87171','#fb7185','#f472b6','#fb923c','#f5c542'];
const ribbonSeries = ribbonPeriods.map((p, idx) =>
  chart.addLineSeries({
    color: ribbonUp[idx], lineWidth: idx===0||idx===4 ? 1.8 : 1.0,
    priceLineVisible: false, lastValueVisible: false,
    crosshairMarkerVisible: false
  })
);

function resize(){
  const w = document.getElementById('chartWrap');
  if(w.clientWidth > 0 && w.clientHeight > 0){
    chart.applyOptions({ width: w.clientWidth, height: w.clientHeight });
  }
}
window.addEventListener('resize', resize);
setTimeout(resize, 60);
function resetZoom(){ chart.timeScale().fitContent(); }

function switchTab(t){
  document.querySelectorAll('.btab').forEach(b => b.classList.toggle('active', b.dataset.tab===t));
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  document.getElementById('view-' + t).classList.add('active');
  if(t === 'chart') setTimeout(resize, 40);
}

// Live candle countdown timer
setInterval(() => {
  const sec = TF_SEC[curTF] || 180;
  const now = Math.floor(Date.now() / 1000);
  const rem = sec - (now % sec);
  const m = Math.floor(rem / 60), s = rem % 60;
  document.getElementById('countdown').textContent =
    String(m).padStart(2,'0') + ':' + String(s).padStart(2,'0');
}, 500);

function calcEMA(bars, p){
  if(!bars.length) return [];
  const k = 2 / (p + 1);
  let e = bars[0].close;
  return bars.map((b, i) => {
    e = i === 0 ? b.close : (b.close * k + e * (1 - k));
    return { time: b.time, value: Number(e.toFixed(2)) };
  });
}

function calcATR(bars, len){
  if(bars.length < 2) return 0;
  let r = bars[0].high - bars[0].low;
  const a = 1 / Math.max(len, 1);
  for(let i = 1; i < bars.length; i++){
    const tr = Math.max(bars[i].high - bars[i].low, Math.abs(bars[i].high - bars[i-1].close), Math.abs(bars[i].low - bars[i-1].close));
    r = a * tr + (1 - a) * r;
  }
  return r;
}

function calcDMI(bars, len, sm){
  const aL = 1 / Math.max(len, 1), aS = 1 / Math.max(sm, 1);
  let rTr = 0, rP = 0, rM = 0, rDx = 0;
  const out = bars.map(() => ({ pI: 0, mI: 0, adx: 0 }));
  for(let i = 1; i < bars.length; i++){
    const upM = bars[i].high - bars[i-1].high, dnM = bars[i-1].low - bars[i].low;
    const pdm = (upM > dnM && upM > 0) ? upM : 0;
    const mdm = (dnM > upM && dnM > 0) ? dnM : 0;
    const tr = Math.max(bars[i].high - bars[i].low, Math.abs(bars[i].high - bars[i-1].close), Math.abs(bars[i].low - bars[i-1].close));
    if(i === 1){ rTr = tr; rP = pdm; rM = mdm; }
    else { rTr = aL*tr + (1-aL)*rTr; rP = aL*pdm + (1-aL)*rP; rM = aL*mdm + (1-aL)*rM; }
    const pI = rTr > 0 ? 100*rP/rTr : 0, mI = rTr > 0 ? 100*rM/rTr : 0;
    const dx = 100*Math.abs(pI - mI)/((pI+mI)===0 ? 1 : (pI+mI));
    rDx = (i === 1) ? dx : (aS*dx + (1-aS)*rDx);
    out[i] = { pI, mI, adx: rDx };
  }
  return out;
}

function getSessionVN(){
  const vnH = (new Date().getUTCHours() + 7) % 24;
  if(vnH >= 19 || vnH < 2) return 'Phiên Mỹ (Biến động mạnh)';
  if(vnH >= 14) return 'Phiên Âu (Thanh khoản tốt)';
  return 'Phiên Á (Êm / Sideway)';
}

function calcAutobotSignals(bars){
  if(bars.length < 40) return [];
  const eF = calcEMA(bars, 9), eS = calcEMA(bars, 21), eTrend = calcEMA(bars, 55);
  const dmi = calcDMI(bars, 20, 4);
  const sens = 20, sigs = [];
  let lastIdx = -99, lastSlIdx = -99, lastSlDir = 0;

  // Compute running ATR array for realistic filtering
  const atrArr = new Array(bars.length).fill(2);
  let rAtr = Math.max(bars[0].high - bars[0].low, 0.1);
  const aAtr = 1 / 14;
  for(let i = 1; i < bars.length; i++){
    const tr = Math.max(bars[i].high - bars[i].low, Math.abs(bars[i].high - bars[i-1].close), Math.abs(bars[i].low - bars[i-1].close));
    rAtr = aAtr * tr + (1 - aAtr) * rAtr;
    atrArr[i] = Math.max(rAtr, 0.1);
  }

  for(let i = sens + 2; i < bars.length; i++){
    if(i - lastIdx < 8) continue;
    const b = bars[i], rng = Math.max(b.high - b.low, 0.01);
    const bodyR = Math.abs(b.close - b.open) / rng;
    const upWick = (b.high - Math.max(b.open, b.close)) / rng;
    const loWick = (Math.min(b.open, b.close) - b.low) / rng;
    const atr = atrArr[i];
    const emaDist = (b.close - eS[i].value) / atr;

    let hh = bars[i-1].high, ll = bars[i-1].low, hhP = bars[i-2].high, llP = bars[i-2].low;
    for(let k = 1; k <= sens; k++){
      if(bars[i-k].high > hh) hh = bars[i-k].high;
      if(bars[i-k].low < ll) ll = bars[i-k].low;
      if(bars[i-1-k].high > hhP) hhP = bars[i-1-k].high;
      if(bars[i-1-k].low < llP) llP = bars[i-1-k].low;
    }

    // Chốt chặn chống SL trên nến thường (theo kiểm chứng backtest 2026)
    const rawBuy  = (eF[i].value > eS[i].value) && (b.close > hh) && !(bars[i-1].close > hhP);
    const rawSell = (eF[i].value < eS[i].value) && (b.close < ll) && !(bars[i-1].close < llP);
    const trendBuy  = b.close > eTrend[i].value && eS[i].value >= eTrend[i].value;
    const trendSell = b.close < eTrend[i].value && eS[i].value <= eTrend[i].value;
    const bodyOk = bodyR >= 0.40 && bodyR <= 0.85;

    const okBuy  = rawBuy  && trendBuy  && dmi[i].adx >= 25 && dmi[i].pI > dmi[i].mI && bodyOk && upWick < 0.45 && emaDist <= 2.8 && !(lastSlDir === 1 && (i - lastSlIdx) <= 20);
    const okSell = rawSell && trendSell && dmi[i].adx >= 25 && dmi[i].mI > dmi[i].pI && bodyOk && loWick < 0.45 && emaDist >= -2.8 && !(lastSlDir === -1 && (i - lastSlIdx) <= 20);

    if(okBuy || okSell){
      const ev = okBuy ? 'BUY' : 'SELL', c = b.close, sgn = okBuy ? 1 : -1;
      const sl = c - sgn * 10, tp1 = c + sgn * 5, tp2 = c + sgn * 10, tp3 = c + sgn * 15;
      // Kiểm tra kết quả thực tế (TP1 trước hay SL trước) trên các nến sau
      let outcome = 'OPEN';
      for(let j = i + 1; j < bars.length; j++){
        const hitSL = okBuy ? bars[j].low <= sl : bars[j].high >= sl;
        const hitT1 = okBuy ? bars[j].high >= tp1 : bars[j].low <= tp1;
        if(hitSL){ outcome = 'SL'; lastSlIdx = j; lastSlDir = sgn; break; }
        if(hitT1){ outcome = 'TP1'; break; }
      }
      sigs.push({
        time: b.time, event: ev,
        symbol: curSource === 'mt5' ? 'XAUUSD' : 'PAXGUSDT',
        timeframe: curTF,
        entry: Number(c.toFixed(2)),
        sl: Number(sl.toFixed(2)),
        tp1: Number(tp1.toFixed(2)),
        tp2: Number(tp2.toFixed(2)),
        tp3: Number(tp3.toFixed(2)),
        adx: Number(dmi[i].adx.toFixed(1)),
        outcome,
        note: 'Lọc chặt · ADX ' + dmi[i].adx.toFixed(1) + ' · ' + outcome
      });
      lastIdx = i;
    }
  }
  return sigs;
}

function clearLineArr(arr){
  arr.forEach(p => { try{ candleSeries.removePriceLine(p); }catch(e){} });
  arr.length = 0;
}

function drawKtrAndPivot(bars){
  clearLineArr(ktrLines);
  if(!showKtr || bars.length < 30) return null;
  const e21 = calcEMA(bars, 21);
  const mid = e21[e21.length - 1].value;
  const atr = calcATR(bars, 14);
  let hi = -Infinity, lo = Infinity;
  for(const b of bars.slice(-60)){ if(b.high > hi) hi = b.high; if(b.low < lo) lo = b.low; }
  const cl = bars[bars.length - 1].close;
  const pivot = (hi + lo + cl) / 3;
  const ktrP2 = mid + atr * 2.8;
  const ktrP1 = mid + atr * 1.5;
  const ktrM1 = mid - atr * 1.5;

  const defs = [
    { p: ktrP2, t: 'KTR+2', c: '#facc15', st: LightweightCharts.LineStyle.Dashed },
    { p: pivot, t: 'Pivot', c: '#22d3ee', st: LightweightCharts.LineStyle.Dotted },
    { p: ktrP1, t: 'KTR+1', c: '#84cc16', st: LightweightCharts.LineStyle.Dashed },
    { p: ktrM1, t: 'KTR-1', c: '#4ade80', st: LightweightCharts.LineStyle.Dashed },
  ];
  defs.forEach(d => {
    ktrLines.push(candleSeries.createPriceLine({
      price: Number(d.p.toFixed(2)), color: d.c, lineWidth: 1, lineStyle: d.st,
      axisLabelVisible: true, title: d.t
    }));
  });
  return { ktrP2, pivot, ktrP1, ktrM1, atr };
}

function drawSignalLevels(sig){
  clearLineArr(sigLines);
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
    sigLines.push(candleSeries.createPriceLine({
      price: Number(d.p), color: d.c, lineWidth: d.w, lineStyle: d.st,
      axisLabelVisible: true, title: d.t
    }));
  });
}

function updateUIStats(ktrObj){
  if(!lastCandles.length) return;
  const b = lastCandles[lastCandles.length - 1];
  const eF = calcEMA(lastCandles, 9), eS = calcEMA(lastCandles, 21);
  const up = eF[eF.length - 1].value >= eS[eS.length - 1].value;
  const dmi = calcDMI(lastCandles, 12, 4);
  const curAdx = dmi[dmi.length - 1].adx;
  const atr = calcATR(lastCandles, 14);

  document.getElementById('ovSession').textContent = getSessionVN();
  document.getElementById('ovPrice').textContent = b.close.toFixed(2);
  document.getElementById('ovTrend').textContent = up ? 'TĂNG ▲' : 'GIẢM ▼';
  document.getElementById('ovTrend').style.color = up ? '#4ade80' : '#f87171';
  document.getElementById('ovAdx').textContent = curAdx.toFixed(1);
  document.getElementById('ovAtr').textContent = '$' + atr.toFixed(2);
  document.getElementById('stSrc').textContent = curSource === 'mt5' ? 'MT5 LIVE (Exness)' : 'PAXGUSDT (Binance 24/7)';

  if(ktrObj){
    document.getElementById('ovLevels').innerHTML =
      '<div class="row"><span style="color:#facc15">KTR+2 (Kháng cự mạnh)</span><b>' + ktrObj.ktrP2.toFixed(2) + '</b></div>' +
      '<div class="row"><span style="color:#84cc16">KTR+1 (Kháng cự gần)</span><b>' + ktrObj.ktrP1.toFixed(2) + '</b></div>' +
      '<div class="row"><span style="color:#22d3ee">Pivot (Điểm xoay)</span><b>' + ktrObj.pivot.toFixed(2) + '</b></div>' +
      '<div class="row"><span style="color:#4ade80">KTR-1 (Hỗ trợ gần)</span><b>' + ktrObj.ktrM1.toFixed(2) + '</b></div>';
  }
  const buys = allSigs.filter(s => s.event==='BUY').length;
  const sells = allSigs.filter(s => s.event==='SELL').length;
  const wins = allSigs.filter(s => s.outcome==='TP1').length;
  const losses = allSigs.filter(s => s.outcome==='SL').length;
  const wrTxt = (wins + losses) > 0 ? Math.round(wins * 100 / (wins + losses)) + '% (' + wins + ' TP1 / ' + losses + ' SL)' : 'Chưa đủ lệnh đóng';
  document.getElementById('ovStats').innerHTML =
    '<div class="row"><span>Tổng tín hiệu (' + lastCandles.length + ' nến)</span><b>' + allSigs.length + '</b></div>' +
    '<div class="row"><span style="color:#4ade80">Tín hiệu MUA</span><b>' + buys + '</b></div>' +
    '<div class="row"><span style="color:#f87171">Tín hiệu BÁN</span><b>' + sells + '</b></div>' +
    '<div class="row"><span>Winrate TP1 thực tế</span><b style="color:var(--gold)">' + wrTxt + '</b></div>';

  if(latestSignal){
    const s = latestSignal;
    const isB = s.event === 'BUY';
    document.getElementById('sigStrip').innerHTML =
      '<span class="badge ' + (isB?'buy':'sell') + '">' + (isB?'▲ MUA':'▼ BÁN') + ' ' + s.entry + '</span>' +
      '<span style="color:#f87171">SL ' + s.sl + '</span>' +
      '<span style="color:#4ade80">TP1 ' + s.tp1 + '</span>' +
      '<span style="color:#4ade80">TP2 ' + s.tp2 + '</span>' +
      '<span style="color:#4ade80">TP3 ' + s.tp3 + '</span>';

    const sb = document.getElementById('stBadge');
    sb.className = 'badge ' + (isB?'buy':'sell');
    sb.textContent = (isB?'MUA ':'BÁN ') + s.symbol + ' M' + s.timeframe;
    document.getElementById('stLvls').innerHTML =
      '<div class="lchip e">ENTRY<br/>' + s.entry + '</div>' +
      '<div class="lchip s">SL<br/>' + s.sl + '</div>' +
      '<div class="lchip t">TP1<br/>' + s.tp1 + '</div>' +
      '<div class="lchip t">TP2<br/>' + s.tp2 + '</div>' +
      '<div class="lchip t">TP3<br/>' + s.tp3 + '</div>';
    document.getElementById('stMeta').textContent = s.note || '';
  }
}

function updateOverlays(){
  if(!lastCandles.length) return;
  const eF = calcEMA(lastCandles, 9), eS = calcEMA(lastCandles, 21);
  const up = eF[eF.length - 1].value >= eS[eS.length - 1].value;
  const cols = up
    ? ['#4ade80','#22c55e','#16a34a','#0ea5e9','#38bdf8']
    : ['#ef4444','#f43f5e','#ec4899','#fb923c','#f5c542'];

  ribbonSeries.forEach((sr, idx) => {
    if(showInd){
      sr.applyOptions({ color: cols[idx] });
      sr.setData(calcEMA(lastCandles, ribbonPeriods[idx]));
    } else {
      sr.setData([]);
    }
  });

  if(showInd){
    allSigs = calcAutobotSignals(lastCandles);
    candleSeries.setMarkers(allSigs.map(s => ({
      time: s.time,
      position: s.event === 'BUY' ? 'belowBar' : 'aboveBar',
      color: s.event === 'BUY' ? '#22c55e' : '#ef4444',
      shape: s.event === 'BUY' ? 'arrowUp' : 'arrowDown',
      text: (s.event === 'BUY' ? 'MUA' : 'BÁN') + (s.outcome && s.outcome !== 'OPEN' ? '·' + s.outcome : '')
    })));
    const active = extSignal || (allSigs.length ? allSigs[allSigs.length - 1] : null);
    if(active){ latestSignal = active; drawSignalLevels(active); }
  } else {
    candleSeries.setMarkers([]);
    if(extSignal){ latestSignal = extSignal; drawSignalLevels(extSignal); }
  }

  const ktrObj = drawKtrAndPivot(lastCandles);
  updateUIStats(ktrObj);
}

function updateHeader(b){
  if(!b) return;
  const el = document.getElementById('livePrice');
  el.textContent = Number(b.close).toFixed(2);
  el.style.color = b.close >= b.open ? '#4ade80' : '#f87171';
  document.getElementById('ohlcBar').textContent =
    'O:' + b.open.toFixed(2) + ' H:' + b.high.toFixed(2) + ' L:' + b.low.toFixed(2) + ' C:' + b.close.toFixed(2);
}

function setSrc(src, sym){
  curSource = src;
  const b = document.getElementById('srcBadge');
  const s = document.getElementById('symName');
  if(src === 'mt5'){
    b.className = 'src mt5'; b.textContent = '● MT5 LIVE'; s.textContent = sym || 'XAUUSD';
  } else {
    b.className = 'src paxg'; b.textContent = '● PAXG 24/7'; s.textContent = 'XAUUSD≈PAXG';
  }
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
      open: parseFloat(k[1]), high: parseFloat(k[2]), low: parseFloat(k[3]), close: parseFloat(k[4])
    }));
    lastCandles = bars;
    candleSeries.setData(bars);
    setSrc('paxg', 'PAXGUSDT');
    updateHeader(bars[bars.length - 1]);
    updateOverlays();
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
        open: parseFloat(k.o), high: parseFloat(k.h), low: parseFloat(k.l), close: parseFloat(k.c)
      };
      candleSeries.update(bar);
      if(lastCandles.length && lastCandles[lastCandles.length-1].time === bar.time) lastCandles[lastCandles.length-1] = bar;
      else lastCandles.push(bar);
      updateHeader(bar);
      updateOverlays();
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
      setSrc('mt5', d.symbol);
      updateHeader(bars[bars.length - 1]);
      updateOverlays();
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
  }, 8000);
}

function switchTF(tf){
  curTF = tf;
  document.querySelectorAll('.btn-tf').forEach(b => b.classList.toggle('active', b.dataset.tf === tf));
  loadFeed(tf);
}
function toggleInd(){
  showInd = !showInd;
  document.getElementById('btnInd').classList.toggle('on', showInd);
  updateOverlays();
}
function toggleKtr(){
  showKtr = !showKtr;
  document.getElementById('btnKtr').classList.toggle('on', showKtr);
  updateOverlays();
}
function toggleLevels(){
  showLevels = !showLevels;
  document.getElementById('btnLvl').classList.toggle('on', showLevels);
  drawSignalLevels(latestSignal);
}
async function loadSig(){
  try{
    const r = await fetch('/api/signal');
    const d = await r.json();
    if(d.signal){ extSignal = d.signal; latestSignal = d.signal; drawSignalLevels(d.signal); updateUIStats(null); }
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
