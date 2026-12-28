<!DOCTYPE html>
<html lang="it">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Guida TV Sportiva • Solo Dirette TV &amp; Streaming (3 Giorni)</title>
  <style>
    :root,
    body[data-palette="graphite"] {
      --bg:#141417; --surface:#1f1f24; --surface-solid:#1f1f24; --surface-alt:#292930; --surface-hover:#34343d;
      --border:#363640; --border-strong:#4a4a57; --text:#e4e4e7; --title-color:#fafafa; --text-dim:#d4d4d8; --muted:#a1a1aa;
      --blue:#f97316; --blue-light:#fdba74; --blue-bg:rgba(249,115,22,.14); --blue-border:rgba(249,115,22,.44);
      --free:#34d399; --free-bg:rgba(16,185,129,.14); --free-border:rgba(52,211,153,.4);
      --pay:#c4b5fd; --pay-bg:rgba(139,92,246,.16); --pay-border:rgba(167,139,250,.42);
      --live:#f87171; --live-bg:rgba(239,68,68,.18); --live-border:rgba(248,113,113,.55);
      --amber:#fbbf24; --amber-bg:rgba(245,158,11,.14); --amber-border:rgba(245,158,11,.42);
      --dazn-bg:rgba(249,115,22,.13); --dazn-border:rgba(249,115,22,.45); --dazn-text:#fdba74;
      --header-bg:linear-gradient(135deg,#0f0f12 0%,#1f1f25 55%,#2c211b 100%);
      --body-grad:linear-gradient(180deg,#1a1a1f 0%,var(--bg) 380px);
      --btn-grad:linear-gradient(135deg,#ea580c,#d97706);
    }
    body[data-palette="carbon"] {
      --bg:#0f1115; --surface:#161a20; --surface-solid:#161a20; --surface-alt:#1e242d; --surface-hover:#272f3a;
      --border:#2a323e; --border-strong:#3c4757; --text:#e2e8f0; --title-color:#67e8f9; --text-dim:#cbd5e1; --muted:#8e9bae;
      --blue:#22d3ee; --blue-light:#67e8f9; --blue-bg:rgba(34,211,238,.12); --blue-border:rgba(34,211,238,.42);
      --free:#34d399; --free-bg:rgba(16,185,129,.14); --free-border:rgba(52,211,153,.4);
      --pay:#93c5fd; --pay-bg:rgba(59,130,246,.15); --pay-border:rgba(96,165,250,.42);
      --dazn-bg:rgba(34,211,238,.12); --dazn-border:rgba(34,211,238,.42); --dazn-text:#67e8f9;
      --header-bg:linear-gradient(135deg,#090b0e 0%,#151b23 55%,#12272c 100%);
      --body-grad:linear-gradient(180deg,#14181f 0%,var(--bg) 380px);
      --btn-grad:linear-gradient(135deg,#0891b2,#059669);
    }
    body[data-palette="slate"] {
      --bg:#0b1120; --surface:#131c31; --surface-solid:#131c31; --surface-alt:#1b2742; --surface-hover:#243356;
      --border:#253454; --border-strong:#374c78; --text:#e2e8f0; --title-color:#f0f9ff; --text-dim:#cbd5e1; --muted:#94a3b8;
      --blue:#38bdf8; --blue-light:#7dd3fc; --blue-bg:rgba(56,189,248,.14); --blue-border:rgba(56,189,248,.4);
      --free:#34d399; --free-bg:rgba(16,185,129,.15); --free-border:rgba(52,211,153,.4);
      --pay:#a5b4fc; --pay-bg:rgba(99,102,241,.16); --pay-border:rgba(129,140,248,.42);
      --dazn-bg:rgba(56,189,248,.14); --dazn-border:rgba(56,189,248,.45); --dazn-text:#7dd3fc;
      --header-bg:linear-gradient(135deg,#070d1b 0%,#0f2042 52%,#0c324a 100%);
      --body-grad:linear-gradient(180deg,#0f1c38 0%,var(--bg) 420px);
      --btn-grad:linear-gradient(135deg,#0284c7,#059669);
    }
    body[data-palette="emerald"] {
      --bg:#0b1412; --surface:#12201c; --surface-solid:#12201c; --surface-alt:#192d27; --surface-hover:#223c35;
      --border:#244239; --border-strong:#346053; --text:#cce6dc; --title-color:#6ee7b7; --text-dim:#a7d3c3; --muted:#7ab09c;
      --blue:#10b981; --blue-light:#6ee7b7; --blue-bg:rgba(16,185,129,.15); --blue-border:rgba(52,211,153,.44);
      --free:#fde047; --free-bg:rgba(250,204,21,.13); --free-border:rgba(250,204,21,.4);
      --pay:#7dd3fc; --pay-bg:rgba(56,189,248,.15); --pay-border:rgba(125,211,252,.4);
      --dazn-bg:rgba(110,231,183,.14); --dazn-border:rgba(110,231,183,.45); --dazn-text:#6ee7b7;
      --header-bg:linear-gradient(135deg,#07100e 0%,#102923 55%,#13382e 100%);
      --body-grad:linear-gradient(180deg,#0f1f1b 0%,var(--bg) 380px);
      --btn-grad:linear-gradient(135deg,#059669,#0d9488);
    }
    body[data-palette="amber"] {
      --bg:#14110e; --surface:#1e1915; --surface-solid:#1e1915; --surface-alt:#2a231c; --surface-hover:#382e24;
      --border:#3d3228; --border-strong:#574738; --text:#ebdcc8; --title-color:#fcd34d; --text-dim:#d8c4aa; --muted:#a69279;
      --blue:#f59e0b; --blue-light:#fcd34d; --blue-bg:rgba(245,158,11,.15); --blue-border:rgba(251,191,36,.44);
      --free:#4ade80; --free-bg:rgba(74,222,128,.13); --free-border:rgba(74,222,128,.38);
      --pay:#fda4af; --pay-bg:rgba(244,63,94,.14); --pay-border:rgba(253,164,175,.4);
      --dazn-bg:rgba(251,191,36,.14); --dazn-border:rgba(251,191,36,.45); --dazn-text:#fcd34d;
      --header-bg:linear-gradient(135deg,#100d0a 0%,#261e16 55%,#382714 100%);
      --body-grad:linear-gradient(180deg,#1a1511 0%,var(--bg) 380px);
      --btn-grad:linear-gradient(135deg,#d97706,#b45309);
    }

    * { box-sizing:border-box; margin:0; padding:0; }
    body { font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Inter,sans-serif; background:var(--body-grad); color:var(--text); line-height:1.48; padding-bottom:74px; -webkit-font-smoothing:antialiased; overflow-x:hidden; }

    header { padding:18px 16px 14px; text-align:center; background:var(--header-bg); border-bottom:1px solid var(--border-strong); box-shadow:0 6px 22px rgba(0,0,0,.35); }
    header h1 { display:inline-flex; align-items:center; justify-content:center; gap:10px; font-size:1.85rem; font-weight:900; letter-spacing:-.03em; margin-bottom:5px; color:#fff; }
    .title-gradient { background:linear-gradient(90deg,var(--title-color) 0%,var(--blue-light) 55%,var(--free) 100%); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
    .hero-desc { color:var(--text-dim); font-size:.87rem; max-width:820px; margin:0 auto; line-height:1.46; }
    .hero-badges { display:flex; justify-content:center; align-items:center; flex-wrap:wrap; gap:7px; margin-top:9px; }
    .hero-pill { font-size:.74rem; font-weight:700; padding:3px 11px; border-radius:999px; display:inline-flex; align-items:center; gap:5px; }
    .creator-badge { color:var(--free); background:var(--free-bg); border:1px solid var(--free-border); }
    .guide-badge { color:var(--text); background:rgba(255,255,255,.08); border:1px solid rgba(255,255,255,.22); }
    .bot-status { color:var(--blue-light); background:var(--blue-bg); border:1px solid var(--blue-border); }

    .container { max-width:1240px; margin:0 auto; padding:12px 14px; }
    .main-tabs { display:grid; grid-template-columns:repeat(7,1fr); gap:6px; margin-bottom:10px; background:var(--surface); padding:5px; border-radius:13px; border:1px solid var(--border-strong); }
    .main-tab-btn { background:transparent; color:var(--text-dim); border:1px solid transparent; border-radius:9px; padding:9px 6px; font-size:.79rem; font-weight:800; cursor:pointer; transition:all .15s; text-align:center; white-space:nowrap; }
    .main-tab-btn:hover { background:var(--surface-alt); color:var(--title-color); }
    .main-tab-btn.active { background:var(--btn-grad); color:#fff; border-color:var(--blue-border); box-shadow:0 3px 10px rgba(0,0,0,.25); }
    .tab-cnt-pill { display:inline-block; margin-left:4px; padding:0 6px; border-radius:999px; font-size:.68rem; background:rgba(255,255,255,.18); }
    @media (max-width:1040px) { .main-tabs { grid-template-columns:repeat(4,1fr); } }
    @media (max-width:560px) { .main-tabs { grid-template-columns:repeat(2,1fr); } .main-tab-btn { font-size:.76rem; padding:8px 5px; } }
    .tab-section { display:none; }
    .tab-section.active { display:block; }

    .style-bar { display:flex; flex-wrap:wrap; gap:6px 12px; align-items:center; justify-content:space-between; padding:6px 10px; margin-bottom:9px; border-radius:10px; background:var(--surface); border:1px dashed var(--blue-border); font-size:.74rem; }
    .nsb-group { display:flex; align-items:center; gap:5px; flex-wrap:wrap; }
    .nsb-label { font-weight:800; color:var(--muted); text-transform:uppercase; font-size:.66rem; }
    .nsb-btn { background:var(--surface-alt); color:var(--text-dim); border:1px solid var(--border); border-radius:7px; padding:3px 8px; font-size:.71rem; font-weight:700; cursor:pointer; display:inline-flex; align-items:center; gap:4px; }
    .nsb-btn:hover { background:var(--surface-hover); }
    .nsb-btn.active { background:var(--blue-bg); color:var(--blue-light); border-color:var(--blue); }
    .pal-dot { width:9px; height:9px; border-radius:50%; display:inline-block; }

    .quick-row { display:flex; gap:6px; overflow-x:auto; scrollbar-width:none; padding-bottom:2px; margin-bottom:9px; }
    .quick-row::-webkit-scrollbar { display:none; }
    .quick-chip { flex:0 0 auto; background:var(--surface); color:var(--text-dim); border:1px solid var(--border-strong); border-radius:999px; padding:5px 11px; font-size:.74rem; font-weight:750; cursor:pointer; white-space:nowrap; }
    .quick-chip:hover { border-color:var(--blue); color:var(--title-color); }
    .quick-chip.active { background:var(--blue-bg); color:var(--blue-light); border-color:var(--blue); }

    .search-wrap { position:relative; margin-bottom:10px; }
    .search-box { width:100%; padding:10px 40px 10px 13px; border-radius:11px; border:1px solid var(--border-strong); background:var(--surface); color:var(--text); font-size:.93rem; outline:none; box-shadow:0 4px 14px rgba(0,0,0,.14); }
    .search-box::placeholder { color:var(--muted); }
    .search-box:focus { border-color:var(--blue); box-shadow:0 0 0 3px var(--blue-bg); }
    .search-clear { position:absolute; right:10px; top:50%; transform:translateY(-50%); background:var(--surface-alt); color:var(--text-dim); border:1px solid var(--border-strong); border-radius:7px; width:26px; height:26px; font-size:.8rem; font-weight:700; cursor:pointer; display:none; align-items:center; justify-content:center; }
    .search-clear.visible { display:flex; }

    .filters-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:9px; margin-bottom:9px; }
    .filter-label { font-size:.69rem; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); margin-bottom:4px; display:block; font-weight:700; }
    .filter-select { width:100%; padding:9px 34px 9px 11px; border-radius:10px; border:1px solid var(--border-strong); background-color:var(--surface-solid); color:var(--text); font-size:.88rem; font-weight:600; cursor:pointer; outline:none; appearance:none; background-image:url("data:image/svg+xml;charset=UTF-8,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' fill='%23a1a1aa' viewBox='0 0 16 16'%3E%3Cpath d='M4.2 6.2a.75.75 0 0 1 1.06 0L8 8.94l2.74-2.74a.75.75 0 1 1 1.06 1.06l-3.27 3.27a.75.75 0 0 1-1.06 0L4.2 7.26a.75.75 0 0 1 0-1.06z'/%3E%3C/svg%3E"); background-repeat:no-repeat; background-position:right 10px center; }
    .filter-select:focus,.filter-select:hover { border-color:var(--blue); }

    .type-row { display:flex; gap:7px; flex-wrap:wrap; margin-bottom:10px; }
    .type-pill { flex:1 1 108px; background:var(--surface); color:var(--text-dim); border:1px solid var(--border-strong); border-radius:10px; padding:7px 10px; font-size:.82rem; font-weight:700; cursor:pointer; text-align:center; }
    .type-pill.active, .type-pill.active[data-type="tutti"] { background:var(--blue-bg); color:var(--blue-light); border-color:var(--blue); }
    .type-pill.active[data-type="free"] { background:var(--free-bg); color:var(--free); border-color:var(--free); }
    .type-pill.active[data-type="pay"] { background:var(--pay-bg); color:var(--pay); border-color:var(--pay); }
    .type-pill.active-live { background:var(--live-bg); color:var(--live); border-color:var(--live); }
    .type-pill.active-fav { background:var(--dazn-bg); color:var(--dazn-text); border-color:var(--dazn-border); }

    .fav-rules-bar { display:none; flex-direction:column; gap:8px; padding:10px 13px; margin-bottom:10px; border-radius:11px; background:var(--surface); border:1px solid var(--dazn-border); }
    .fav-rules-bar.open { display:flex; }
    .fav-rules-top { display:flex; flex-wrap:wrap; gap:7px; align-items:center; }
    .fav-rule-inp { flex:1 1 200px; padding:6px 10px; border-radius:8px; border:1px solid var(--border-strong); background:var(--surface-alt); color:var(--text); font-size:.82rem; outline:none; }
    .fav-rule-btn { background:var(--dazn-bg); color:var(--dazn-text); border:1px solid var(--dazn-border); border-radius:8px; padding:6px 11px; font-size:.78rem; font-weight:700; cursor:pointer; }
    .fav-rules-chips { display:flex; flex-wrap:wrap; gap:6px; }
    .fav-chip { display:inline-flex; align-items:center; gap:5px; padding:3px 9px; border-radius:999px; font-size:.74rem; font-weight:700; background:var(--amber-bg); color:var(--amber); border:1px solid var(--amber-border); }
    .fav-chip button { background:transparent; border:none; color:inherit; cursor:pointer; font-weight:900; font-size:.78rem; }

    .days-row { display:flex; gap:7px; overflow-x:auto; scrollbar-width:none; padding-bottom:3px; }
    .days-row.dimmed { opacity:.42; }
    .days-row::-webkit-scrollbar { display:none; }
    .day-pill { flex:1 0 auto; min-width:110px; background:var(--surface); color:var(--text-dim); border:1px solid var(--border); border-radius:10px; padding:7px 12px; cursor:pointer; text-align:center; display:flex; flex-direction:column; align-items:center; gap:2px; }
    .day-pill .d-top { font-size:.67rem; font-weight:800; letter-spacing:.05em; color:var(--muted); }
    .day-pill .d-sub { font-size:.84rem; font-weight:700; }
    .day-pill .d-cnt { font-size:.68rem; font-weight:700; color:var(--muted); background:var(--surface-alt); padding:0 7px; border-radius:999px; }
    .day-pill.active { background:var(--btn-grad); color:#fff; border-color:var(--blue); }
    .day-pill.active .d-top { color:rgba(255,255,255,.85); }
    .day-pill.active .d-cnt { background:rgba(255,255,255,.22); color:#fff; }

    .toolbar-row { margin:10px 0 12px; padding:8px 13px; background:var(--surface); border:1px solid var(--border); border-radius:11px; font-size:.83rem; color:var(--text-dim); font-weight:600; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; }
    .toolbar-right { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
    .tz-badge { font-size:.74rem; font-weight:700; color:var(--muted); background:var(--surface-alt); border:1px solid var(--border); padding:3px 8px; border-radius:6px; }
    .reset-btn { background:var(--live-bg); color:var(--live); border:1px solid var(--live-border); border-radius:7px; padding:4px 10px; font-size:.76rem; font-weight:700; cursor:pointer; display:none; }
    .reset-btn.visible { display:inline-block; }

    .concluded-box { margin:10px 0 16px; background:var(--surface); border:1px solid var(--border); border-radius:11px; overflow:hidden; }
    .concluded-toggle { width:100%; background:var(--surface-alt); border:none; color:var(--text-dim); padding:10px 14px; font-size:.85rem; font-weight:700; display:flex; justify-content:space-between; align-items:center; cursor:pointer; }
    .concluded-panel { display:none; padding:0 12px 12px; border-top:1px solid var(--border); }
    .concluded-panel.open { display:block; padding-top:12px; }

    .day-group { margin-top:14px; }
    .day-header { display:flex; align-items:center; justify-content:space-between; font-size:.94rem; font-weight:800; padding:8px 14px; background:var(--surface); border:1px solid var(--border); border-left:4px solid var(--blue); border-radius:9px; margin-bottom:10px; text-transform:capitalize; color:var(--title-color); }
    .slot-count { font-size:.76rem; color:var(--muted); font-weight:700; }

    .events-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(320px,1fr)); gap:12px; align-items:start; }
    .events-timeline { display:flex; flex-direction:column; gap:8px; }

    .card { background:var(--surface); border:1px solid var(--border); border-left:4px solid var(--accent,var(--blue)); border-radius:12px; padding:14px 15px; display:flex; flex-direction:column; justify-content:space-between; gap:10px; box-shadow:0 3px 10px rgba(0,0,0,.15); content-visibility:auto; contain-intrinsic-size:230px; transition:border-color .15s,transform .15s; }
    .card:hover { border-color:var(--border-strong); transform:translateY(-2px); }
    .card.live-card { border-color:rgba(248,113,113,.55); border-left-color:var(--live); }
    .card.concluded { opacity:.66; }

    .card-top { display:grid; grid-template-columns:1fr auto; grid-template-rows:auto auto; align-items:center; gap:7px 8px; }
    .time-badge { font-variant-numeric:tabular-nums; color:var(--title-color); font-weight:800; font-size:1.15rem; }
    .card.concluded .time-badge { color:var(--muted); }
    .card-actions-top { display:flex; align-items:center; gap:5px; justify-self:end; }
    .card-status-slot { display:flex; align-items:center; gap:5px; flex-wrap:wrap; min-height:24px; }
    .card-sport-slot { justify-self:end; }

    .mini-icon-btn { background:var(--surface-alt); border:1px solid var(--border); color:var(--muted); border-radius:7px; width:26px; height:26px; font-size:.8rem; cursor:pointer; display:inline-flex; align-items:center; justify-content:center; }
    .mini-icon-btn:hover { border-color:var(--blue); color:var(--title-color); }
    .mini-icon-btn.fav-on { color:#f59e0b; border-color:rgba(245,158,11,.5); background:rgba(245,158,11,.12); }
    .mini-icon-btn.admin-hide-btn { color:var(--live); border-color:var(--live-border); }

    .live-badge { display:inline-flex; align-items:center; gap:5px; background:var(--live-bg); color:var(--live); border:1px solid var(--live-border); font-size:.69rem; font-weight:800; padding:2px 8px; border-radius:999px; white-space:nowrap; }
    .live-dot { width:6px; height:6px; border-radius:50%; background:var(--live); }
    .sched-badge { display:inline-flex; align-items:center; gap:4px; background:var(--surface-alt); color:var(--muted); border:1px solid var(--border); font-size:.68rem; font-weight:700; padding:2px 8px; border-radius:999px; white-space:nowrap; }
    .sched-badge.soon { color:var(--amber); background:var(--amber-bg); border-color:var(--amber-border); }
    .verif-badge { display:inline-flex; align-items:center; gap:3px; background:var(--free-bg); color:var(--free); border:1px solid var(--free-border); font-size:.64rem; font-weight:800; padding:1px 6px; border-radius:999px; white-space:nowrap; }
    .verif-badge.amber { background:var(--amber-bg); color:var(--amber); border-color:var(--amber-border); }
    .sport-tag { font-size:.79rem; color:var(--blue-light); font-weight:800; background:var(--blue-bg); border:1px solid var(--blue-border); padding:3px 9px; border-radius:999px; white-space:nowrap; display:inline-block; }

    .live-progress { height:4px; background:rgba(148,163,184,.18); border-radius:999px; overflow:hidden; margin-top:7px; }
    .live-progress-bar { height:100%; background:linear-gradient(90deg,#ef4444,#f97316); border-radius:999px; }
    .comp-name { font-size:.75rem; font-weight:700; color:var(--blue-light); text-transform:uppercase; letter-spacing:.04em; margin-top:8px; opacity:.94; }
    .event-title { font-size:1.06rem; font-weight:780; color:var(--title-color); line-height:1.34; margin-top:3px; }
    .event-desc { font-size:.82rem; color:var(--text-dim); opacity:.92; line-height:1.5; margin-top:7px; padding-top:6px; border-top:1px dashed var(--border); }

    .card-tabs { display:flex; gap:6px; padding-top:8px; border-top:1px solid var(--border); }
    .card-tab-btn { flex:1; padding:5px 8px; border-radius:7px; border:1px solid var(--border); background:var(--surface-alt); color:var(--muted); font-size:.76rem; font-weight:700; cursor:pointer; }
    .card-tab-btn.active-free { background:var(--free-bg); color:var(--free); border-color:var(--free-border); }
    .card-tab-btn.active-pay { background:var(--pay-bg); color:var(--pay); border-color:var(--pay-border); }
    .card-channels { display:flex; flex-direction:column; gap:5px; }
    .card-channels.no-tabs { padding-top:8px; border-top:1px solid var(--border); }
    .channel-pane { display:flex; flex-direction:column; gap:5px; }
    .channel-pane.hidden { display:none; }
    .channel-row { display:flex; justify-content:space-between; align-items:center; gap:8px; padding:6px 10px; border-radius:8px; background:var(--surface-alt); border:1px solid var(--border); text-decoration:none; color:var(--text-dim); font-size:.82rem; font-weight:600; }
    .channel-row:hover { border-color:var(--blue); background:var(--surface-hover); color:var(--title-color); }
    .channel-row.dazn { background:var(--dazn-bg); color:var(--dazn-text); border-color:var(--dazn-border); }
    .channel-row.it-free { border-color:var(--free-border); background:rgba(16,185,129,.08); }
    .channel-name { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .channel-time { color:var(--muted); font-weight:500; font-size:.72rem; }
    .ch-badge { font-size:.67rem; font-weight:800; padding:2px 7px; border-radius:5px; white-space:nowrap; }
    .ch-badge.free { background:var(--free-bg); color:var(--free); border:1px solid var(--free-border); }
    .ch-badge.pay { background:var(--pay-bg); color:var(--pay); border:1px solid var(--pay-border); }
    .extra-channels { display:none; flex-direction:column; gap:5px; }
    .extra-channels.open { display:flex; }
    .toggle-channels-btn { width:100%; background:var(--surface-alt); color:var(--blue-light); border:1px dashed var(--blue-border); border-radius:7px; padding:5px 8px; font-size:.76rem; font-weight:700; cursor:pointer; }

    .tl-row { display:grid; grid-template-columns:82px 1fr auto auto; align-items:center; gap:8px 12px; background:var(--surface); border:1px solid var(--border); border-left:4px solid var(--accent,var(--blue)); border-radius:10px; padding:11px 13px; content-visibility:auto; contain-intrinsic-size:66px; }
    .tl-row.live-card { border-color:rgba(248,113,113,.55); border-left-color:var(--live); }
    .tl-row.concluded { opacity:.65; }
    .tl-time { display:flex; flex-direction:column; gap:3px; }
    .tl-main { min-width:0; }
    .tl-meta { font-size:.74rem; color:var(--blue-light); font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
    .tl-title { font-size:.98rem; font-weight:760; color:var(--title-color); }
    .tl-chans-toggle { background:var(--surface-alt); color:var(--blue-light); border:1px solid var(--blue-border); border-radius:8px; padding:5px 10px; font-size:.76rem; font-weight:700; cursor:pointer; white-space:nowrap; }
    .tl-chans-toggle:hover { background:var(--surface-hover); }
    .tl-chans-panel { display:none; grid-column:1 / -1; flex-wrap:wrap; gap:6px; padding-top:8px; margin-top:4px; border-top:1px dashed var(--border); }
    .tl-chans-panel.open { display:flex; }
    .tl-pill { display:inline-flex; align-items:center; gap:4px; padding:4px 9px; border-radius:7px; font-size:.75rem; font-weight:700; text-decoration:none; border:1px solid var(--border-strong); background:var(--surface-alt); color:var(--text-dim); }
    .tl-pill.free { border-color:var(--free-border); color:var(--free); background:var(--free-bg); }
    .tl-pill.pay { border-color:var(--pay-border); color:var(--pay); background:var(--pay-bg); }
    .tl-actions { display:flex; gap:4px; }
    @media (max-width:700px) { .tl-row { grid-template-columns:1fr auto; gap:6px; } .tl-time { flex-direction:row; align-items:center; } .tl-main { grid-column:1/-1; } }

    .news-scope {
      --n-bg:transparent; --n-surface:var(--surface); --n-surface-alt:var(--surface-alt); --n-surface-hover:var(--surface-hover); --n-border:var(--border-strong);
      --n-text:var(--title-color); --n-dim:var(--text); --n-muted:var(--muted); --n-accent:var(--blue); --n-accent-text:var(--blue-light);
      --n-accent-bg:var(--blue-bg); --n-accent-border:var(--blue-border);
      --n-ita:var(--free); --n-ita-bg:var(--free-bg); --n-ita-border:var(--free-border);
      --n-warm:var(--amber); --n-warm-bg:var(--amber-bg); --n-warm-border:var(--amber-border);
      border-radius:16px; padding:12px; background:var(--n-bg);
    }
    .news-scope .search-box, .news-scope .toolbar-row, .news-scope .empty-msg { background:var(--n-surface); border-color:var(--n-border); color:var(--n-dim); }
    .news-ticker { display:flex; align-items:center; gap:10px; overflow:hidden; background:var(--n-surface); border:1px solid var(--n-border); border-radius:11px; padding:8px 12px; margin-bottom:10px; font-size:.82rem; }
    .news-ticker-badge { background:var(--n-warm-bg); color:var(--n-warm); border:1px solid var(--n-warm-border); font-weight:800; font-size:.7rem; padding:2px 8px; border-radius:999px; white-space:nowrap; }
    .news-ticker-wrap { overflow:hidden; flex:1; }
    .news-ticker-track { display:inline-block; white-space:nowrap; color:var(--n-dim); font-weight:600; animation:newsTicker 38s linear infinite; }
    .news-ticker:hover .news-ticker-track { animation-play-state:paused; }
    .news-ticker-track a { color:inherit; text-decoration:none; }
    @media (prefers-reduced-motion:reduce) { .news-ticker-track { animation:none; white-space:normal; } }
    @keyframes newsTicker { 0% { transform:translateX(12%); } 100% { transform:translateX(-100%); } }
    .news-chips { display:flex; gap:7px; overflow-x:auto; scrollbar-width:none; padding-bottom:4px; margin-bottom:10px; }
    .news-chips::-webkit-scrollbar { display:none; }
    .news-chip { flex:0 0 auto; background:var(--n-surface); color:var(--n-dim); border:1px solid var(--n-border); border-radius:999px; padding:7px 13px; font-size:.81rem; font-weight:700; cursor:pointer; white-space:nowrap; }
    .news-chip.sub { padding:4px 10px; font-size:.74rem; }
    .news-chip.active { background:var(--n-accent-bg); color:var(--n-accent-text); border-color:var(--n-accent); }
    .news-chip.ita-chip.active { background:var(--n-ita-bg); color:var(--n-ita); border-color:var(--n-ita-border); }
    .news-chip.dazn-chip.active { background:var(--dazn-bg); color:var(--dazn-text); border-color:var(--dazn-border); }
    .news-date-pill, .news-src-pill { font-size:.71rem; font-weight:700; color:var(--n-muted); }
    .news-ita-badge { font-size:.67rem; font-weight:800; padding:2px 7px; border-radius:999px; background:var(--n-ita-bg); color:var(--n-ita); border:1px solid var(--n-ita-border); }
    .news-cat-pill { font-size:.7rem; font-weight:800; padding:2px 8px; border-radius:999px; background:var(--n-accent-bg); color:var(--n-accent-text); border:1px solid var(--n-accent-border); }
    .news-cat-pill.tv { background:var(--n-warm-bg); color:var(--n-warm); border-color:var(--n-warm-border); }
    .news-cat-pill.it { background:var(--n-ita-bg); color:var(--n-ita); border-color:var(--n-ita-border); }
    .news-cat-pill.da { background:var(--dazn-bg); color:var(--dazn-text); border-color:var(--dazn-border); }
    .news-ch-row { display:flex; flex-wrap:wrap; gap:5px; }
    .news-ch-chip { font-size:.69rem; font-weight:700; padding:2px 7px; border-radius:999px; background:var(--n-surface-alt); border:1px solid var(--n-border); color:var(--n-dim); }
    .news-bm-btn { background:var(--n-surface-alt); color:var(--n-muted); border:1px solid var(--n-border); border-radius:8px; padding:3px 8px; font-size:.74rem; font-weight:800; cursor:pointer; }
    .news-bm-btn.saved { background:var(--n-warm-bg); color:var(--n-warm); border-color:var(--n-warm-border); }
    .news-link-a { color:inherit; text-decoration:none; }
    .news-link-a:hover { text-decoration:underline; }
    .news-grid { display:grid; grid-template-columns:1fr; gap:13px; }
    @media (min-width:780px) { .news-grid { grid-template-columns:repeat(2,1fr); gap:15px; } }
    .news-card, .news-mag-hero, .news-tl-item { display:flex; flex-direction:column; gap:9px; padding:16px 17px; background:var(--n-surface); border:1px solid var(--n-border); border-left:4px solid var(--n-accent); border-radius:14px; }
    .news-mag { display:flex; flex-direction:column; gap:15px; }
    .news-mag-hero { padding:22px 24px; gap:12px; border-left-width:5px; border-radius:16px; }
    .news-mag-hero .news-card-title { font-size:1.28rem; line-height:1.3; }
    .news-mag-hero .news-card-desc { font-size:.96rem; line-height:1.6; }
    .news-card.ita-card, .news-mag-hero.ita-card { border-left-color:var(--n-ita); }
    .news-card-top, .news-card-foot { display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; }
    .news-card-meta { display:flex; align-items:center; gap:6px; flex-wrap:wrap; }
    .news-card-title { font-size:1.04rem; font-weight:800; color:var(--n-text); display:flex; justify-content:space-between; gap:10px; }
    .news-card-desc { font-size:.87rem; color:var(--n-dim); line-height:1.52; }
    .news-list-b, .news-tl-wrap { display:flex; flex-direction:column; gap:8px; }
    .news-row-b { display:grid; grid-template-columns:118px 1fr auto; align-items:center; gap:12px; padding:11px 14px; background:var(--n-surface); border:1px solid var(--n-border); border-left:3px solid var(--n-accent); border-radius:10px; }
    .news-split { display:grid; grid-template-columns:minmax(290px,42%) 1fr; gap:14px; }
    .news-split-list { display:flex; flex-direction:column; gap:6px; max-height:70vh; overflow-y:auto; }
    .news-split-item { text-align:left; background:var(--n-surface); border:1px solid var(--n-border); border-radius:10px; padding:10px 12px; cursor:pointer; color:var(--n-text); }
    .news-split-item.active { background:var(--n-accent-bg); border-color:var(--n-accent-border); }
    .news-split-preview { background:var(--n-surface); border:1px solid var(--n-border); border-radius:14px; padding:22px; display:flex; flex-direction:column; gap:13px; }
    .news-split-cta { align-self:flex-start; padding:9px 16px; border-radius:9px; background:var(--n-accent); color:#0b0f16; text-decoration:none; font-size:.85rem; font-weight:800; }
    @media (max-width:860px) { .news-split, .news-row-b { grid-template-columns:1fr; } }

    .empty-msg { text-align:center; padding:28px 18px; background:var(--surface); border:1px solid var(--border); border-radius:12px; color:var(--muted); margin-top:12px; }
    .channels-directory { margin-top:34px; background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:16px; }
    .channels-directory h2 { font-size:1.02rem; margin-bottom:12px; color:var(--title-color); }
    .dir-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(220px,1fr)); gap:14px; font-size:.82rem; }
    .dir-box h3 { font-size:.85rem; margin-bottom:6px; color:var(--blue-light); }
    .dir-box a { display:inline-block; color:var(--text-dim); text-decoration:none; margin-right:8px; margin-bottom:4px; }
    .dir-box a:hover { color:var(--blue-light); text-decoration:underline; }

    .admin-toggle-wrap { margin-top:18px; text-align:right; }
    .admin-toggle-btn { background:transparent; border:1px dashed var(--border-strong); color:var(--muted); font-size:.76rem; font-weight:700; padding:5px 11px; border-radius:8px; cursor:pointer; }
    .admin-box { display:none; margin-top:12px; background:var(--surface); border:1px solid var(--blue-border); border-radius:12px; padding:16px; }
    .admin-box.open { display:block; }
    .admin-box h3 { font-size:.96rem; color:var(--blue-light); margin-bottom:10px; display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px; }
    .admin-health { margin-bottom:12px; padding:10px 12px; border-radius:8px; background:var(--surface-alt); border:1px solid var(--border); font-size:.77rem; color:var(--text-dim); line-height:1.5; }
    .admin-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:8px; margin-bottom:10px; }
    .admin-inp { width:100%; padding:8px 10px; border-radius:8px; border:1px solid var(--border-strong); background:var(--surface-alt); color:var(--text); font-size:.84rem; outline:none; }
    .admin-btn { padding:8px 13px; border-radius:8px; border:1px solid var(--blue-border); background:var(--blue-bg); color:var(--blue-light); font-size:.82rem; font-weight:800; cursor:pointer; }
    .admin-btn.save { background:var(--free-bg); color:var(--free); border-color:var(--free-border); }
    .admin-btn.danger { background:var(--live-bg); color:var(--live); border-color:var(--live-border); }
    .admin-note { font-size:.76rem; color:var(--muted); margin-bottom:10px; }

    .scroll-top-btn { position:fixed; right:18px; bottom:18px; width:42px; height:42px; border-radius:50%; background:var(--btn-grad); color:#fff; border:1px solid var(--blue-border); font-size:1.15rem; font-weight:800; cursor:pointer; box-shadow:0 6px 18px rgba(0,0,0,.4); display:none; align-items:center; justify-content:center; z-index:50; }
    .scroll-top-btn.visible { display:flex; }
    .toast { position:fixed; left:50%; bottom:24px; transform:translateX(-50%) translateY(20px); background:#111; color:var(--free); border:1px solid var(--free-border); padding:8px 16px; border-radius:999px; font-size:.83rem; font-weight:700; opacity:0; pointer-events:none; transition:all .22s; z-index:99; }
    .toast.show { opacity:1; transform:translateX(-50%) translateY(0); }
  </style>
</head>
<body data-palette="graphite">
  <header>
    <h1>📺 <span class="title-gradient">Guida TV Sportiva</span></h1>
    <p class="hero-desc">
      Solo eventi sportivi in <strong>diretta verificata</strong> (Event-First v2, zero repliche): oggi e prossimi <strong>3 giorni</strong> con canali Italia, <strong>RSI Svizzera</strong>, Europa, <strong>beIN MENA</strong>, <strong>Setanta Eurasia</strong>, <strong>ABEMA</strong>, <strong>ZEE5</strong>, <strong>DAZN</strong>, <strong>YouTube</strong>, <strong>FAST</strong> e Americhe in ora italiana.
    </p>
    <div class="hero-badges">
      <span id="heroStatsPill" class="hero-pill guide-badge" style="display:none;"></span>
      <span class="hero-pill creator-badge">⚽ Creata da <strong>Semprejuve</strong></span>
      <span id="botStatus" class="hero-pill bot-status" style="display:none;"></span>
    </div>
  </header>

  <div class="container">
    <nav class="main-tabs">
      <button type="button" class="main-tab-btn active" data-section="tabGuida">📺 Palinsesto TV</button>
      <button type="button" class="main-tab-btn" data-section="tabDiritti">📡 Diritti Sportivi</button>
      <button type="button" class="main-tab-btn" data-section="tabNotizie">🏆 Notizie Sportive</button>
      <button type="button" class="main-tab-btn" data-section="tabMercato">🔁 Calciomercato</button>
      <button type="button" class="main-tab-btn" data-section="tabUsa">🇺🇸 Sport USA</button>
      <button type="button" class="main-tab-btn" data-section="tabFantasy">🎮 Fantasy USA</button>
      <button type="button" class="main-tab-btn" data-section="tabSaved">🔖 Da leggere<span class="tab-cnt-pill" id="savedCountBadge">0</span></button>
    </nav>

    <section id="tabGuida" class="tab-section active">
      <div class="style-bar" id="tvStyleBar"></div>
      <div class="quick-row" id="quickRow">
        <button type="button" class="quick-chip" data-q="serie b" data-qsport="Calcio">⚽ Serie B</button>
        <button type="button" class="quick-chip" data-qsport="Pallavolo">🏐 Pallavolo</button>
        <button type="button" class="quick-chip" data-q="sisalclub" data-qsport="Basket">🏀 Basket A</button>
        <button type="button" class="quick-chip" data-qsport="ALL_INVERNALI">⛷️ Invernali</button>
        <button type="button" class="quick-chip" data-qcountry="ALL_ITALIA" data-qtype="free">🆓 Free IT</button>
        <button type="button" class="quick-chip" data-qcountry="ALL_DAZN">⚡ DAZN</button>
      </div>
      <div class="search-wrap">
        <input type="text" id="searchInput" class="search-box" placeholder="🔍 Cerca squadra, torneo, canale (es. DAZN, RSI, VBTV, ZEE5, Ziggo, beIN, Setanta, YouTube, ABEMA)..." />
        <button type="button" id="searchClear" class="search-clear" aria-label="Pulisci ricerca">✕</button>
      </div>
      <div class="filters-grid">
        <div><label class="filter-label" for="sportSelect">Sport</label><select id="sportSelect" class="filter-select"></select></div>
        <div><label class="filter-label" for="countrySelect">Nazione / Piattaforma</label><select id="countrySelect" class="filter-select"></select></div>
        <div>
          <label class="filter-label" for="timeSlotSelect">Fascia Oraria</label>
          <select id="timeSlotSelect" class="filter-select">
            <option value="tutti">🕒 Tutto il giorno (00:00 – 23:59)</option>
            <option value="live">🔴 In onda ora</option>
            <option value="next2h">⏱️ Prossime 2 ore (+ Live)</option>
            <option value="mattina">🌅 Mattina (06:00 – 12:59)</option>
            <option value="pomeriggio">☀️ Pomeriggio (13:00 – 17:59)</option>
            <option value="sera">🌙 Sera (18:00 – 23:59)</option>
            <option value="notte">🦉 Notte (00:00 – 05:59)</option>
          </select>
        </div>
      </div>
      <div class="type-row">
        <button type="button" class="type-pill active" data-type="tutti">🌍 Tutti</button>
        <button type="button" class="type-pill" data-type="free">🆓 Solo Free</button>
        <button type="button" class="type-pill" data-type="pay">💎 Solo Pay TV</button>
        <button type="button" class="type-pill" id="liveNowBtn">🔴 In onda ora</button>
        <button type="button" class="type-pill" id="favOnlyBtn">⭐ Preferiti</button>
      </div>
      <div class="fav-rules-bar" id="favRulesBar">
        <div class="fav-rules-top">
          <input type="text" id="favRuleInp" class="fav-rule-inp" placeholder="⭐ Segui sempre squadra, atleta o canale (es. Sinner, Juventus, RSI, SuperLega)..." />
          <button type="button" id="favRuleAddBtn" class="fav-rule-btn">➕ Segui</button>
          <button type="button" id="favRuleSportBtn" class="fav-rule-btn" style="display:none;"></button>
        </div>
        <div class="fav-rules-chips" id="favRulesChips"></div>
      </div>
      <div style="margin-bottom:10px;">
        <span class="filter-label">Giorno (prossimi 3 giorni)</span>
        <div class="days-row" id="dayFilters"></div>
      </div>
      <div class="toolbar-row">
        <span id="resultsCount">Caricamento eventi...</span>
        <div class="toolbar-right">
          <button type="button" id="resetFiltersBtn" class="reset-btn">↺ Azzera</button>
          <span class="tz-badge">🕒 Ora IT</span>
        </div>
      </div>
      <div id="eventsContainer"></div>

      <div class="channels-directory">
        <h2>🔗 Accesso rapido ai canali &amp; piattaforme ufficiali</h2>
        <div class="dir-grid">
          <div class="dir-box">
            <h3>🇮🇹 Italia &amp; YouTube IT</h3>
            <a href="https://www.raiplay.it/dirette" target="_blank" rel="noopener noreferrer">RaiPlay / Rai Sport</a>
            <a href="https://mediasetinfinity.mediaset.it/diretta" target="_blank" rel="noopener noreferrer">Mediaset Infinity</a>
            <a href="https://tv8.it/streaming" target="_blank" rel="noopener noreferrer">TV8</a>
            <a href="https://www.supertennis.tv/" target="_blank" rel="noopener noreferrer">SuperTennis</a>
            <a href="https://www.sportitalia.it/" target="_blank" rel="noopener noreferrer">Sportitalia</a>
            <a href="https://www.youtube.com/@legavolleyfemminile" target="_blank" rel="noopener noreferrer">Lega Volley Femminile YT</a>
            <a href="https://www.youtube.com/@corrieredellosport" target="_blank" rel="noopener noreferrer">Corriere dello Sport TV YT</a>
            <a href="https://tv.comofootball.com/" target="_blank" rel="noopener noreferrer">Como TV</a>
            <a href="https://www.lbatv.com/" target="_blank" rel="noopener noreferrer">LBA TV</a>
            <a href="https://tv.volleyballworld.com/" target="_blank" rel="noopener noreferrer">VBTV</a>
            <a href="https://sport.sky.it/" target="_blank" rel="noopener noreferrer">Sky Sport / NOW</a>
            <a href="https://www.dazn.com/it-IT/home" target="_blank" rel="noopener noreferrer">DAZN IT / DAZN 1 / NFL Game Pass</a>
            <a href="https://www.primevideo.com/" target="_blank" rel="noopener noreferrer">Prime Video / LaB Channel</a>
            <a href="https://www.netflix.com/" target="_blank" rel="noopener noreferrer">Netflix</a>
            <a href="https://www.nba.com/watch/league-pass-stream" target="_blank" rel="noopener noreferrer">NBA League Pass</a>
            <a href="https://www.disneyplus.com/" target="_blank" rel="noopener noreferrer">Disney+ IT</a>
          </div>
          <div class="dir-box">
            <h3>🇪🇺 Svizzera &amp; Europa Free/Pay</h3>
            <a href="https://www.rsi.ch/play/tv" target="_blank" rel="noopener noreferrer">RSI La 1 / La 2 / RSI Play (CH)</a>
            <a href="https://www.ziggosport.nl/" target="_blank" rel="noopener noreferrer">Ziggo Sport / ESPN NL (NL)</a>
            <a href="https://www.ceskatelevize.cz/ivysilani/" target="_blank" rel="noopener noreferrer">ČT sport / iVysílání (CZ)</a>
            <a href="https://tv.nova.cz/sport" target="_blank" rel="noopener noreferrer">Nova Sport / Canal+ Sport (CZ)</a>
            <a href="https://www.ertflix.gr/" target="_blank" rel="noopener noreferrer">ERTFLIX / Nova Sports (GR)</a>
            <a href="https://www.rtp.pt/play/" target="_blank" rel="noopener noreferrer">RTP Play / DAZN PT (PT)</a>
            <a href="https://www.rtve.es/play/deportes/" target="_blank" rel="noopener noreferrer">RTVE Play / CayoTV (ES)</a>
            <a href="https://www.bbc.co.uk/iplayer/categories/sport/featured" target="_blank" rel="noopener noreferrer">BBC iPlayer / S4C / ITVX</a>
            <a href="https://viaplay.dk/" target="_blank" rel="noopener noreferrer">TV 2 / TV3 / See (DK)</a>
            <a href="https://www.tv4play.se/" target="_blank" rel="noopener noreferrer">TV4 / V Sport (SE)</a>
            <a href="https://www.magentasport.de/" target="_blank" rel="noopener noreferrer">MagentaSport / Sport1 (DE)</a>
            <a href="https://on.orf.at/live" target="_blank" rel="noopener noreferrer">ORF SPORT + / Sporteurope.TV (AT)</a>
            <a href="https://www.digisport.ro/" target="_blank" rel="noopener noreferrer">Digi Sport / Prima Sport (RO)</a>
          </div>
          <div class="dir-box">
            <h3>🌎 Mondo • MENA • Asia • Africa</h3>
            <a href="https://www.beinsports.com/en-mena/tv-guide" target="_blank" rel="noopener noreferrer">beIN SPORTS MENA / TR</a>
            <a href="https://app.setantasports.com/" target="_blank" rel="noopener noreferrer">Setanta Eurasia</a>
            <a href="https://abema.tv/video/genre/sports" target="_blank" rel="noopener noreferrer">ABEMA (JP)</a>
            <a href="https://www.zee5.com/" target="_blank" rel="noopener noreferrer">ZEE5 (IN)</a>
            <a href="https://www.tvnz.co.nz/livetv" target="_blank" rel="noopener noreferrer">TVNZ+ / TVNZ Duke (NZ)</a>
            <a href="https://www.espn.com/watch/" target="_blank" rel="noopener noreferrer">ESPN / ABC / Tubi / YES</a>
            <a href="https://www.tennischannel.com/" target="_blank" rel="noopener noreferrer">Tennis Channel / Willow (US)</a>
            <a href="https://tv.destinationcalcio.com/" target="_blank" rel="noopener noreferrer">Destination Calcio TV</a>
            <a href="https://www.tsn.ca/live" target="_blank" rel="noopener noreferrer">TSN / Sportsnet (CA)</a>
            <a href="https://www.youtube.com/@getv" target="_blank" rel="noopener noreferrer">GE TV / CazéTV / ESPN YT (BR)</a>
            <a href="https://www.sportytv.com/" target="_blank" rel="noopener noreferrer">SportyTV (Africa)</a>
          </div>
        </div>
      </div>

      <div class="admin-toggle-wrap">
        <button type="button" id="adminToggleBtn" class="admin-toggle-btn">⚙️ Gestione Rapida &amp; Salute Fonti</button>
      </div>
      <div id="adminBox" class="admin-box">
        <h3>
          <span>🛠️ Gestione Manuale &amp; Diagnostica Pipeline v2</span>
          <span id="adminAuthStatus" style="font-size:.76rem;color:var(--muted);">🔒 Token non impostato</span>
        </h3>
        <div id="adminHealthSummary" class="admin-health" style="display:none;"></div>
        <p class="admin-note">Token GitHub limitato a <code>semprejuve/guida-tv</code> (<code>Contents: Read &amp; Write</code>). Salvato solo nel tuo browser.</p>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
          <input type="password" id="adminTokenInp" class="admin-inp" style="flex:1 1 260px;" placeholder="🔑 Incolla GitHub Token (github_pat_...)" />
          <button type="button" id="adminSaveTokenBtn" class="admin-btn">Salva Token</button>
          <button type="button" id="adminClearTokenBtn" class="admin-btn danger">Esci</button>
        </div>
        <div class="admin-grid">
          <input type="date" id="admData" class="admin-inp" />
          <input type="time" id="admOra" class="admin-inp" value="18:00" />
          <input type="text" id="admSport" class="admin-inp" placeholder="Sport (es. Calcio, NBA)" />
          <input type="text" id="admComp" class="admin-inp" placeholder="Competizione" />
          <input type="text" id="admEvento" class="admin-inp" placeholder="Evento (es. Squadra A - Squadra B)" />
          <input type="text" id="admCanale" class="admin-inp" placeholder="Canale" />
          <input type="text" id="admPaese" class="admin-inp" value="Italia" placeholder="Paese" />
          <select id="admTipo" class="admin-inp"><option value="free">🆓 Free</option><option value="pay">💎 Pay TV</option></select>
          <input type="url" id="admLink" class="admin-inp" placeholder="Link ufficiale (obbligatorio)" />
        </div>
        <button type="button" id="adminAddBtn" class="admin-btn save">➕ Aggiungi al sito (salva su GitHub)</button>
      </div>
    </section>

    <section id="tabDiritti" class="tab-section news-scope">
      <div class="style-bar" data-style-host></div>
      <div class="news-ticker" id="dirittiTickerBox" style="display:none;"><span class="news-ticker-badge">⚡ DIRITTI TV</span><div class="news-ticker-wrap"><div class="news-ticker-track" id="dirittiTickerTrack"></div></div></div>
      <div class="search-wrap"><input type="text" id="dirittiSearch" class="search-box" placeholder="🔍 Cerca DAZN (EU/CA/JP), ABEMA, ZEE5, ProSieben, Sky, beIN, Dakar, Pluto TV..." /><button type="button" id="dirittiSearchClear" class="search-clear">✕</button></div>
      <div class="news-chips" id="dirittiFilters">
        <button type="button" class="news-chip active" data-dcat="Tutti">🌍 Tutte</button>
        <button type="button" class="news-chip dazn-chip" data-dcat="DAZN_ABEMA">⚡ DAZN + ABEMA</button>
        <button type="button" class="news-chip ita-chip" data-dcat="ITA_ONLY">🇮🇹 Italia / Azzurri</button>
        <button type="button" class="news-chip" data-dcat="IT">🇮🇹 Mercato Italia</button>
        <button type="button" class="news-chip" data-dcat="COPPE">🇪🇺 Europa &amp; Coppe</button>
        <button type="button" class="news-chip" data-dcat="EXTRA">🏅 Motori, Pallamano &amp; Altri</button>
        <button type="button" class="news-chip" data-dcat="PLUTO">📺 Pluto TV &amp; FAST</button>
        <button type="button" class="news-chip" data-dcat="MEDIA">📡 Media &amp; Streaming</button>
      </div>
      <div class="toolbar-row"><span id="dirittiStatus">Seleziona questa sezione per caricare i Diritti Sportivi...</span></div>
      <div id="dirittiContainer"></div>
    </section>

    <section id="tabNotizie" class="tab-section news-scope">
      <div class="style-bar" data-style-host></div>
      <div class="news-ticker" id="notizieTickerBox" style="display:none;"><span class="news-ticker-badge">🏆 NOTIZIE SPORTIVE</span><div class="news-ticker-wrap"><div class="news-ticker-track" id="notizieTickerTrack"></div></div></div>
      <div class="search-wrap"><input type="text" id="notizieSearch" class="search-box" placeholder="🔍 Cerca disciplina, atleta, Eurolega o Serie A Basket..." /><button type="button" id="notizieSearchClear" class="search-clear">✕</button></div>
      <div class="news-chips" id="notizieFilters">
        <button type="button" class="news-chip active" data-ncat="Tutti">🌍 Tutte</button>
        <button type="button" class="news-chip ita-chip" data-ncat="ITA_ONLY">🇮🇹 Italia / Azzurri</button>
        <button type="button" class="news-chip" data-ncat="🏅 Sport Individuali">🏅 Sport Individuali</button>
        <button type="button" class="news-chip" data-ncat="🏎️ Motori">🏎️ Motori</button>
        <button type="button" class="news-chip" data-ncat="🤝 Sport di Squadra">🤝 Sport di Squadra</button>
      </div>
      <div class="news-chips" id="notizieSubFilters" style="display:none;"></div>
      <div class="toolbar-row"><span id="notizieStatus">Seleziona questa sezione per caricare le Notizie Sportive...</span></div>
      <div id="notizieContainer"></div>
    </section>

    <section id="tabMercato" class="tab-section news-scope">
      <div class="style-bar" data-style-host></div>
      <div class="news-ticker" id="mercatoTickerBox" style="display:none;"><span class="news-ticker-badge">🔁 MERCATO</span><div class="news-ticker-wrap"><div class="news-ticker-track" id="mercatoTickerTrack"></div></div></div>
      <div class="search-wrap"><input type="text" id="mercatoSearch" class="search-box" placeholder="🔍 Cerca giocatore, club o insider (Di Marzio, Schira, Romano)..." /><button type="button" id="mercatoSearchClear" class="search-clear">✕</button></div>
      <div class="news-chips" id="mercatoFilters">
        <button type="button" class="news-chip active" data-mcat="Tutti">🌍 Tutte</button>
        <button type="button" class="news-chip ita-chip" data-mcat="✅ Ufficiale">✅ Ufficiali</button>
        <button type="button" class="news-chip" data-mcat="Gianluca Di Marzio">Gianluca Di Marzio</button>
        <button type="button" class="news-chip" data-mcat="Nicolò Schira">Nicolò Schira</button>
        <button type="button" class="news-chip" data-mcat="Fabrizio Romano">Fabrizio Romano</button>
        <button type="button" class="news-chip" data-mcat="🇮🇹 Serie A">🇮🇹 Serie A</button>
        <button type="button" class="news-chip" data-mcat="🌍 Estero & Altri">🌍 Estero &amp; Altri</button>
      </div>
      <div class="toolbar-row"><span id="mercatoStatus">Seleziona questa sezione per caricare il Calciomercato...</span></div>
      <div id="mercatoContainer"></div>
    </section>

    <section id="tabUsa" class="tab-section news-scope">
      <div class="style-bar" data-style-host></div>
      <div class="news-ticker" id="usaTickerBox" style="display:none;"><span class="news-ticker-badge">🇺🇸 SPORT USA</span><div class="news-ticker-wrap"><div class="news-ticker-track" id="usaTickerTrack"></div></div></div>
      <div class="search-wrap"><input type="text" id="usaSearch" class="search-box" placeholder="🔍 Cerca NFL, NBA, NHL, MLB, NCAA..." /><button type="button" id="usaSearchClear" class="search-clear">✕</button></div>
      <div class="news-chips" id="usaFilters">
        <button type="button" class="news-chip active" data-ucat="Tutti">🌍 Tutte</button>
        <button type="button" class="news-chip ita-chip" data-ucat="ITA_ONLY">🇮🇹 Italia / Azzurri</button>
        <button type="button" class="news-chip" data-ucat="🏈 NFL">🏈 NFL</button>
        <button type="button" class="news-chip" data-ucat="🏀 NBA">🏀 NBA</button>
        <button type="button" class="news-chip" data-ucat="🏒 NHL">🏒 NHL</button>
        <button type="button" class="news-chip" data-ucat="⚾ MLB">⚾ MLB</button>
        <button type="button" class="news-chip" data-ucat="🎓 NCAA">🎓 NCAA</button>
      </div>
      <div class="toolbar-row"><span id="usaStatus">Seleziona questa sezione per caricare le notizie di Sport USA...</span></div>
      <div id="usaContainer"></div>
    </section>

    <section id="tabFantasy" class="tab-section news-scope">
      <div class="style-bar" data-style-host></div>
      <div class="news-ticker" id="fantasyTickerBox" style="display:none;"><span class="news-ticker-badge">🎮 FANTASY USA</span><div class="news-ticker-wrap"><div class="news-ticker-track" id="fantasyTickerTrack"></div></div></div>
      <div class="search-wrap"><input type="text" id="fantasySearch" class="search-box" placeholder="🔍 Cerca waiver, infortunio, start/sit o ranking Fantasy USA..." /><button type="button" id="fantasySearchClear" class="search-clear">✕</button></div>
      <div class="news-chips" id="fantasyFilters">
        <button type="button" class="news-chip active" data-fcat="Tutti">🌍 Tutte</button>
        <button type="button" class="news-chip" data-fcat="🏈 Fantasy NFL">🏈 Fantasy NFL</button>
        <button type="button" class="news-chip" data-fcat="🏀 Fantasy NBA">🏀 Fantasy NBA</button>
        <button type="button" class="news-chip" data-fcat="⚾ Fantasy MLB">⚾ Fantasy MLB</button>
        <button type="button" class="news-chip" data-fcat="🏒 Fantasy NHL">🏒 Fantasy NHL</button>
        <button type="button" class="news-chip" data-fcat="🎓 Fantasy CFB">🎓 Fantasy CFB</button>
      </div>
      <div class="toolbar-row"><span id="fantasyStatus">Seleziona questa sezione per caricare le news Fantasy USA...</span></div>
      <div id="fantasyContainer"></div>
    </section>

    <section id="tabSaved" class="tab-section news-scope">
      <div class="style-bar" data-style-host></div>
      <div class="search-wrap"><input type="text" id="savedSearch" class="search-box" placeholder="🔍 Cerca negli articoli salvati..." /><button type="button" id="savedSearchClear" class="search-clear">✕</button></div>
      <div class="news-chips" id="savedFilters">
        <button type="button" class="news-chip active" data-scat="Tutti">🌍 Tutti</button>
        <button type="button" class="news-chip" data-scat="Diritti">📡 Diritti</button>
        <button type="button" class="news-chip" data-scat="Notizie">🏆 Notizie Sportive</button>
        <button type="button" class="news-chip" data-scat="Mercato">🔁 Mercato</button>
        <button type="button" class="news-chip" data-scat="USA">🇺🇸 Sport USA</button>
        <button type="button" class="news-chip" data-scat="Fantasy">🎮 Fantasy USA</button>
      </div>
      <div class="toolbar-row"><span id="savedStatus">0 articoli salvati da leggere</span><div class="toolbar-right"><button type="button" id="savedClearAllBtn" class="reset-btn">🗑️ Svuota elenco</button></div></div>
      <div id="savedContainer"></div>
    </section>
  </div>

  <button type="button" id="scrollTopBtn" class="scroll-top-btn" title="Torna in cima">↑</button>
  <div id="toast" class="toast"></div>

  <script>
    const STORAGE_KEY="guidaTvV2_filters", FAVS_KEY="guidaTvSportFavs_v1", FAV_RULES_KEY="guidaTvFavRules_v1", GH_PAT_KEY="guidaTvGhPat_v1";
    const PALETTE_KEY="guidaTvPalette_v3", NEWS_LAYOUT_KEY="guidaTvNewsLayout_v2", BOOKMARKS_KEY="guidaTvBookmarks_v1";
    const PREVIEW_CHANNELS_COUNT=4, GH_REPO="semprejuve/guida-tv", MANUAL_FILE="manual_events.json";

    const PALETTES=[
      {id:"graphite",label:"Graphite",dot:"#f97316"},
      {id:"carbon",label:"Carbon Steel",dot:"#22d3ee"},
      {id:"slate",label:"Dark Slate",dot:"#38bdf8"},
      {id:"emerald",label:"Emerald Broadcast",dot:"#6ee7b7"},
      {id:"amber",label:"Amber Editorial",dot:"#fcd34d"}
    ];
    const TV_VIEWS=[
      {id:"cards",label:"⊞ Schede"},
      {id:"timeline",label:"☰ Timeline"}
    ];
    const NEWS_LAYOUTS=[
      {id:"cards",label:"⊞ Card"},
      {id:"magazine",label:"📰 Magazine"},
      {id:"list",label:"☰ Lista"},
      {id:"timeline",label:"│ Timeline"},
      {id:"split",label:"◫ Split"}
    ];

    const SPORT_GROUPS = {
      ALL_INVERNALI: { label:"⛷️ Sci, Salto & Sport Invernali", sports:["Sci Alpino","Snowboard","Salto con gli Sci","Biathlon & Fondo","Bob & Skeleton","Pattinaggio"] },
      ALL_COMBATTIMENTO: { label:"🥊 Combattimento (Boxe & UFC)", sports:["Boxe","UFC & MMA"] },
    };
    const VALIDATION_BADGES = {
      fixture_exact: { label:"✔ Ufficiale", cls:"" },
      calendar_venue: { label:"📅 Calendario", cls:"" },
      editorial_live: { label:"✍️ Editoriale", cls:"" },
      quorum_live: { label:"👥 Confermato", cls:"amber" },
      manual: { label:"🛠️ Manuale", cls:"amber" },
    };
    const sportIcons = {
      "Calcio":"⚽","Pallavolo":"🏐","Basket":"🏀","NBA":"🏀","Motorsport":"🏁","Tennis":"🎾",
      "Sci Alpino":"⛷️","Snowboard":"🏂","Salto con gli Sci":"🪂","Biathlon & Fondo":"🎿","Bob & Skeleton":"🛷","Pattinaggio":"⛸️",
      "Hockey su ghiaccio":"🏒","Pallamano":"🤾","Pallanuoto":"🤽","Rugby":"🏉","Boxe":"🥊","UFC & MMA":"🥊",
      "Cricket":"🏏","Nuoto":"🏊","Atletica":"🏃","Ciclismo":"🚴","Vela":"⛵","Baseball":"⚾","Golf":"⛳","Snooker & Darts":"🎯","Football Americano":"🏈"
    };
    const SPORT_ACCENTS = {
      "Calcio":"#10b981","Motorsport":"#ef4444","NBA":"#f97316","Basket":"#fb923c","Tennis":"#84cc16",
      "Sci Alpino":"#06b6d4","Snowboard":"#06b6d4","Salto con gli Sci":"#06b6d4","Biathlon & Fondo":"#06b6d4","Bob & Skeleton":"#06b6d4","Pattinaggio":"#06b6d4",
      "Football Americano":"#6366f1","Rugby":"#6366f1","Pallavolo":"#8b5cf6","Pallamano":"#8b5cf6","Pallanuoto":"#8b5cf6",
      "Boxe":"#dc2626","UFC & MMA":"#dc2626","Cricket":"#14b8a6","Snooker & Darts":"#14b8a6","Ciclismo":"#eab308","Hockey su ghiaccio":"#38bdf8"
    };
    const countryFlags = {
      "Italia":"🇮🇹","DAZN Free Italia":"🇮🇹⚡","DAZN Free Spagna":"🇪🇸⚡","DAZN Free Belgio":"🇧🇪⚡","DAZN Free Germania":"🇩🇪⚡","DAZN Free Portogallo":"🇵🇹⚡","DAZN Free Canada":"🇨🇦⚡","DAZN Free Francia":"🇫🇷⚡","DAZN Free UK":"🇬🇧⚡","San Marino":"🇸🇲",
      "Svizzera":"🇨🇭","Cipro":"🇨🇾","Russia":"🇷🇺","Israele":"🇮🇱","Giappone":"🇯🇵","India":"🇮🇳","Slovenia":"🇸🇮","Estonia":"🇪🇪","Lussemburgo":"🇱🇺","Islanda":"🇮🇸","Montenegro":"🇲🇪","Macedonia del Nord":"🇲🇰","Moldavia":"🇲🇩","Kosovo":"🇽🇰","Georgia":"🇬🇪","Azerbaigian":"🇦🇿","Kazakistan":"🇰🇿",
      "MENA":"🇶🇦","Setanta Eurasia":"🌏","Lettonia":"🇱🇻","Lituania":"🇱🇹","Ucraina":"🇺🇦","Germania":"🇩🇪","Francia":"🇫🇷","Inghilterra":"🇬🇧","Irlanda":"🇮🇪",
      "Spagna":"🇪🇸","Austria":"🇦🇹","Belgio":"🇧🇪","Olanda":"🇳🇱","Romania":"🇷🇴","Portogallo":"🇵🇹","Polonia":"🇵🇱",
      "Grecia":"🇬🇷","Bulgaria":"🇧🇬","Malta":"🇲🇹","Turchia":"🇹🇷","Rep. Ceca":"🇨🇿","Slovacchia":"🇸🇰","Ungheria":"🇭🇺",
      "Serbia":"🇷🇸","Croazia":"🇭🇷","Bosnia":"🇧🇦","Albania":"🇦🇱","Svezia":"🇸🇪","Norvegia":"🇳🇴","Danimarca":"🇩🇰",
      "Finlandia":"🇫🇮","USA":"🇺🇸","Canada":"🇨🇦","Brasile":"🇧🇷","Argentina":"🇦🇷","Africa":"🌍","Asia":"🌏","Australia":"🇦🇺","Nuova Zelanda":"🇳🇿"
    };

    const ITALIA_COUNTRIES = ["Italia","DAZN Free Italia","San Marino"];
    const EU_COUNTRIES = ["Germania","Francia","Inghilterra","Irlanda","Spagna","Austria","Belgio","Olanda","Romania","Portogallo","Polonia","Grecia","Bulgaria","Malta","Turchia","Rep. Ceca","Slovacchia","Ungheria","Serbia","Croazia","Bosnia","Albania","Svezia","Norvegia","Danimarca","Finlandia","Svizzera","Slovenia","Estonia","Lettonia","Lituania","Lussemburgo","Islanda","Montenegro","Macedonia del Nord","Moldavia","Kosovo","DAZN Free Spagna","DAZN Free Belgio","DAZN Free Germania","DAZN Free Portogallo","DAZN Free Francia","DAZN Free UK"];
    const ASIA_OCEANIA_COUNTRIES = ["MENA","Setanta Eurasia","Giappone","India","Asia","Israele","Georgia","Azerbaigian","Kazakistan","Australia","Nuova Zelanda"];
    const NORTH_AMERICA_COUNTRIES = ["USA","Canada","DAZN Free Canada"];
    const SOUTH_AMERICA_COUNTRIES = ["Brasile","Argentina"];
    const AFRICA_COUNTRIES = ["Africa"];

    let channelsById = {}, allEvents = [], manualHidden = [], unmappedChannelCount = 0;
    let selectedSport="Tutti", selectedCountry="Tutti", selectedTimeSlot="tutti", selectedTipo="tutti", onlyFavorites=false, viewMode="cards", selectedDay="", searchQuery="", showConcluded=false, favKeys=new Set(), favRules=[];
    let activeTab="tabGuida", activePalette="graphite", newsLayout="cards", bookmarks=[], splitActiveIdx={}, cacheVersion="", lastHealthIso="";

    try{ const p=localStorage.getItem(PALETTE_KEY); if(PALETTES.some(x=>x.id===p)) activePalette=p; }catch(_){}
    try{ const nl=localStorage.getItem(NEWS_LAYOUT_KEY); if(NEWS_LAYOUTS.some(x=>x.id===nl)) newsLayout=nl; }catch(_){}
    try{ bookmarks=JSON.parse(localStorage.getItem(BOOKMARKS_KEY)||"[]"); if(!Array.isArray(bookmarks)) bookmarks=[]; }catch(_){}
    try{ favRules=JSON.parse(localStorage.getItem(FAV_RULES_KEY)||"[]"); if(!Array.isArray(favRules)) favRules=[]; }catch(_){}

    function escapeHtml(s){ return String(s||"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;"); }
    function safeUrl(u){ const s=String(u||"").trim(); return /^https?:\/\//i.test(s)?s:"#"; }
    function normSearch(s){ return String(s||"").toLowerCase().replace(/ł/g,"l").replace(/ø/g,"o").replace(/đ/g,"d").replace(/ß/g,"ss").replace(/ı/g,"i").normalize("NFD").replace(/[\u0300-\u036f]/g,""); }
    function debounce(fn,ms){ let t; return (...a)=>{ clearTimeout(t); t=setTimeout(()=>fn(...a),ms); }; }
    function showToast(msg){ const t=document.getElementById("toast"); t.textContent=msg; t.classList.add("show"); clearTimeout(t._tm); t._tm=setTimeout(()=>t.classList.remove("show"),2600); }
    function hasAdminToken(){ return Boolean((localStorage.getItem(GH_PAT_KEY)||"").trim()); }

    function formatRelAge(iso){
      const ts=Date.parse(iso);
      if(!Number.isFinite(ts)) return "";
      const mins=Math.max(0,Math.round((Date.now()-ts)/60000));
      if(mins<1) return "ora";
      if(mins<60) return `${mins} min fa`;
      const h=Math.floor(mins/60), r=mins%60;
      return r?`${h}h ${r}m fa`:`${h}h fa`;
    }
    function refreshBotStatus(){
      if(!lastHealthIso) return;
      const el=document.getElementById("botStatus");
      if(!el) return;
      const age=formatRelAge(lastHealthIso);
      const dt=new Date(lastHealthIso).toLocaleString("it-IT",{timeZone:"Europe/Rome",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"});
      el.textContent=`🤖 Aggiornato ${age?`${age} (${dt})`:dt}`;
      el.style.display="inline-flex";
    }

    function applyPalette(id){
      activePalette=PALETTES.some(x=>x.id===id)?id:"graphite";
      document.body.dataset.palette=activePalette;
      try{localStorage.setItem(PALETTE_KEY,activePalette);}catch(_){}
      document.querySelectorAll("[data-set-pal]").forEach(b=>b.classList.toggle("active",b.dataset.setPal===activePalette));
    }
    function mountTvStyleBar(){
      const bar=document.getElementById("tvStyleBar");
      bar.innerHTML=`<div class="nsb-group"><span class="nsb-label">👁️ Vista:</span>${TV_VIEWS.map(v=>`<button type="button" class="nsb-btn" data-set-tvview="${v.id}">${v.label}</button>`).join("")}</div><div class="nsb-group"><span class="nsb-label">🎨 Colori:</span>${PALETTES.map(p=>`<button type="button" class="nsb-btn" data-set-pal="${p.id}"><span class="pal-dot" style="background:${p.dot}"></span>${p.label}</button>`).join("")}</div>`;
      bar.querySelectorAll("[data-set-tvview]").forEach(b=>b.onclick=()=>{ viewMode=b.dataset.setTvview; saveFilters(); updateUI(); });
      bar.querySelectorAll("[data-set-pal]").forEach(b=>b.onclick=()=>applyPalette(b.dataset.setPal));
    }
    function mountNewsStyleBars(){
      const html=`<div class="nsb-group"><span class="nsb-label">📰 Layout:</span>${NEWS_LAYOUTS.map(l=>`<button type="button" class="nsb-btn" data-set-nlayout="${l.id}">${l.label}</button>`).join("")}</div><div class="nsb-group"><span class="nsb-label">🎨 Colori:</span>${PALETTES.map(p=>`<button type="button" class="nsb-btn" data-set-pal="${p.id}"><span class="pal-dot" style="background:${p.dot}"></span>${p.label}</button>`).join("")}</div>`;
      document.querySelectorAll("[data-style-host]").forEach(h=>{
        h.innerHTML=html;
        h.querySelectorAll("[data-set-nlayout]").forEach(b=>b.onclick=()=>{ newsLayout=b.dataset.setNlayout; try{localStorage.setItem(NEWS_LAYOUT_KEY,newsLayout);}catch(_){} document.querySelectorAll("[data-set-nlayout]").forEach(x=>x.classList.toggle("active",x.dataset.setNlayout===newsLayout)); rerenderAllLoadedNews(); });
        h.querySelectorAll("[data-set-pal]").forEach(b=>b.onclick=()=>applyPalette(b.dataset.setPal));
      });
      document.querySelectorAll("[data-set-nlayout]").forEach(x=>x.classList.toggle("active",x.dataset.setNlayout===newsLayout));
      applyPalette(activePalette);
      document.getElementById("savedCountBadge").textContent=String(bookmarks.length);
    }

    function saveBookmarks(){ try{localStorage.setItem(BOOKMARKS_KEY,JSON.stringify(bookmarks));}catch(_){} document.getElementById("savedCountBadge").textContent=String(bookmarks.length); }
    function getBmKey(x){ return String(x.url||x.link||x.titolo||"").trim(); }
    function isBookmarked(x){ const k=getBmKey(x); return Boolean(k)&&bookmarks.some(b=>getBmKey(b)===k); }
    function toggleBookmark(it,sec){ const k=getBmKey(it); if(!k) return false; const i=bookmarks.findIndex(b=>getBmKey(b)===k); if(i>=0){bookmarks.splice(i,1);saveBookmarks();showToast("🗑️ Rimosso");return false;} bookmarks.unshift({...it,sezione:sec,savedAt:Math.floor(Date.now()/1000)}); saveBookmarks(); showToast("🔖 Salvato!"); return true; }

    function getRomeNow(){ const m=Object.fromEntries(new Intl.DateTimeFormat("en-CA",{timeZone:"Europe/Rome",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).formatToParts(new Date()).map(p=>[p.type,p.value])); return { dateStr:`${m.year}-${m.month}-${m.day}`, mins:(parseInt(m.hour,10)%24)*60+parseInt(m.minute,10), ms:Date.now() }; }
    function getDaysList(todayStr){ const [y,m,d]=todayStr.split("-").map(Number), days=[]; for(let i=0;i<3;i++){ const dt=new Date(Date.UTC(y,m-1,d+i)); days.push({ dateStr:`${dt.getUTCFullYear()}-${String(dt.getUTCMonth()+1).padStart(2,"0")}-${String(dt.getUTCDate()).padStart(2,"0")}`, topLabel:i===0?"OGGI":(i===1?"DOMANI":dt.toLocaleDateString("it-IT",{weekday:"short",timeZone:"UTC"}).replace(".","").toUpperCase()), subLabel:dt.toLocaleDateString("it-IT",{day:"2-digit",month:"short",timeZone:"UTC"}).replace(".","") }); } return days; }
    function formatDayLabel(ds){ const today=getRomeNow().dateStr, [y,m,d]=ds.split("-").map(Number), lbl=new Date(Date.UTC(y,m-1,d)).toLocaleDateString("it-IT",{weekday:"long",day:"numeric",month:"long",timeZone:"UTC"}); return ds===today?`OGGI • ${lbl}`:lbl; }
    function formatShortDay(ds,ts){ if(ds===ts) return "Oggi"; const [y,m,d]=ds.split("-").map(Number); return new Date(Date.UTC(y,m-1,d)).toLocaleDateString("it-IT",{weekday:"short",day:"numeric",month:"short",timeZone:"UTC"}); }
    function timeToMinutes(o){ const m=/^(\d{1,2}):(\d{2})$/.exec((o||"").trim()); return m?parseInt(m[1],10)*60+parseInt(m[2],10):0; }
    function formatCountdown(startMs,nowMs){
      const diffM=Math.round((startMs-nowMs)/60000);
      if(diffM<=0) return "Tra poco";
      if(diffM<60) return `Tra ${diffM}m`;
      if(diffM<=180){ const h=Math.floor(diffM/60), r=diffM%60; return r?`Tra ${h}h ${r}m`:`Tra ${h}h`; }
      return "";
    }

    function isFastCh(c){ const s=`${c.name} ${c.link||""}`.toLowerCase(); return /\b(?:tubi|pluto|golazo|fast)\b|bein\s*sports?\s*xtra/.test(s); }
    function isYouTubeCh(c){ const s=`${c.name} ${c.link||""}`.toLowerCase(); return s.includes("youtube")||/\b(?:cayotv|ge\s*tv|caz[ée]\s*tv|rom[áa]rio\s*tv|jovem\s*pan|sportynet)\b/.test(s); }
    function isDaznCh(c){ const s=`${c.name} ${c.country}`.toLowerCase(); return s.includes("dazn"); }

    function chPrio(c){ const pay=c.tier==="pay"?20:0, p=c.country||""; return pay+(p==="Italia"?1:(p.startsWith("DAZN Free")?2:(p==="Svizzera"?3:(p==="MENA"?5:(EU_COUNTRIES.includes(p)?6:10))))); }
    function hydrateEvent(ev){
      const chans = (ev.broadcasts||[]).map(b=>{
        const meta = channelsById[b.channel_id] || (unmappedChannelCount++, { id:b.channel_id, name:b.channel_id, country:"Europa", tier:b.tier||"pay", link:"#" });
        return { ...meta, tier:b.tier||meta.tier, pre_game_min:b.pre_game_min||0, source_kind:b.source_kind||"", prio:chPrio({ ...meta, tier:b.tier||meta.tier }) };
      }).sort((a,b)=>a.prio-b.prio||a.name.localeCompare(b.name));
      return {
        ...ev,
        startMs: Date.parse(ev.start_utc),
        endMs: Date.parse(ev.end_utc_est),
        mins: timeToMinutes(ev.time_rome),
        channels: chans,
        searchBlob: normSearch(`${ev.title} ${ev.competition} ${ev.sport} ${ev.venue||""} ${ev.note||""} ${chans.map(c=>`${c.name} ${c.country}`).join(" ")}`),
      };
    }

    function matchesSport(ev,sel){ return sel==="Tutti"||(SPORT_GROUPS[sel]?SPORT_GROUPS[sel].sports.includes(ev.sport):ev.sport===sel); }
    function matchesCountryCh(c,sel){
      if(sel==="Tutti") return true;
      if(sel==="ALL_ITALIA") return ITALIA_COUNTRIES.includes(c.country);
      if(sel==="ALL_EU") return EU_COUNTRIES.includes(c.country)||c.country==="Europa";
      if(sel==="ALL_ASIA_OCEANIA") return ASIA_OCEANIA_COUNTRIES.includes(c.country);
      if(sel==="ALL_NORTH_AMERICA") return NORTH_AMERICA_COUNTRIES.includes(c.country);
      if(sel==="ALL_SOUTH_AMERICA") return SOUTH_AMERICA_COUNTRIES.includes(c.country);
      if(sel==="ALL_AFRICA") return AFRICA_COUNTRIES.includes(c.country);
      if(sel==="ALL_FAST") return isFastCh(c);
      if(sel==="ALL_YOUTUBE") return isYouTubeCh(c);
      if(sel==="ALL_DAZN") return isDaznCh(c);
      return c.country===sel;
    }
    function matchesTimeSlot(ev,slot,nowMs){
      if(slot==="tutti") return true;
      if(slot==="live") return ev.isLive;
      if(slot==="next2h") return ev.isLive||(ev.startMs>=nowMs&&ev.startMs-nowMs<=120*60000);
      if(slot==="notte") return ev.mins<360;
      if(slot==="mattina") return ev.mins>=360&&ev.mins<780;
      if(slot==="pomeriggio") return ev.mins>=780&&ev.mins<1080;
      return ev.mins>=1080;
    }
    function filterEvChannels(ev){ return ev.channels.filter(c=>matchesCountryCh(c,selectedCountry)&&(selectedTipo==="tutti"||c.tier===selectedTipo)); }
    function isHiddenByManual(ev){
      return manualHidden.some(h=>{
        if(h.id&&ev.id&&String(h.id)===String(ev.id)) return true;
        return (!h.data||h.data===ev.date_rome)&&(!h.sport||h.sport.toLowerCase()===(ev.sport||"").toLowerCase())&&h.evento&&h.evento.length>=3&&(ev.title||"").toLowerCase().includes(h.evento.toLowerCase());
      });
    }
    function isFavoriteEvent(ev){
      if(favKeys.has(ev.id)) return true;
      return favRules.some(r=>{
        if(r.startsWith("sport:")) return ev.sport===r.slice(6);
        const rn=normSearch(r);
        return rn.length>=2&&ev.searchBlob.includes(rn);
      });
    }

    function syncUrlParams(){
      try{
        const u=new URL(window.location.href), p=u.searchParams;
        if(activeTab&&activeTab!=="tabGuida") p.set("tab",activeTab); else p.delete("tab");
        if(selectedSport!=="Tutti") p.set("sport",selectedSport); else p.delete("sport");
        if(selectedCountry!=="Tutti") p.set("country",selectedCountry); else p.delete("country");
        if(selectedTipo!=="tutti") p.set("type",selectedTipo); else p.delete("type");
        if(searchQuery.trim()) p.set("q",searchQuery.trim()); else p.delete("q");
        history.replaceState(null,"",u.toString());
      }catch(_){}
    }
    function saveFilters(){
      try{
        const slotToSave=(selectedTimeSlot==="live"||selectedTimeSlot==="next2h")?"tutti":selectedTimeSlot;
        localStorage.setItem(STORAGE_KEY,JSON.stringify({sport:selectedSport,country:selectedCountry,timeSlot:slotToSave,tipo:selectedTipo,onlyFavorites,viewMode}));
      }catch(_){}
      syncUrlParams();
    }
    function saveFavs(){ try{localStorage.setItem(FAVS_KEY,JSON.stringify([...favKeys]));}catch(_){} }
    function saveFavRules(){ try{localStorage.setItem(FAV_RULES_KEY,JSON.stringify(favRules));}catch(_){} }
    function clearSearch(){ document.getElementById("searchInput").value=""; searchQuery=""; document.getElementById("searchClear").classList.remove("visible"); syncUrlParams(); updateUI(); }
    function resetAllFilters(){ selectedSport="Tutti"; selectedCountry="Tutti"; selectedTimeSlot="tutti"; selectedTipo="tutti"; onlyFavorites=false; document.getElementById("timeSlotSelect").value="tutti"; document.querySelectorAll(".type-pill[data-type]").forEach(b=>b.classList.toggle("active",b.dataset.type==="tutti")); clearSearch(); selectedDay=getRomeNow().dateStr; saveFilters(); updateUI(); }

    function syncQuickChips(){
      document.querySelectorAll("#quickRow .quick-chip").forEach(b=>{
        const qs=b.dataset.qsport||"Tutti", qc=b.dataset.qcountry||"Tutti", qt=b.dataset.qtype||"tutti", qq=(b.dataset.q||"").toLowerCase();
        const isOn=(selectedSport===qs)&&(selectedCountry===qc)&&(selectedTipo===qt)&&(searchQuery.trim().toLowerCase()===qq);
        b.classList.toggle("active",isOn);
      });
    }

    function downloadEventIcs(ev){
      const fmtIcs=ms=>new Date(ms).toISOString().replace(/[-:]/g,"").replace(/\.\d{3}/,"");
      const escIcs=s=>String(s||"").replace(/\\/g,"\\\\").replace(/,/g,"\\,").replace(/;/g,"\\;").replace(/\n/g,"\\n");
      const chNames=ev.channels.slice(0,6).map(c=>`${c.name} (${c.tier.toUpperCase()})`).join(", ");
      const desc=[ev.competition,ev.note,`Canali: ${chNames}`].filter(Boolean).join(" | ");
      const ics=[
        "BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//GuidaTVSportiva//IT","BEGIN:VEVENT",
        `UID:${ev.id}@guidatvsportiva`,
        `DTSTAMP:${fmtIcs(Date.now())}`,
        `DTSTART:${fmtIcs(ev.startMs)}`,
        `DTEND:${fmtIcs(ev.endMs)}`,
        `SUMMARY:${escIcs(`${ev.title} (${ev.sport})`)}`,
        ev.venue?`LOCATION:${escIcs(ev.venue)}`:"",
        `DESCRIPTION:${escIcs(desc)}`,
        "END:VEVENT","END:VCALENDAR"
      ].filter(Boolean).join("\r\n");
      const blob=new Blob([ics],{type:"text/calendar;charset=utf-8"});
      const a=document.createElement("a");
      a.href=URL.createObjectURL(blob);
      a.download=`${(ev.title||"evento").toLowerCase().replace(/[^a-z0-9]+/g,"-").slice(0,40)}.ics`;
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),1500);
      showToast("📅 Evento aggiunto (.ics)");
    }

    const PLATFORM_OPTIONS = [
      ["Tutti","🌍 Tutte le nazioni"],
      ["ALL_ITALIA","🇮🇹 Italia (free + pay)"],
      ["ALL_EU","🇪🇺 TV europee"],
      ["ALL_ASIA_OCEANIA","🌏 TV Asia e Oceania"],
      ["ALL_NORTH_AMERICA","🌎 TV nordamericane"],
      ["ALL_SOUTH_AMERICA","🌎 TV sudamericane"],
      ["ALL_AFRICA","🌍 TV africane"],
      ["ALL_FAST","📺 Canali FAST"],
      ["ALL_YOUTUBE","▶️ YouTube"],
      ["ALL_DAZN","⚡ DAZN"]
    ];

    function renderFavRulesBar(){
      const bar=document.getElementById("favRulesBar");
      bar.classList.toggle("open",onlyFavorites);
      if(!onlyFavorites) return;
      const sb=document.getElementById("favRuleSportBtn");
      const spKey=selectedSport!=="Tutti"&&!SPORT_GROUPS[selectedSport]?`sport:${selectedSport}`:"";
      if(spKey&&!favRules.includes(spKey)){
        sb.style.display="inline-block";
        sb.textContent=`⭐ Segui tutto ${selectedSport}`;
        sb.onclick=()=>{ if(!favRules.includes(spKey)){ favRules.push(spKey); saveFavRules(); updateUI(); showToast(`⭐ Segui ${selectedSport}`); } };
      } else {
        sb.style.display="none";
      }
      const chips=document.getElementById("favRulesChips");
      chips.innerHTML=favRules.length
        ? favRules.map((r,idx)=>`<span class="fav-chip">${r.startsWith("sport:")?`🏆 ${escapeHtml(r.slice(6))}`:`🔍 ${escapeHtml(r)}`}<button type="button" data-del-rule="${idx}" title="Rimuovi">✕</button></span>`).join("")
        : `<span style="font-size:.76rem;color:var(--muted);">Aggiungi una regola per seguire automaticamente tutte le gare di una squadra, un atleta, un canale o uno sport.</span>`;
      chips.querySelectorAll("[data-del-rule]").forEach(b=>b.onclick=()=>{ favRules.splice(parseInt(b.dataset.delRule,10),1); saveFavRules(); updateUI(); });
    }

    function renderControls(){
      const ss=document.getElementById("sportSelect"), uniq=[...new Set(allEvents.map(e=>e.sport))].sort();
      ss.innerHTML=`<option value="Tutti">🏆 Tutti gli sport</option>`;
      Object.entries(SPORT_GROUPS).forEach(([k,g])=>{ const o=document.createElement("option"); o.value=k; o.textContent=g.label; ss.appendChild(o); });
      uniq.forEach(s=>{ const o=document.createElement("option"); o.value=s; o.textContent=`${sportIcons[s]||"🏅"} ${s}`; ss.appendChild(o); });
      ss.value=(selectedSport==="Tutti"||SPORT_GROUPS[selectedSport]||uniq.includes(selectedSport))?selectedSport:(selectedSport="Tutti");

      const cs=document.getElementById("countrySelect");
      const countryCnt={};
      allEvents.forEach(ev=>{
        if(isHiddenByManual(ev)) return;
        const seenC=new Set();
        ev.channels.forEach(c=>{ if(c.country&&!seenC.has(c.country)){ seenC.add(c.country); countryCnt[c.country]=(countryCnt[c.country]||0)+1; } });
      });
      const singleCountries=Object.keys(countryCnt).sort((a,b)=>a.localeCompare(b,"it"));
      cs.innerHTML=PLATFORM_OPTIONS.map(([v,lbl])=>`<option value="${v}">${lbl}</option>`).join("")+
        (singleCountries.length?`<optgroup label="🏳️ Singole nazioni e piattaforme">${singleCountries.map(c=>`<option value="${escapeHtml(c)}">${countryFlags[c]||"📺"} ${escapeHtml(c)} (${countryCnt[c]})</option>`).join("")}</optgroup>`:"");
      const validCountries=new Set([...PLATFORM_OPTIONS.map(x=>x[0]),...singleCountries]);
      if(!validCountries.has(selectedCountry)) selectedCountry="Tutti";
      cs.value=selectedCountry;

      const {dateStr:todayStr, ms:nowMs}=getRomeNow(), daysList=getDaysList(todayStr);
      if(!daysList.some(d=>d.dateStr===selectedDay)) selectedDay=todayStr;
      const qN=normSearch(searchQuery.trim());
      const base=allEvents.filter(ev=>!isHiddenByManual(ev)&&matchesSport(ev,selectedSport)&&(!qN||ev.searchBlob.includes(qN)));
      const dCnt={};
      base.forEach(ev=>{ if((!onlyFavorites||isFavoriteEvent(ev))&&filterEvChannels(ev).length) dCnt[ev.date_rome]=(dCnt[ev.date_rome]||0)+1; });
      const curDay=base.filter(ev=>ev.date_rome===selectedDay&&(!onlyFavorites||isFavoriteEvent(ev))&&ev.channels.some(c=>matchesCountryCh(c,selectedCountry)));
      document.querySelector('[data-type="tutti"]').textContent=`🌍 Tutti (${curDay.length})`;
      document.querySelector('[data-type="free"]').textContent=`🆓 Solo Free (${curDay.filter(e=>e.channels.some(c=>matchesCountryCh(c,selectedCountry)&&c.tier==="free")).length})`;
      document.querySelector('[data-type="pay"]').textContent=`💎 Solo Pay TV (${curDay.filter(e=>e.channels.some(c=>matchesCountryCh(c,selectedCountry)&&c.tier==="pay")).length})`;
      const liveNow=base.filter(e=>(!onlyFavorites||isFavoriteEvent(e))&&nowMs>=e.startMs&&nowMs<=e.endMs&&filterEvChannels(e).length).length;
      document.getElementById("liveNowBtn").textContent=`🔴 In onda ora (${liveNow})`;
      document.getElementById("liveNowBtn").classList.toggle("active-live",selectedTimeSlot==="live");
      const totalFavs=favKeys.size+favRules.length;
      document.getElementById("favOnlyBtn").textContent=`⭐ Preferiti${totalFavs?` (${totalFavs})`:""}`;
      document.getElementById("favOnlyBtn").classList.toggle("active-fav",onlyFavorites);
      renderFavRulesBar();
      syncQuickChips();
      document.querySelectorAll("[data-set-tvview]").forEach(b=>b.classList.toggle("active",b.dataset.setTvview===viewMode));
      const hs=document.getElementById("heroStatsPill");
      hs.textContent=`📡 ${allEvents.length} Dirette • ${new Set(allEvents.flatMap(e=>e.channels.map(c=>c.id))).size} Canali`;
      hs.style.display=allEvents.length?"inline-flex":"none";

      const dc=document.getElementById("dayFilters"); dc.innerHTML="";
      daysList.forEach(d=>{
        const b=document.createElement("button"); b.type="button"; b.className=`day-pill ${selectedDay===d.dateStr?"active":""}`;
        b.innerHTML=`<span class="d-top">${d.topLabel}</span><span class="d-sub">${d.subLabel}</span><span class="d-cnt">${dCnt[d.dateStr]||0}</span>`;
        b.onclick=()=>{ selectedDay=d.dateStr; showConcluded=false; updateUI(); };
        dc.appendChild(b);
      });
    }

    function buildChRow(c){
      const isPay=c.tier==="pay", isDazn=isDaznCh(c)&&!isPay, pre=c.pre_game_min>0?` <span class="channel-time">• pre -${c.pre_game_min}m</span>`:"";
      return `<a class="channel-row ${isDazn?"dazn":(!isPay&&ITALIA_COUNTRIES.includes(c.country)?"it-free":"")}" href="${escapeHtml(safeUrl(c.link))}" target="_blank" rel="noopener noreferrer"><span class="channel-name">${countryFlags[c.country]||"📺"} ${escapeHtml(c.name)}${pre}</span><span class="ch-badge ${isPay?"pay":"free"}">${isPay?"PAY ↗":"FREE ↗"}</span></a>`;
    }
    function renderPane(chans){
      const p=chans.slice(0,PREVIEW_CHANNELS_COUNT), ex=chans.slice(PREVIEW_CHANNELS_COUNT);
      return p.map(buildChRow).join("")+(ex.length?`<div class="extra-channels">${ex.map(buildChRow).join("")}</div><button type="button" class="toggle-channels-btn">+ ${ex.length} altri canali ▾</button>`:"");
    }

    function renderEvents(){
      const container=document.getElementById("eventsContainer"), qN=normSearch(searchQuery.trim());
      const isGlobal=qN.length>=2||selectedTimeSlot==="live"||selectedTimeSlot==="next2h"||onlyFavorites;
      const {dateStr:todayStr, ms:nowMs}=getRomeNow();
      document.getElementById("dayFilters").classList.toggle("dimmed",isGlobal);
      document.getElementById("resetFiltersBtn").classList.toggle("visible",selectedSport!=="Tutti"||selectedCountry!=="Tutti"||selectedTimeSlot!=="tutti"||selectedTipo!=="tutti"||onlyFavorites||qN.length>0);

      const prepared=allEvents
        .filter(ev=>!isHiddenByManual(ev)&&matchesSport(ev,selectedSport)&&(isGlobal||ev.date_rome===selectedDay)&&(!onlyFavorites||isFavoriteEvent(ev))&&(!qN||ev.searchBlob.includes(qN)))
        .map(ev=>{
          const visCh=filterEvChannels(ev);
          const durMs=Math.max(1,ev.endMs-ev.startMs);
          const isLive=nowMs>=ev.startMs&&nowMs<=ev.endMs;
          const isConcluded=nowMs>ev.endMs;
          const countdown=!isLive&&!isConcluded?formatCountdown(ev.startMs,nowMs):"";
          return { ...ev, visCh, isLive, isConcluded, countdown, elapsedMins:isLive?Math.round((nowMs-ev.startMs)/60000):0, livePct:isLive?Math.min(100,Math.round((nowMs-ev.startMs)/durMs*100)):0 };
        })
        .filter(ev=>ev.visCh.length>0&&matchesTimeSlot(ev,selectedTimeSlot,nowMs));

      const active=prepared.filter(e=>!(e.isConcluded&&selectedTimeSlot==="tutti")), concl=prepared.filter(e=>e.isConcluded&&selectedTimeSlot==="tutti");
      const scopeLbl=isGlobal?(selectedTimeSlot==="live"?"In onda ora":(selectedTimeSlot==="next2h"?"Prossime 2 ore":(onlyFavorites?"Preferiti (3 giorni)":"3 giorni"))):formatShortDay(selectedDay,todayStr);
      document.getElementById("resultsCount").textContent=`${scopeLbl}: ${active.length} dirette verificate${concl.length?` • ${concl.length} concluse`:""}`;
      container.innerHTML="";
      if(!active.length&&!concl.length){ container.innerHTML=`<div class="empty-msg">😕 Nessuna diretta verificata con questi filtri.</div>`; return; }

      const buildGroup=(evs,isC)=>{
        const wrap=document.createElement("div");
        wrap.className=viewMode==="timeline"?"events-timeline":"events-grid";
        evs.forEach(ev=>{
          const isFav=favKeys.has(ev.id), isAdmin=hasAdminToken(), vb=VALIDATION_BADGES[ev.validation]||{label:"✔ Live",cls:""};
          const el=document.createElement("div");
          el.style.setProperty("--accent",SPORT_ACCENTS[ev.sport]||"var(--blue)");
          const freeC=ev.visCh.filter(c=>c.tier==="free"), payC=ev.visCh.filter(c=>c.tier==="pay"), both=freeC.length&&payC.length;

          if(viewMode==="timeline"){
            el.className=`tl-row ${!isC&&ev.isLive?"live-card":""} ${isC?"concluded":""}`;
            el.innerHTML=`<div class="tl-time"><span class="time-badge">${ev.time_rome}</span>${ev.isLive?`<span class="live-badge">LIVE • ${ev.elapsedMins}'</span>`:(ev.countdown?`<span class="sched-badge soon">${ev.countdown}</span>`:"")}</div><div class="tl-main"><div class="tl-meta">${sportIcons[ev.sport]||"🏅"} ${escapeHtml(ev.sport)} ${ev.competition?`• ${escapeHtml(ev.competition)}`:""}</div><div class="tl-title">${escapeHtml(ev.title)}</div></div><button type="button" class="tl-chans-toggle">📺 Canali (${ev.visCh.length}) ▾</button><div class="tl-actions">${isAdmin?`<button type="button" class="mini-icon-btn admin-hide-btn" title="Nascondi">🗑️</button>`:""}<button type="button" class="mini-icon-btn ics-btn" title="Aggiungi al calendario (.ics)">📅</button><button type="button" class="mini-icon-btn fav-btn ${isFav?"fav-on":""}" title="Preferito">${isFav?"★":"☆"}</button></div><div class="tl-chans-panel">${ev.visCh.map(c=>`<a class="tl-pill ${c.tier}" href="${escapeHtml(safeUrl(c.link))}" target="_blank" rel="noopener noreferrer">${countryFlags[c.country]||"📺"} ${escapeHtml(c.name)} <span style="opacity:.75;">${c.tier==="pay"?"PAY":"FREE"} ↗</span></a>`).join("")}</div>`;
            const tbtn=el.querySelector(".tl-chans-toggle"), panel=el.querySelector(".tl-chans-panel");
            tbtn.onclick=()=>{ const open=panel.classList.toggle("open"); tbtn.textContent=open?`📺 Nascondi canali ▴`:`📺 Canali (${ev.visCh.length}) ▾`; };
          } else {
            const schedTxt=ev.countdown?`⏱️ ${ev.countdown}`:"🕒 In programma";
            el.className=`card ${!isC&&ev.isLive?"live-card":""} ${isC?"concluded":""}`;
            el.innerHTML=`<div><div class="card-top"><span class="time-badge">${ev.time_rome}</span><div class="card-actions-top">${isAdmin?`<button type="button" class="mini-icon-btn admin-hide-btn" title="Nascondi">🗑️</button>`:""}<button type="button" class="mini-icon-btn ics-btn" title="Aggiungi al calendario (.ics)">📅</button><button type="button" class="mini-icon-btn fav-btn ${isFav?"fav-on":""}" title="Preferito">${isFav?"★":"☆"}</button></div><div class="card-status-slot">${!isC&&ev.isLive?`<span class="live-badge"><span class="live-dot"></span>IN ONDA • ${ev.elapsedMins}'</span>`:(isC?`<span class="sched-badge">🏁 Concluso</span>`:`<span class="sched-badge ${ev.countdown?"soon":""}">${schedTxt}</span>`)}<span class="verif-badge ${vb.cls}">${vb.label}</span></div><div class="card-sport-slot"><span class="sport-tag">${sportIcons[ev.sport]||"🏅"} ${escapeHtml(ev.sport)}</span></div></div>${!isC&&ev.isLive?`<div class="live-progress"><div class="live-progress-bar" style="width:${ev.livePct}%"></div></div>`:""}${ev.competition?`<div class="comp-name">${escapeHtml(ev.competition)}</div>`:""}<div class="event-title">${escapeHtml(ev.title)}</div>${ev.note?`<div class="event-desc">ℹ️ ${escapeHtml(ev.note)}</div>`:""}</div>${both?`<div class="card-tabs"><button type="button" class="card-tab-btn active-free" data-tab="free">Free (${freeC.length})</button><button type="button" class="card-tab-btn" data-tab="pay">Pay TV (${payC.length})</button></div>`:""}<div class="card-channels ${both?"":"no-tabs"}">${freeC.length?`<div class="channel-pane" data-pane="free">${renderPane(freeC)}</div>`:""}${payC.length?`<div class="channel-pane ${freeC.length?"hidden":""}" data-pane="pay">${renderPane(payC)}</div>`:""}</div>`;
            el.querySelectorAll(".toggle-channels-btn").forEach(b=>{ const box=b.previousElementSibling, cl=b.textContent; b.onclick=()=>{ b.textContent=box.classList.toggle("open")?"Mostra meno ▴":cl; }; });
            if(both){
              const bf=el.querySelector('[data-tab="free"]'), bp=el.querySelector('[data-tab="pay"]'), pf=el.querySelector('[data-pane="free"]'), pp=el.querySelector('[data-pane="pay"]');
              bf.onclick=()=>{ bf.classList.add("active-free"); bp.classList.remove("active-pay"); pf.classList.remove("hidden"); pp.classList.add("hidden"); };
              bp.onclick=()=>{ bp.classList.add("active-pay"); bf.classList.remove("active-free"); pp.classList.remove("hidden"); pf.classList.add("hidden"); };
            }
          }
          el.querySelector(".fav-btn").onclick=()=>{ if(favKeys.has(ev.id)) favKeys.delete(ev.id); else favKeys.add(ev.id); saveFavs(); updateUI(); };
          el.querySelector(".ics-btn").onclick=()=>downloadEventIcs(ev);
          const hb=el.querySelector(".admin-hide-btn"); if(hb) hb.onclick=()=>adminHideEvent(ev);
          wrap.appendChild(el);
        });
        return wrap;
      };

      if(concl.length){
        const box=document.createElement("div"); box.className="concluded-box";
        const tgl=document.createElement("button"); tgl.type="button"; tgl.className="concluded-toggle"; tgl.innerHTML=`<span>🏁 ${concl.length} eventi conclusi oggi</span><span>${showConcluded?"Nascondi ▴":"Mostra ▾"}</span>`;
        const pnl=document.createElement("div"); pnl.className=`concluded-panel ${showConcluded?"open":""}`; pnl.appendChild(buildGroup(concl,true));
        tgl.onclick=()=>{ showConcluded=!showConcluded; pnl.classList.toggle("open",showConcluded); tgl.lastElementChild.textContent=showConcluded?"Nascondi ▴":"Mostra ▾"; };
        box.append(tgl,pnl); container.appendChild(box);
      }
      [...new Set(active.map(e=>e.date_rome))].sort().forEach(ds=>{
        const sec=document.createElement("div"); sec.className="day-group";
        const list=active.filter(e=>e.date_rome===ds);
        sec.innerHTML=`<div class="day-header"><span>${escapeHtml(formatDayLabel(ds))}</span><span class="slot-count">${list.length} dirette</span></div>`;
        sec.appendChild(buildGroup(list,false)); container.appendChild(sec);
      });
    }

    function updateUI(){ renderControls(); renderEvents(); }
    try{
      const s=JSON.parse(localStorage.getItem(STORAGE_KEY)||"{}");
      if(s.sport) selectedSport=s.sport;
      if(s.country) selectedCountry=s.country;
      if(s.timeSlot&&s.timeSlot!=="live"&&s.timeSlot!=="next2h") selectedTimeSlot=s.timeSlot;
      if(s.tipo) selectedTipo=s.tipo;
      if(s.onlyFavorites) onlyFavorites=true;
      if(s.viewMode&&TV_VIEWS.some(v=>v.id===s.viewMode)) viewMode=s.viewMode;
    }catch(_){}
    try{ favKeys=new Set(JSON.parse(localStorage.getItem(FAVS_KEY)||"[]")); }catch(_){}

    try{
      const up=new URLSearchParams(window.location.search);
      if(up.get("sport")) selectedSport=up.get("sport");
      if(up.get("country")) selectedCountry=up.get("country");
      if(up.get("type")&&["tutti","free","pay"].includes(up.get("type"))) selectedTipo=up.get("type");
      if(up.get("q")) searchQuery=up.get("q");
      if(up.get("tab")&&document.getElementById(up.get("tab"))) activeTab=up.get("tab");
    }catch(_){}

    mountTvStyleBar();
    mountNewsStyleBars();

    if(searchQuery){ document.getElementById("searchInput").value=searchQuery; document.getElementById("searchClear").classList.add("visible"); }
    if(selectedTimeSlot!=="tutti") document.getElementById("timeSlotSelect").value=selectedTimeSlot;
    document.querySelectorAll(".type-pill[data-type]").forEach(x=>x.classList.toggle("active",x.dataset.type===selectedTipo));

    document.querySelectorAll("#quickRow .quick-chip").forEach(b=>b.onclick=()=>{
      const qs=b.dataset.qsport||"Tutti", qc=b.dataset.qcountry||"Tutti", qt=b.dataset.qtype||"tutti", qq=b.dataset.q||"";
      if(b.classList.contains("active")){
        resetAllFilters();
        return;
      }
      selectedSport=qs; selectedCountry=qc; selectedTipo=qt; searchQuery=qq; onlyFavorites=false; selectedTimeSlot="tutti";
      document.getElementById("searchInput").value=qq;
      document.getElementById("searchClear").classList.toggle("visible",!!qq);
      document.getElementById("timeSlotSelect").value="tutti";
      document.querySelectorAll(".type-pill[data-type]").forEach(x=>x.classList.toggle("active",x.dataset.type===selectedTipo));
      saveFilters(); updateUI();
    });

    document.getElementById("sportSelect").onchange=e=>{ selectedSport=e.target.value; saveFilters(); updateUI(); };
    document.getElementById("countrySelect").onchange=e=>{ selectedCountry=e.target.value; saveFilters(); updateUI(); };
    document.getElementById("timeSlotSelect").onchange=e=>{ selectedTimeSlot=e.target.value; saveFilters(); updateUI(); };
    document.getElementById("liveNowBtn").onclick=()=>{ selectedTimeSlot=selectedTimeSlot==="live"?"tutti":"live"; document.getElementById("timeSlotSelect").value=selectedTimeSlot; saveFilters(); updateUI(); };
    document.getElementById("favOnlyBtn").onclick=()=>{ onlyFavorites=!onlyFavorites; saveFilters(); updateUI(); };
    document.getElementById("favRuleAddBtn").onclick=()=>{
      const inp=document.getElementById("favRuleInp"), val=inp.value.trim();
      if(val.length<2){ showToast("⚠️ Scrivi almeno 2 caratteri"); return; }
      if(!favRules.some(r=>r.toLowerCase()===val.toLowerCase())){ favRules.push(val); saveFavRules(); updateUI(); showToast(`⭐ Segui "${val}"`); }
      inp.value="";
    };
    document.getElementById("favRuleInp").onkeydown=e=>{ if(e.key==="Enter"){ e.preventDefault(); document.getElementById("favRuleAddBtn").click(); } };

    const onTvSearchDebounced=debounce(()=>{ syncUrlParams(); updateUI(); },120);
    document.getElementById("searchInput").oninput=e=>{ searchQuery=e.target.value; document.getElementById("searchClear").classList.toggle("visible",!!searchQuery); onTvSearchDebounced(); };
    document.getElementById("searchClear").onclick=clearSearch;
    document.getElementById("resetFiltersBtn").onclick=resetAllFilters;
    document.querySelectorAll(".type-pill[data-type]").forEach(b=>b.onclick=()=>{ selectedTipo=b.dataset.type; document.querySelectorAll(".type-pill[data-type]").forEach(x=>x.classList.toggle("active",x===b)); saveFilters(); updateUI(); });
    window.addEventListener("scroll",()=>document.getElementById("scrollTopBtn").classList.toggle("visible",window.scrollY>450),{passive:true});
    document.getElementById("scrollTopBtn").onclick=()=>window.scrollTo({top:0,behavior:"smooth"});

    setInterval(()=>{
      refreshBotStatus();
      if(document.visibilityState==="visible"&&activeTab==="tabGuida"&&allEvents.length) updateUI();
    },60000);

    async function loadDataWithRetry(attempt = 1) {
      try {
        if (window.location.protocol === "file:") {
          throw new Error("Stai aprendo il file in locale (file://). Avvia un server locale o visita il sito online su GitHub Pages.");
        }

        const healthRes = await fetch(`data/health.json?v=${Date.now()}`, { cache: "no-store" }).catch(() => null);
        const health = healthRes && healthRes.ok ? await healthRes.json().catch(() => null) : null;
        cacheVersion = encodeURIComponent(health?.generated_at_utc || String(Date.now()));

        const [chRes, evRes, manRes] = await Promise.all([
          fetch(`data/channels.json?v=${cacheVersion}`),
          fetch(`data/events.json?v=${cacheVersion}`),
          fetch(`manual_events.json?v=${Date.now()}`, { cache: "no-store" }).catch(() => null),
        ]);

        if ((!evRes.ok || !chRes.ok) && attempt < 3) {
          await new Promise(res => setTimeout(res, 1800));
          return loadDataWithRetry(attempt + 1);
        }

        if (!evRes.ok) throw new Error(`data/events.json non disponibile (HTTP ${evRes.status})`);
        if (!chRes.ok) throw new Error(`data/channels.json non disponibile (HTTP ${chRes.status})`);

        const [chRaw, evRaw, manRaw] = await Promise.all([
          chRes.text(),
          evRes.text(),
          manRes && manRes.ok ? manRes.text() : Promise.resolve('{"nascosti":[]}'),
        ]);
        let chD, evD, manD;
        try { chD = JSON.parse(chRaw); } catch (_) { throw new Error("data/channels.json contiene JSON non valido"); }
        try { evD = JSON.parse(evRaw); } catch (_) { throw new Error("data/events.json contiene JSON non valido"); }
        try { manD = JSON.parse(manRaw); } catch (_) { manD = { nascosti: [] }; }

        channelsById = Object.fromEntries(((chD && chD.channels) || (Array.isArray(chD) ? chD : [])).map(c => [c.id, c]));
        manualHidden = Array.isArray(manD?.nascosti) ? manD.nascosti : [];
        unmappedChannelCount = 0;
        allEvents = ((evD && evD.events) || (Array.isArray(evD) ? evD : [])).map(hydrateEvent);
        updateUI();

        if (health && health.generated_at_utc) {
          lastHealthIso = health.generated_at_utc;
          refreshBotStatus();
          const rej = Object.entries(health.rejected_by_reason || {}).slice(0, 6).map(([k, v]) => `${k}: ${v}`).join(" • ");
          const h = document.getElementById("adminHealthSummary");
          if (h) {
            h.style.display = "block";
            h.innerHTML = `<strong>🩺 Pipeline v2 (${escapeHtml(health.duration_sec)}s):</strong> ${escapeHtml(health.events_count)} eventi • ${escapeHtml(health.fixtures_count)} fixture • Fonti OK/Warn/Dead: ${escapeHtml(health.sources_ok)}/${escapeHtml(health.sources_warn)}/${escapeHtml(health.sources_dead)}${unmappedChannelCount?` • ⚠️ Canali non mappati: ${unmappedChannelCount}`:""}${rej ? `<br><strong>🛡️ Scarti anti-replica:</strong> ${escapeHtml(rej)}` : ""}`;
          }
        }
      } catch (err) {
        console.error("Errore caricamento Guida TV:", err);
        const container = document.getElementById("eventsContainer");
        if (container) {
          container.innerHTML = `<div class="empty-msg" style="border-color:var(--live-border);color:var(--live);">⚠️ ${escapeHtml(err.message || String(err))}</div>`;
        }
        const rc = document.getElementById("resultsCount");
        if (rc) rc.textContent = "Errore di caricamento";
      }
    }

    loadDataWithRetry();

    function encodeUtf8Base64(str){
      const bytes=new TextEncoder().encode(str);
      let bin="";
      bytes.forEach(b=>{ bin+=String.fromCharCode(b); });
      return btoa(bin);
    }
    function decodeUtf8Base64(b64){
      const bin=atob(b64.replace(/\s+/g,""));
      const bytes=Uint8Array.from(bin,c=>c.charCodeAt(0));
      return new TextDecoder().decode(bytes);
    }

    function refreshAdminUI(){ const t=(localStorage.getItem(GH_PAT_KEY)||"").trim(); document.getElementById("adminAuthStatus").textContent=t?"🔓 Token attivo":"🔒 Token non impostato"; if(!document.getElementById("admData").value) document.getElementById("admData").value=getRomeNow().dateStr; }
    async function ghUpdateManualBox(fn, attempt=1){
      const pat=(localStorage.getItem(GH_PAT_KEY)||"").trim(); if(!pat) throw new Error("Token mancante");
      const api=`https://api.github.com/repos/${GH_REPO}/contents/${MANUAL_FILE}`, hdrs={"Authorization":`Bearer ${pat}`,"Accept":"application/vnd.github+json","Content-Type":"application/json"};
      let cur={aggiunti:[],nascosti:[]}, sha=null;
      const gr=await fetch(`${api}?ref=main&v=${Date.now()}`,{headers:hdrs});
      if(gr.ok){
        const gj=await gr.json();
        sha=gj.sha;
        cur=JSON.parse(decodeUtf8Base64(gj.content||"e30="));
        if(!Array.isArray(cur.aggiunti)) cur.aggiunti=[];
        if(!Array.isArray(cur.nascosti)) cur.nascosti=[];
      } else if(gr.status!==404){
        throw new Error(`Errore lettura GitHub HTTP ${gr.status}`);
      }
      fn(cur);
      const body={message:"✍️ Update manuale",content:encodeUtf8Base64(JSON.stringify(cur,null,2)),branch:"main"};
      if(sha) body.sha=sha;
      const pr=await fetch(api,{method:"PUT",headers:hdrs,body:JSON.stringify(body)});
      if(pr.status===409&&attempt<2) return ghUpdateManualBox(fn,attempt+1);
      if(!pr.ok) throw new Error(`Errore GitHub ${pr.status}`);
      manualHidden=cur.nascosti||[]; updateUI();
    }
    async function adminHideEvent(ev){ if(!confirm(`Nascondere "${ev.title}"?`)) return; try{ await ghUpdateManualBox(b=>{ b.nascosti.push({id:ev.id,data:ev.date_rome,sport:ev.sport,evento:ev.title}); }); showToast("🗑️ Nascosto!"); }catch(e){ showToast("❌ "+e.message); } }
    document.getElementById("adminToggleBtn").onclick=()=>{ document.getElementById("adminBox").classList.toggle("open"); refreshAdminUI(); };
    document.getElementById("adminSaveTokenBtn").onclick=()=>{ const v=document.getElementById("adminTokenInp").value.trim(); if(v){localStorage.setItem(GH_PAT_KEY,v); document.getElementById("adminTokenInp").value=""; refreshAdminUI(); updateUI(); showToast("🔓 Token salvato!");} };
    document.getElementById("adminClearTokenBtn").onclick=()=>{ localStorage.removeItem(GH_PAT_KEY); refreshAdminUI(); updateUI(); };
    document.getElementById("adminAddBtn").onclick=async()=>{
      const data=document.getElementById("admData").value||getRomeNow().dateStr, ora=document.getElementById("admOra").value||"18:00", sport=document.getElementById("admSport").value.trim()||"Calcio", competizione=document.getElementById("admComp").value.trim()||sport, evento=document.getElementById("admEvento").value.trim(), canale=document.getElementById("admCanale").value.trim(), paese=document.getElementById("admPaese").value.trim()||"Italia", tipo=document.getElementById("admTipo").value, link=document.getElementById("admLink").value.trim();
      if(!evento||!canale||!/^https?:\/\//i.test(link)){ showToast("⚠️ Inserisci Evento, Canale e Link ufficiale!"); return; }
      try{ await ghUpdateManualBox(b=>{ b.aggiunti.push({data,ora,sport,competizione,evento,paese,canale,link,tipo}); }); showToast("✅ Salvato su GitHub! Il deploy parte in automatico."); }catch(e){ showToast("❌ "+e.message); }
    };

    // ===== SEZIONI NOTIZIE =====
    let dirittiData=null, dirittiCat="Tutti", dirittiQ="", notizieData=null, notizieCat="Tutti", notizieSub="Tutti", notizieQ="";
    let mercatoData=null, mercatoCat="Tutti", mercatoQ="", usaData=null, usaCat="Tutti", usaQ="", fantasyData=null, fantasyCat="Tutti", fantasyQ="", savedCat="Tutti", savedQ="";
    const NEWS_MESI_IT=["GEN","FEB","MAR","APR","MAG","GIU","LUG","AGO","SET","OTT","NOV","DIC"];

    function formatNewsDateTime(x){ if(x.ts){ const m=Object.fromEntries(new Intl.DateTimeFormat("it-IT",{timeZone:"Europe/Rome",day:"2-digit",month:"numeric",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).formatToParts(new Date(Number(x.ts)*1000)).map(p=>[p.type,p.value])); return `${m.day} ${NEWS_MESI_IT[Math.max(0,parseInt(m.month,10)-1)]} • ${m.hour}:${m.minute}`; } return [x.data_str,x.ora_str].filter(Boolean).join(" • "); }
    function bmBtn(x){ const s=isBookmarked(x); return `<button type="button" class="news-bm-btn ${s?"saved":""}" data-bm-key="${escapeHtml(getBmKey(x))}">${s?"🔖 Salvato":"🔖 Salva"}</button>`; }
    function renderSingleArt(x,lbl,cls,cName){
      const dt=formatNewsDateTime(x), href=escapeHtml(safeUrl(x.url||x.link)), src=escapeHtml(x.fonte||""), chs=(x.canali&&x.canali.length)?`<div class="news-ch-row">${x.canali.map(c=>`<span class="news-ch-chip">📺 ${escapeHtml(c)}</span>`).join("")}</div>`:"";
      if(newsLayout==="list") return `<article class="news-row-b"><div class="news-b-left"><span class="news-date-pill">${dt||"—"}</span><div class="news-src-pill">${src}</div></div><div class="news-b-main"><div class="news-card-title"><a class="news-link-a" href="${href}" target="_blank" rel="noopener noreferrer">${escapeHtml(x.titolo)}</a></div>${x.riassunto?`<div class="news-card-desc">${escapeHtml(x.riassunto)}</div>`:""}</div><div style="display:flex;gap:6px;align-items:center;"><span class="news-cat-pill ${cls}">${escapeHtml(lbl)}</span>${bmBtn(x)}</div></article>`;
      return `<article class="${cName} ${x.italia?"ita-card":""}"><div class="news-card-top"><div class="news-card-meta">${dt?`<span class="news-date-pill">${dt}</span>`:""}${x.italia?`<span class="news-ita-badge">🇮🇹 ITALIA</span>`:""}<span class="news-cat-pill ${cls}">${escapeHtml(lbl)}</span></div>${bmBtn(x)}</div><div class="news-card-title"><a class="news-link-a" href="${href}" target="_blank" rel="noopener noreferrer">${escapeHtml(x.titolo)} ↗</a></div>${x.riassunto?`<div class="news-card-desc">${escapeHtml(x.riassunto)}</div>`:""}<div class="news-card-foot"><span class="news-src-pill">${src}</span>${chs}</div></article>`;
    }
    function renderNewsInto(cId,items,secKey,secLbl,metaFn){
      const box=document.getElementById(cId); if(!items.length){ box.innerHTML=`<div class="empty-msg">Nessun articolo per questi filtri.</div>`; return; }
      const map=new Map(items.map(it=>[getBmKey(it),it]));
      if(newsLayout==="magazine"){ box.innerHTML=`<div class="news-mag">${items.map(x=>{const m=metaFn(x); return renderSingleArt(x,m.label,m.cls,"news-mag-hero");}).join("")}</div>`; }
      else if(newsLayout==="list"){ box.innerHTML=`<div class="news-list-b">${items.map(x=>{const m=metaFn(x); return renderSingleArt(x,m.label,m.cls,"news-row-b");}).join("")}</div>`; }
      else if(newsLayout==="timeline"){ box.innerHTML=`<div class="news-tl-wrap">${items.map(x=>{const m=metaFn(x); return renderSingleArt(x,m.label,m.cls,"news-tl-item");}).join("")}</div>`; }
      else if(newsLayout==="split"){
        let idx=splitActiveIdx[secKey]||0; if(idx>=items.length) idx=0; const cur=items[idx];
        box.innerHTML=`<div class="news-split"><div class="news-split-list">${items.map((x,i)=>`<button type="button" class="news-split-item ${i===idx?"active":""}" data-sp-idx="${i}"><span class="news-date-pill">${formatNewsDateTime(x)}</span><div style="font-weight:750;">${escapeHtml(x.titolo)}</div></button>`).join("")}</div><div class="news-split-preview"><div style="display:flex;justify-content:space-between;align-items:center;gap:8px;"><span class="news-src-pill">${escapeHtml(cur.fonte||"")} • ${formatNewsDateTime(cur)}</span>${bmBtn(cur)}</div><div class="news-card-title">${escapeHtml(cur.titolo)}</div><div class="news-card-desc">${escapeHtml(cur.riassunto||"")}</div><a class="news-split-cta" href="${escapeHtml(safeUrl(cur.url||cur.link))}" target="_blank" rel="noopener noreferrer">Leggi articolo ↗</a></div></div>`;
        box.querySelectorAll("[data-sp-idx]").forEach(b=>b.onclick=()=>{ splitActiveIdx[secKey]=parseInt(b.dataset.spIdx,10); renderNewsInto(cId,items,secKey,secLbl,metaFn); });
      }
      else { box.innerHTML=`<div class="news-grid">${items.map(x=>{const m=metaFn(x); return renderSingleArt(x,m.label,m.cls,"news-card");}).join("")}</div>`; }

      box.querySelectorAll(".news-bm-btn").forEach(b=>b.onclick=()=>{ const it=map.get(b.dataset.bmKey); if(!it) return; const on=toggleBookmark(it,secLbl); if(secKey==="saved") renderSaved(); else { b.classList.toggle("saved",on); b.textContent=on?"🔖 Salvato":"🔖 Salva"; } });
    }
    function renderTicker(bId,tId,items){ const b=document.getElementById(bId), t=document.getElementById(tId); if(b&&t&&items.length){ t.innerHTML=items.slice(0,6).map(x=>`<a href="${escapeHtml(safeUrl(x.url||x.link))}" target="_blank" rel="noopener noreferrer">${escapeHtml(x.titolo)}</a>`).join(" &nbsp;•&nbsp; "); b.style.display="flex"; } }
    function rerenderAllLoadedNews(){ if(dirittiData) renderDiritti(); if(notizieData) renderNotizie(); if(mercatoData) renderMercato(); if(usaData) renderUsa(); if(fantasyData) renderFantasy(); renderSaved(); }

    async function fetchNewsFeed(file, statusId, containerId, onDone){
      const st=document.getElementById(statusId), box=document.getElementById(containerId);
      if(st) st.textContent="⏳ Caricamento in corso...";
      try{
        const r=await fetch(`${file}?v=${cacheVersion||Date.now()}`);
        if(!r.ok) throw new Error(`${file}: HTTP ${r.status}`);
        const raw=await r.text();
        let d;
        try{ d=JSON.parse(raw); }catch(_){ throw new Error(`${file}: JSON non valido o corrotto`); }
        onDone(d);
      }catch(err){
        if(st) st.textContent=`⚠️ Errore in ${file}`;
        if(box) box.innerHTML=`<div class="empty-msg" style="border-color:var(--live-border);color:var(--live);">⚠️ ${escapeHtml(err.message||String(err))}</div>`;
      }
    }

    function activateTab(id){
      activeTab=id;
      document.querySelectorAll(".main-tab-btn").forEach(x=>x.classList.toggle("active",x.dataset.section===id));
      document.querySelectorAll(".tab-section").forEach(s=>s.classList.toggle("active",s.id===id));
      if(id==="tabDiritti"&&!dirittiData) fetchNewsFeed("diritti_tv.json","dirittiStatus","dirittiContainer",d=>{dirittiData=d;renderDiritti();});
      if(id==="tabNotizie"&&!notizieData) fetchNewsFeed("notizie_sport.json","notizieStatus","notizieContainer",d=>{notizieData=d;renderNotizie();});
      if(id==="tabMercato"&&!mercatoData) fetchNewsFeed("calciomercato.json","mercatoStatus","mercatoContainer",d=>{mercatoData=d;renderMercato();});
      if(id==="tabUsa"&&!usaData) fetchNewsFeed("sport_usa.json","usaStatus","usaContainer",d=>{usaData=d;renderUsa();});
      if(id==="tabFantasy"&&!fantasyData) fetchNewsFeed("fantasy_usa.json","fantasyStatus","fantasyContainer",d=>{fantasyData=d;renderFantasy();});
      if(id==="tabSaved") renderSaved();
      syncUrlParams();
    }
    document.querySelectorAll(".main-tab-btn").forEach(b=>b.onclick=()=>activateTab(b.dataset.section));
    if(activeTab!=="tabGuida") activateTab(activeTab);

    function bindNewsControls(filterSel, attr, searchId, clearId, setCat, setQ, renderFn){
      document.querySelectorAll(`${filterSel} [${attr}]`).forEach(b=>b.onclick=()=>{
        setCat(b.getAttribute(attr));
        document.querySelectorAll(`${filterSel} [${attr}]`).forEach(x=>x.classList.toggle("active",x===b));
        renderFn();
      });
      const deb=debounce(renderFn,120);
      document.getElementById(searchId).oninput=e=>{ setQ(e.target.value); document.getElementById(clearId).classList.toggle("visible",!!e.target.value); deb(); };
      document.getElementById(clearId).onclick=()=>{ document.getElementById(searchId).value=""; setQ(""); document.getElementById(clearId).classList.remove("visible"); renderFn(); };
    }

    function renderDiritti(){
      if(!dirittiData) return;
      const q=normSearch(dirittiQ.trim());
      const all=(dirittiData.notizie||[]).map(x=>{
        const blob=`${x.titolo} ${x.riassunto} ${x.fonte} ${(x.canali||[]).join(" ")}`;
        return {
          ...x,
          _pl:/pluto\s*tv|tubi|fast\s+channel/i.test(blob),
          _da:/\b(?:dazn|abema)\b/i.test(blob),
        };
      });
      const daCnt=all.filter(x=>x._da).length;
      const daBtn=document.querySelector('#dirittiFilters [data-dcat="DAZN_ABEMA"]');
      if(daBtn) daBtn.textContent=`⚡ DAZN + ABEMA${daCnt?` (${daCnt})`:""}`;
      renderTicker("dirittiTickerBox","dirittiTickerTrack",all);
      const items=all.filter(x=>{
        const catOk=dirittiCat==="Tutti"||(dirittiCat==="DAZN_ABEMA"?x._da:(dirittiCat==="ITA_ONLY"?x.italia:(dirittiCat==="PLUTO"?x._pl:x.categoria===dirittiCat)));
        const qOk=!q||normSearch(`${x.titolo} ${x.riassunto} ${x.fonte} ${(x.canali||[]).join(" ")}`).includes(q);
        return catOk&&qOk;
      });
      document.getElementById("dirittiStatus").textContent=`📡 ${items.length} notizie diritti TV • ${dirittiData.aggiornato||""}`;
      renderNewsInto("dirittiContainer",items,"diritti","Diritti",x=>({
        label:x._da?"⚡ DAZN + ABEMA":(x._pl?"📺 Pluto TV & FAST":x.categoria),
        cls:x._da?"da":(x.categoria==="IT"?"it":"tv"),
      }));
    }
    bindNewsControls("#dirittiFilters","data-dcat","dirittiSearch","dirittiSearchClear",v=>{dirittiCat=v;},v=>{dirittiQ=v;},renderDiritti);

    function renderNotizie(){ if(!notizieData) return; const q=normSearch(notizieQ.trim()), all=notizieData.notizie||[]; renderTicker("notizieTickerBox","notizieTickerTrack",all); const cnt={}; all.forEach(x=>{ cnt[x.categoria]=(cnt[x.categoria]||0)+1; }); document.querySelectorAll("#notizieFilters [data-ncat]").forEach(b=>{ const c=b.dataset.ncat; if(c==="Tutti") b.textContent=`🌍 Tutte (${all.length})`; else if(c==="ITA_ONLY") b.textContent=`🇮🇹 Italia / Azzurri (${all.filter(x=>x.italia).length})`; else b.textContent=`${c} (${cnt[c]||0})`; }); const subRow=document.getElementById("notizieSubFilters"); if(["🏅 Sport Individuali","🏎️ Motori","🤝 Sport di Squadra"].includes(notizieCat)){ const subs=[...new Set(all.filter(x=>x.categoria===notizieCat&&x.sotto_categoria).map(x=>x.sotto_categoria))].sort(); subRow.style.display=subs.length?"flex":"none"; subRow.innerHTML=`<button type="button" class="news-chip sub ${notizieSub==="Tutti"?"active":""}" data-nsub="Tutti">Tutte</button>`+subs.map(s=>`<button type="button" class="news-chip sub ${notizieSub===s?"active":""}" data-nsub="${escapeHtml(s)}">${escapeHtml(s)}</button>`).join(""); subRow.querySelectorAll("[data-nsub]").forEach(sb=>sb.onclick=()=>{ notizieSub=sb.dataset.nsub; renderNotizie(); }); } else { subRow.style.display="none"; notizieSub="Tutti"; } const items=all.filter(x=>(notizieCat==="Tutti"||(notizieCat==="ITA_ONLY"?x.italia:x.categoria===notizieCat))&&(notizieSub==="Tutti"||x.sotto_categoria===notizieSub)&&(!q||normSearch(`${x.titolo} ${x.riassunto} ${x.sotto_categoria} ${x.fonte}`).includes(q))); document.getElementById("notizieStatus").textContent=`🏆 ${items.length} notizie sportive • ${notizieData.aggiornato||""}`; renderNewsInto("notizieContainer",items,"notizie","Notizie",x=>({label:x.sotto_categoria||x.categoria,cls:"it"})); }
    bindNewsControls("#notizieFilters","data-ncat","notizieSearch","notizieSearchClear",v=>{notizieCat=v;notizieSub="Tutti";},v=>{notizieQ=v;},renderNotizie);

    function renderMercato(){ if(!mercatoData) return; const q=normSearch(mercatoQ.trim()), all=mercatoData.notizie||[]; renderTicker("mercatoTickerBox","mercatoTickerTrack",all); const items=all.filter(x=>(mercatoCat==="Tutti"||x.categoria===mercatoCat||x.insider===mercatoCat||x.fonte===mercatoCat)&&(!q||normSearch(`${x.titolo} ${x.riassunto} ${x.fonte}`).includes(q))); document.getElementById("mercatoStatus").textContent=`🔁 ${items.length} news (Di Marzio, Schira, Romano) • ${mercatoData.aggiornato||""}`; renderNewsInto("mercatoContainer",items,"mercato","Mercato",x=>({label:`${x.fonte} • ${x.categoria}`,cls:x.categoria==="✅ Ufficiale"?"it":"tv"})); }
    bindNewsControls("#mercatoFilters","data-mcat","mercatoSearch","mercatoSearchClear",v=>{mercatoCat=v;},v=>{mercatoQ=v;},renderMercato);

    function renderUsa(){ if(!usaData) return; const q=normSearch(usaQ.trim()), all=usaData.notizie||[]; renderTicker("usaTickerBox","usaTickerTrack",all); const items=all.filter(x=>(usaCat==="Tutti"||(usaCat==="ITA_ONLY"?x.italia:x.categoria===usaCat))&&(!q||normSearch(`${x.titolo} ${x.riassunto} ${x.fonte}`).includes(q))); document.getElementById("usaStatus").textContent=`🇺🇸 ${items.length} news Sport USA • ${usaData.aggiornato||""}`; renderNewsInto("usaContainer",items,"usa","USA",x=>({label:x.categoria,cls:x.italia?"it":""})); }
    bindNewsControls("#usaFilters","data-ucat","usaSearch","usaSearchClear",v=>{usaCat=v;},v=>{usaQ=v;},renderUsa);

    function renderFantasy(){ if(!fantasyData) return; const q=normSearch(fantasyQ.trim()), all=fantasyData.notizie||[]; renderTicker("fantasyTickerBox","fantasyTickerTrack",all); const items=all.filter(x=>(fantasyCat==="Tutti"||x.categoria===fantasyCat)&&(!q||normSearch(`${x.titolo} ${x.riassunto} ${x.fonte}`).includes(q))); document.getElementById("fantasyStatus").textContent=`🎮 ${items.length} news Fantasy USA • ${fantasyData.aggiornato||""}`; renderNewsInto("fantasyContainer",items,"fantasy","Fantasy",x=>({label:x.categoria,cls:"tv"})); }
    bindNewsControls("#fantasyFilters","data-fcat","fantasySearch","fantasySearchClear",v=>{fantasyCat=v;},v=>{fantasyQ=v;},renderFantasy);

    function renderSaved(){ const q=normSearch(savedQ.trim()), items=bookmarks.filter(x=>(savedCat==="Tutti"||x.sezione===savedCat)&&(!q||normSearch(`${x.titolo} ${x.riassunto} ${x.fonte}`).includes(q))); document.getElementById("savedStatus").textContent=`🔖 ${items.length} articoli salvati`; document.getElementById("savedClearAllBtn").classList.toggle("visible",bookmarks.length>0); renderNewsInto("savedContainer",items,"saved","Da leggere",x=>({label:x.categoria||x.sezione,cls:"tv"})); }
    bindNewsControls("#savedFilters","data-scat","savedSearch","savedSearchClear",v=>{savedCat=v;},v=>{savedQ=v;},renderSaved);
    document.getElementById("savedClearAllBtn").onclick=()=>{ if(bookmarks.length&&confirm("Svuotare elenco?")){ bookmarks=[]; saveBookmarks(); rerenderAllLoadedNews(); } };
  </script>
</body>
</html>
