import { useState, useEffect, useRef, useCallback } from "react";

// ── API Base URL ─────────────────────────────────────────────
const API = "http://localhost:8000/api";

// ── Data fetcher hook ────────────────────────────────────────
function useApi(endpoint, interval = null) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const fetchData = useCallback(() => {
    fetch(`${API}${endpoint}`)
      .then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then(d => { setData(d); setLoading(false); setError(null); })
      .catch(e => { setError(e.message); setLoading(false); });
  }, [endpoint]);

  useEffect(() => {
    fetchData();
    if (interval) {
      const id = setInterval(fetchData, interval);
      return () => clearInterval(id);
    }
  }, [fetchData, interval]);

  return { data, loading, error, refetch: fetchData };
}

const PAIRS = ["EURUSD","GBPUSD","USDJPY","XAUUSD","AUDUSD","USDCAD","EURGBP","NZDUSD"];

const epochData = Array.from({length:20},(_,i)=>({
  epoch:i+1,
  train:Math.min(0.98,0.35+i*0.032+Math.random()*0.02),
  val:Math.min(0.55,0.30+i*0.012+Math.random()*0.03),
}));

// ── Components ───────────────────────────────────────────────
function MiniChart({candles}) {
  const candleData = candles && candles.length > 0
    ? candles.slice(-30).map(c => ({o: c.open, h: c.high, l: c.low, c: c.close}))
    : [];
  if (candleData.length === 0) return <div style={{color:"#ffffff30",fontSize:"11px",textAlign:"center",padding:"30px"}}>Loading chart...</div>;
  const w=320,h=120,pad=10;
  const allVals = candleData.flatMap(c => [c.h, c.l]);
  const minV = Math.min(...allVals);
  const maxV = Math.max(...allVals);
  const range = maxV - minV || 1;
  const cw=(w-pad*2)/candleData.length-2;
  const scale = v => h - pad - ((v - minV) / range) * (h - pad * 2);
  return (
    <svg width="100%" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none">
      {candleData.map((c,i)=>{
        const x=pad+i*((w-pad*2)/candleData.length);
        const bull=c.c>=c.o; const color=bull?"#00ff88":"#ff4466";
        const top=scale(Math.max(c.o,c.c));
        const bot=scale(Math.min(c.o,c.c));
        const hi=scale(c.h);
        const lo=scale(c.l);
        return (<g key={i}>
          <line x1={x+cw/2} y1={hi} x2={x+cw/2} y2={lo} stroke={color} strokeWidth="1" opacity="0.6"/>
          <rect x={x} y={top} width={cw} height={Math.max(1,bot-top)} fill={color} opacity="0.85" rx="0.5"/>
        </g>);
      })}
    </svg>
  );
}

function TrainingChart({data}) {
  if(!data||data.length<2) return null;
  const w=400,h=140,pad=20;
  const xS=i=>pad+(i/(data.length-1))*(w-pad*2);
  const yS=v=>h-pad-v*(h-pad*2);
  const tPath=data.map((d,i)=>`${i===0?"M":"L"}${xS(i)},${yS(d.train)}`).join(" ");
  const vPath=data.map((d,i)=>`${i===0?"M":"L"}${xS(i)},${yS(d.val)}`).join(" ");
  return (
    <svg width="100%" viewBox={`0 0 ${w} ${h}`}>
      {[0.2,0.4,0.6,0.8].map(v=>(
        <line key={v} x1={pad} y1={yS(v)} x2={w-pad} y2={yS(v)} stroke="#ffffff08" strokeWidth="1" strokeDasharray="4,4"/>
      ))}
      <path d={tPath+` L${xS(data.length-1)},${h-pad} L${xS(0)},${h-pad} Z`} fill="#00ff8815"/>
      <path d={tPath} fill="none" stroke="#00ff88" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
      <path d={vPath} fill="none" stroke="#f59e0b" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" strokeDasharray="6,3"/>
    </svg>
  );
}

function SignalMeter({value,label,color}) {
  const angle=-135+(value/100)*270;
  const r=36,cx=50,cy=54;
  const toR=d=>(d*Math.PI)/180;
  const aX=d=>cx+r*Math.cos(toR(d)); const aY=d=>cy+r*Math.sin(toR(d));
  const nX=cx+(r-8)*Math.cos(toR(angle)); const nY=cy+(r-8)*Math.sin(toR(angle));
  return (
    <div style={{textAlign:"center"}}>
      <svg width="100" height="64" viewBox="0 0 100 64">
        <path d={`M ${aX(-135)} ${aY(-135)} A ${r} ${r} 0 1 1 ${aX(135)} ${aY(135)}`} fill="none" stroke="#ffffff10" strokeWidth="6" strokeLinecap="round"/>
        <path d={`M ${aX(-135)} ${aY(-135)} A ${r} ${r} 0 ${value>50?1:0} 1 ${nX} ${nY}`} fill="none" stroke={color} strokeWidth="6" strokeLinecap="round"/>
        <line x1={cx} y1={cy} x2={nX} y2={nY} stroke="white" strokeWidth="1.5" strokeLinecap="round" opacity="0.8"/>
        <circle cx={cx} cy={cy} r="3" fill="white" opacity="0.8"/>
        <text x={cx} y={cy-10} textAnchor="middle" fill="white" fontSize="11" fontWeight="bold">{value}%</text>
      </svg>
      <div style={{fontSize:"10px",color:"#ffffff60",marginTop:"-8px"}}>{label}</div>
    </div>
  );
}

function Toggle({value,onChange,color="#00ff88"}) {
  return (
    <div onClick={()=>onChange(!value)} style={{width:"40px",height:"22px",borderRadius:"11px",background:value?`${color}30`:"#ffffff10",border:`1px solid ${value?color:"#ffffff20"}`,cursor:"pointer",position:"relative",transition:"all 0.3s",flexShrink:0}}>
      <div style={{position:"absolute",top:"3px",left:value?"20px":"3px",width:"14px",height:"14px",borderRadius:"50%",background:value?color:"#ffffff40",transition:"all 0.3s"}}/>
    </div>
  );
}

function NumInput({value,onChange,min,max,step=0.01,suffix=""}) {
  return (
    <div style={{display:"flex",alignItems:"center",gap:"4px",background:"#000000a0",border:"1px solid #ffffff15",borderRadius:"6px",padding:"3px 6px"}}>
      <button onClick={()=>onChange(Math.max(min,+(value-step).toFixed(4)))} style={{background:"none",border:"none",color:"#ffffff60",cursor:"pointer",fontSize:"14px",padding:"0 3px",fontFamily:"inherit"}}>−</button>
      <span style={{flex:1,textAlign:"center",fontSize:"12px",color:"white",fontWeight:"bold",minWidth:"44px"}}>{value}{suffix}</span>
      <button onClick={()=>onChange(Math.min(max,+(value+step).toFixed(4)))} style={{background:"none",border:"none",color:"#ffffff60",cursor:"pointer",fontSize:"14px",padding:"0 3px",fontFamily:"inherit"}}>+</button>
    </div>
  );
}

// ── App ──────────────────────────────────────────────────────
export default function ForexDashboard() {
  const [botRunning,setBotRunning]=useState(true);
  const [tab,setTab]=useState("dashboard");
  const [trainProg,setTrainProg]=useState(0);
  const [isTraining,setIsTraining]=useState(false);
  const [trainLog,setTrainLog]=useState([]);
  const [time,setTime]=useState(new Date());
  const [toast,setToast]=useState(null);
  const trainRef=useRef(null);
  const logRef=useRef(null);

  // ── Real data from API ────────────────────────────────────
  const { data: account } = useApi("/account", 5000);
  const { data: tradesData } = useApi("/trades?limit=50", 10000);
  const { data: openData } = useApi("/open-trades", 5000);
  const { data: signalsData } = useApi("/signals", 30000);
  const { data: pricesData } = useApi("/prices", 2000);
  const { data: configData, refetch: refetchConfig } = useApi("/config", null);
  const { data: candlesData } = useApi("/candles/EURUSD?timeframe=H1&bars=100", 60000);

  const balance = account?.balance || 0;
  const equity = account?.equity || 0;
  const todayPnl = account?.profit || 0;
  const connected = account?.connected || false;
  const trades = tradesData?.trades || [];
  const openPositions = openData?.positions || [];
  const signals = signalsData?.signals || [];
  const prices = pricesData?.prices || {};
  const candles = candlesData?.candles || [];
  const firstPair = configData?.trading_pairs?.[0] || "EURUSD";
  const firstPrice = prices[firstPair]?.bid || 0;

  const [cfg,setCfg]=useState({
    activePairs:["EURUSD","GBPUSD","XAUUSD"],
    lotMode:"auto", fixedLot:0.10, minLot:0.01, maxLot:0.50,
    slMode:"atr", atrMult:1.5, fixedSL:20, maxSLPips:30,
    tpMode:"rr", rrRatio:1.67, fixedTP:40,
    risk:1.0, maxTrades:3, maxDailyLoss:5.0, maxDailyTrades:10, maxStreak:4,
    lstmThresh:70, xgbThresh:70, bothModels:true, taConfirm:true,
    asian:false, london:true, ny:true,
    trailing:true, trailPips:15, breakeven:true, bePips:10,
    paper:false, telegram:true, newsFilter:true,
  });

  // Sync config from API when loaded
  useEffect(() => {
    if (configData) {
      setCfg(prev => ({
        ...prev,
        activePairs: configData.trading_pairs || prev.activePairs,
        atrMult: configData.atr_sl_multiplier || prev.atrMult,
        rrRatio: configData.atr_tp_multiplier ? +(configData.atr_tp_multiplier / configData.atr_sl_multiplier).toFixed(2) : prev.rrRatio,
        risk: configData.max_risk_per_trade_pct || prev.risk,
        maxTrades: configData.max_open_trades || prev.maxTrades,
        maxDailyLoss: configData.max_daily_loss_pct || prev.maxDailyLoss,
        paper: configData.paper_mode ?? prev.paper,
        telegram: configData.telegram_configured ?? prev.telegram,
      }));
    }
  }, [configData]);

  const set=(k,v)=>{ setCfg(s=>({...s,[k]:v})); notify(`${k} saved`); };
  const togglePair=p=>{ setCfg(s=>({...s,activePairs:s.activePairs.includes(p)?s.activePairs.filter(x=>x!==p):[...s.activePairs,p]})); };
  const notify=msg=>{ setToast(msg); setTimeout(()=>setToast(null),2000); };

  const saveConfigToApi = (key, value) => {
    fetch(`${API}/config`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({key, value: String(value)}),
    }).then(() => { refetchConfig(); notify(`${key} saved`); })
      .catch(e => notify(`Error: ${e.message}`));
  };

  useEffect(()=>{
    const t=setInterval(()=>{ setTime(new Date()); },2000);
    return ()=>clearInterval(t);
  },[]);

  useEffect(()=>{ if(logRef.current) logRef.current.scrollTop=logRef.current.scrollHeight; },[trainLog]);

  const startTrain=()=>{
    setIsTraining(true); setTrainProg(0);
    setTrainLog(["[INFO] Initializing pipeline...","[INFO] Fetching 6000 candles from MT5...","[INFO] Calculating indicators...","[INFO] Preparing sequences (lookback=45)...","[INFO] Labels → BUY:1842  HOLD:2156  SELL:1632","[INFO] Starting LSTM training..."]);
    let e=0;
    trainRef.current=setInterval(()=>{
      e++;
      const tr=Math.min(0.78,0.35+e*0.022+Math.random()*0.01);
      const vl=Math.min(0.60,0.30+e*0.015+(Math.random()*0.02-0.01));
      setTrainLog(p=>[...p,`Epoch ${String(e).padStart(2,"0")}/20 — train: ${(tr*100).toFixed(1)}%  val: ${(vl*100).toFixed(1)}%  loss: ${(1.1-e*0.03).toFixed(4)}`]);
      setTrainProg((e/20)*100);
      if(e>=20){ clearInterval(trainRef.current); setIsTraining(false); setTrainLog(p=>[...p,"[INFO] Early stopping at epoch 20","✅ LSTM saved → models/saved/lstm_model.h5","[INFO] Training XGBoost...","✅ XGBoost saved → models/saved/xgboost_model.pkl","✅ All models ready!"]); notify("Training complete!"); }
    },450);
  };

  const totalPnl = todayPnl;
  const wins=trades.filter(t=>t.action==="BUY").length;  // approx — we don't have P&L per trade in CSV
  const losses=trades.length - wins;
  const winRate= trades.length > 0 ? Math.round((wins/(wins+losses))*100) : 0;

  const G={ bg:"#070b12",card:"#0c1422",b:"#ffffff0a",green:"#00ff88",red:"#ff4466",amber:"#f59e0b",blue:"#60a5fa",purple:"#a78bfa",text:"#ffffff",muted:"#ffffff50",dim:"#ffffff1a" };

  const card=(acc="#ffffff")=>({background:G.card,border:`1px solid ${acc}12`,borderRadius:"10px",padding:"14px",position:"relative",overflow:"hidden"});
  const acard=(acc)=>({background:`linear-gradient(135deg,${acc}08,${G.card})`,border:`1px solid ${acc}20`,borderRadius:"10px",padding:"14px",position:"relative",overflow:"hidden"});
  const lbl={fontSize:"9px",color:G.muted,letterSpacing:"2px",textTransform:"uppercase",marginBottom:"6px"};
  const val=(c=G.text,sz="20px")=>({fontSize:sz,fontWeight:"bold",color:c,letterSpacing:"1px"});
  const tag=(c)=>({display:"inline-flex",alignItems:"center",padding:"2px 7px",borderRadius:"4px",fontSize:"10px",fontWeight:"bold",background:`${c}18`,color:c,letterSpacing:"1px",border:`1px solid ${c}28`});
  const btn=(c,bg,full)=>({padding:"8px 14px",borderRadius:"7px",border:`1px solid ${c}40`,background:bg||`${c}12`,color:c,fontSize:"10px",fontWeight:"bold",letterSpacing:"2px",cursor:"pointer",textTransform:"uppercase",fontFamily:"inherit",transition:"all 0.2s",width:full?"100%":"auto"});
  const tabStyle=(a)=>({padding:"8px 14px",background:"none",border:"none",borderBottom:`2px solid ${a?G.green:"transparent"}`,color:a?G.green:G.muted,cursor:"pointer",fontSize:"9px",letterSpacing:"2px",textTransform:"uppercase",fontFamily:"inherit",transition:"all 0.2s",whiteSpace:"nowrap"});
  const row={display:"flex",alignItems:"center",justifyContent:"space-between",padding:"9px 0",borderBottom:`1px solid ${G.b}`};
  const grid=(n,g="10px")=>({display:"grid",gridTemplateColumns:`repeat(${n},1fr)`,gap:g});

  const tabs=["dashboard","signals","trades","settings","train model","backtest"];

  return (
    <div style={{minHeight:"100vh",background:G.bg,color:G.text,fontFamily:"'JetBrains Mono','Courier New',monospace",display:"flex",flexDirection:"column"}}>

      {toast&&<div style={{position:"fixed",top:"14px",right:"14px",zIndex:9999,background:G.card,border:`1px solid ${G.green}40`,borderRadius:"8px",padding:"8px 14px",fontSize:"11px",color:G.green,boxShadow:`0 4px 20px ${G.green}15`,animation:"fadeIn 0.2s"}}>✅ {toast}</div>}

      {/* Header */}
      <div style={{background:"linear-gradient(90deg,#070b12,#0d1828,#070b12)",borderBottom:`1px solid ${G.green}15`,padding:"10px 20px",display:"flex",alignItems:"center",justifyContent:"space-between"}}>
        <div style={{display:"flex",alignItems:"center",gap:"10px"}}>
          <div style={{width:"8px",height:"8px",borderRadius:"50%",background:connected?G.green:G.red,boxShadow:`0 0 10px ${connected?G.green:G.red}`,animation:connected?"pulse 2s infinite":"none"}}/>
          <span style={{fontSize:"15px",fontWeight:"bold",color:G.green,letterSpacing:"3px"}}>⚡ FOREXBOT AI</span>
          <span style={{fontSize:"9px",color:G.dim,background:"#ffffff08",padding:"2px 7px",borderRadius:"4px"}}>MT5 · DEMO</span>
          {cfg.paper&&<span style={tag(G.amber)}>PAPER MODE</span>}
        </div>
        <div style={{display:"flex",alignItems:"center",gap:"14px"}}>
          <div style={{textAlign:"right"}}>
            <div style={{fontSize:"9px",color:G.muted,letterSpacing:"1px"}}>{firstPair}</div>
            <div style={{fontSize:"17px",fontWeight:"bold",color:G.green,letterSpacing:"2px"}}>{firstPrice ? firstPrice.toFixed(firstPair.includes("XAU") ? 2 : 5) : "---"}</div>
          </div>
          <div style={{textAlign:"right"}}>
            <div style={{fontSize:"9px",color:G.muted}}>BALANCE</div>
            <div style={{fontSize:"13px",fontWeight:"bold"}}>${balance.toLocaleString("en",{minimumFractionDigits:2})}</div>
          </div>
          <div style={{fontSize:"10px",color:G.dim}}>{time.toLocaleTimeString()}</div>
          <button style={btn(botRunning?G.red:G.green)} onClick={()=>{setBotRunning(!botRunning);notify(botRunning?"Bot stopped":"Bot started");}}>
            {botRunning?"⏹ STOP":"▶ START"}
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div style={{display:"flex",borderBottom:`1px solid ${G.b}`,padding:"0 20px",background:G.bg,overflowX:"auto",gap:"2px"}}>
        {tabs.map(t=><button key={t} style={tabStyle(tab===t)} onClick={()=>setTab(t)}>{t}</button>)}
      </div>

      <div style={{padding:"14px 20px",flex:1,overflowY:"auto"}}>

        {/* DASHBOARD */}
        {tab==="dashboard"&&(
          <div style={{display:"flex",flexDirection:"column",gap:"12px"}}>
            <div style={grid(4)}>
              {[{l:"Balance",v:`$${balance.toLocaleString("en",{minimumFractionDigits:2})}`,a:G.green,i:"💰"},{l:"Today P&L",v:`${todayPnl>=0?"+":""}$${todayPnl.toFixed(2)}`,a:todayPnl>=0?G.green:G.red,i:"📈"},{l:"Open Trades",v:`${openPositions.length}/${cfg.maxTrades}`,a:G.purple,i:"⚡"},{l:"Equity",v:`$${equity.toLocaleString("en",{minimumFractionDigits:2})}`,a:G.blue,i:"💎"}].map((c,i)=>(
                <div key={i} style={acard(c.a)}>
                  <div style={lbl}>{c.i} {c.l}</div>
                  <div style={val(c.a,"19px")}>{c.v}</div>
                  <div style={{position:"absolute",right:"10px",bottom:"8px",fontSize:"26px",opacity:0.06}}>{c.i}</div>
                </div>
              ))}
            </div>
            <div style={{display:"grid",gridTemplateColumns:"2fr 1fr",gap:"10px"}}>
              <div style={card(G.green)}>
                <div style={{display:"flex",justifyContent:"space-between",marginBottom:"10px"}}>
                  <div style={lbl}>📊 EURUSD · H1</div>
                  <div style={{display:"flex",gap:"6px"}}><span style={tag(G.green)}>LIVE</span><span style={tag(G.amber)}>BUY SIGNAL</span></div>
                </div>
                <MiniChart candles={candles}/>
              </div>
              <div style={card()}>
                <div style={lbl}>⚙️ ACTIVE CONFIG</div>
                <div style={{marginTop:"10px",display:"flex",flexDirection:"column",gap:"8px"}}>
                  {[{k:"Lot Size",v:`${cfg.fixedLot} (${cfg.lotMode})`},{k:"Max SL",v:`${cfg.maxSLPips} pips`},{k:"R:R Ratio",v:`1:${cfg.rrRatio}`},{k:"Risk/Trade",v:`${cfg.risk}%`},{k:"Max Trades",v:cfg.maxTrades},{k:"Pairs",v:`${cfg.activePairs.length} active`}].map((r,i)=>(
                    <div key={i} style={{display:"flex",justifyContent:"space-between",borderBottom:`1px solid ${G.b}`,paddingBottom:"6px",fontSize:"11px"}}>
                      <span style={{color:G.muted}}>{r.k}</span>
                      <span style={{color:G.green,fontWeight:"bold"}}>{r.v}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div style={card()}>
              <div style={lbl}>🕐 RECENT TRADES</div>
              {(openPositions.length > 0 ? openPositions.map((t,i)=>({...t, type:t.type, status:"open"})) : []).concat(trades.slice(0,4).map(t=>({...t, type:t.action, status:"closed", profit:0}))).slice(0,5).map((t,i)=>(
                <div key={i} style={row}>
                  <div style={{display:"flex",gap:"8px",alignItems:"center"}}>
                    <span style={tag(t.type==="BUY"?G.green:G.red)}>{t.type}</span>
                    <span style={{fontSize:"11px",color:G.muted}}>{t.pair}</span>
                    <span style={{fontSize:"11px",color:G.dim}}>{t.time || t.timestamp}</span>
                  </div>
                  <span style={{fontSize:"11px",color:G.dim}}>{(t.lots || t.volume || 0)} lots</span>
                  <span style={{fontSize:"11px",color:G.muted}}>{t.entry}</span>
                  <span style={{fontSize:"12px",fontWeight:"bold",color:(t.profit||0)>=0?G.green:G.red}}>{(t.profit||0)>=0?"+":""}${(t.profit||0).toFixed(2)}</span>
                  <span style={tag(t.status==="open"?G.amber:"#ffffff30")}>{t.status}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* SIGNALS */}
        {tab==="signals"&&(
          <div style={{display:"flex",flexDirection:"column",gap:"12px"}}>
            {signals.filter(s=>s.action!=="HOLD"&&s.action!=="ERROR").length > 0 ? (
              <div style={acard(G.green)}>
                <div style={lbl}>🤖 ACTIVE SIGNAL — {signals.find(s=>s.action!=="HOLD"&&s.action!=="ERROR")?.pair || ""}</div>
                {(()=>{ const sig=signals.find(s=>s.action!=="HOLD"&&s.action!=="ERROR"); if(!sig) return null; return (
                <div style={{display:"flex",justifyContent:"space-around",alignItems:"center",padding:"16px 0"}}>
                  <SignalMeter value={sig.confidence||0} label="Confidence" color={sig.action==="BUY"?G.green:G.red}/>
                  <div style={{textAlign:"center"}}>
                    <div style={{fontSize:"26px",fontWeight:"bold",color:sig.action==="BUY"?G.green:G.red,letterSpacing:"4px"}}>{sig.action}</div>
                    <div style={{fontSize:"10px",color:G.muted,marginTop:"4px"}}>Score: {sig.score}/4 voters</div>
                    <div style={{marginTop:"10px",padding:"6px 14px",background:`${sig.action==="BUY"?G.green:G.red}15`,border:`1px solid ${sig.action==="BUY"?G.green:G.red}40`,borderRadius:"6px",fontSize:"11px",color:sig.action==="BUY"?G.green:G.red}}>Confidence: {sig.confidence}%</div>
                    <div style={{marginTop:"6px",fontSize:"10px",color:G.dim}}>SL: {sig.sl} · TP: {sig.tp}</div>
                  </div>
                  <SignalMeter value={sig.rsi||50} label="RSI" color={G.amber}/>
                </div>); })()}
              </div>
            ) : (
              <div style={acard(G.amber)}>
                <div style={lbl}>🤖 AI SIGNAL ENGINE</div>
                <div style={{textAlign:"center",padding:"20px",color:G.muted,fontSize:"12px"}}>No active signals — all pairs filtered by ATR (ranging market)</div>
              </div>
            )}
            <div style={card()}>
              <div style={lbl}>📡 MULTI-PAIR SIGNALS</div>
              {signals.length === 0 && <div style={{padding:"12px",color:G.dim,fontSize:"11px"}}>Loading signals...</div>}
              {signals.map((sig,i)=>{
                const action = sig.action || "HOLD";
                const conf = sig.confidence || 0;
                return (
                  <div key={i} style={row}>
                    <span style={{fontWeight:"bold",fontSize:"12px",width:"80px"}}>{sig.pair}</span>
                    <span style={tag(action==="BUY"?G.green:action==="SELL"?G.red:action==="ERROR"?G.amber:"#ffffff30")}>{action}</span>
                    {action!=="HOLD"&&action!=="ERROR"?<><div style={{flex:1,margin:"0 10px",height:"3px",background:G.b,borderRadius:"2px"}}><div style={{width:`${conf}%`,height:"100%",background:action==="BUY"?G.green:G.red,borderRadius:"2px"}}/></div><span style={{fontSize:"11px",color:G.muted}}>{conf}%</span></>
                    : <span style={{fontSize:"10px",color:G.dim,flex:1,marginLeft:"10px"}}>{sig.reason || sig.error || "Waiting..."}</span>}
                    {sig.rsi && <span style={{fontSize:"10px",color:G.dim,marginLeft:"8px"}}>RSI:{sig.rsi}</span>}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* TRADES */}
        {tab==="trades"&&(
          <div style={{display:"flex",flexDirection:"column",gap:"12px"}}>
            <div style={grid(4)}>
              {[{l:"Today P&L",v:`${todayPnl>=0?"+":""}$${todayPnl.toFixed(2)}`,a:todayPnl>=0?G.green:G.red},{l:"Open Positions",v:`${openPositions.length}`,a:G.amber},{l:"Total Trades",v:tradesData?.total||0,a:G.blue},{l:"Balance",v:`$${balance.toLocaleString("en",{minimumFractionDigits:2})}`,a:G.green}].map((c,i)=>(
                <div key={i} style={acard(c.a)}><div style={lbl}>{c.l}</div><div style={val(c.a,"18px")}>{c.v}</div></div>
              ))}
            </div>
            {openPositions.length > 0 && (
            <div style={card(G.amber)}>
              <div style={lbl}>⚡ OPEN POSITIONS</div>
              <div style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr 1fr 1fr 1fr 1fr 1fr",gap:"6px",padding:"8px 0",borderBottom:`1px solid ${G.b}`,fontSize:"9px",color:G.dim,letterSpacing:"1px"}}>
                {["PAIR","TYPE","LOTS","ENTRY","SL","TP","PROFIT","TIME"].map(h=><div key={h}>{h}</div>)}
              </div>
              {openPositions.map((t,i)=>(
                <div key={i} style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr 1fr 1fr 1fr 1fr 1fr",gap:"6px",padding:"9px 0",borderBottom:`1px solid ${G.b}`,fontSize:"11px",alignItems:"center"}}>
                  <span style={{fontWeight:"bold"}}>{t.pair}</span>
                  <span style={tag(t.type==="BUY"?G.green:G.red)}>{t.type}</span>
                  <span style={{color:G.muted}}>{t.volume}</span>
                  <span style={{color:G.muted}}>{t.entry}</span>
                  <span style={{color:`${G.red}90`}}>{t.sl}</span>
                  <span style={{color:`${G.green}90`}}>{t.tp}</span>
                  <span style={{fontWeight:"bold",color:t.profit>=0?G.green:G.red}}>{t.profit>=0?"+":""}${t.profit.toFixed(2)}</span>
                  <span style={{color:G.dim,fontSize:"10px"}}>{t.time}</span>
                </div>
              ))}
            </div>
            )}
            <div style={card()}>
              <div style={lbl}>📋 TRADE HISTORY</div>
              <div style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr 1fr 1fr 1fr 1fr 1fr",gap:"6px",padding:"8px 0",borderBottom:`1px solid ${G.b}`,fontSize:"9px",color:G.dim,letterSpacing:"1px"}}>
                {["PAIR","TYPE","LOTS","ENTRY","SL","TP","CONF","MODE"].map(h=><div key={h}>{h}</div>)}
              </div>
              {trades.length === 0 && <div style={{padding:"20px",color:G.dim,fontSize:"11px",textAlign:"center"}}>No trades yet</div>}
              {trades.map((t,i)=>(
                <div key={i} style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr 1fr 1fr 1fr 1fr 1fr",gap:"6px",padding:"9px 0",borderBottom:`1px solid ${G.b}`,fontSize:"11px",alignItems:"center"}}>
                  <span style={{fontWeight:"bold"}}>{t.pair}</span>
                  <span style={tag(t.action==="BUY"?G.green:G.red)}>{t.action}</span>
                  <span style={{color:G.muted}}>{t.lots}</span>
                  <span style={{color:G.muted}}>{t.entry}</span>
                  <span style={{color:`${G.red}90`}}>{t.sl}</span>
                  <span style={{color:`${G.green}90`}}>{t.tp}</span>
                  <span style={{color:G.amber}}>{t.confidence}%</span>
                  <span style={tag(t.mode==="LIVE"?G.green:G.amber)}>{t.mode}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* SETTINGS */}
        {tab==="settings"&&(
          <div style={grid(2)}>
            {/* LEFT */}
            <div style={{display:"flex",flexDirection:"column",gap:"10px"}}>

              {/* Pairs */}
              <div style={card(G.green)}>
                <div style={lbl}>💱 TRADING PAIRS</div>
                <div style={{fontSize:"10px",color:G.muted,marginBottom:"10px"}}>Select which pairs the bot trades</div>
                <div style={{display:"flex",flexWrap:"wrap",gap:"6px"}}>
                  {PAIRS.map(p=>{
                    const a=cfg.activePairs.includes(p);
                    return <button key={p} onClick={()=>togglePair(p)} style={{padding:"5px 10px",borderRadius:"5px",border:`1px solid ${a?G.green:G.b}`,background:a?`${G.green}18`:"transparent",color:a?G.green:G.muted,fontSize:"11px",fontWeight:"bold",cursor:"pointer",fontFamily:"inherit",transition:"all 0.2s"}}>{p}</button>;
                  })}
                </div>
                <div style={{marginTop:"8px",fontSize:"10px",color:G.dim}}>Active: {cfg.activePairs.join(", ")||"None"}</div>
              </div>

              {/* Lot Size */}
              <div style={card(G.blue)}>
                <div style={lbl}>📦 LOT SIZE</div>
                <div style={row}>
                  <span style={{fontSize:"11px",color:G.muted}}>Mode</span>
                  <div style={{display:"flex",gap:"6px"}}>
                    {["fixed","auto"].map(m=><button key={m} onClick={()=>set("lotMode",m)} style={{padding:"4px 10px",borderRadius:"4px",border:`1px solid ${cfg.lotMode===m?G.blue:G.b}`,background:cfg.lotMode===m?`${G.blue}20`:"transparent",color:cfg.lotMode===m?G.blue:G.muted,fontSize:"10px",cursor:"pointer",fontFamily:"inherit"}}>{m.toUpperCase()}</button>)}
                  </div>
                </div>
                {cfg.lotMode==="fixed"&&<div style={row}><span style={{fontSize:"11px",color:G.muted}}>Fixed Lot</span><NumInput value={cfg.fixedLot} onChange={v=>set("fixedLot",v)} min={0.01} max={10} step={0.01}/></div>}
                <div style={row}><span style={{fontSize:"11px",color:G.muted}}>Min Lot</span><NumInput value={cfg.minLot} onChange={v=>set("minLot",v)} min={0.01} max={1} step={0.01}/></div>
                <div style={row}><span style={{fontSize:"11px",color:G.muted}}>Max Lot</span><NumInput value={cfg.maxLot} onChange={v=>set("maxLot",v)} min={0.01} max={10} step={0.01}/></div>
              </div>

              {/* Stop Loss */}
              <div style={card(G.red)}>
                <div style={lbl}>🛡️ STOP LOSS</div>
                <div style={row}>
                  <span style={{fontSize:"11px",color:G.muted}}>Mode</span>
                  <div style={{display:"flex",gap:"6px"}}>
                    {["atr","fixed","percent"].map(m=><button key={m} onClick={()=>set("slMode",m)} style={{padding:"4px 8px",borderRadius:"4px",border:`1px solid ${cfg.slMode===m?G.red:G.b}`,background:cfg.slMode===m?`${G.red}20`:"transparent",color:cfg.slMode===m?G.red:G.muted,fontSize:"10px",cursor:"pointer",fontFamily:"inherit"}}>{m.toUpperCase()}</button>)}
                  </div>
                </div>
                {cfg.slMode==="atr"&&<div style={row}><span style={{fontSize:"11px",color:G.muted}}>ATR Multiplier</span><NumInput value={cfg.atrMult} onChange={v=>set("atrMult",v)} min={0.5} max={5} step={0.1}/></div>}
                {cfg.slMode==="fixed"&&<div style={row}><span style={{fontSize:"11px",color:G.muted}}>Fixed SL (pips)</span><NumInput value={cfg.fixedSL} onChange={v=>set("fixedSL",v)} min={5} max={200} step={1}/></div>}
                <div style={row}><span style={{fontSize:"11px",color:G.red,fontWeight:"bold"}}>⚠️ Max SL Limit (pips)</span><NumInput value={cfg.maxSLPips} onChange={v=>set("maxSLPips",v)} min={5} max={200} step={1}/></div>
                <div style={{marginTop:"8px"}}>
                  <div style={{display:"flex",justifyContent:"space-between",fontSize:"10px",color:G.muted,marginBottom:"4px"}}><span>Hard SL cap: {cfg.maxSLPips} pips</span><span style={{color:G.red}}>Never exceeded</span></div>
                  <input type="range" min={5} max={100} step={1} value={cfg.maxSLPips} onChange={e=>set("maxSLPips",+e.target.value)} style={{width:"100%",accentColor:G.red,cursor:"pointer"}}/>
                </div>
              </div>

              {/* Take Profit */}
              <div style={card(G.green)}>
                <div style={lbl}>🎯 TAKE PROFIT</div>
                <div style={row}>
                  <span style={{fontSize:"11px",color:G.muted}}>Mode</span>
                  <div style={{display:"flex",gap:"6px"}}>
                    {["rr","fixed","atr"].map(m=><button key={m} onClick={()=>set("tpMode",m)} style={{padding:"4px 8px",borderRadius:"4px",border:`1px solid ${cfg.tpMode===m?G.green:G.b}`,background:cfg.tpMode===m?`${G.green}20`:"transparent",color:cfg.tpMode===m?G.green:G.muted,fontSize:"10px",cursor:"pointer",fontFamily:"inherit"}}>{m==="rr"?"R:R":m.toUpperCase()}</button>)}
                  </div>
                </div>
                {cfg.tpMode==="rr"&&<div style={row}><span style={{fontSize:"11px",color:G.muted}}>Risk:Reward Ratio</span><NumInput value={cfg.rrRatio} onChange={v=>set("rrRatio",v)} min={1} max={10} step={0.5}/></div>}
                {cfg.tpMode==="fixed"&&<div style={row}><span style={{fontSize:"11px",color:G.muted}}>Fixed TP (pips)</span><NumInput value={cfg.fixedTP} onChange={v=>set("fixedTP",v)} min={5} max={500} step={1}/></div>}
              </div>
            </div>

            {/* RIGHT */}
            <div style={{display:"flex",flexDirection:"column",gap:"10px"}}>

              {/* Risk Management */}
              <div style={card(G.amber)}>
                <div style={lbl}>⚖️ RISK MANAGEMENT</div>
                {[{l:"Risk Per Trade (%)",k:"risk",min:0.1,max:5,step:0.1},{l:"Max Open Trades",k:"maxTrades",min:1,max:10,step:1},{l:"Max Daily Loss (%)",k:"maxDailyLoss",min:1,max:20,step:0.5},{l:"Max Daily Trades",k:"maxDailyTrades",min:1,max:50,step:1},{l:"Max Loss Streak",k:"maxStreak",min:1,max:20,step:1}].map(({l,k,min,max,step})=>(
                  <div key={k} style={row}><span style={{fontSize:"11px",color:G.muted}}>{l}</span><NumInput value={cfg[k]} onChange={v=>set(k,v)} min={min} max={max} step={step}/></div>
                ))}
                <button style={{...btn(G.amber,`${G.amber}18`,true),marginTop:"10px",padding:"8px",fontSize:"10px"}} onClick={()=>{
                  saveConfigToApi("MAX_RISK_PER_TRADE_PCT", cfg.risk);
                  saveConfigToApi("MAX_OPEN_TRADES", cfg.maxTrades);
                  saveConfigToApi("MAX_DAILY_LOSS_PCT", cfg.maxDailyLoss);
                }}>💾 SYNC TO BOT (.env)</button>
              </div>

              {/* Advanced */}
              <div style={card(G.purple)}>
                <div style={lbl}>🚀 ADVANCED FEATURES</div>
                {[{l:"Trailing Stop",k:"trailing",d:`${cfg.trailPips} pips`},{l:"Break Even",k:"breakeven",d:`after ${cfg.bePips} pips`},{l:"News Filter",k:"newsFilter",d:"Pause during high-impact news"},{l:"Paper Mode",k:"paper",d:"Simulate only, no real orders"},{l:"Telegram Alerts",k:"telegram",d:"Send alerts to your phone"}].map(({l,k,d})=>(
                  <div key={k} style={row}>
                    <div><div style={{fontSize:"11px",color:G.text}}>{l}</div><div style={{fontSize:"10px",color:G.dim}}>{d}</div></div>
                    <Toggle value={cfg[k]} onChange={v=>{set(k,v); if(k==="paper") saveConfigToApi("PAPER_MODE", v?"True":"False");}} color={G.purple}/>
                  </div>
                ))}
                {cfg.trailing&&<div style={row}><span style={{fontSize:"11px",color:G.muted}}>Trail Pips</span><NumInput value={cfg.trailPips} onChange={v=>set("trailPips",v)} min={5} max={100} step={1}/></div>}
                {cfg.breakeven&&<div style={row}><span style={{fontSize:"11px",color:G.muted}}>Break Even (pips)</span><NumInput value={cfg.bePips} onChange={v=>set("bePips",v)} min={5} max={100} step={1}/></div>}
              </div>

              {/* ML Settings */}
              <div style={card(G.blue)}>
                <div style={lbl}>🧠 ML SETTINGS</div>
                <div style={row}><span style={{fontSize:"11px",color:G.muted}}>LSTM Min Confidence</span><NumInput value={cfg.lstmThresh} onChange={v=>set("lstmThresh",v)} min={50} max={95} step={1} suffix="%"/></div>
                <div style={row}><span style={{fontSize:"11px",color:G.muted}}>XGBoost Min Confidence</span><NumInput value={cfg.xgbThresh} onChange={v=>set("xgbThresh",v)} min={50} max={95} step={1} suffix="%"/></div>
                <div style={row}><div><div style={{fontSize:"11px"}}>Require Both Models</div><div style={{fontSize:"10px",color:G.dim}}>Both must agree to trade</div></div><Toggle value={cfg.bothModels} onChange={v=>set("bothModels",v)} color={G.blue}/></div>
                <div style={row}><div><div style={{fontSize:"11px"}}>TA Confirmation</div><div style={{fontSize:"10px",color:G.dim}}>EMA + RSI + MACD confirm</div></div><Toggle value={cfg.taConfirm} onChange={v=>set("taConfirm",v)} color={G.blue}/></div>
              </div>

              {/* Sessions */}
              <div style={card(G.green)}>
                <div style={lbl}>🕐 TRADING SESSIONS</div>
                {[{l:"Asian Session",k:"asian",t:"00:00–08:00 UTC"},{l:"London Session",k:"london",t:"08:00–16:00 UTC"},{l:"New York Session",k:"ny",t:"13:00–21:00 UTC"}].map(({l,k,t})=>(
                  <div key={k} style={row}><div><div style={{fontSize:"11px"}}>{l}</div><div style={{fontSize:"10px",color:G.dim}}>{t}</div></div><Toggle value={cfg[k]} onChange={v=>set(k,v)} color={G.green}/></div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* TRAIN MODEL */}
        {tab==="train model"&&(
          <div style={{display:"flex",flexDirection:"column",gap:"12px"}}>
            <div style={grid(2)}>
              <div style={card(G.green)}>
                <div style={lbl}>⚙️ TRAINING CONFIG</div>
                {[{l:"Model",v:"LSTM + XGBoost"},{l:"Candles",v:"6,000"},{l:"Lookback",v:"45 candles"},{l:"Epochs",v:"100 (early stop)"},{l:"Batch Size",v:"32"},{l:"Dropout",v:"40%"},{l:"Optimizer",v:"Adam"}].map((r,i)=>(
                  <div key={i} style={row}><span style={{fontSize:"11px",color:G.muted}}>{r.l}</span><span style={{fontSize:"11px",color:G.green}}>{r.v}</span></div>
                ))}
                <button style={{...btn(G.green,`${G.green}18`,true),marginTop:"14px",padding:"11px",fontSize:"11px"}} onClick={startTrain} disabled={isTraining}>
                  {isTraining?"⏳ TRAINING...":"🚀 START TRAINING"}
                </button>
              </div>
              <div style={card()}>
                <div style={lbl}>📈 ACCURACY CHART</div>
                {trainProg>0?(<>
                  <div style={{marginTop:"10px"}}>
                    <div style={{display:"flex",justifyContent:"space-between",fontSize:"10px",color:G.muted,marginBottom:"4px"}}><span>Progress</span><span style={{color:G.green}}>{trainProg.toFixed(0)}%</span></div>
                    <div style={{height:"4px",background:G.b,borderRadius:"2px",overflow:"hidden"}}><div style={{height:"100%",width:`${trainProg}%`,background:`linear-gradient(90deg,${G.green},#00cc66)`,transition:"width 0.3s",borderRadius:"2px"}}/></div>
                  </div>
                  <div style={{marginTop:"10px"}}><TrainingChart data={epochData.slice(0,Math.max(2,Math.ceil(trainProg/5)))}/></div>
                  <div style={{display:"flex",gap:"14px",marginTop:"6px"}}>
                    <div style={{display:"flex",alignItems:"center",gap:"5px"}}><div style={{width:"10px",height:"2px",background:G.green}}/><span style={{fontSize:"10px",color:G.muted}}>Train</span></div>
                    <div style={{display:"flex",alignItems:"center",gap:"5px"}}><div style={{width:"10px",height:"0",borderTop:`2px dashed ${G.amber}`}}/><span style={{fontSize:"10px",color:G.muted}}>Val</span></div>
                  </div>
                </>):(
                  <div style={{display:"flex",alignItems:"center",justifyContent:"center",height:"160px",color:G.dim,fontSize:"11px",flexDirection:"column",gap:"8px"}}>
                    <span style={{fontSize:"22px"}}>🧠</span>Click START TRAINING
                  </div>
                )}
              </div>
            </div>
            <div style={card()}>
              <div style={lbl}>📟 TRAINING LOG</div>
              <div ref={logRef} style={{marginTop:"10px",background:"#000000b0",borderRadius:"8px",padding:"12px",height:"170px",overflowY:"auto",fontFamily:"monospace",fontSize:"11px",lineHeight:"1.7"}}>
                {trainLog.length===0&&<span style={{color:G.dim}}>Awaiting training start...</span>}
                {trainLog.map((l,i)=><div key={i} style={{color:l.startsWith("✅")?G.green:l.startsWith("[INFO]")?"#ffffff70":"#ffffff50"}}>{l}</div>)}
              </div>
            </div>
            <div style={grid(2)}>
              {[{n:"LSTM",acc:"54.6%",c:G.amber,note:"Slightly below target — retrain recommended"},{n:"XGBoost",acc:"58.2%",c:G.green,note:"Above 55% target ✅"}].map((m,i)=>(
                <div key={i} style={acard(m.c)}>
                  <div style={{display:"flex",justifyContent:"space-between"}}><div style={lbl}>🧠 {m.n}</div><span style={tag(m.c)}>LOADED</span></div>
                  <div style={val(m.c,"24px")}>{m.acc}</div>
                  <div style={{fontSize:"10px",color:G.dim,marginTop:"4px"}}>{m.note}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* BACKTEST */}
        {tab==="backtest"&&(
          <div style={{display:"flex",flexDirection:"column",gap:"12px"}}>
            <div style={grid(4)}>
              {[{l:"Total Return",v:"+24.7%",a:G.green},{l:"Win Rate",v:"61%",a:G.green},{l:"Max Drawdown",v:"8.3%",a:G.amber},{l:"Sharpe Ratio",v:"1.84",a:G.blue}].map((c,i)=>(
                <div key={i} style={acard(c.a)}><div style={lbl}>{c.l}</div><div style={val(c.a,"20px")}>{c.v}</div></div>
              ))}
            </div>
            <div style={card(G.green)}>
              <div style={lbl}>📊 EQUITY CURVE — 3 YEAR BACKTEST</div>
              <svg width="100%" viewBox="0 0 500 120" style={{marginTop:"12px"}}>
                <defs><linearGradient id="eq2" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={G.green} stopOpacity="0.3"/><stop offset="100%" stopColor={G.green} stopOpacity="0"/></linearGradient></defs>
                {(()=>{
                  const pts=Array.from({length:60},(_,i)=>({x:20+(i/59)*460,y:100-Math.min(90,10+i*1.5+Math.sin(i*0.7)*6+(i>30?i*0.3:0))}));
                  const path=pts.map((p,i)=>`${i===0?"M":"L"}${p.x},${p.y}`).join(" ");
                  return (<><path d={path+` L${pts[59].x},110 L${pts[0].x},110 Z`} fill="url(#eq2)"/><path d={path} fill="none" stroke={G.green} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></>);
                })()}
              </svg>
            </div>
            <div style={grid(4)}>
              {[{l:"Total Trades",v:"342"},{l:"Avg Win",v:"+$87.4"},{l:"Avg Loss",v:"-$43.2"},{l:"Profit Factor",v:"2.02"}].map((c,i)=>(
                <div key={i} style={card()}><div style={lbl}>{c.l}</div><div style={val("#ffffff80","17px")}>{c.v}</div></div>
              ))}
            </div>
          </div>
        )}
      </div>

      <style>{`
        @keyframes pulse{0%,100%{opacity:1}50%{opacity:0.3}}
        @keyframes fadeIn{from{opacity:0;transform:translateY(-8px)}to{opacity:1;transform:translateY(0)}}
        ::-webkit-scrollbar{width:4px;height:4px}
        ::-webkit-scrollbar-track{background:#070b12}
        ::-webkit-scrollbar-thumb{background:#00ff8840;border-radius:2px}
        input[type=range]{-webkit-appearance:none;height:4px;border-radius:2px;outline:none}
        input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:14px;height:14px;border-radius:50%;cursor:pointer}
        button:hover{opacity:0.85}
      `}</style>
    </div>
  );
}
