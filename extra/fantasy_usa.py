import concurrent.futures
import json
import re
from collections import defaultdict
from datetime import timedelta
from urllib.parse import quote_plus

from extra.common import (
    ascii_fold,
    clean_desc,
    dedup_translated,
    enrich_missing_summaries,
    extract_rss_items,
    http_text,
    load_transl_cache,
    looks_italian,
    now_roma,
    parse_pubdate,
    save_transl_cache,
    strip_outlet_suffix,
    translate_text,
    trusted_source,
    write_json_atomic,
)

OUTPUT_FILE = "fantasy_usa.json"

TRUSTED_FANTASY_DOMAINS = {
    "rotowire.com", "fantasypros.com", "fftoday.com", "rotoballer.com",
    "espn.com", "cbssports.com", "sports.yahoo.com", "nbcsports.com", "si.com",
}

# Solo contenuti utili: infortuni + sostituto, waiver wire, buy-low, trade targets!
FANTASY_FOCUS_RE = re.compile(
    r"\b(?:injury|injuries|injured|questionable|doubtful|ruled\s+out|out\s+\d|concussion|surgery|\bir\b|"
    r"replaces?|replacement|takes?\s+over|backup|next\s+man\s+up|opens?\s+door|starting\s+in\s+place|"
    r"waiver|pickup\w*|must-?add|stash\w*|buy\s+low|sell\s+high|trade\s+(?:target|value|impact|candidate)|"
    r"breakout|adds?|drop\w*|return(?:s|ing)?\s+from|limited\s+practice|full\s+practice|no\s+practice)\b",
    re.I,
)
BAD_FANTASY_RE = re.compile(
    r"\b(?:top\s+\d+|rankings?\s*:|expert\s+rankings?|power\s+rankings?|who\s+should\s+i\s+start|"
    r"best\s+bets?|parlay|prop\s+bets?|props?\b|odds\b|promo\s+code|bonus\s+bet|dfs\s+picks?|dfs\s+lineup|"
    r"heat\s+map|premium\s+content|trophysmack|commemorate\s+your|sponsored|giveaway|"
    r"anytime\s+touchdown|first\s+td|expert\s+league\s+recap|pours?\s+in\s+\d+|scores?\s+\d+\s+points\s+in|"
    r"records?\s+\d+|posts?\s+\d+\s+points|makes?\s+\d+\s+saves|earns?\s+\d+th\s+win|strong\s+scoring\s+display|"
    r"diverse\s+line|reaches?\s+[\d,]+-point|scores?\s+twice|lineup\s+landmines?|smash\s+starts?|"
    r"stats\s+you\s+need\s+to\s+know|players\s+with\s+the\s+highest\s+win)\b",
    re.I,
)


def _num(val):
    if val is None:
        return 0.0
    s = str(val).replace(",", "").strip()
    if s in ("", "-", "--", "N/A"):
        return 0.0
    try:
        return float(s)
    except Exception:
        return 0.0


def _fmt_pt(val):
    return f"{val:.1f}".replace(".", ",")


def _protect_leading_name(title, transl_cache):
    """Impedisce a Google Translate di tradurre 'Artemi Panarin:' in 'Artemi Shooter:'!"""
    if ":" in title:
        head, tail = title.split(":", 1)
        head_s, tail_s = head.strip(), tail.strip()
        if 1 <= len(head_s.split()) <= 4 and all(w[:1].isupper() or w.lower() in ("jr.", "sr.", "ii", "iii", "iv", "de", "st.") for w in head_s.split()):
            tr_tail = tail_s if looks_italian(tail_s) else translate_text(tail_s, transl_cache)
            return f"{head_s}: {tr_tail}"
    return title if looks_italian(title) else translate_text(title, transl_cache)


def _categorizza_strict(title, desc, fallback_cat=""):
    """Classifica prima sul TESTO così un articolo NFL non può MAI finire in Fantasy NHL."""
    low = ascii_fold(f"{title} {desc}")
    if re.search(r"\b(?:fantasy\s+football|\bnfl\b|quarterback|\bqb\b|\brb\b|\bwr\b|\bte\b|tight\s+end|wide\s+receiver|running\s+back|touchdown|waiver\s+wire\s+qb|rushing|passing)\b", low):
        return "🏈 Fantasy NFL"
    if re.search(r"\b(?:fantasy\s+basketball|fantasy\s+hoops|\bnba\b|\bpg\b|\bsg\b|\bsf\b|\bpf\b|rebounds?|assists?|triple-?double)\b", low):
        return "🏀 Fantasy NBA"
    if re.search(r"\b(?:fantasy\s+hockey|\bnhl\b|goalie|skater|shutout|power\s*play|hat\s+trick|defenseman)\b", low):
        return "🏒 Fantasy NHL"
    if re.search(r"\b(?:fantasy\s+baseball|\bmlb\b|pitcher|batter|homer|home\s+run|innings?|bullpen|shortstop|outfielder|closer)\b", low):
        return "⚾ Fantasy MLB"
    return fallback_cat or "🏈 Fantasy NFL"


def _espn_completed_events(sport, league, days_back):
    now = now_roma()
    events = {}
    for d in range(days_back + 1):
        ds = (now - timedelta(days=d)).strftime("%Y%m%d")
        raw = http_text(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard?dates={ds}", timeout=8)
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        for ev in (data.get("events") or []):
            eid = str(ev.get("id") or "")
            comp = (ev.get("competitions") or [{}])[0]
            if not eid or not ((comp.get("status") or {}).get("type") or {}).get("completed"):
                continue
            events[eid] = ev
    return list(events.values())


def _espn_summary(sport, league, eid):
    raw = http_text(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/summary?event={eid}", timeout=8)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def _build_nba_top_cards(now):
    evs = _espn_completed_events("basketball", "nba", days_back=1)
    if not evs:
        return []
    evs.sort(key=lambda e: e.get("date") or "", reverse=True)
    # Solo la notte più recente (entro 20h dall'ultima partita completata)
    latest_dt = parse_pubdate(evs[0].get("date"))
    if latest_dt:
        evs = [e for e in evs if parse_pubdate(e.get("date")) and (latest_dt - parse_pubdate(e.get("date"))).total_seconds() <= 20 * 3600][:15]
    else:
        evs = evs[:12]

    players = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(_espn_summary, "basketball", "nba", str(e["id"])): e for e in evs}
        for fut in concurrent.futures.as_completed(futs):
            ev = futs[fut]
            summ = fut.result()
            if not summ:
                continue
            dt = parse_pubdate(ev.get("date")) or now
            game_lbl = ev.get("shortName") or ""
            for tblock in ((summ.get("boxscore") or {}).get("players") or []):
                tabbr = ((tblock.get("team") or {}).get("abbreviation") or "").upper()
                stat_grp = (tblock.get("statistics") or [{}])[0]
                labels = [str(l).upper() for l in (stat_grp.get("labels") or [])]
                if "PTS" not in labels:
                    continue
                for a in (stat_grp.get("athletes") or []):
                    stats = a.get("stats") or []
                    if len(stats) != len(labels):
                        continue
                    row = dict(zip(labels, stats))
                    pts = int(_num(row.get("PTS")))
                    reb = int(_num(row.get("REB")))
                    ast = int(_num(row.get("AST")))
                    stl = int(_num(row.get("STL")))
                    blk = int(_num(row.get("BLK")))
                    to = int(_num(row.get("TO")))
                    fp = pts + 1.2 * reb + 1.5 * ast + 3.0 * stl + 3.0 * blk - to
                    name = (a.get("athlete") or {}).get("displayName") or ""
                    if not name or fp < 25:
                        continue
                    dd_cats = sum(1 for v in (pts, reb, ast, stl, blk) if v >= 10)
                    badge = " (Tripla Doppia!)" if dd_cats >= 3 else (" (Doppia Doppia)" if dd_cats == 2 else "")
                    players.append({
                        "name": name, "team": tabbr, "game": game_lbl, "eid": str(ev["id"]),
                        "pts": pts, "reb": reb, "ast": ast, "stl": stl, "blk": blk, "to": to,
                        "fp": fp, "badge": badge, "dt": dt,
                    })

    if not players:
        return []
    players.sort(key=lambda x: x["fp"], reverse=True)
    top5 = players[:5]
    dt_ref = top5[0]["dt"]
    lines = [
        f"{i+1}) {p['name']} ({p['team']}): {p['pts']} PT, {p['reb']} REB, {p['ast']} AST"
        + (f", {p['stl']} STL" if p["stl"] >= 2 else "")
        + (f", {p['blk']} BLK" if p["blk"] >= 2 else "")
        + f" — {_fmt_pt(p['fp'])} FP{p['badge']}"
        for i, p in enumerate(top5)
    ]
    top_pts = max(players, key=lambda x: x["pts"])
    return [{
        "titolo": f"🏀 NBA Top Fantasy della notte: {top5[0]['name']} ({_fmt_pt(top5[0]['fp'])} FP) · Top scorer {top_pts['name']} ({top_pts['pts']} PT)",
        "titolo_orig": "",
        "riassunto": " · ".join(lines),
        "url": f"https://www.espn.com/nba/boxscore/_/gameId/{top5[0]['eid']}",
        "fonte": "Boxscore ESPN • NBA",
        "categoria": "🏀 Fantasy NBA",
        "italia": False,
        "data_str": dt_ref.strftime("%d/%m/%Y"),
        "ora_str": dt_ref.strftime("%H:%M"),
        "ts": int(now.timestamp()) - 10,
        "lingua": "IT",
    }]


def _build_nfl_top_cards(now):
    evs = _espn_completed_events("football", "nfl", days_back=6)
    if not evs:
        return []
    evs = evs[:16]
    agg = {}
    latest_dt = now
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(_espn_summary, "football", "nfl", str(e["id"])): e for e in evs}
        for fut in concurrent.futures.as_completed(futs):
            ev = futs[fut]
            summ = fut.result()
            if not summ:
                continue
            dt = parse_pubdate(ev.get("date")) or now
            if latest_dt == now or dt > latest_dt:
                latest_dt = dt
            for tblock in ((summ.get("boxscore") or {}).get("players") or []):
                tabbr = ((tblock.get("team") or {}).get("abbreviation") or "").upper()
                for grp in (tblock.get("statistics") or []):
                    gname = (grp.get("name") or "").lower()
                    if gname not in ("passing", "rushing", "receiving"):
                        continue
                    labels = [str(l).upper() for l in (grp.get("labels") or [])]
                    for a in (grp.get("athletes") or []):
                        name = (a.get("athlete") or {}).get("displayName") or ""
                        stats = a.get("stats") or []
                        if not name or len(stats) != len(labels):
                            continue
                        row = dict(zip(labels, stats))
                        rec = agg.setdefault(name, {"name": name, "team": tabbr, "eid": str(ev["id"]), "pass_yds": 0, "pass_td": 0, "pass_int": 0, "rush_yds": 0, "rush_td": 0, "rec": 0, "rec_yds": 0, "rec_td": 0})
                        if gname == "passing":
                            rec["pass_yds"] += int(_num(row.get("YDS")))
                            rec["pass_td"] += int(_num(row.get("TD")))
                            rec["pass_int"] += int(_num(row.get("INT")))
                        elif gname == "rushing":
                            rec["rush_yds"] += int(_num(row.get("YDS")))
                            rec["rush_td"] += int(_num(row.get("TD")))
                        elif gname == "receiving":
                            rec["rec"] += int(_num(row.get("REC")))
                            rec["rec_yds"] += int(_num(row.get("YDS")))
                            rec["rec_td"] += int(_num(row.get("TD")))

    if not agg:
        return []
    plist = list(agg.values())
    for p in plist:
        p["fp"] = p["pass_yds"] / 25.0 + p["pass_td"] * 4.0 - p["pass_int"] * 2.0 + p["rush_yds"] / 10.0 + p["rush_td"] * 6.0 + p["rec_yds"] / 10.0 + p["rec_td"] * 6.0 + p["rec"] * 0.5
        p["scrim_yds"] = p["rush_yds"] + p["rec_yds"]
    plist.sort(key=lambda x: x["fp"], reverse=True)
    top5 = plist[:5]
    top_pass = max(plist, key=lambda x: x["pass_yds"])
    top_scrim = max(plist, key=lambda x: x["scrim_yds"])

    def _fmt_p(p):
        parts = []
        if p["pass_yds"] > 0:
            parts.append(f"{p['pass_yds']} pass YDS, {p['pass_td']} TD" + (f", {p['pass_int']} INT" if p["pass_int"] else ""))
        if p["rush_yds"] > 0 or p["rush_td"] > 0:
            parts.append(f"{p['rush_yds']} rush YDS" + (f", {p['rush_td']} TD" if p["rush_td"] else ""))
        if p["rec"] > 0 or p["rec_yds"] > 0:
            parts.append(f"{p['rec']} ric, {p['rec_yds']} YDS" + (f", {p['rec_td']} TD" if p["rec_td"] else ""))
        return f"{p['name']} ({p['team']}): " + " · ".join(parts) + f" — {_fmt_pt(p['fp'])} FP"

    cards = [{
        "titolo": f"🏈 NFL Top Fantasy (Half-PPR): {top5[0]['name']} ({_fmt_pt(top5[0]['fp'])} FP) · Top Yard: {top_scrim['name']} ({top_scrim['scrim_yds']} YDS)",
        "titolo_orig": "",
        "riassunto": " | ".join(f"{i+1}) {_fmt_p(p)}" for i, p in enumerate(top5[:4])),
        "url": f"https://www.espn.com/nfl/boxscore/_/gameId/{top5[0]['eid']}",
        "fonte": "Boxscore ESPN • NFL",
        "categoria": "🏈 Fantasy NFL",
        "italia": False,
        "data_str": latest_dt.strftime("%d/%m/%Y"),
        "ora_str": latest_dt.strftime("%H:%M"),
        "ts": int(now.timestamp()) - 20,
        "lingua": "IT",
    }]
    if top_pass["pass_yds"] >= 180:
        cards.append({
            "titolo": f"🏈 NFL Leader Yard (Passaggi & Corsa): {top_pass['name']} ({top_pass['pass_yds']} YDS) · {top_scrim['name']} ({top_scrim['scrim_yds']} YDS scrimmage)",
            "titolo_orig": "",
            "riassunto": f"Miglior QB: {_fmt_p(top_pass)} | Miglior RB/WR/TE per yard totali: {_fmt_p(top_scrim)}",
            "url": f"https://www.espn.com/nfl/boxscore/_/gameId/{top_pass['eid']}",
            "fonte": "Boxscore ESPN • NFL",
            "categoria": "🏈 Fantasy NFL",
            "italia": False,
            "data_str": latest_dt.strftime("%d/%m/%Y"),
            "ora_str": latest_dt.strftime("%H:%M"),
            "ts": int(now.timestamp()) - 30,
            "lingua": "IT",
        })
    return cards


def _build_nhl_top_cards(now):
    evs = _espn_completed_events("hockey", "nhl", days_back=1)
    if not evs:
        return []
    evs.sort(key=lambda e: e.get("date") or "", reverse=True)
    evs = evs[:15]
    skaters, goalies = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(_espn_summary, "hockey", "nhl", str(e["id"])): e for e in evs}
        for fut in concurrent.futures.as_completed(futs):
            ev = futs[fut]
            summ = fut.result()
            if not summ:
                continue
            dt = parse_pubdate(ev.get("date")) or now
            for tblock in ((summ.get("boxscore") or {}).get("players") or []):
                tabbr = ((tblock.get("team") or {}).get("abbreviation") or "").upper()
                for grp in (tblock.get("statistics") or []):
                    labels = [str(l).upper() for l in (grp.get("labels") or [])]
                    is_goalie = ("SV" in labels and "GA" in labels)
                    for a in (grp.get("athletes") or []):
                        name = (a.get("athlete") or {}).get("displayName") or ""
                        stats = a.get("stats") or []
                        if not name or len(stats) != len(labels):
                            continue
                        row = dict(zip(labels, stats))
                        if is_goalie:
                            sv = int(_num(row.get("SV")))
                            ga = int(_num(row.get("GA")))
                            sa = int(_num(row.get("SA")))
                            if sa >= 15:
                                goalies.append({"name": name, "team": tabbr, "eid": str(ev["id"]), "sv": sv, "ga": ga, "sa": sa, "pct": (sv / sa * 100.0) if sa else 0.0, "dt": dt})
                        elif "G" in labels and "A" in labels:
                            g = int(_num(row.get("G")))
                            ast = int(_num(row.get("A")))
                            sog = int(_num(row.get("SOG") or row.get("S")))
                            fp = g * 3.0 + ast * 2.0 + sog * 0.5
                            if (g + ast) >= 2 or fp >= 6.0:
                                skaters.append({"name": name, "team": tabbr, "eid": str(ev["id"]), "g": g, "a": ast, "pts": g + ast, "sog": sog, "fp": fp, "dt": dt})

    if not skaters and not goalies:
        return []
    skaters.sort(key=lambda x: (x["fp"], x["pts"], x["g"]), reverse=True)
    goalies.sort(key=lambda x: (x["ga"] == 0, x["sv"], x["pct"]), reverse=True)
    parts = [f"{i+1}) {s['name']} ({s['team']}): {s['g']}G {s['a']}A ({s['sog']} SOG, {_fmt_pt(s['fp'])} FP)" for i, s in enumerate(skaters[:4])]
    if goalies:
        g0 = goalies[0]
        parts.append(f"Top Portiere: {g0['name']} ({g0['team']}) — {g0['sv']}/{g0['sa']} parate ({g0['pct']:.1f}%{' · SHUTOUT' if g0['ga'] == 0 else ''})")
    lead = skaters[0] if skaters else goalies[0]
    lead_txt = f"{lead['name']} ({lead['g']}G {lead['a']}A)" if skaters else f"{lead['name']} ({lead['sv']} parate)"
    return [{
        "titolo": f"🏒 NHL Top Fantasy della notte: {lead_txt}",
        "titolo_orig": "",
        "riassunto": " · ".join(parts),
        "url": f"https://www.espn.com/nhl/boxscore/_/gameId/{lead['eid']}",
        "fonte": "Boxscore ESPN • NHL",
        "categoria": "🏒 Fantasy NHL",
        "italia": False,
        "data_str": lead["dt"].strftime("%d/%m/%Y"),
        "ora_str": lead["dt"].strftime("%H:%M"),
        "ts": int(now.timestamp()) - 40,
        "lingua": "IT",
    }]


def aggiorna():
    now, transl_cache = now_roma(), load_transl_cache()
    print("🎮 Aggiorno Fantasy USA (Boxscore Top Performer + Infortuni/Sostituti + Waiver/Scambi)...")

    # 1. Card numeriche REALI della notte/giornata (zero fluff, zero errori di traduzione!)
    top_cards = []
    for builder in (_build_nba_top_cards, _build_nfl_top_cards, _build_nhl_top_cards):
        try:
            top_cards.extend(builder(now))
        except Exception:
            pass

    # 2. Infortuni + chi sostituisce & obiettivi Waiver / Buy-Low / Scambi
    sources = [
        ("RotoWire • NFL", "🏈 Fantasy NFL", "https://www.rotowire.com/rss/news.php?sport=NFL", False),
        ("RotoWire • NBA", "🏀 Fantasy NBA", "https://www.rotowire.com/rss/news.php?sport=NBA", False),
        ("RotoWire • NHL", "🏒 Fantasy NHL", "https://www.rotowire.com/rss/news.php?sport=NHL", False),
        ("RotoWire • MLB", "⚾ Fantasy MLB", "https://www.rotowire.com/rss/news.php?sport=MLB", False),
        ("FFToday", "🏈 Fantasy NFL", "https://www.fftoday.com/rss/news.xml", False),
        ("FantasyPros", "", "https://www.fantasypros.com/feed/", False),
        ("RotoBaller", "", "https://www.rotoballer.com/feed", False),
        ("CBS Fantasy NFL", "🏈 Fantasy NFL", "https://www.cbssports.com/rss/headlines/fantasy-football/", False),
        ("GN Fantasy NFL", "🏈 Fantasy NFL", "https://news.google.com/rss/search?q=" + quote_plus('fantasy NFL (waiver OR injury OR replaces OR "buy low" OR stash OR pickup) -"top 10" -"power rankings" -odds -parlay when:4d') + "&hl=en-US&gl=US&ceid=US:en", True),
        ("GN Fantasy NBA", "🏀 Fantasy NBA", "https://news.google.com/rss/search?q=" + quote_plus('fantasy basketball (waiver OR injury OR replaces OR trade OR "buy low" OR stash) -"top 10" -"power rankings" -odds -parlay when:5d') + "&hl=en-US&gl=US&ceid=US:en", True),
        ("GN Fantasy NHL", "🏒 Fantasy NHL", "https://news.google.com/rss/search?q=" + quote_plus('fantasy hockey (waiver OR injury OR goalie OR stash OR adds) -"power rankings" -odds -parlay -dfs when:6d') + "&hl=en-US&gl=US&ceid=US:en", True),
    ]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 10, False): (src, cat, is_gn) for src, cat, u, is_gn in sources}
    done, _ = concurrent.futures.wait(futs, timeout=30)
    for fut in done:
        src, cat, is_gn = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["source"] = (it["source"] or src) if is_gn else src
                it["_cat"] = cat
                it["_is_gn"] = is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt = now - timedelta(days=5)
    candidates = []
    for it in raw_items:
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt:
            continue
        if it["_is_gn"] and not trusted_source(it.get("source_url", ""), it["source"], TRUSTED_FANTASY_DOMAINS):
            continue
        title, _ = strip_outlet_suffix(it["title"], is_gn=it["_is_gn"])
        desc_c = clean_desc(it["desc"], title, it["source"], max_len=350)
        full = f"{title} {desc_c}"
        if BAD_FANTASY_RE.search(full) or title.count(",") >= 4:
            continue
        if not FANTASY_FOCUS_RE.search(full):
            continue
        cat = _categorizza_strict(title, desc_c, it["_cat"])
        low = ascii_fold(full)
        is_action = bool(re.search(r"\b(?:waiver|pickup|must-?add|buy\s+low|sell\s+high|stash|replaces?|replacement|takes?\s+over|opens?\s+door|starting\s+in\s+place)\b", low))
        score = (0 if it["_is_gn"] else 40) + (30 if is_action else 0) + (18 if len(desc_c) >= 60 else 0)
        candidates.append({
            "_raw_title": title, "_raw_desc": desc_c, "url": it["url"], "fonte": it["source"],
            "categoria": cat, "data_str": dt.strftime("%d/%m/%Y"), "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()), "_score": score,
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    translated, seen_u = [], set()
    for item in candidates:
        if item["url"] in seen_u:
            continue
        seen_u.add(item["url"])
        t_raw, d_raw = item["_raw_title"], item["_raw_desc"]
        tr_t = _protect_leading_name(t_raw, transl_cache)
        tr_d = d_raw if (not d_raw or looks_italian(d_raw)) else translate_text(d_raw, transl_cache)
        translated.append({
            "titolo": tr_t, "titolo_orig": "" if tr_t == t_raw else t_raw, "riassunto": tr_d,
            "url": item["url"], "fonte": item["fonte"], "categoria": item["categoria"],
            "italia": False, "data_str": item["data_str"], "ora_str": item["ora_str"],
            "ts": item["ts"], "lingua": "Tradotta IT", "_score": item["_score"],
        })
        if len(translated) >= 85:
            break

    deduped = dedup_translated(translated, sim_thr=0.45, window_days=4)
    caps = {"🏈 Fantasy NFL": 12, "🏀 Fantasy NBA": 8, "🏒 Fantasy NHL": 5, "⚾ Fantasy MLB": 4}
    picked_news, cat_counts = [], defaultdict(int)
    for it in deduped:
        cat = it["categoria"]
        if cat_counts[cat] >= caps.get(cat, 5):
            continue
        cat_counts[cat] += 1
        picked_news.append({k: v for k, v in it.items() if not k.startswith("_")})
        if len(picked_news) >= 26:
            break

    picked_news.sort(key=lambda x: x["ts"], reverse=True)
    enrich_missing_summaries(picked_news, max_fetch=14, transl_cache=transl_cache)

    results = top_cards + picked_news
    save_transl_cache(transl_cache)
    write_json_atomic(OUTPUT_FILE, {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🎮 Salvate {len(top_cards)} card Top Performer + {len(picked_news)} news infortuni/waiver in {OUTPUT_FILE}")
