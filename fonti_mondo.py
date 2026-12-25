import concurrent.futures
import html as html_lib
import json
import re
import threading
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus
from bs4 import BeautifulSoup
from dati_tv import *


def _log_wm(src, url="", msg="", status=None):
    parts = [f"⚠️ [{src}]"]
    if status is not None:
        parts.append(f"HTTP {status}")
    if msg:
        parts.append(str(msg))
    if url:
        parts.append(f"({url})")
    print(" ".join(parts))


def _is_cf_wm(text):
    low = (text or "")[:4000].lower()
    return "just a moment" in low or "attention required" in low or "cf-browser-verification" in low or "enable javascript and cookies to continue" in low


def _safe_get_wm(url, src="WM", timeout=12, headers=None, impersonate=True, retry_on_403=False, quiet_404=False):
    try:
        try:
            r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate, retry_on_403=retry_on_403)
        except TypeError:
            r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate)
        if r.status_code != 200:
            if quiet_404 and r.status_code == 404:
                return None
            _log_wm(src, url, "[CF]" if _is_cf_wm(r.text) else "", status=r.status_code)
            return None
        if _is_cf_wm(r.text):
            _log_wm(src, url, "blocco Cloudflare / JS challenge", status=r.status_code)
            return None
        return r
    except Exception as e:
        _log_wm(src, url, f"{type(e).__name__}: {e}")
        return None


_HARD_REPLAY_WM_RE = re.compile(
    r"\b(?:replic[ah]e?|differita|replay|re-?run|reruns?|re-?live|re-?air|zeitversetzt|zv\.?|hl\.?\s+|highlights?|sintesi|recap|"
    r"the\s+six\b|naver\s*x\s*hyundai|mlb\s+(?:ultimate|25)|ultimate\s+lineup|christmas\s+day\s*[-–—]?\s*(?:smg|msg)|"
    r"washington\s+spirit|kansas\s+city\s+current|warrington\s+wolves|wakefield\s+trinity|"
    r"rediffusion|reprise|wiederholung|powt[óo]rka|herhaling\w*|ism[ée]tl[ée]s|tekrar\w*|reluare|repetici[óo]n|diferido|repeti[çc][ãa]o|z[áa]znam\w*|repr[íi]za)\b",
    re.I,
)
_UAE_PRO_LEAGUE_WM_RE = re.compile(r"\b(?:uae\s+pro\s+league|adnoc\s+pro\s+league|arabian\s+gulf\s+league|hatta\b|dubai\s+united|\bajman\b|al[- ]?wasl|al[- ]?ittihad\s+kalba|bani\s*yas)\b", re.I)
_WINTER_SPORTS_WM = {"Sci Alpino", "Sci Freestyle", "Snowboard", "Salto con gli Sci", "Biathlon & Fondo", "Bob & Skeleton", "Slittino", "Pattinaggio"}
_WINTER_PLACEHOLDER_WM_RE = re.compile(r"^(?:sci\s+alpino|snowboard|biathlon|sci\s+di\s+fondo|salto\s+con\s+gli\s+sci|pattinaggio|sci\s+freestyle|slittino|bob)$", re.I)
_NA_WM_RE = re.compile(r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|lake\s+placid|lake\s+louise|park\s+city|whistler|salt\s+lake|sun\s+valley|calgary|vermont)\b", re.I)
_ASIA_WM_RE = re.compile(r"\b(?:yanqing|pechino|beijing|zhangjiakou|chongli|harbin|shanghai|sapporo|pyeongchang)\b", re.I)
_GETV_BLOCK_RE = re.compile(r"\b(?:superliga|copa\s+do\s+brasil|copa\s+brasil|coppa\s+del\s+brasile)\b", re.I)
_GETV_ALLOW_RE = re.compile(r"\b(?:champions\s+league|ucl|mondiale\s+per\s+club|mundial\s+de\s+clubes|club\s+world\s+cup|vnl|nations\s+league|sele[çc][ãa]o|world\s+cup|copa\s+am[ée]rica|eliminat[óo]rias|brasil\s+x\b)\b", re.I)
_REMOVED_LEAGUES_WM_RE = re.compile(r"\b(?:azerbaijan|azerbaigian|misli\s+premyer|indian\s+super\s+league|\bi-?league\b)\b", re.I)
MESI_MONDO = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}


def _clean_wm_title(s):
    s = re.sub(r"\s*\(joins\s+match\s+in\s+progress\)\s*", "", (s or "").strip(), flags=re.I)
    return re.sub(r"\s+", " ", re.sub(r"^\s*[•·\-–—]+\s*", "", s)).strip()


def _winter_wm_live_ok(dt_ev, txt, sport=""):
    low = (txt or "").lower()
    if _ASIA_WM_RE.search(low):
        return 1 <= dt_ev.hour <= 12
    if _NA_WM_RE.search(low):
        return dt_ev.hour >= 15 or dt_ev.hour <= 3
    return 8 <= dt_ev.hour <= 22


def _is_indycar_offseason_wm(dt_ev, txt):
    return dt_ev.month in (11, 12, 1, 2) and bool(re.search(r"\bindy\s*car\b", (txt or "").lower()))


def _getv_allowed_wm(txt):
    return (not _GETV_BLOCK_RE.search(txt or "")) and bool(_GETV_ALLOW_RE.search(txt or ""))


def _infer_basket_comp_wm(txt):
    return "Basketball Champions League" if re.search(r"\b(?:basketball\s+champions\s+league|\bbcl\b|galatasaray|cibona|bamberg|peristeri|rytas|alba\s+berlin)\b", (txt or "").lower()) else "FIBA Europe Cup"


def scarica_nfl_tv_schedule(real_fixtures=None):
    nfl_fx = [fx for fx in (real_fixtures or []) if fx.get("sport") == "Football Americano" and fx.get("comp") == "NFL" and MIN_DT <= fx["dt"] <= MAX_DT]
    if not nfl_fx:
        return {}
    by_pair = {}
    for fx in nfl_fx:
        for pk in fx.get("keys_list", []):
            by_pair.setdefault(pk, []).append(fx)
    net_pats = (
        ("ESPN DEPORTES", r"\bespn\s+deportes\b"), ("ESPN2", r"\bespn\s*2\b"), ("ESPN", r"\bespn\b(?![\s+]*(?:2|deportes|\+|news|u))"),
        ("ABC", r"\babc\b"), ("NFL NETWORK", r"\bnfl\s*net(?:work)?\b"), ("PRIME VIDEO", r"\bprime\s*video\b|\bamazon\b"),
        ("CBS", r"\bcbs\b"), ("FOX", r"\bfox\b(?!\s+deportes)"), ("NBC", r"\bnbc\b|\bpeacock\b"), ("NETFLIX", r"\bnetflix\b"),
    )
    matched_nets = {}
    for url in ("https://506sports.com/nfl.php", "https://www.sportsmediawatch.com/tv-schedules/nfl-tv-schedule/"):
        r = _safe_get_wm(url, src="NFL-TV", headers={"Accept-Language": "en-US,en;q=0.9"}, timeout=10)
        if r is None:
            continue
        lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
        for i, ln in enumerate(lines):
            pair = extract_team_pair_py(ln)
            if not pair or pair not in by_pair:
                continue
            blk = " ".join(lines[i:min(len(lines), i + 3)]).lower()
            found = {lbl for lbl, pat in net_pats if re.search(pat, blk)}
            if found:
                for fx in by_pair[pair]:
                    fx.setdefault("nets", set()).update(found)
                matched_nets.setdefault(pair, set()).update(found)
    return matched_nets


def scarica_tennis_fixtures(start_ref):
    out, seen = [], set()
    # 1) API ufficiali gratuite ESPN ATP & WTA (affidabili, zero scraping fragile!)
    for tour, label in (("atp", "ATP"), ("wta", "WTA")):
        for d in range(-1, DAYS_WINDOW + 1):
            d_s = (NOW + timedelta(days=d)).strftime("%Y%m%d")
            r = _safe_get_wm(f"https://site.api.espn.com/apis/site/v2/sports/tennis/{tour}/scoreboard?dates={d_s}", src=f"ESPN-Tennis-{label}", headers={"Accept": "application/json"}, timeout=8, quiet_404=True)
            if r is None or not r.text.strip().startswith("{"):
                continue
            try:
                for ev in (r.json().get("events") or []):
                    tourn = (ev.get("name") or label).strip()
                    for grp in (ev.get("groupings") or []):
                        for comp in (grp.get("competitions") or []):
                            dt_raw, comps = comp.get("date") or ev.get("date") or "", comp.get("competitors") or []
                            if not dt_raw or len(comps) < 2:
                                continue
                            p1 = ((comps[0].get("athlete") or {}).get("displayName") or "").strip()
                            p2 = ((comps[1].get("athlete") or {}).get("displayName") or "").strip()
                            if not p1 or not p2 or p1.upper() == "TBD" or p2.upper() == "TBD":
                                continue
                            dt_t = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                            if not (start_ref <= dt_t <= MAX_DT):
                                continue
                            ln1, ln2 = norm_team_py(p1.split()[-1]), norm_team_py(p2.split()[-1])
                            k1, k2 = norm_team_py(p1), norm_team_py(p2)
                            uk = (dt_t.strftime("%Y-%m-%d"), tuple(sorted((ln1, ln2))))
                            if len(ln1) >= 3 and len(ln2) >= 3 and uk not in seen:
                                seen.add(uk)
                                out.append({"dt": dt_t, "sport": "Tennis", "comp": tourn, "t1": p1, "t2": p2, "keys_list": list({tuple(sorted((k1, k2))), tuple(sorted((ln1, ln2)))}), "team_keys": {ln1, ln2}, "nets": set(), "round": ""})
            except Exception as e:
                _log_wm(f"ESPN-Tennis-{label}", "", f"parse {type(e).__name__}: {e}")

    # 2) Integrazione livetennis.it
    r_lt = _safe_get_wm("https://www.livetennis.it/", src="Tennis-Cal", timeout=8)
    if r_lt is not None:
        sp = BeautifulSoup(r_lt.text, "html.parser")
        cur_tourn = "Tennis"
        for blk in sp.find_all(["h2", "h3", "tr", "li"]):
            txt = re.sub(r"\s+", " ", blk.get_text(" ", strip=True)).strip()
            if blk.name in ("h2", "h3") and 4 <= len(txt) <= 75:
                cur_tourn = txt
                continue
            if len(txt) > 150 or re.search(r"\b(?:risultat|vince|batte|ritiro|6-\d|7-\d)\b", txt.lower()):
                continue
            mt, m_vs = re.search(r"\b(\d{1,2})[:.](\d{2})\b", txt), re.search(r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ.'\s-]{2,28}?)\s+(?:vs\.?|[-–—])\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ.'\s-]{2,28})", txt)
            if mt and m_vs:
                p1, p2 = m_vs.group(1).strip(), m_vs.group(2).strip()
                ln1, ln2 = norm_team_py(p1.split()[-1]), norm_team_py(p2.split()[-1])
                dt_t = NOW.replace(hour=int(mt.group(1)), minute=int(mt.group(2)), second=0, microsecond=0)
                uk = (dt_t.strftime("%Y-%m-%d"), tuple(sorted((ln1, ln2))))
                if len(ln1) >= 3 and len(ln2) >= 3 and ln1 != ln2 and uk not in seen and start_ref <= dt_t <= MAX_DT:
                    seen.add(uk)
                    out.append({"dt": dt_t, "sport": "Tennis", "comp": cur_tourn, "t1": p1, "t2": p2, "keys_list": [tuple(sorted((ln1, ln2)))], "team_keys": {ln1, ln2}, "nets": set(), "round": ""})
    print(f"✅ Tennis Calendari (ESPN API + livetennis): {len(out)} match")
    return out


def scarica_yahoo_sports_euroleague(real_fixtures=None):
    YAHOO_EL_GAMES = [
        ("2026-12-29 12:45", "Fenerbahçe", "Panathinaikos"),
        ("2026-12-30 14:30", "Virtus Bologna", "Olimpia Milano"),
        ("2027-01-06 14:30", "Barcellona", "Besiktas"),
        ("2027-01-07 12:30", "Anadolu Efes", "Fenerbahçe"),
        ("2027-01-08 11:00", "Dubai Basketball", "Bayern Monaco"),
        ("2027-01-08 14:00", "Stella Rossa", "ASVEL Lyon-Villeurbanne"),
        ("2027-01-12 11:00", "Dubai Basketball", "Fenerbahçe"),
        ("2027-01-12 14:15", "Panathinaikos", "Valencia"),
        ("2027-01-13 12:00", "Besiktas", "Partizan"),
        ("2027-01-14 13:45", "Hapoel Tel Aviv", "Valencia"),
        ("2027-01-15 11:00", "Dubai Basketball", "Maccabi Tel Aviv"),
        ("2027-01-15 14:30", "Virtus Bologna", "Barcellona"),
    ]
    by_pair = {}
    for fx in (real_fixtures or []):
        if fx.get("sport") == "Basket":
            for pk in fx.get("keys_list", []):
                by_pair.setdefault(pk, []).append(fx)
    out = []
    for dt_s, home, away in YAHOO_EL_GAMES:
        dt_it = datetime.strptime(dt_s, "%Y-%m-%d %H:%M").replace(tzinfo=ET_TZ).astimezone(ROME_TZ)
        if not (MIN_DT <= dt_it <= MAX_DT):
            continue
        pair = tuple(sorted((norm_team_py(home), norm_team_py(away))))
        fx_cands = [fx for fx in by_pair.get(pair, []) if abs((fx["dt"] - dt_it).total_seconds()) <= 7200]
        comp = fx_cands[0]["comp"] if fx_cands and fx_cands[0].get("comp") else "Eurolega"
        rnd = f" • {fx_cands[0]['round']}" if fx_cands and fx_cands[0].get("round") else ""
        dt_use = fx_cands[0]["dt"] if fx_cands else dt_it
        out.append({"data": dt_use.strftime("%Y-%m-%d"), "ora": dt_use.strftime("%H:%M"), "sport": "Basket", "competizione": f"{comp}{rnd}", "evento": f"{home} - {away}", "paese": "USA", "canale": "Yahoo Sports Network", "link": "https://www.yahoosports.tv/", "tipo": "free", "_live": True, "_fx_confirmed": True, "_raw": f"EuroLeague {home} - {away}"})
    if out:
        print(f"✅ Yahoo Sports Network (EuroLeague USA Free): {len(out)} eventi")
    return out


def scarica_livesportsontv_usa_canada(real_fixtures=None):
    risultati = []
    print("🇺🇸🇨🇦 Controllo LiveSportsOnTV (USA Nazionali & Canada)...")
    channels = [
        ("https://www.livesportsontv.com/channel/cbs-sports-golazo-network", "CBS Sports Golazo", "USA", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free"),
        ("https://www.livesportsontv.com/channel/bein-sports-xtra", "beIN SPORTS XTRA", "USA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free"),
        ("https://www.livesportsontv.com/channel/fubo-sports-network", "Fubo Sports Network", "USA", "https://www.fubosportsnetwork.com/", "free"),
        ("https://www.livesportsontv.com/channel/stadium", "Stadium", "USA", "https://watchstadium.com/", "free"),
        ("https://www.livesportsontv.com/channel/cbc-gem", "CBC Gem", "Canada", "https://gem.cbc.ca/live", "free"),
        ("https://www.livesportsontv.com/channel/fox", "FOX", "USA", "https://www.foxsports.com/", "free"),
        ("https://www.livesportsontv.com/channel/cbs", "CBS", "USA", "https://www.cbssports.com/", "free"),
        ("https://www.livesportsontv.com/channel/nbc", "NBC", "USA", "https://www.nbcsports.com/", "free"),
        ("https://www.livesportsontv.com/channel/abc", "ABC", "USA", "https://abc.com/", "free"),
        ("https://www.livesportsontv.com/channel/usa-network", "USA Network", "USA", "https://www.usanetwork.com/", "pay"),
        ("https://www.livesportsontv.com/channel/cbs-sports-network", "CBS Sports Network", "USA", "https://www.cbssports.com/cbssn/", "pay"),
        ("https://www.livesportsontv.com/channel/tnt", "TNT", "USA", "https://www.tntdrama.com/", "pay"),
        ("https://www.livesportsontv.com/channel/peacock", "Peacock", "USA", "https://www.peacocktv.com/sports", "pay"),
        ("https://www.livesportsontv.com/channel/espn", "ESPN", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/espn2", "ESPN2", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/espn-deportes", "ESPN Deportes", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/fox-deportes", "FOX Deportes", "USA", "https://www.foxdeportes.com/", "pay"),
        ("https://www.livesportsontv.com/channel/nba-tv", "NBA TV", "USA", "https://www.nba.com/watch/nbatv", "pay"),
        ("https://www.livesportsontv.com/channel/nfl-network", "NFL Network", "USA", "https://www.nfl.com/network/", "pay"),
        ("https://www.livesportsontv.com/channel/nhl-network", "NHL Network", "USA", "https://www.nhl.com/info/nhl-network", "pay"),
        ("https://www.livesportsontv.com/channel/mlb-network", "MLB Network", "USA", "https://www.mlb.com/network", "pay"),
    ]
    by_pair_fx = {}
    for fx in (real_fixtures or []):
        if fx.get("comp") != "__EXCLUDED__":
            for pk in fx.get("keys_list", []):
                by_pair_fx.setdefault(pk, []).append(fx)
    now_et = NOW.astimezone(ET_TZ)

    def fetch_ch(item):
        url, ch_name, paese, ch_link, tipo = item
        out = []
        if is_channel_blocked(ch_name, paese):
            return out
        r = _safe_get_wm(url, src=f"LSOTV/{ch_name}", headers={"Accept-Language": "en-US,en;q=0.9"}, timeout=10)
        if r is None:
            return out
        try:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = None
            for i, ln in enumerate(lines):
                low = ln.lower()
                if low == "today":
                    cur_date = now_et.date()
                    continue
                if low == "tomorrow":
                    cur_date = (now_et + timedelta(days=1)).date()
                    continue
                md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", low) or re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b", low)
                if md and len(ln) < 30:
                    g1, g2 = md.group(1), md.group(2)
                    m_num, d_num = (MESI_MONDO[g2], int(g1)) if g1.isdigit() else (MESI_MONDO[g1], int(g2))
                    cur_date = datetime(now_et.year + (1 if now_et.month == 12 and m_num == 1 else 0), m_num, d_num).date()
                    continue
                if cur_date is None:
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s*(am|pm)?$", low)
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3) == "pm" and hh != 12:
                    hh += 12
                elif mt.group(3) == "am" and hh == 12:
                    hh = 0
                chunk = []
                for off in range(1, 6):
                    if i + off >= len(lines) or re.match(r"^\d{1,2}:\d{2}\s*(?:am|pm)?$", lines[i + off], re.I) or lines[i + off].lower() in ("today", "tomorrow", "live"):
                        break
                    chunk.append(lines[i + off])
                if not chunk:
                    continue
                ev_title = f"{chunk[0]} - {chunk[2]}" if (len(chunk) >= 3 and re.match(r"^(?:vs\.?|v|@|x|×|-|–)$", chunk[1].strip(), re.I)) else next((c for c in chunk if re.search(r"(\bvs\.?\b|\s-\s|\bx\b|\s@\s)", c.lower()) or len(c) >= 5), "")
                comp_hint = next((c for c in chunk if c != ev_title and len(c) < 45 and ch_name.split()[0].lower() not in c.lower()), "")
                ev_title = _clean_wm_title(ev_title)
                full_ls = f"{ev_title} {comp_hint}".strip()
                if not ev_title or _HARD_REPLAY_WM_RE.search(full_ls) or _REMOVED_LEAGUES_WM_RE.search(full_ls):
                    continue
                sport = classifica_sport(full_ls, full_ls, True, paese=paese, canale=ch_name)
                if not sport or (ch_name == "NBA TV" and sport != "NBA"):
                    continue
                dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                if _is_indycar_offseason_wm(dt_it, full_ls) or (sport in _WINTER_SPORTS_WM and not _winter_wm_live_ok(dt_it, full_ls, sport)):
                    continue
                pair, fx_match = extract_team_pair_py(ev_title), None
                if pair and pair in by_pair_fx:
                    cands = [fx for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_it).total_seconds()) <= 36000]
                    if cands:
                        fx_match = min(cands, key=lambda fx: abs((fx["dt"] - dt_it).total_seconds()))
                        dt_it = fx_match["dt"]
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(ev_title, comp_hint, "", "", sport, paese, dt=dt_it)
                    ev_clean = _clean_wm_title(ev_clean)
                    if ev_clean and not (sport in _WINTER_SPORTS_WM and _WINTER_PLACEHOLDER_WM_RE.match(ev_clean.strip())):
                        out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": ch_link, "tipo": tipo, "_live": bool(fx_match) or bool(re.search(LIVE_WORDS_REGEX, full_ls.lower())), "_epg": not bool(fx_match), "_fx_confirmed": bool(fx_match), "_raw": full_ls})
        except Exception as e:
            _log_wm(f"LSOTV/{ch_name}", url, f"parse {type(e).__name__}: {e}")
        return out

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    done, _ = concurrent.futures.wait([ex.submit(fetch_ch, c) for c in channels], timeout=36)
    for fut in done:
        try:
            risultati.extend(fut.result())
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ LiveSportsOnTV USA/CA: {len(risultati)} eventi")
    return risultati


FOTMOB_COUNTRY_SPECS = {
    "us": ("USA", [("Yahoo Sports Network", "https://www.yahoosports.tv/", "free", r"yahoo\s*sports"), ("CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free", r"golazo"), ("beIN SPORTS XTRA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free", r"bein\s+sports?\s+xtra"), ("FOX", "https://www.foxsports.com/", "free", r"^fox(?:\s+hd)?$"), ("CBS", "https://www.cbssports.com/", "free", r"^cbs(?:\s+hd)?$"), ("NBC", "https://www.nbcsports.com/", "free", r"^nbc(?:\s+hd)?$"), ("ABC", "https://abc.com/", "free", r"^abc(?:\s+hd)?$"), ("USA Network", "https://www.usanetwork.com/", "pay", r"usa\s*network"), ("CBS Sports Network", "https://www.cbssports.com/cbssn/", "pay", r"cbs\s*sports?\s*network|cbssn"), ("Peacock", "https://www.peacocktv.com/sports", "pay", r"peacock"), ("Telemundo", "https://www.telemundo.com/deportes", "pay", r"^telemundo\b(?!\s+deportes\s+ahora)"), ("Universo", "https://www.nbcuniverso.com/", "pay", r"universo"), ("ESPN", "https://www.espn.com/watch/", "pay", r"^espn$"), ("ESPN2", "https://www.espn.com/watch/", "pay", r"espn\s*2"), ("FS1", "https://www.foxsports.com/", "pay", r"\bfs1\b|fox\s+sports\s+1")]),
    "fr": ("Francia", [("Eurosport 1 FR", "https://www.eurosport.fr/", "pay", r"eurosport\s*1"), ("Eurosport 2 FR", "https://www.eurosport.fr/", "pay", r"eurosport\s*2"), *[(f"Canal+ Live {i}", "https://www.canalplus.com/sport/", "pay", rf"canal\+\s*live\s*{i}\b") for i in range(1, 11)], ("Canal+ Foot", "https://www.canalplus.com/sport/", "pay", r"canal\+\s*foot"), ("Canal+ Sport 360", "https://www.canalplus.com/sport/", "pay", r"canal\+\s*sport\s*360"), ("Canal+ Sport", "https://www.canalplus.com/sport/", "pay", r"canal\+\s*sport(?!\s*360)"), ("Canal+", "https://www.canalplus.com/", "pay", r"^canal\+$"), *[(f"beIN SPORTS MAX {i}", "https://www.beinsports.com/fr-fr", "pay", rf"bein\s*sports?\s*max\s*{i}\b") for i in range(4, 11)], ("beIN SPORTS 1 FR", "https://www.beinsports.com/fr-fr", "pay", r"bein\s*sports?\s*1\b"), ("beIN SPORTS 2 FR", "https://www.beinsports.com/fr-fr", "pay", r"bein\s*sports?\s*2\b"), ("beIN SPORTS 3 FR", "https://www.beinsports.com/fr-fr", "pay", r"bein\s*sports?\s*3\b"), ("DAZN 1 FR", "https://www.dazn.com/fr-FR/home", "pay", r"dazn\s*1(?:\s*fr)?\b"), ("Ligue 1+", "https://www.ligue1plus.fr/", "pay", r"ligue\s*1\s*\+"), ("TF1", "https://www.tf1.fr/tf1/direct", "free", r"^tf1\b"), ("France 2", "https://www.france.tv/france-2/direct.html", "free", r"france\s*2"), ("France 3", "https://www.france.tv/france-3/direct.html", "free", r"france\s*3")]),
    "it": ("Italia", [("Como TV", "https://tv.comofootball.com/", "pay", r"como\s*tv"), ("Corriere dello Sport", "https://www.corrieredellosport.it/", "free", r"corriere\s+dello\s+sport"), ("DAZN 1 IT", "https://www.dazn.com/it-IT/home", "pay", r"dazn\s*1\b|zona\s+dazn\b"), ("DAZN 2 IT", "https://www.dazn.com/it-IT/home", "pay", r"dazn\s*2\b"), ("DAZN 3 IT", "https://www.dazn.com/it-IT/home", "pay", r"dazn\s*3\b"), ("DAZN IT", "https://www.dazn.com/it-IT/home", "pay", r"^dazn(?:\.com)?(?:\s*it)?$"), ("Sky Sport Uno", "https://sport.sky.it/", "pay", r"sky\s*sport\s*(?:uno|1)\b"), ("Sky Sport Calcio", "https://sport.sky.it/", "pay", r"sky\s*sport\s*calcio"), ("Sky Sport Arena", "https://sport.sky.it/", "pay", r"sky\s*sport\s*arena"), ("Sky Sport Mix", "https://sport.sky.it/", "pay", r"sky\s*sport\s*mix"), ("NOW", "https://www.nowtv.it/", "pay", r"^now\b"), ("Prime Video IT", "https://www.primevideo.com/", "pay", r"amazon\s*prime|prime\s*video"), ("Rai 1", "https://www.raiplay.it/dirette/rai1", "free", r"^rai\s*1\b"), ("Rai 2", "https://www.raiplay.it/dirette/rai2", "free", r"^rai\s*2\b"), ("Rai Sport", "https://www.raiplay.it/dirette/raisport", "free", r"rai\s*sport"), ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", "free", r"canale\s*5"), ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", "free", r"italia\s*1")]),
    "de": ("Germania", [("DAZN 1 DE", "https://www.dazn.com/de-DE/home", "pay", r"dazn\s*1\b"), ("DAZN 2 DE", "https://www.dazn.com/de-DE/home", "pay", r"dazn\s*2\b"), ("Sky Sport Premier League", "https://www.skysport.de/", "pay", r"sky\s*sport\s*premier\s*league"), ("Sky Sport Top Event", "https://www.skysport.de/", "pay", r"sky\s*sport\s*top\s*event"), ("Sky Sport Mix DE", "https://www.skysport.de/", "pay", r"sky\s*sport\s*mix"), *[(f"Sky Sport Bundesliga {i}", "https://www.skysport.de/", "pay", rf"sky\s*sport\s*bundesliga\s*{i}\b") for i in range(2, 6)], ("Sky Sport Bundesliga", "https://www.skysport.de/", "pay", r"sky\s*sport\s*bundesliga\b"), ("Sportdigital", "https://www.sportdigital.de/", "pay", r"sportdigital"), ("RTL", "https://www.rtl.de/", "free", r"^rtl\b(?!\s*\+)"), ("Das Erste", "https://www.ardmediathek.de/live", "free", r"das\s*erste|\bard\b"), ("ZDF", "https://www.zdf.de/live-tv", "free", r"^zdf\b")]),
    "pt": ("Portogallo", [("Eurosport 1 PT", "https://www.eurosport.pt/", "pay", r"eurosport\s*1"), ("Eurosport 2 PT", "https://www.eurosport.pt/", "pay", r"eurosport\s*2"), ("Canal 11", "https://www.canal11.pt/", "free", r"canal\s*11"), ("RTP 1", "https://www.rtp.pt/play/direto/rtp1", "free", r"^rtp\s*1\b"), ("SIC", "https://sic.pt/", "free", r"^sic\b"), ("TVI", "https://tviplayer.iol.pt/direto/TVI", "free", r"^tvi\b"), *[(f"Sport TV {i}", "https://www.sporttv.pt/", "pay", rf"sport\s*tv\s*{i}\b") for i in range(1, 8)], *[(f"DAZN {i} PT", "https://www.dazn.com/pt-PT/home", "pay", rf"(?:dazn|eleven\s*sports?)\s*{i}\b") for i in range(1, 7)]]),
    "es": ("Spagna", [("Eurosport 1 ES", "https://www.eurosport.es/", "pay", r"eurosport\s*1"), ("Eurosport 2 ES", "https://www.eurosport.es/", "pay", r"eurosport\s*2"), ("La 1", "https://www.rtve.es/play/videos/directo/la-1/", "free", r"^la\s*1\b|tve\s*1"), ("Teledeporte", "https://www.rtve.es/play/videos/directo/teledeporte/", "free", r"teledeporte|\btdp\b"), ("GOL PLAY", "https://www.golplay.com/", "free", r"gol\s*play"), ("M+ Vamos", "https://www.movistarplus.es/", "pay", r"vamos"), *[(f"M+ LaLiga {i}", "https://www.movistarplus.es/", "pay", rf"(?:m\+|movistar)\s*laliga(?:\s*tv)?\s*{i}\b") for i in range(2, 6)], ("M+ LaLiga", "https://www.movistarplus.es/", "pay", r"(?:m\+|movistar)\s*laliga"), *[(f"M+ Liga de Campeones {i}", "https://www.movistarplus.es/", "pay", rf"(?:m\+|movistar)\s*liga\s*de\s*campeones\s*{i}\b") for i in range(2, 9)], ("M+ Liga de Campeones", "https://www.movistarplus.es/", "pay", r"(?:m\+|movistar)\s*liga\s*de\s*campeones"), ("Movistar Plus+", "https://www.movistarplus.es/", "pay", r"movistar\s*plus\+"), *[(f"DAZN {i} ES", "https://www.dazn.com/es-ES/home", "pay", rf"dazn\s*{i}\b") for i in range(1, 5)], ("DAZN LaLiga 2", "https://www.dazn.com/es-ES/home", "pay", r"dazn\s*laliga\s*2"), ("DAZN LaLiga", "https://www.dazn.com/es-ES/home", "pay", r"dazn\s*laliga(?!\s*2)")]),
    "pl": ("Polonia", [("TVP Sport", "https://sport.tvp.pl/", "free", r"tvp\s*sport"), *[(f"Canal+ Extra {i} PL", "https://www.canalplus.com/pl/", "pay", rf"canal\+\s*extra\s*{i}\b") for i in range(1, 10)], *[(f"Canal+ Sport {i} PL", "https://www.canalplus.com/pl/", "pay", rf"canal\+\s*sport\s*{i}\b") for i in range(2, 6)], ("Canal+ Sport PL", "https://www.canalplus.com/pl/", "pay", r"canal\+\s*sport\b"), *[(f"Eleven Sports {i} PL", "https://www.elevensports.pl/", "pay", rf"eleven\s*sports\s*{i}\b") for i in range(1, 5)], ("Polsat Sport Premium 1", "https://www.polsatsport.pl/", "pay", r"polsat\s*sport\s*premium\s*1")]),
    "tr": ("Turchia", [("TRT 1", "https://www.trtizle.com/canli/tv/trt-1", "free", r"\btrt\s*1\b"), ("TRT Spor", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", "free", r"trt\s*spor(?!\s*y)"), ("A Spor", "https://www.aspor.com.tr/webtv/canli-yayin", "free", r"\ba\s*spor\b"), ("beIN Sports Haber", "https://www.beinsports.com/tr-tr", "free", r"bein\s*sports?\s*haber"), ("S Sport 2", "https://www.ssportplus.com/", "pay", r"s\s*sport\s*2"), ("S Sport", "https://www.ssportplus.com/", "pay", r"s\s*sport(?!\s*2)")]),
    "gb": ("Inghilterra", [("BBC One", "https://www.bbc.co.uk/iplayer/live/bbcone", "free", r"bbc\s*one"), ("ITV1", "https://www.itv.com/", "free", r"itv\s*1"), ("Sky Sports Main Event", "https://www.skysports.com/", "pay", r"sky\s*sports\s*main\s*event"), ("Sky Sports Premier League", "https://www.skysports.com/", "pay", r"sky\s*sports\s*premier\s*league"), ("Sky Sports Football", "https://www.skysports.com/", "pay", r"sky\s*sports\s*football"), ("Sky Sports Mix", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*mix"), ("Sky Sports+", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*(?:\+|plus)"), *[(f"TNT Sports {i}", "https://www.tntsports.co.uk/", "pay", rf"tnt\s*sports\s*{i}\b") for i in range(1, 5)], ("Premier Sports 1", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*1"), ("Premier Sports 2", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*2")]),
    "be": ("Belgio", [
        *[(f"DAZN Pro League {i}", "https://www.dazn.com/fr-BE/home", "pay", rf"(?:dazn|eleven)\s*pro\s*league\s*{i}\b") for i in range(1, 4)],
        ("DAZN Belgium", "https://www.dazn.com/fr-BE/home", "pay", r"\bdazn\b(?:\s*(?:belgium|be|pro\s*league))?"),
        ("La Une", "https://auvio.rtbf.be/", "free", r"la\s*une"), ("Tipik", "https://auvio.rtbf.be/", "free", r"tipik"),
        ("VRT 1", "https://www.vrt.be/vrtmax/kanalen/vrt-1/", "free", r"vrt\s*1|[ée]én"), ("VRT MAX", "https://www.vrt.be/vrtmax/", "free", r"vrt\s*max|sporza"),
        ("Club RTL", "https://www.rtlplay.be/", "free", r"club\s*rtl"), ("RTL TVI", "https://www.rtlplay.be/", "free", r"rtl\s*tvi"),
    ]),
    "gr": ("Grecia", [*[(f"Magenta Sport {i}", "https://www.magentatv.gr/", "pay", rf"(?:magenta|cosmote)\s*sports?\s*{i}\b") for i in range(1, 6)], ("ERT 1", "https://www.ertflix.gr/", "free", r"ert\s*1|ερτ\s*1"), ("ERT 2", "https://www.ertflix.gr/", "free", r"ert\s*2|ερτ\s*2")]),
    "ro": ("Romania", [*[(f"Digi Sport {i}", f"https://www.digisport.ro/live/digisport-{i}", "free", rf"digi\s*sport\s*{i}\b") for i in range(1, 5)], *[(f"Prima Sport {i}", "https://www.primaplay.ro/", "free", rf"prima\s*sport\s*{i}\b") for i in range(1, 6)]]),
    "al": ("Albania", [*[(f"SuperSport {i}", "https://www.digitalb.al/", "pay", rf"super\s*sport\s*{i}\b") for i in range(1, 8)], *[(f"Tring Sport {i}", "https://tring.al/", "pay", rf"tring\s*sport\s*{i}\b") for i in range(1, 8)], *[(f"Art Sport {i}", "https://artmotion.net/", "pay", rf"(?:art\s*sport|artmotion\s*sport)\s*{i}\b|\bsport\s*{i}\s*ks\b") for i in range(1, 7)], ("TV Klan", "https://tvklan.al/", "free", r"tv\s*klan"), ("RTSH Sport", "https://tvsh.rtsh.al/", "free", r"rtsh\s*sport")]),
    "hr": ("Croazia", [*[(f"Arena Sport {i} HR", "https://www.tvarenasport.hr/", "pay", rf"arena\s*sport\s*{i}\b") for i in range(1, 9)], *[(f"SportKlub {i} HR", "https://sportklub.n1info.hr/", "pay", rf"(?:sport\s*klub|\bsk)\s*{i}\b") for i in range(1, 7)]]),
    "rs": ("Serbia", [*[(f"Arena Premium {i} RS", "https://www.tvarenasport.com/", "pay", rf"arena\s*(?:sport\s*)?(?:premium\s*{i}|{i}\s*premium)\b") for i in range(1, 6)], *[(f"Arena Sport {i} RS", "https://www.tvarenasport.com/", "pay", rf"arena\s*sport\s*{i}\b") for i in range(1, 11)]]),
    "ba": ("Bosnia", [*[(f"Arena Premium {i} BA", "https://www.tvarenasport.ba/", "pay", rf"arena\s*(?:sport\s*)?(?:premium\s*{i}|{i}\s*premium)\b") for i in range(1, 4)], *[(f"Arena Sport {i} BA", "https://www.tvarenasport.ba/", "pay", rf"arena\s*sport\s*{i}\b") for i in range(1, 7)]]),
    "ch": ("Svizzera", [("RSI La 2", "https://www.rsi.ch/play/tv", "free", r"rsi\s*la\s*2"), ("RSI Play", "https://www.rsi.ch/play/tv/sport", "free", r"rsi\s*play")]),
    "at": ("Austria", [("ORF 1", "https://on.orf.at/live", "free", r"orf\s*1"), ("ORF SPORT +", "https://on.orf.at/live", "free", r"orf\s*sport"), ("ServusTV", "https://www.servustv.com/sport/", "free", r"servus\s*tv")]),
    "nl": ("Olanda", [("Ziggo Sport Free", "https://www.ziggosport.nl/", "free", r"ziggo\s*sport\s*free"), ("NOS.nl", "https://nos.nl/sport", "free", r"\bnos\b")]),
    "no": ("Norvegia", [("NRK 1", "https://tv.nrk.no/direkte/nrk1", "free", r"nrk\s*1"), ("TV 2 Direkte", "https://play.tv2.no/", "free", r"tv\s*2(?:\s*direkte)?\b")]),
    "dk": ("Danimarca", [("TV 2 Sport X DK", "https://play.tv2.dk/", "pay", r"tv\s*2\s*sport\s*x"), ("TV 2 Sport DK", "https://play.tv2.dk/", "pay", r"tv\s*2\s*sport")]),
    "cz": ("Rep. Ceca", [("ČT sport Plus", "https://www.ceskatelevize.cz/ivysilani/", "free", r"[čc]t\s*sport\s*plus|ivys[ií]l[áa]n[ií]"), ("ČT sport", "https://sport.ceskatelevize.cz/", "free", r"[čc]t\s*sport")]),
    "br": ("Brasile", [("Xsports", "https://www.xsports.com.br/", "free", r"\bxsports\b"), ("CazéTV (YouTube)", "https://www.youtube.com/@CazeTV", "free", r"caz[ée]\s*tv", "Brasile YouTube")]),
    "mx": ("Messico", [("Tubi MX", "https://tubitv.com/live", "free", r"\btubi\b"), ("Azteca 7", "https://www.tvazteca.com/azteca7/envivo", "free", r"azteca\s*7")]),
}


def _scrape_livesoccertv_channel(url, ch_name, paese, ch_link, by_pair_fx, tipo="free"):
    out = []
    if is_channel_blocked(ch_name, paese):
        return out
    r_ls = _safe_get_wm(url, src=f"LSTV/{ch_name}", headers={"Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}, timeout=10)
    if r_ls is None:
        return out
    try:
        for tr in BeautifulSoup(r_ls.text, "html.parser").find_all("tr"):
            ts_el = tr.find(attrs={"dv": True}) or tr.find(class_=re.compile(r"\bts\b"))
            if not ts_el:
                continue
            raw_ts = (ts_el.get("dv") or ts_el.get("data-timestamp") or "").strip()
            if not raw_ts.isdigit():
                continue
            ts_val = int(raw_ts) // (1000 if int(raw_ts) > 10_000_000_000 else 1)
            dt_it = datetime.fromtimestamp(ts_val, tz=timezone.utc).astimezone(ROME_TZ)
            if not (MIN_DT <= dt_it <= MAX_DT):
                continue
            ev_cand = next((re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip() for a in tr.find_all("a") if re.search(r"\s+(?:vs\.?|[-–—])\s+", a.get_text(" ", strip=True), re.I)), "")
            ev_cand = _clean_wm_title(ev_cand)
            if not ev_cand or _HARD_REPLAY_WM_RE.search(ev_cand) or _REMOVED_LEAGUES_WM_RE.search(ev_cand):
                continue
            pair = extract_team_pair_py(ev_cand)
            if not pair or classifica_sport(f"calcio {ev_cand}", f"calcio {ev_cand}", True, paese=paese, canale=ch_name) != "Calcio":
                continue
            if pair in by_pair_fx:
                cands = [fx["dt"] for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_it).total_seconds()) <= 36000]
                if cands:
                    dt_it = min(cands, key=lambda d: abs((d - dt_it).total_seconds()))
            comp, ev_clean = arricchisci_epg(ev_cand, "", "", "", "Calcio", paese, dt=dt_it)
            out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": ch_link, "tipo": tipo, "_live": True, "_raw": ev_cand})
    except Exception as e:
        _log_wm(f"LSTV/{ch_name}", url, f"parse {type(e).__name__}: {e}")
    return out


def scarica_fotmob_multi_e_livesoccertv(real_fixtures=None):
    risultati, fm_stats, stop_429, cnt_429 = [], {}, threading.Event(), [0]
    print("🌍 Controllo FotMob (Tier 1 + Tier 2) & LiveSoccerTV...")
    TIER1_CC = ["it", "de", "fr", "gb", "es", "pt", "be", "pl", "tr", "gr", "ro", "rs", "hr", "ba", "al", "us"]
    TIER2_CC = ["ch", "at", "nl", "no", "dk", "cz", "br", "mx"]

    def fetch_fotmob_url(cc, url):
        if stop_429.is_set() or cc not in FOTMOB_COUNTRY_SPECS:
            return []
        paese, tv_specs = FOTMOB_COUNTRY_SPECS[cc]
        local = []
        r = _safe_get_wm(url, src=f"FotMob/{cc}", headers={"Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}, timeout=10)
        if r is None:
            return local
        try:
            nd = BeautifulSoup(r.text, "html.parser").find("script", id="__NEXT_DATA__")
            if not nd or not nd.string:
                return local
            fallback = (json.loads(nd.string).get("props", {}).get("pageProps", {}) or {}).get("fallback", {})
            tv_groups = fallback.get(f"tvguide-groups:{cc}") or next((fv for fk, fv in fallback.items() if fk.startswith("tvguide-groups:") and isinstance(fv, dict)), None)
            if not isinstance(tv_groups, dict):
                return local
            for leagues_list in tv_groups.values():
                if not isinstance(leagues_list, list):
                    continue
                for lg in leagues_list:
                    comp_name = (lg.get("leagueName") or "Calcio").strip()
                    if _REMOVED_LEAGUES_WM_RE.search(comp_name) or _HARD_REPLAY_WM_RE.search(comp_name) or _UAE_PRO_LEAGUE_WM_RE.search(comp_name):
                        continue
                    if not re.search(EURO_CUPS_REGEX, comp_name, re.I) and ((re.search(SECONDA_DIVISIONE_REGEX, comp_name, re.I) and not re.search(r"\bserie\s*b(?:kt)?\b", comp_name, re.I)) or re.search(UK_MINOR_CALCIO_REGEX, comp_name, re.I)):
                        continue
                    for mt in (lg.get("matches") or []):
                        h_name, a_name, utc_s = _clean_wm_title((mt.get("home") or {}).get("name") or ""), _clean_wm_title((mt.get("away") or {}).get("name") or ""), (mt.get("utcTime") or "").strip()
                        if not h_name or not a_name or not utc_s:
                            continue
                        dt_it = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        if not (MIN_DT <= dt_it <= MAX_DT):
                            continue
                        ev_title = f"{h_name} - {a_name}"
                        if classifica_sport(f"calcio {comp_name} {ev_title}", f"calcio {comp_name} {ev_title}", True, paese=paese) != "Calcio":
                            continue
                        raw_chans = [it if isinstance(it, str) else (it.get("name") or it.get("channelName") or "") for ck in ("channels", "tv", "tvs", "tvChannels", "broadcasters") if isinstance(mt.get(ck), list) for it in mt.get(ck)]
                        comp, ev_clean = arricchisci_epg(ev_title, comp_name, "", "", "Calcio", paese, dt=dt_it)
                        seen_ch = set()
                        for ch_raw in raw_chans:
                            for spec in tv_specs:
                                cname, clink, ctipo, pat = spec[:4]
                                paese_eff = spec[4] if len(spec) > 4 else paese
                                if cname not in seen_ch and re.search(pat, ch_raw.lower()) and not is_channel_blocked(cname, paese_eff):
                                    seen_ch.add(cname)
                                    local.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": paese_eff, "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": f"{comp_name} {ev_title}"})
                                    break
        except Exception as e:
            _log_wm(f"FotMob/{cc}", url, f"parse {type(e).__name__}: {e}")
        return local

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    futs = {ex.submit(fetch_fotmob_url, cc, f"https://www.fotmob.com/it/tv-guide/{cc}"): cc for cc in TIER1_CC + TIER2_CC if cc in FOTMOB_COUNTRY_SPECS}
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        try:
            loc = fut.result()
            if loc:
                fm_stats[futs[fut]] = len(loc)
                risultati.extend(loc)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    by_pair_fx = {}
    for fx in (real_fixtures or []):
        if fx["sport"] == "Calcio" and fx.get("comp") != "__EXCLUDED__":
            for pk in fx["keys_list"]:
                by_pair_fx.setdefault(pk, []).append(fx)
    ls_targets = [
        ("https://www.livesoccertv.com/it/channels/como-tv/", "Como TV", "Italia", "https://tv.comofootball.com/", "pay"),
        ("https://www.livesoccertv.com/it/channels/tubi-mexico/", "Tubi MX", "Messico", "https://tubitv.com/live", "free"),
        ("https://www.livesoccertv.com/it/channels/dazn-belgium/", "DAZN Belgium", "Belgio", "https://www.dazn.com/fr-BE/home", "pay"),
        ("https://www.livesoccertv.com/it/channels/dazn-pro-league-1/", "DAZN Pro League 1", "Belgio", "https://www.dazn.com/fr-BE/home", "pay"),
    ]
    ls_cnt = 0
    ex_ls = concurrent.futures.ThreadPoolExecutor(max_workers=4)
    done_ls, _ = concurrent.futures.wait([ex_ls.submit(_scrape_livesoccertv_channel, u, cn, cp, cl, by_pair_fx, ct) for u, cn, cp, cl, ct in ls_targets], timeout=24)
    for fut in done_ls:
        try:
            res_ls = fut.result()
            ls_cnt += len(res_ls)
            risultati.extend(res_ls)
        except Exception:
            pass
    ex_ls.shutdown(wait=False, cancel_futures=True)
    print(f"✅ FotMob Multi ({len(fm_stats)} paesi) + LiveSoccerTV (+{ls_cnt}): {len(risultati)} eventi")
    return risultati


def scarica_worldsoccertalk_usa(real_fixtures=None):
    return []


def scarica_sudafrica_free(real_fixtures=None):
    return []


def scarica_centroamerica_free(real_fixtures=None):
    return []


def _extract_yt_initial_json(html_text, marker_names):
    for m_name in marker_names:
        idx = html_text.find(m_name)
        if idx == -1:
            continue
        brace = html_text.find("{", idx)
        if brace == -1:
            continue
        try:
            obj, _ = json.JSONDecoder().raw_decode(html_text, brace)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def scarica_youtube_streams():
    risultati = []
    yt_channels = [
        ("LVF - Serie A (YouTube)", "Italia YouTube", "legavolleyfemminile", "https://www.youtube.com/@legavolleyfemminile", True, "Pallavolo"),
        ("Sportsnet (YouTube)", "Canada YouTube", "Sportsnet", "https://www.youtube.com/@Sportsnet", True, "Hockey su ghiaccio"),
        ("FIS TV (YouTube)", "YouTube", "skiandsnowboardworldcup", "https://www.youtube.com/@skiandsnowboardworldcup", True, ""),
        ("IBU Biathlon (YouTube)", "YouTube", "biathlonworld", "https://www.youtube.com/@biathlonworld", True, "Biathlon & Fondo"),
        ("Skating ISU (YouTube)", "YouTube", "SkatingISU", "https://www.youtube.com/@SkatingISU", True, "Pattinaggio"),
        ("FIL Luge (YouTube)", "YouTube", "FILuge", "https://www.youtube.com/@FILuge", True, "Slittino"),
        ("IBSF (YouTube)", "YouTube", "IBSFsliding", "https://www.youtube.com/@IBSFsliding", True, "Bob & Skeleton"),
        ("European Volleyball (YouTube)", "Europa", "CEVolleyball", "https://www.youtube.com/@CEVolleyball", True, "Pallavolo"),
        ("FIE Fencing (YouTube)", "YouTube", "FIEvideo", "https://www.youtube.com/@FIEvideo", True, "Scherma"),
        ("ISSF (YouTube)", "YouTube", "issfchannel", "https://www.youtube.com/@issfchannel", True, "Tiro a Segno"),
        ("Basketball Champions League (YouTube)", "YouTube", "BasketballCL", "https://www.youtube.com/@BasketballCL", True, "Basket"),
        ("CazéTV (YouTube)", "Brasile YouTube", "CazeTV", "https://www.youtube.com/@CazeTV", True, ""),
        ("GE TV (YouTube)", "Brasile YouTube", "getv", "https://www.youtube.com/@getv", True, ""),
        ("TNT Sports (YouTube)", "Brasile YouTube", "TNTSportsBR", "https://www.youtube.com/@TNTSportsBR", True, ""),
        ("Xsports (YouTube)", "Brasile YouTube", "xsports.brasil", "https://www.youtube.com/@xsports.brasil", True, ""),
        ("NBA Brasil (YouTube)", "Brasile YouTube", "nbabrasil", "https://www.youtube.com/@nbabrasil", True, "NBA"),
    ]
    seen_h = {x[2].lower() for x in yt_channels}
    for g in GLOBAL_FREE_YOUTUBE_CHANNELS:
        if g[2].lower() not in seen_h:
            yt_channels.append(g)
            seen_h.add(g[2].lower())
    print(f"▶️ Controllo dirette/programmate su {len(yt_channels)} canali YouTube...")
    now_utc_ts = datetime.now(timezone.utc).timestamp()

    def fetch_yt(item):
        ch_name, paese, handle, ch_url, sport_only, default_sport = item
        out = []
        r = _safe_get_wm(f"https://www.youtube.com/@{handle}/streams?hl=en&ucbcb=1", src=f"YT/{handle}", headers=YT_HEADERS, timeout=10, quiet_404=True)
        if r is None:
            return out
        yt_data = _extract_yt_initial_json(r.text, ("var ytInitialData =", 'window["ytInitialData"] ='))
        items_yt = []
        def find_v(obj):
            if isinstance(obj, dict):
                if "videoRenderer" in obj:
                    items_yt.append(obj["videoRenderer"])
                else:
                    for v in obj.values():
                        find_v(v)
            elif isinstance(obj, list):
                for v in obj:
                    find_v(v)
        if yt_data:
            find_v(yt_data)
        for node in items_yt[:35]:
            vid = node.get("videoId") or ""
            title = "".join(x.get("text", "") for x in ((node.get("title") or {}).get("runs") or [])).strip()
            pub_txt = ((node.get("publishedTimeText") or {}).get("simpleText") or "").lower()
            if not title or "streamed" in pub_txt or "ago" in pub_txt:
                continue
            start_ts = (node.get("upcomingEventData") or {}).get("startTime")
            is_live = any(((ov.get("thumbnailOverlayTimeStatusRenderer") or {}).get("style") or "").upper() == "LIVE" for ov in node.get("thumbnailOverlays", []))
            if not (is_live or start_ts):
                continue
            dt_it = datetime.fromtimestamp(int(start_ts), tz=timezone.utc).astimezone(ROME_TZ) if start_ts else NOW
            if start_ts and int(start_ts) < now_utc_ts - 14400:
                continue
            if not (MIN_DT <= dt_it <= MAX_DT) or _HARD_REPLAY_WM_RE.search(title):
                continue
            if handle == "Sportsnet" and not re.search(r"\b(?:nhl|winter\s+classic|all-?star|stadium\s+series)\b", title.lower()):
                continue
            sport = classifica_sport(title, title, sport_only, paese=paese, canale=ch_name) or (default_sport or None)
            if sport and sport != "Match Sconosciuto":
                comp, ev_clean = arricchisci_epg(title, "", "", "", sport, paese, dt=dt_it)
                out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": f"https://www.youtube.com/watch?v={vid}" if vid else ch_url, "tipo": "free", "_live": True, "_raw": title})
        return out

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    done, _ = concurrent.futures.wait([ex.submit(fetch_yt, item) for item in yt_channels], timeout=45)
    for fut in done:
        try:
            risultati.extend(fut.result())
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ YouTube Streams: {len(risultati)} eventi")
    return risultati


def scarica_xsports_br():
    risultati, seen, now_br = [], set(), NOW.astimezone(BR_TZ)
    r = _safe_get_wm("https://www.xsports.com.br/", src="XsportsBR", timeout=10)
    if r is not None:
        lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
        cur_date = now_br.date()
        for i, ln in enumerate(lines):
            md = re.search(r"\b(\d{2})/(\d{2})\b", ln)
            if md and len(ln) < 35:
                m_num = int(md.group(2))
                cur_date = datetime(now_br.year + (1 if now_br.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date()
                continue
            mt = re.match(r"^(\d{1,2})[h:](\d{2})", ln.lower())
            if mt and i + 1 < len(lines):
                blk = " ".join(lines[i + 1:min(len(lines), i + 4)]).strip()
                if ("ao vivo" not in blk.lower() and "live" not in blk.lower()) or _HARD_REPLAY_WM_RE.search(blk):
                    continue
                sport = classifica_sport(blk, blk, True, paese="Brasile", canale="Xsports")
                if sport and sport != "Match Sconosciuto":
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BR_TZ).astimezone(ROME_TZ)
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(blk, "", "", "", sport, "Brasile", dt=dt_it)
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                        if ev_clean and k not in seen:
                            seen.add(k)
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Brasile", "canale": "Xsports", "link": "https://www.xsports.com.br/", "tipo": "free", "_live": True, "_raw": blk})
    print(f"✅ Xsports Brasil: {len(risultati)} eventi")
    return risultati


def scarica_auvaromaia_br():
    return []


def scarica_futebolnatv_br():
    return []


def scarica_cbc_sports_ca():
    risultati, seen, now_et = [], set(), NOW.astimezone(ET_TZ)
    r = _safe_get_wm("https://www.cbc.ca/sports/streaming-schedule", src="CBC-Gem", headers={"Accept-Language": "en-CA,en;q=0.9"}, timeout=10)
    if r is not None:
        lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
        cur_date = None
        for i, ln in enumerate(lines):
            low = ln.lower()
            md = re.search(r"\b(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)\s+(\d{1,2})\b", low)
            if md and len(ln) < 35:
                m_num = MESI_MONDO[md.group(1)]
                cur_date = datetime(now_et.year + (1 if now_et.month == 12 and m_num == 1 else 0), m_num, int(md.group(2))).date()
                continue
            mt = re.match(r"^(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)?", low)
            if cur_date and mt and i + 1 < len(lines):
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3) and "p" in mt.group(3) and hh != 12:
                    hh += 12
                elif mt.group(3) and "a" in mt.group(3) and hh == 12:
                    hh = 0
                tit = _clean_wm_title(" ".join(lines[i + 1:min(len(lines), i + 3)]))
                if len(tit) < 5 or _HARD_REPLAY_WM_RE.search(tit):
                    continue
                sport = classifica_sport(tit, tit, True, paese="Canada", canale="CBC Gem")
                if sport and sport != "Match Sconosciuto":
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                    if MIN_DT <= dt_it <= MAX_DT and not (sport in _WINTER_SPORTS_WM and not _winter_wm_live_ok(dt_it, tit, sport)):
                        comp, ev_clean = arricchisci_epg(tit, "", tit, "", sport, "Canada", dt=dt_it)
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                        if ev_clean and k not in seen:
                            seen.add(k)
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Canada", "canale": "CBC Gem", "link": "https://gem.cbc.ca/live", "tipo": "free", "_live": bool(re.search(LIVE_WORDS_REGEX, tit.lower())), "_epg": True, "_raw": tit})
    print(f"✅ CBC Gem CA (Stream): {len(risultati)} eventi")
    return risultati


def scarica_plus_fifa_free(real_fixtures=None):
    risultati, seen = [], set()
    for fx in (real_fixtures or []):
        if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("sport") in ("Calcio", "Futsal") and fx.get("comp") in ("Mondiali Under 17", "Mondiali Under 20", "FIFA Intercontinental Cup"):
            ev_tit = f"{fx['t1']} - {fx['t2']}"
            k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_tit.lower())
            if k not in seen:
                seen.add(k)
                risultati.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": fx.get("sport"), "competizione": fx["comp"], "evento": ev_tit, "paese": "Europa", "canale": "FIFA+", "link": "https://www.plus.fifa.com/", "tipo": "free", "_live": True, "_fx_confirmed": True, "_raw": f"{fx['comp']} {ev_tit}"})
    print(f"✅ FIFA+ Free: {len(risultati)} eventi")
    return risultati


def scarica_cricket_fixtures(start_ref):
    """FIX GLOBALE: scopre AUTOMATICAMENTE tutte le serie internazionali via ESPN scorepanel (Test, ODI, T20I, Women's T20I, BBL, Super Smash)!"""
    out, seen = [], set()

    def add_crk(dt_c, comp_c, t1, t2):
        if not dt_c or not (start_ref <= dt_c <= MAX_DT):
            return
        t1_it, t2_it = traduci_squadra_it(t1, True), traduci_squadra_it(t2, True)
        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
        if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
            pair = tuple(sorted((k1, k2)))
            uk = (dt_c.strftime("%Y-%m-%d"), comp_c.lower()[:20], pair)
            if uk not in seen:
                seen.add(uk)
                out.append({"dt": dt_c, "sport": "Cricket", "comp": comp_c, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set()})

    # 1) Endpoint globale ESPN Cricinfo scorepanel: copre Test Match, T20I, ODI, Women's, BBL, Super Smash!
    r_sp = _safe_get_wm("https://site.web.api.espn.com/apis/site/v2/sports/cricket/scorepanel", src="Cricket-Scorepanel", headers={"Accept": "application/json"}, timeout=10)
    if r_sp is not None and r_sp.text.strip().startswith("{"):
        try:
            js_sp = r_sp.json()
            for sc in (js_sp.get("scores") or []):
                league_name = ((sc.get("leagues") or [{}])[0].get("name") or "Cricket").strip()
                for ev in (sc.get("events") or []):
                    dt_s = ev.get("date") or ""
                    c0 = (ev.get("competitions") or [{}])[0]
                    comps = c0.get("competitors") or []
                    if dt_s and len(comps) >= 2:
                        dt_c = datetime.fromisoformat(dt_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        t1 = ((comps[0].get("team") or {}).get("displayName") or "").strip()
                        t2 = ((comps[1].get("team") or {}).get("displayName") or "").strip()
                        add_crk(dt_c, league_name, t1, t2)
        except Exception as e:
            _log_wm("Cricket-Scorepanel", "", f"parse {type(e).__name__}: {e}")

    # 2) Backup BBL (8044) solo sui 3 giorni + buffer
    for d in range(-1, DAYS_WINDOW + 1):
        d_s = (NOW + timedelta(days=d)).strftime("%Y%m%d")
        r = _safe_get_wm(f"https://site.api.espn.com/apis/site/v2/sports/cricket/8044/scoreboard?dates={d_s}", src="Cricket-BBL", headers={"Accept": "application/json"}, timeout=7, quiet_404=True)
        if r is not None and r.text.strip().startswith("{"):
            try:
                for ev in (r.json().get("events") or []):
                    dt_s, comps = ev.get("date") or "", ((ev.get("competitions") or [{}])[0].get("competitors") or [])
                    if dt_s and len(comps) >= 2:
                        add_crk(datetime.fromisoformat(dt_s.replace("Z", "+00:00")).astimezone(ROME_TZ), "Big Bash League", ((comps[0].get("team") or {}).get("displayName") or "").strip(), ((comps[1].get("team") or {}).get("displayName") or "").strip())
            except Exception:
                pass
    print(f"✅ Cricket Real Fixtures (Internazionali + BBL): {len(out)} partite")
    return out


def scarica_icc_tv_cricket(real_fixtures=None):
    risultati, seen = [], set()
    for fx in (real_fixtures or []):
        if fx.get("sport") == "Cricket" and MIN_DT <= fx["dt"] <= MAX_DT and any(k in (fx.get("comp") or "").lower() for k in ("icc", "qualifier", "challenge")):
            ev_tit = f"{fx['t1']} - {fx['t2']}"
            k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_tit)
            if k not in seen:
                seen.add(k)
                risultati.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Cricket", "competizione": fx.get("comp") or "ICC Cricket", "evento": ev_tit, "paese": "Europa", "canale": "ICC.tv", "link": "https://www.icc-cricket.com/icc-tv", "tipo": "free", "_live": True, "_fx_confirmed": True, "_raw": f"ICC.tv {ev_tit}"})
    print(f"✅ ICC.tv Cricket: {len(risultati)} eventi")
    return risultati
