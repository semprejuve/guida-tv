import concurrent.futures
import html as html_lib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus
from bs4 import BeautifulSoup
from dati_tv import *


def _norm_apos(text):
    return (text or "").replace("’", "'").replace("‘", "'").replace("´", "'").replace("\u0307", "")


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
    return (
        "just a moment" in low
        or "attention required" in low
        or "cf-browser-verification" in low
        or "enable javascript and cookies to continue" in low
    )


def _safe_get_wm(url, src="WM", timeout=12, headers=None, impersonate=True, retry_on_403=False, quiet_404=False):
    try:
        try:
            r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate, retry_on_403=retry_on_403)
        except TypeError:
            r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate)
        if r.status_code != 200:
            if quiet_404 and r.status_code == 404:
                return None
            cf = " [CF]" if _is_cf_wm(r.text) else ""
            _log_wm(src, url, cf.strip(), status=r.status_code)
            return None
        if _is_cf_wm(r.text):
            _log_wm(src, url, "blocco Cloudflare / JS challenge", status=r.status_code)
            return None
        return r
    except Exception as e:
        _log_wm(src, url, f"{type(e).__name__}: {e}")
        return None


_HARD_REPLAY_WM_RE = re.compile(
    r"\b(?:replic[ah]e?|differita|replay|re-?run|reruns?|re-?live|re-?air|re-?broadcast|zeitversetzt|zv\.?|hl\.?\s+|"
    r"highlights?|highlighty|sintesi|features?|helden|world\s+record|look\s+ahead|wraparound|"
    r"recap|encores?|on\s*demand|big\s+bang\s+theory|zo\s+z[áa]znamu|z[áa]znam\w*|repr[íi]za|sest[řr]ih\w*|"
    r"rediffusion|redif\b|reprise|en\s+diff[ée]r[ée]|wiederholung|zusammenfassung|powt[óo]rka|skr[óo]t\w*|"
    r"herhaling\w*|samenvatting|ism[ée]tl[ée]s|[öo]sszefoglal[óo]|tekrar\w*|[öo]zet\w*|reluare|rezumat|"
    r"repetici[óo]n|diferido|repeti[çc][ãa]o|compacto|resumen|"
    r"crouchy\s+(?:and|vs\.?)\s+cole|ebony\s+rainford|carsten\s+fu[ßs]{1,2}|taktik\s*[-–—]\s*fans|"
    r"pub\s*[-–—]\s*feeling|jovens\s+talentos|speciale\s+(?:il\s+202\d\s+)?atletica|"
    r"una\s+stagione\s+da|oltre\s+l['’]oro|la\s+forza\s+dell['’]acqua|"
    r"nbb|novo\s+basquete\s+brasil|abo\s+qir\s+semad|abu\s+qir\s+semad)\b",
    re.I,
)
_UAE_PRO_LEAGUE_WM_RE = re.compile(
    r"\b(?:uae\s+pro\s+league|adnoc\s+pro\s+league|arabian\s+gulf\s+league|"
    r"hatta\b|dubai\s+united|\bajman\b|al[- ]?wasl|al[- ]?ittihad\s+kalba|kalba\b|bani\s*yas)\b",
    re.I,
)
_WINTER_SPORTS_WM = {"Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Slittino", "Pattinaggio"}
_WINTER_PLACEHOLDER_WM_RE = re.compile(
    r"^(?:sci\s+alpino(?:\s+(?:uomini|donne))?|snowboard(?:\s+(?:uomini|donne))?|"
    r"biathlon\s*(?:&|e)?\s*fondo|biathlon|sci\s+di\s+fondo|pattinaggio(?:\s+di\s+figura(?:\s+(?:uomini|donne))?)?|"
    r"sci\s+freestyle|slittino|bob(?:\s*&\s*skeleton)?)$",
    re.I,
)
_NA_OR_ASIA_WM_RE = re.compile(
    r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|lake\s+placid|lake\s+louise|"
    r"park\s+city|whistler|salt\s+lake|sun\s+valley|nakiska|craigleith|breckenridge|"
    r"snowmass|yanqing|pechino|beijing|snow\s+ruyi|zhangjiakou|chongli|secret\s+garden|"
    r"harbin|shanghai|sapporo|pyeongchang|chongqing)\b",
    re.I,
)
_GETV_BLOCK_RE = re.compile(r"\b(?:superliga|copa\s+do\s+brasil|copa\s+brasil|coppa\s+del\s+brasile)\b", re.I)
_GETV_ALLOW_RE = re.compile(
    r"\b(?:champions\s+league|ucl|mondiale\s+per\s+club|mundial\s+de\s+clubes|club\s+world\s+cup|"
    r"intercontinental|vnl|liga\s+das\s+na[çc][õo]es|nations\s+league|sele[çc][ãa]o|sele[çc][õo]es|"
    r"nazional[ei]|world\s+cup|copa\s+do\s+mundo|copa\s+am[ée]rica|eliminat[óo]rias|qualifiers?|"
    r"amistoso|amichevol[ei]|brasil\s+x\b|brazil\s+v)\b",
    re.I,
)
_REMOVED_LEAGUES_WM_RE = re.compile(
    r"\b(?:azerbaijan|azerbaigian|misli\s+premyer|indian\s+super\s+league|\bi-?league\b|\bisl\b.*india)\b",
    re.I,
)


def _clean_wm_title(s):
    s = re.sub(r"\s*\(joins\s+match\s+in\s+progress\)\s*", "", (s or "").strip(), flags=re.I)
    s = re.sub(r"^\s*[•·\-–—]+\s*", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _winter_wm_live_ok(dt_ev, txt, sport=""):
    low = (txt or "").lower()
    if sport in ("Pattinaggio", "Snowboard", "Sci Freestyle") or _NA_OR_ASIA_WM_RE.search(low):
        return True
    if re.search(r"\b(?:snowboard|freestyle|skicross|ski\s+cross|speed\s+skating|short\s*track|pattinaggio|halfpipe|slopestyle|big\s*air)\b", low):
        return True
    return 8 <= dt_ev.hour <= 22


def _is_indycar_offseason_wm(dt_ev, txt):
    return dt_ev.month in (11, 12, 1, 2) and bool(re.search(r"\bindy\s*car\b", (txt or "").lower()))


def _getv_allowed_wm(txt):
    t = txt or ""
    if _GETV_BLOCK_RE.search(t):
        return False
    return bool(_GETV_ALLOW_RE.search(t))


def _infer_basket_comp_wm(txt):
    low = (txt or "").lower()
    if re.search(r"\b(?:aba\s+(?:liga|league)\s*2?|zlatibor|cedevita\s+junior|virtus\s+zagreb)\b", low):
        return "ABA League 2"
    if re.search(r"\b(?:basketball\s+champions\s+league|fiba\s+champions\s+league|\bbcl\b|galatasaray|cibona|bamberg|peristeri|rytas|alba\s+berlin)\b", low):
        return "Basketball Champions League"
    return "FIBA Europe Cup"


MESI_MONDO = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def scarica_nfl_tv_schedule(real_fixtures=None):
    nfl_fx = [fx for fx in (real_fixtures or []) if fx.get("sport") == "Football Americano" and fx.get("comp") == "NFL" and MIN_DT <= fx["dt"] <= MAX_DT]
    if not nfl_fx:
        return {}
    by_pair = {}
    for fx in nfl_fx:
        for pk in fx.get("keys_list", []):
            by_pair.setdefault(pk, []).append(fx)
    net_pats = (
        ("ESPN DEPORTES", r"\bespn\s+deportes\b"),
        ("ESPN2", r"\bespn\s*2\b"),
        ("ESPN", r"\bespn\b(?![\s+]*(?:2|deportes|\+|news|u))"),
        ("ABC", r"\babc\b"),
        ("NFL NETWORK", r"\bnfl\s*net(?:work)?\b"),
        ("PRIME VIDEO", r"\bprime\s*video\b|\bamazon\b"),
        ("CBS", r"\bcbs\b"),
        ("FOX", r"\bfox\b(?!\s+deportes)"),
        ("NBC", r"\bnbc\b|\bpeacock\b"),
        ("NETFLIX", r"\bnetflix\b"),
    )
    matched_nets = {}
    for url in ("https://506sports.com/nfl.php", "https://www.sportsmediawatch.com/tv-schedules/nfl-tv-schedule/"):
        r = _safe_get_wm(url, src="NFL-TV", headers={"Accept-Language": "en-US,en;q=0.9"}, timeout=10)
        if r is None:
            continue
        try:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                blk = " ".join(lines[i:min(len(lines), i + 3)])
                pair = extract_team_pair_py(ln)
                if not pair or pair not in by_pair:
                    continue
                found = {lbl for lbl, pat in net_pats if re.search(pat, blk.lower())}
                if found:
                    for fx in by_pair[pair]:
                        fx.setdefault("nets", set()).update(found)
                    matched_nets.setdefault(pair, set()).update(found)
        except Exception as e:
            _log_wm("NFL-TV", url, f"parse {type(e).__name__}: {e}")
    return matched_nets


def scarica_tennis_fixtures(start_ref):
    out, seen = [], set()
    for url in ("https://www.livetennis.it/",):
        r = _safe_get_wm(url, src="Tennis-Cal", timeout=10)
        if r is None:
            continue
        try:
            sp = BeautifulSoup(r.text, "html.parser")
            cur_tourn, cur_cat = "", "Tennis"
            for blk in sp.find_all(["h2", "h3", "h4", "tr", "div", "li"]):
                txt = re.sub(r"\s+", " ", blk.get_text(" ", strip=True)).strip()
                if not txt or len(txt) > 180:
                    continue
                if (blk.name in ("h2", "h3", "h4") or re.search(r"\b(?:atp|wta|challenger|itf|open)\b", txt.lower())) and not re.search(r"\s+[-–—]\s+|\bvs\b", txt.lower()):
                    if 4 <= len(txt) <= 75:
                        cur_tourn = txt
                        cur_cat = "WTA" if "wta" in txt.lower() else ("ATP" if "atp" in txt.lower() else "Tennis")
                    continue
                m_vs = re.search(r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ.'\s-]{2,28}?)\s+(?:vs\.?|[-–—])\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ.'\s-]{2,28})", txt)
                if not m_vs:
                    continue
                p1, p2 = m_vs.group(1).strip(), m_vs.group(2).strip()
                if re.search(r"\d{1,2}[:.]\d{2}|set|live|oggi|risultati|diretta", f"{p1} {p2}".lower()):
                    continue
                ln1, ln2 = norm_team_py(p1.split()[-1]), norm_team_py(p2.split()[-1])
                k1, k2 = norm_team_py(p1), norm_team_py(p2)
                if len(ln1) < 3 or len(ln2) < 3 or ln1 == ln2:
                    continue
                keys_t = list({tuple(sorted((k1, k2))), tuple(sorted((ln1, ln2)))})
                dt_t = NOW
                mt = re.search(r"\b(\d{1,2})[:.](\d{2})\b", txt)
                if mt:
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if 0 <= hh <= 23 and 0 <= mm <= 59:
                        dt_t = NOW.replace(hour=hh, minute=mm, second=0, microsecond=0)
                uk = (dt_t.strftime("%Y-%m-%d"), tuple(sorted((ln1, ln2))))
                if uk not in seen and start_ref <= dt_t <= MAX_DT:
                    seen.add(uk)
                    out.append({"dt": dt_t, "sport": "Tennis", "comp": cur_tourn or cur_cat, "t1": p1, "t2": p2, "keys_list": keys_t, "team_keys": {ln1, ln2}, "nets": set(), "round": ""})
        except Exception as e:
            _log_wm("Tennis-Cal", url, f"parse {type(e).__name__}: {e}")
    print(f"✅ Tennis Calendari (livetennis): {len(out)} match")
    return out


def scarica_yahoo_sports_euroleague(real_fixtures=None):
    YAHOO_EL_GAMES = [
        ("2026-12-18 14:00", "Bayern Monaco", "Panathinaikos"),
        ("2026-12-22 12:00", "Besiktas", "Fenerbahçe"),
        ("2026-12-22 14:30", "Virtus Bologna", "Real Madrid"),
        ("2026-12-23 11:00", "Dubai Basketball", "Panathinaikos"),
        ("2026-12-23 14:30", "Olimpia Milano", "Paris"),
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
        ("2027-01-21 12:00", "Hapoel Tel Aviv", "Panathinaikos"),
        ("2027-01-21 14:45", "Partizan", "Olympiacos"),
        ("2027-01-22 13:00", "Zalgiris", "Virtus Bologna"),
        ("2027-01-26 14:15", "Olympiacos", "Paris"),
        ("2027-01-28 12:00", "Besiktas", "Stella Rossa"),
        ("2027-01-28 14:30", "Virtus Bologna", "Paris"),
        ("2027-01-29 14:30", "Barcellona", "Dubai Basketball"),
        ("2027-02-02 14:15", "Panathinaikos", "Dubai Basketball"),
        ("2027-02-03 13:45", "Hapoel Tel Aviv", "Olympiacos"),
        ("2027-02-04 11:00", "Dubai Basketball", "Virtus Bologna"),
        ("2027-02-04 14:45", "Real Madrid", "Paris"),
        ("2027-02-05 14:30", "Olimpia Milano", "Panathinaikos"),
        ("2027-02-10 14:00", "ASVEL Lyon-Villeurbanne", "Anadolu Efes"),
        ("2027-02-11 14:00", "Stella Rossa", "Partizan"),
        ("2027-02-12 14:15", "Olympiacos", "Panathinaikos"),
        ("2027-03-04 14:15", "Panathinaikos", "Besiktas"),
        ("2027-03-05 11:00", "Dubai Basketball", "Olympiacos"),
        ("2027-03-05 14:30", "Barcellona", "Real Madrid"),
        ("2027-03-09 13:00", "Zalgiris", "Barcellona"),
        ("2027-03-10 11:00", "Dubai Basketball", "Valencia"),
        ("2027-03-10 14:30", "Olimpia Milano", "Olympiacos"),
        ("2027-03-11 14:45", "Paris", "Panathinaikos"),
        ("2027-03-12 12:45", "Fenerbahçe", "Valencia"),
        ("2027-03-18 15:15", "Panathinaikos", "Zalgiris"),
        ("2027-03-19 12:00", "Dubai Basketball", "Olimpia Milano"),
        ("2027-03-19 15:00", "Stella Rossa", "Olympiacos"),
        ("2027-03-23 15:00", "ASVEL Lyon-Villeurbanne", "Panathinaikos"),
        ("2027-03-24 15:15", "Olympiacos", "Barcellona"),
        ("2027-03-25 15:15", "Panathinaikos", "Partizan"),
        ("2027-03-26 15:00", "Stella Rossa", "Valencia"),
        ("2027-03-31 14:30", "Virtus Bologna", "Stella Rossa"),
        ("2027-04-01 14:30", "Valencia", "Real Madrid"),
        ("2027-04-02 14:30", "Barcellona", "Panathinaikos"),
        ("2027-04-06 14:30", "Stella Rossa", "Panathinaikos"),
        ("2027-04-07 12:00", "Dubai Basketball", "Zalgiris"),
        ("2027-04-08 14:15", "Panathinaikos", "Virtus Bologna"),
        ("2027-04-09 14:15", "Olympiacos", "Zalgiris"),
        ("2027-04-15 14:15", "Panathinaikos", "Real Madrid"),
        ("2027-04-16 14:15", "Olympiacos", "Valencia"),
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
        out.append({
            "data": dt_use.strftime("%Y-%m-%d"), "ora": dt_use.strftime("%H:%M"),
            "sport": "Basket", "competizione": f"{comp}{rnd}", "evento": f"{home} - {away}",
            "paese": "USA", "canale": "Yahoo Sports Network", "link": "https://www.yahoosports.tv/",
            "tipo": "free", "_live": True, "_raw": f"EuroLeague {home} - {away}",
        })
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
        ("https://www.livesportsontv.com/channel/t2", "Tennis Channel 2", "USA", "https://www.tennischannel.com/", "free"),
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
            cur_date = now_et.date()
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
                    try:
                        cur_date = datetime(now_et.year + (1 if now_et.month == 12 and m_num == 1 else 0), m_num, d_num).date()
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s*(am|pm)?$", low)
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3):
                    if mt.group(3) == "pm" and hh != 12:
                        hh += 12
                    elif mt.group(3) == "am" and hh == 12:
                        hh = 0
                chunk = []
                for off in range(1, 6):
                    if i + off >= len(lines):
                        break
                    cand = lines[i + off]
                    if re.match(r"^\d{1,2}:\d{2}\s*(?:am|pm)?$", cand, re.I) or cand.lower() in ("today", "tomorrow", "live"):
                        break
                    chunk.append(cand)
                if not chunk:
                    continue
                if len(chunk) >= 3 and re.match(r"^(?:vs\.?|v|@|x|×|-|–)$", chunk[1].strip(), re.I):
                    ev_title, comp_hint = f"{chunk[0]} - {chunk[2]}", (chunk[3] if len(chunk) >= 4 and len(chunk[3]) < 55 and ch_name.split()[0].lower() not in chunk[3].lower() else "")
                else:
                    ev_title = next((c for c in chunk if re.search(r"(\bvs\.?\b|\s-\s|\bx\b|\s@\s)", c.lower()) or len(c) >= 5), "")
                    comp_hint = next((c for c in chunk if c != ev_title and len(c) < 45 and ch_name.split()[0].lower() not in c.lower()), "")
                ev_title = _clean_wm_title(ev_title)
                if not ev_title or re.search(r"\b(?:center|arena|stadium|pavilion|fieldhouse|coliseum|pre-?game|post-?game|halftime)\b|\bin\s*$", ev_title, re.I):
                    continue
                full_ls = f"{ev_title} {comp_hint}".strip()
                if _HARD_REPLAY_WM_RE.search(full_ls) or _REMOVED_LEAGUES_WM_RE.search(full_ls):
                    continue
                sport = classifica_sport(full_ls, full_ls, True, paese=paese, canale=ch_name)
                if not sport:
                    continue
                if sport == "Boxe" and (BOXE_EXCL_RE.search(full_ls) or re.search(REPLAY_REGEX, full_ls, re.I)):
                    continue
                dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                if _is_indycar_offseason_wm(dt_it, full_ls):
                    continue
                if sport in _WINTER_SPORTS_WM and not _winter_wm_live_ok(dt_it, full_ls, sport):
                    continue
                pair, fx_match = extract_team_pair_py(ev_title), None
                if pair and pair in by_pair_fx:
                    cands = [fx for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_it).total_seconds()) <= 36000]
                    if cands:
                        fx_match = min(cands, key=lambda fx: abs((fx["dt"] - dt_it).total_seconds()))
                        dt_it = fx_match["dt"]
                if sport == "Football Americano" and fx_match and fx_match.get("nets"):
                    nets_u = fx_match["nets"]
                    if (ch_name == "ESPN" and "ESPN" not in nets_u) or (ch_name == "ESPN2" and "ESPN2" not in nets_u and "manning" not in full_ls.lower()) or (ch_name == "ESPN Deportes" and "ESPN DEPORTES" not in nets_u and "ESPN" not in nets_u) or (ch_name == "NFL Network" and not any("NFL" in n for n in nets_u)) or (ch_name == "FOX" and "FOX" not in nets_u) or (ch_name == "CBS" and "CBS" not in nets_u) or (ch_name == "NBC" and "NBC" not in nets_u):
                        continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(ev_title, comp_hint, "", "", sport, paese, dt=dt_it)
                    ev_clean = _clean_wm_title(ev_clean)
                    if ev_clean and not (sport in _WINTER_SPORTS_WM and _WINTER_PLACEHOLDER_WM_RE.match(ev_clean.strip())):
                        out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": ch_link, "tipo": tipo, "_live": True, "_raw": full_ls})
        except Exception as e:
            _log_wm(f"LSOTV/{ch_name}", url, f"parse {type(e).__name__}: {e}")
        return out

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(fetch_ch, c): c[1] for c in channels}
    done, not_done = concurrent.futures.wait(futs, timeout=36)
    for fut in done:
        try:
            risultati.extend(fut.result())
        except Exception:
            pass
    if not_done:
        print(f"⚠️ Timeout LiveSportsOnTV ({len(not_done)}): {', '.join(futs[f] for f in not_done)}")
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ LiveSportsOnTV USA/CA: {len(risultati)} eventi")
    return risultati


FOTMOB_COUNTRY_SPECS = {
    "us": ("USA", [
        ("Yahoo Sports Network", "https://www.yahoosports.tv/", "free", r"yahoo\s*sports"),
        ("FanDuel TV Extra", "https://www.fanduel.com/watch", "free", r"fanduel\s*tv\s*extra|fanduel\s*extra"),
        ("CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free", r"golazo"),
        ("Telemundo Deportes Ahora", "https://www.telemundo.com/deportes", "free", r"telemundo\s+deportes\s+ahora"),
        ("beIN SPORTS XTRA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free", r"bein\s+sports?\s+xtra"),
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+|fifa\s+plus"),
        ("Fubo Sports Network", "https://www.fubosportsnetwork.com/", "free", r"fubo\s*sports?\s*network"),
        ("Roku Sports Channel", "https://therokuchannel.roku.com/", "free", r"roku\s*sports"),
        ("Tubi USA", "https://tubitv.com/live", "free", r"\btubi\b"),
        ("Pluto TV Sports", "https://pluto.tv/", "free", r"pluto\s*(?:tv\s*)?sports"),
        ("Stadium", "https://watchstadium.com/", "free", r"\bstadium\b"),
        ("TrillerTV", "https://www.trillertv.com/", "free", r"triller\s*tv|trillertv|\bfite\b"),
        ("ViX", "https://vix.com/", "free", r"^vix$|\bvix\s*(?:gratis|free|deportes)\b"),
        ("The CW", "https://www.cwtv.com/", "free", r"^the\s*cw$|\bcw\s*network\b"),
        ("USA Network", "https://www.usanetwork.com/", "pay", r"\busa\s*network\b"),
        ("CBS Sports Network", "https://www.cbssports.com/cbssn/", "pay", r"\bcbs\s*sports?\s*network\b|\bcbssn\b"),
        ("Peacock", "https://www.peacocktv.com/sports", "pay", r"\bpeacock\b"),
        ("TNT", "https://www.tntdrama.com/", "pay", r"^tnt$|\btnt\s+(?:east|west|hd)\b"),
        ("truTV", "https://www.trutv.com/", "pay", r"\btrutv\b"),
        ("Telemundo", "https://www.telemundo.com/deportes", "pay", r"^telemundo\b(?!\s+deportes\s+ahora)"),
        ("Universo", "https://www.nbcuniverso.com/", "pay", r"\buniverso\b"),
        ("Univision", "https://www.univision.com/", "pay", r"\bunivision\b"),
        ("UniMás", "https://www.unimas.com/", "pay", r"\bunim[áa]s\b"),
        ("FOX", "https://www.foxsports.com/", "free", r"^fox(?:\s+hd|\s+network)?$"),
        ("CBS", "https://www.cbssports.com/", "free", r"^cbs(?:\s+hd|\s+network)?$"),
        ("NBC", "https://www.nbcsports.com/", "free", r"^nbc(?:\s+hd|\s+network)?$"),
        ("ABC", "https://abc.com/", "free", r"^abc(?:\s+hd|\s+network)?$"),
        ("Apple TV", "https://tv.apple.com/", "pay", r"apple\s*tv|mls\s*season\s*pass"),
        ("FOX Deportes", "https://www.foxdeportes.com/", "pay", r"fox\s+deportes"),
        ("FS1", "https://www.foxsports.com/", "pay", r"\bfs1\b|fox\s+sports\s+1"),
        ("FS2", "https://www.foxsports.com/", "pay", r"\bfs2\b|fox\s+sports\s+2"),
        ("ESPN Deportes", "https://www.espn.com/watch/", "pay", r"espn\s+deportes"),
        ("ESPN2", "https://www.espn.com/watch/", "pay", r"\bespn\s*2\b"),
        ("ESPN", "https://www.espn.com/watch/", "pay", r"^espn$"),
    ]),
    "fr": ("Francia", [
        ("Ligue 1+", "https://www.ligue1plus.fr/", "pay", r"ligue\s*1\s*\+|ligue\s*1\s+plus"),
        *[(f"Canal+ Live {i}", "https://www.canalplus.com/sport/", "pay", rf"canal\+\s*live\s*{i}\b") for i in range(1, 11)],
        ("Canal+ Foot", "https://www.canalplus.com/sport/", "pay", r"canal\+\s*foot"),
        ("Canal+ Sport 360", "https://www.canalplus.com/sport/", "pay", r"canal\+\s*sport\s*360"),
        ("Canal+ Sport", "https://www.canalplus.com/sport/", "pay", r"canal\+\s*sport(?!\s*360)"),
        ("Canal+", "https://www.canalplus.com/", "pay", r"^canal\+$|canal\+\s*$"),
        *[(f"beIN SPORTS MAX {i}", "https://www.beinsports.com/fr-fr", "pay", rf"bein\s*sports?\s*max\s*{i}\b") for i in range(4, 11)],
        ("beIN SPORTS 1 FR", "https://www.beinsports.com/fr-fr", "pay", r"bein\s*sports?\s*1\b"),
        ("beIN SPORTS 2 FR", "https://www.beinsports.com/fr-fr", "pay", r"bein\s*sports?\s*2\b"),
        ("beIN SPORTS 3 FR", "https://www.beinsports.com/fr-fr", "pay", r"bein\s*sports?\s*3\b"),
        ("DAZN 1 FR", "https://www.dazn.com/fr-FR/home", "pay", r"dazn\s*1(?:\s*\(fr\)|\s*fr)?\b"),
        ("Sport en France", "https://www.sportenfrance.com/", "free", r"sport\s*en\s*france"),
        ("TMC", "https://www.tf1.fr/tmc/direct", "free", r"^tmc\b"),
        ("TF1+", "https://www.tf1.fr/sport", "free", r"tf1\+|mytf1"),
        ("TF1", "https://www.tf1.fr/tf1/direct", "free", r"^tf1\b"),
        ("France.tv Sport", "https://www.france.tv/sport/", "free", r"france\.tv\s*sport|francetv\s*sport"),
        ("France 2", "https://www.france.tv/france-2/direct.html", "free", r"france\s*2\b"),
        ("France 3", "https://www.france.tv/france-3/direct.html", "free", r"france\s*3\b"),
        ("France 4", "https://www.france.tv/france-4/direct.html", "free", r"france\s*4\b"),
        ("M6+", "https://www.m6.fr/", "free", r"m6\+|6play"),
        ("M6", "https://www.m6.fr/", "free", r"^m6\b"),
        ("W9", "https://www.m6.fr/w9", "free", r"^w9\b"),
        ("L'Équipe Live", "https://www.lequipe.fr/tv/", "free", r"l['’]?[ée]quipe\s*live"),
        ("L'Équipe", "https://www.lequipe.fr/tv/", "free", r"l['’]?[ée]quipe"),
        ("RMC Sport 1", "https://rmcsport.bfmtv.com/", "pay", r"rmc\s*sport\s*1"),
        ("RMC Sport 2", "https://rmcsport.bfmtv.com/", "pay", r"rmc\s*sport\s*2"),
    ]),
    "it": ("Italia", [
        ("Como TV", "https://tv.comofootball.com/", "pay", r"como\s*tv"),
        ("Vivo Azzurro TV", "https://www.vivoazzurrotv.it/", "free", r"vivo\s*azzurro"),
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+|fifa\s+plus"),
        ("DAZN 1 IT", "https://www.dazn.com/it-IT/home", "pay", r"dazn\s*1(?:\s*\(it\)|\s*it)?\b|zona\s+dazn\b"),
        ("DAZN 2 IT", "https://www.dazn.com/it-IT/home", "pay", r"dazn\s*2(?:\s*\(it\)|\s*it)?\b|zona\s+dazn\s*2"),
        ("DAZN 3 IT", "https://www.dazn.com/it-IT/home", "pay", r"dazn\s*3(?:\s*\(it\)|\s*it)?\b|zona\s+dazn\s*3"),
        ("DAZN IT", "https://www.dazn.com/it-IT/home", "pay", r"^dazn(?:\.com)?(?:\s*\(it\)|\s*it)?$"),
        ("Sky Sport Uno", "https://sport.sky.it/", "pay", r"sky\s*sport\s*(?:uno|1)\b"),
        ("Sky Sport Calcio", "https://sport.sky.it/", "pay", r"sky\s*sport\s*calcio"),
        ("Sky Sport Arena", "https://sport.sky.it/", "pay", r"sky\s*sport\s*arena"),
        ("Sky Sport Max", "https://sport.sky.it/", "pay", r"sky\s*sport\s*max"),
        ("Sky Sport Mix", "https://sport.sky.it/", "pay", r"sky\s*sport\s*mix"),
        ("NOW", "https://www.nowtv.it/", "pay", r"^now\b"),
        ("Prime Video IT", "https://www.primevideo.com/", "pay", r"amazon\s*prime|prime\s*video"),
        ("Disney+ IT", "https://www.disneyplus.com/", "pay", r"disney\s*\+|disney\s+plus"),
        ("HBO Max IT", "https://www.max.com/", "pay", r"hbo\s*max"),
        ("Discovery+", "https://www.discoveryplus.com/it/sport", "pay", r"discovery\s*\+|discovery\s+plus"),
        ("Apple TV", "https://tv.apple.com/", "pay", r"apple\s*tv"),
        ("RaiPlay", "https://www.raiplay.it/dirette", "free", r"rai\s*play"),
        ("Rai 1", "https://www.raiplay.it/dirette/rai1", "free", r"^rai\s*1\b"),
        ("Rai 2", "https://www.raiplay.it/dirette/rai2", "free", r"^rai\s*2\b"),
        ("Rai Sport", "https://www.raiplay.it/dirette/raisport", "free", r"rai\s*sport"),
        ("Mediaset Infinity", "https://mediasetinfinity.mediaset.it/diretta", "free", r"mediaset\s*infinity"),
        ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", "free", r"canale\s*5"),
        ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", "free", r"italia\s*1"),
        ("20 Mediaset", "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", "free", r"20\s*mediaset|canale\s*20"),
        ("La7", "https://www.la7.it/dirette-tv", "free", r"^la\s*7\b"),
        ("TV8", "https://tv8.it/streaming", "free", r"^tv8\b"),
        ("Cielo", "https://www.cielotv.it/streaming.html", "free", r"^cielo\b"),
        ("Nove", "https://www.nove.tv/", "free", r"^nove\b"),
        ("DMAX", "https://dmax.it/", "free", r"^dmax\b"),
        ("Sportitalia", "https://www.sportitalia.it/", "free", r"sportitalia"),
        ("SoloCalcio", "https://www.sportitalia.it/", "free", r"solocalcio"),
    ]),
    "de": ("Germania", [
        ("DFB Play", "https://www.dfbplay.tv/", "free", r"dfb\s*(?:play|tv)"),
        ("ARD Mediathek", "https://www.ardmediathek.de/sport", "free", r"ard\s*mediathek|sportschau"),
        ("ZDF Mediathek", "https://www.zdf.de/sport", "free", r"zdf\s*mediathek|zdf\s*sportstudio"),
        ("ran.de", "https://www.ran.de/", "free", r"^ran(?:\.de|\s*sport)?\b"),
        ("Sport1", "https://www.sport1.de/tv-programm", "free", r"^sport\s*1\b"),
        ("DF1", "https://df1.de/", "free", r"^df1\b"),
        ("DAZN 1 DE", "https://www.dazn.com/de-DE/home", "pay", r"dazn\s*1(?:\s*\(de\)|\s*de|\s*bar)?\b"),
        ("DAZN 2 DE", "https://www.dazn.com/de-DE/home", "pay", r"dazn\s*2(?:\s*\(de\)|\s*de|\s*bar)?\b"),
        ("Sky Sport Premier League", "https://www.skysport.de/", "pay", r"sky\s*sport\s*premier\s*league"),
        ("Sky Sport Top Event", "https://www.skysport.de/", "pay", r"sky\s*sport\s*top\s*event"),
        ("Sky Sport Mix DE", "https://www.skysport.de/", "pay", r"sky\s*sport\s*mix"),
        *[(f"Sky Sport Bundesliga {i}", "https://www.skysport.de/", "pay", rf"sky\s*sport\s*bundesliga\s*{i}\b") for i in range(2, 6)],
        ("Sky Sport Bundesliga", "https://www.skysport.de/", "pay", r"sky\s*sport\s*bundesliga\b"),
        ("RTL+", "https://plus.rtl.de/", "pay", r"rtl\+|rtl\s*plus"),
        ("RTL", "https://www.rtl.de/", "free", r"^rtl\b(?!\s*\+)"),
        ("Nitro", "https://www.rtl.de/", "free", r"nitro"),
        ("Das Erste", "https://www.ardmediathek.de/live", "free", r"das\s*erste|\bard\b"),
        ("ZDF", "https://www.zdf.de/live-tv", "free", r"^zdf\b"),
        ("Sat.1", "https://www.ran.de/", "free", r"sat\.?1"),
        ("ProSieben MAXX", "https://www.ran.de/", "free", r"prosieben\s*maxx"),
        ("ProSieben", "https://www.prosieben.de/", "free", r"prosieben"),
        ("MagentaSport DE", "https://www.magentasport.de/", "pay", r"magentasport|magenta\s*sport"),
        ("Sportdigital1+", "https://www.sportdigital.de/", "pay", r"sportdigital\s*1\+|sportdigital\s*fussball\s*2"),
        ("Sportdigital", "https://www.sportdigital.de/", "pay", r"sportdigital"),
    ]),
    "pt": ("Portogallo", [
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+|fifa\s+plus"),
        ("Canal 11", "https://www.canal11.pt/", "free", r"canal\s*11"),
        ("RTP 1", "https://www.rtp.pt/play/direto/rtp1", "free", r"^rtp\s*1\b"),
        ("RTP 2", "https://www.rtp.pt/play/direto/rtp2", "free", r"^rtp\s*2\b"),
        ("RTP 3", "https://www.rtp.pt/play/direto/rtp3", "free", r"^rtp\s*3\b"),
        ("SIC", "https://sic.pt/", "free", r"^sic\b(?!\s*not)"),
        ("TVI", "https://tviplayer.iol.pt/direto/TVI", "free", r"^tvi\b"),
        ("V+ TVI", "https://tviplayer.iol.pt/direto/VMAIS", "free", r"v\+\s*tvi"),
        ("CMTV", "https://www.cmjornal.pt/cmtv", "free", r"cmtv"),
        *[(f"Sport TV {i}", "https://www.sporttv.pt/", "pay", rf"sport\s*tv\s*{i}\b") for i in range(1, 8)],
        *[(f"DAZN {i} PT", "https://www.dazn.com/pt-PT/home", "pay", rf"(?:dazn|eleven\s*sports?)\s*{i}(?:\s*\(pt\)|\s*pt)?\b") for i in range(1, 7)],
    ]),
    "es": ("Spagna", [
        ("La 1", "https://www.rtve.es/play/videos/directo/la-1/", "free", r"^la\s*1\b|tve\s*1"),
        ("La 2", "https://www.rtve.es/play/videos/directo/la-2/", "free", r"^la\s*2\b"),
        ("Teledeporte", "https://www.rtve.es/play/videos/directo/teledeporte/", "free", r"teledeporte|\btdp\b"),
        ("RTVE Play", "https://www.rtve.es/play/videos/directos/", "free", r"rtve\s*play"),
        ("Cuatro", "https://www.cuatro.com/", "free", r"^cuatro\b"),
        ("Telecinco", "https://www.telecinco.es/", "free", r"^telecinco\b"),
        ("GOL PLAY", "https://www.golplay.com/", "free", r"gol\s*play"),
        ("3Cat", "https://www.ccma.cat/3cat/directes/", "free", r"\b3cat\b"),
        ("TV3", "https://www.ccma.cat/3cat/directes/tv3/", "free", r"^tv3\b"),
        ("Esport3", "https://www.ccma.cat/3cat/directes/esport3/", "free", r"esport\s*3"),
        ("ETB 1", "https://www.eitb.eus/es/television/etb1/", "free", r"etb\s*1"),
        ("M+ Vamos", "https://www.movistarplus.es/", "pay", r"vamos"),
        *[(f"M+ LaLiga {i}", "https://www.movistarplus.es/", "pay", rf"(?:m\+|movistar)\s*laliga(?:\s*tv)?\s*{i}\b") for i in range(2, 6)],
        ("M+ LaLiga", "https://www.movistarplus.es/", "pay", r"(?:m\+|movistar)\s*laliga"),
        *[(f"M+ Liga de Campeones {i}", "https://www.movistarplus.es/", "pay", rf"(?:m\+|movistar)\s*liga\s*de\s*campeones\s*{i}\b") for i in range(2, 9)],
        ("M+ Liga de Campeones", "https://www.movistarplus.es/", "pay", r"(?:m\+|movistar)\s*liga\s*de\s*campeones"),
        ("M+ Copa del Rey", "https://www.movistarplus.es/", "pay", r"(?:m\+|movistar)\s*copa\s*del\s*rey"),
        ("Movistar Plus+", "https://www.movistarplus.es/", "pay", r"movistar\s*plus\+"),
        ("LaLiga+", "https://www.laligaplus.laliga.com/", "pay", r"laliga\+|laliga\s*plus"),
        *[(f"DAZN {i} ES", "https://www.dazn.com/es-ES/home", "pay", rf"dazn\s*{i}(?:\s*\(es\)|\s*es)?\b") for i in range(1, 5)],
        ("DAZN LaLiga 2", "https://www.dazn.com/es-ES/home", "pay", r"dazn\s*laliga\s*2"),
        ("DAZN LaLiga", "https://www.dazn.com/es-ES/home", "pay", r"dazn\s*laliga(?!\s*2)"),
    ]),
    "pl": ("Polonia", [
        ("TVP 1", "https://sport.tvp.pl/", "free", r"^tvp\s*1\b"), ("TVP 2", "https://sport.tvp.pl/", "free", r"^tvp\s*2\b"),
        ("TVP Sport", "https://sport.tvp.pl/", "free", r"tvp\s*sport"), ("TVP Sport Online", "https://sport.tvp.pl/transmisje", "free", r"tvp\s*sport\s*online|sport\.tvp\.pl"),
        ("Polsat", "https://www.polsatsport.pl/", "free", r"^polsat$"), ("Super Polsat", "https://www.polsatsport.pl/", "free", r"super\s*polsat"),
        *[(f"Canal+ Sport {i} PL", "https://www.canalplus.com/pl/", "pay", rf"canal\+\s*sport\s*{i}\b") for i in range(2, 6)],
        ("Canal+ Sport PL", "https://www.canalplus.com/pl/", "pay", r"canal\+\s*sport\b"),
        *[(f"Canal+ Extra {i} PL", "https://www.canalplus.com/pl/", "pay", rf"canal\+\s*extra\s*{i}\b") for i in range(1, 19)],
        *[(f"Eleven Sports {i} PL", "https://www.elevensports.pl/", "pay", rf"eleven\s*sports\s*{i}\b") for i in range(1, 5)],
        ("Polsat Sport 1", "https://www.polsatsport.pl/", "pay", r"polsat\s*sport(?:\s*1)?$"),
        ("Polsat Sport 2", "https://www.polsatsport.pl/", "pay", r"polsat\s*sport\s*(?:2|extra)"),
        ("Polsat Sport 3", "https://www.polsatsport.pl/", "pay", r"polsat\s*sport\s*(?:3|news)"),
        *[(f"Polsat Sport Premium {i}", "https://www.polsatsport.pl/", "pay", rf"polsat\s*sport\s*premium\s*{i}\b") for i in range(1, 7)],
    ]),
    "tr": ("Turchia", [
        ("TRT 1", "https://www.trtizle.com/canli/tv/trt-1", "free", r"\btrt\s*1\b|trt1"),
        ("TRT Spor", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", "free", r"trt\s*spor(?!\s*y)"),
        ("TRT Spor Yıldız", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", "free", r"trt\s*spor\s*y"),
        ("tabii", "https://www.tabii.com/", "free", r"\btabii\b(?!\s*spor)"),
        ("HT Spor", "https://www.htspor.com/", "free", r"ht\s*spor"), ("A Spor", "https://www.aspor.com.tr/webtv/canli-yayin", "free", r"\ba\s*spor\b"),
        ("beIN Sports Haber", "https://www.beinsports.com/tr-tr", "free", r"bein\s*sports?\s*haber"),
        ("TV8,5", "https://www.tv8bucuk.com/", "free", r"tv8[,.]5"),
        ("S Sport 2", "https://www.ssportplus.com/", "pay", r"s\s*sport\s*2"), ("S Sport", "https://www.ssportplus.com/", "pay", r"s\s*sport(?!\s*2)"),
    ]),
    "gb": ("Inghilterra", [
        ("BBC iPlayer", "https://www.bbc.co.uk/iplayer", "free", r"bbc\s*iplayer"), ("BBC Red Button", "https://www.bbc.co.uk/sport", "free", r"bbc\s*red\s*button|red\s*button"),
        ("BBC One", "https://www.bbc.co.uk/iplayer/live/bbcone", "free", r"bbc\s*one"), ("BBC Two", "https://www.bbc.co.uk/iplayer/live/bbctwo", "free", r"bbc\s*two"),
        ("BBC Three", "https://www.bbc.co.uk/iplayer/live/bbcthree", "free", r"bbc\s*three"), ("BBC Four", "https://www.bbc.co.uk/iplayer/live/bbcfour", "free", r"bbc\s*four"),
        ("BBC Scotland", "https://www.bbc.co.uk/iplayer/live/bbcscotland", "free", r"bbc\s*scotland"), ("BBC Alba", "https://www.bbc.co.uk/iplayer/live/bbcalba", "free", r"bbc\s*alba"),
        ("ITV1", "https://www.itv.com/", "free", r"itv\s*1"), ("ITV4", "https://www.itv.com/", "free", r"itv\s*4"), ("ITVX", "https://www.itv.com/", "free", r"itvx"),
        ("Channel 4", "https://www.channel4.com/", "free", r"channel\s*4"), ("E4", "https://www.channel4.com/now/e4", "free", r"\be4\b"), ("4seven", "https://www.channel4.com/now/4seven", "free", r"4\s*seven"),
        ("Channel 5", "https://www.channel5.com/", "free", r"channel\s*5"), ("5Action", "https://www.channel5.com/", "free", r"\b5\s*action\b"), ("S4C", "https://www.s4c.cymru/clic/", "free", r"\bs4c\b"),
        ("Sky Sports Main Event", "https://www.skysports.com/", "pay", r"sky\s*sports\s*main\s*event"),
        ("Sky Sports Premier League", "https://www.skysports.com/", "pay", r"sky\s*sports\s*premier\s*league"),
        ("Sky Sports Football", "https://www.skysports.com/", "pay", r"sky\s*sports\s*football"),
        ("Sky Sports NFL", "https://www.skysports.com/", "pay", r"sky\s*sp\w*\s*nfl"),
        ("Sky Sports Cricket", "https://www.skysports.com/", "pay", r"sky\s*sp\w*\s*cricket"),
        ("Sky Sports Darts", "https://www.skysports.com/", "pay", r"sky\s*sp\w*\s*darts"),
        ("Sky Sports Action", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*action"),
        ("Sky Sports Arena", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*arena"),
        ("Sky Sports Mix", "https://www.skysports.com/", "pay", r"sky\s*sports?\s*mix"),
        *[(f"TNT Sports {i}", "https://www.tntsports.co.uk/", "pay", rf"tnt\s*sports\s*{i}\b") for i in range(1, 5)],
        ("Premier Sports 1", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*1"), ("Premier Sports 2", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*2"),
        ("Prime Video UK", "https://www.amazon.co.uk/gp/video/storefront", "pay", r"prime\s*video|amazon\s*prime"),
    ]),
    "hu": ("Ungheria", [("M4 Sport", "https://mediaklikk.hu/m4-sport/", "free", r"m4\s*sport"), ("Duna", "https://mediaklikk.hu/duna/", "free", r"^duna\b"), ("Sport 1 HU", "https://www.sport1tv.hu/", "pay", r"^sport\s*1\b"), ("Sport 2 HU", "https://www.sport1tv.hu/", "pay", r"^sport\s*2\b")]),
    "gr": ("Grecia", [*[(f"Magenta Sport {i}", "https://www.magentatv.gr/", "pay", rf"(?:magenta|cosmote)\s*sports?\s*{i}\b") for i in range(1, 6)], ("ERT 1", "https://www.ertflix.gr/", "free", r"ert\s*1|ερτ\s*1"), ("ERT 2", "https://www.ertflix.gr/", "free", r"ert\s*2|ερτ\s*2"), ("ERT 3", "https://www.ertflix.gr/", "free", r"ert\s*3|ερτ\s*3"), ("ERT Sports 1", "https://www.ertflix.gr/", "free", r"ert\s*sports|ερτ\s*σπορ"), ("Action 24", "https://www.action24.gr/live-tv/", "free", r"action\s*24"), ("ANT1", "https://www.antenna.gr/live", "free", r"ant1|αντ1"), ("OPEN", "https://www.tvopen.gr/live", "free", r"\bopen\b"), ("MEGA", "https://www.megatv.com/live/", "free", r"\bmega\b")]),
    "ro": ("Romania", [("TVR 1", "https://www.tvrplus.ro/", "free", r"tvr\s*1"), ("TVR 2", "https://www.tvrplus.ro/", "free", r"tvr\s*2"), ("TVR Sport", "https://www.tvrplus.ro/", "free", r"tvr\s*sport"), ("Antena 1", "https://a1.ro/", "free", r"antena\s*1"), ("Pro TV", "https://voyo.ro/", "free", r"pro\s*tv|protv"), ("Pro Arena", "https://voyo.ro/", "free", r"pro\s*arena|proarena"), *[(f"Digi Sport {i}", f"https://www.digisport.ro/live/digisport-{i}", "free", rf"digi\s*sport\s*{i}\b") for i in range(1, 5)], *[(f"Prima Sport {i}", "https://www.primaplay.ro/", "free", rf"prima\s*sport\s*{i}\b") for i in range(1, 6)]]),
    "al": ("Albania", [*[(f"SuperSport {i}", "https://www.digitalb.al/", "pay", rf"super\s*sport\s*{i}\b") for i in range(1, 8)], *[(f"Tring Sport {i}", "https://tring.al/", "pay", rf"tring\s*sport\s*{i}\b") for i in range(1, 8)], *[(f"Art Sport {i}", "https://artmotion.net/", "pay", rf"(?:art\s*sport|artmotion\s*sport)\s*{i}\b|\bsport\s*{i}\s*ks\b") for i in range(1, 7)], ("TV Klan", "https://www.google.com/search?q=TV+Klan+Albania+live", "free", r"tv\s*klan"), ("RTSH Sport", "https://tvsh.rtsh.al/", "free", r"rtsh\s*sport")]),
    "hr": ("Croazia", [("HRT 1", "https://hrti.hrt.hr/", "free", r"hrt\s*1|htv\s*1|hrt1|htv1"), ("HRT 2", "https://hrti.hrt.hr/", "free", r"hrt\s*2|htv\s*2|hrt2|htv2"), ("HRTi", "https://hrti.hrt.hr/", "free", r"\bhrti\b"), ("SPTV", "https://www.sptv.hr/", "free", r"sptv|sportska"), *[(f"Arena Sport {i} HR", "https://www.tvarenasport.hr/", "pay", rf"arena\s*sport\s*{i}\b") for i in range(1, 9)], *[(f"SportKlub {i} HR", "https://sportklub.n1info.hr/", "pay", rf"(?:sport\s*klub|\bsk)\s*{i}\b") for i in range(1, 7)]]),
    "rs": ("Serbia", [("RTS 1", "https://rtsplaneta.rs/", "free", r"rts\s*1"), ("RTS 2", "https://rtsplaneta.rs/", "free", r"rts\s*2"), ("RTS 3", "https://rtsplaneta.rs/", "free", r"rts\s*3"), *[(f"Arena Premium {i} RS", "https://www.tvarenasport.com/", "pay", rf"arena\s*(?:sport\s*)?(?:premium\s*{i}|{i}\s*premium)\b") for i in range(1, 6)], *[(f"Arena Sport {i} RS", "https://www.tvarenasport.com/", "pay", rf"arena\s*sport\s*{i}\b") for i in range(1, 6)], ("Arena Tenis RS", "https://www.tvarenasport.com/", "pay", r"arena\s*tenis"), ("Arena Adrenalin RS", "https://www.tvarenasport.com/", "pay", r"arena.*adrenalin"), ("Arena Sport 1x2 RS", "https://www.tvarenasport.com/", "pay", r"arena.*1x2")]),
    "ba": ("Bosnia", [("BHT 1", "https://www.bhrt.ba/", "free", r"bht\s*1"), ("FTV", "https://www.federalna.ba/", "free", r"^ftv\b|federalna"), *[(f"Arena Premium {i} BA", "https://www.tvarenasport.ba/", "pay", rf"arena\s*(?:sport\s*)?(?:premium\s*{i}|{i}\s*premium)\b") for i in range(1, 4)], *[(f"Arena Sport {i} BA", "https://www.tvarenasport.ba/", "pay", rf"arena\s*sport\s*{i}\b") for i in range(1, 6)]]),
    "ch": ("Svizzera", [("RSI La 2", "https://www.rsi.ch/play/tv", "free", r"rsi\s*la\s*2"), ("RSI Play", "https://www.rsi.ch/play/tv/sport", "free", r"rsi\s*play")]),
    "at": ("Austria", [("ORF 1", "https://on.orf.at/live", "free", r"orf\s*(?:1|eins)"), ("ORF SPORT +", "https://on.orf.at/live", "free", r"orf\s*sport"), ("ORF ON", "https://on.orf.at/live", "free", r"orf\s*on"), ("ServusTV", "https://www.servustv.com/sport/", "free", r"servus\s*tv"), ("Puls 4", "https://www.joyn.at/live-tv/puls-4", "free", r"puls\s*4")]),
    "nl": ("Olanda", [("Ziggo Sport Free", "https://www.ziggosport.nl/", "free", r"ziggo\s*sport\s*free"), ("NOS.nl", "https://nos.nl/sport", "free", r"\bnos\b"), ("NPO 1", "https://npo.nl/start/live/npo-1", "free", r"npo\s*1"), ("NPO 2", "https://npo.nl/start/live/npo-2", "free", r"npo\s*2"), ("NPO 3", "https://npo.nl/start/live/npo-3", "free", r"npo\s*3")]),
    "be": ("Belgio", [("La Une", "https://auvio.rtbf.be/", "free", r"la\s*une"), ("Tipik", "https://auvio.rtbf.be/", "free", r"tipik"), ("RTBF Auvio", "https://auvio.rtbf.be/", "free", r"auvio"), ("Club RTL", "https://www.rtlplay.be/", "free", r"club\s*rtl|rtl\s*club"), ("RTL TVI", "https://www.rtlplay.be/", "free", r"rtl\s*tvi"), ("VRT 1", "https://www.vrt.be/vrtmax/kanalen/vrt-1/", "free", r"vrt\s*1|[ée]én"), ("VRT Canvas", "https://www.vrt.be/vrtmax/kanalen/vrt-canvas/", "free", r"canvas"), ("VRT MAX", "https://www.vrt.be/vrtmax/", "free", r"vrt\s*max|sporza"), ("VTM 2", "https://vtm.be/vtmgo/live-kijken/vtm2", "free", r"vtm\s*2"), ("VTM", "https://vtm.be/vtmgo/live-kijken", "free", r"^vtm\b")]),
    "ie": ("Irlanda", [("RTÉ One", "https://www.rte.ie/player/onnow/66546216067", "free", r"rt[ée]\s*(?:one|1)"), ("RTÉ2", "https://www.rte.ie/player/onnow/66546216068", "free", r"rt[ée]\s*(?:two|2)"), ("TG4", "https://www.tg4.ie/en/player/watch-live/", "free", r"\btg4\b"), ("Virgin Media One", "https://play.virginmediatelevision.ie/live", "free", r"virgin\s*media\s*(?:one|1)"), ("Virgin Media Two", "https://play.virginmediatelevision.ie/live", "free", r"virgin\s*media\s*(?:two|2)")]),
    "se": ("Svezia", [("SVT 1", "https://www.svtplay.se/kanaler/svt1", "free", r"svt\s*1"), ("SVT 2", "https://www.svtplay.se/kanaler/svt2", "free", r"svt\s*2"), ("SVT Play", "https://www.svtplay.se/kategori/sport", "free", r"svt\s*play"), ("TV4 SE", "https://www.tv4play.se/", "free", r"^tv4\b"), ("TV6 SE", "https://www.tv6.se/", "free", r"^tv6\b"), ("TV3 SE", "https://www.tv3.se/", "free", r"^tv3\b")]),
    "no": ("Norvegia", [("NRK 1", "https://tv.nrk.no/direkte/nrk1", "free", r"nrk\s*1"), ("NRK 2", "https://tv.nrk.no/direkte/nrk2", "free", r"nrk\s*2"), ("NRK TV", "https://tv.nrk.no/kategori/sport", "free", r"nrk\s*(?:tv|sport)"), ("VGTV", "https://tv.vg.no/", "free", r"\bvgtv\b"), ("TV 2 Direkte", "https://play.tv2.no/", "free", r"tv\s*2(?:\s*direkte)?\b"), ("TVNorge", "https://www.discoveryplus.no/", "free", r"tvnorge")]),
    "dk": ("Danimarca", [("DR 1", "https://www.dr.dk/drtv/kanal/dr1", "free", r"dr\s*1\b"), ("DR 2", "https://www.dr.dk/drtv/kanal/dr2", "free", r"dr\s*2\b"), ("DRTV", "https://www.dr.dk/drtv/", "free", r"drtv|dr\s*tv"), ("TV 2 Sport X DK", "https://play.tv2.dk/", "pay", r"tv\s*2\s*sport\s*x"), ("TV 2 Sport DK", "https://play.tv2.dk/", "pay", r"tv\s*2\s*sport(?!\s*x)"), ("TV 2 DK", "https://play.tv2.dk/", "pay", r"^tv\s*2\b")]),
    "fi": ("Finlandia", [("Yle TV1", "https://areena.yle.fi/tv/ohjelmat/yle-tv1", "free", r"yle\s*tv\s*1"), ("Yle TV2", "https://areena.yle.fi/tv/ohjelmat/yle-tv2", "free", r"yle\s*tv\s*2"), ("Yle Areena", "https://areena.yle.fi/tv/urheilu", "free", r"yle\s*areena"), ("MTV3 FI", "https://www.mtv.fi/", "free", r"mtv\s*3"), ("Nelonen", "https://www.ruutu.fi/", "free", r"nelonen")]),
    "cz": ("Rep. Ceca", [("ČT sport Plus", "https://www.ceskatelevize.cz/ivysilani/", "free", r"[čc]t\s*sport\s*plus|ivys[ií]l[áa]n[ií]"), ("ČT sport", "https://sport.ceskatelevize.cz/", "free", r"[čc]t\s*sport(?!\s*plus)"), ("ČT2", "https://www.ceskatelevize.cz/ivysilani/", "free", r"[čc]t\s*2"), ("Nova Action", "https://tv.nova.cz/nova-action", "free", r"nova\s*action"), ("Sport 1 CZ", "https://www.sport1tv.cz/", "pay", r"^sport\s*1\b"), ("Sport 2 CZ", "https://www.sport1tv.cz/", "pay", r"^sport\s*2\b")]),
    "sk": ("Slovacchia", [("STVR :Šport", "https://www.stvr.sk/televizia/sport", "free", r"stvr\s*:?[šs]port|rtvs\s*:?[šs]port|(?<![a-z]):[šs]port\b|^[šs]port$"), ("JOJ Šport", "https://www.joj.sk/", "free", r"joj\s*[šs]port"), ("Jednotka", "https://www.stvr.sk/televizia/live-1", "free", r"jednotka"), ("Dvojka", "https://www.stvr.sk/televizia/live-2", "free", r"dvojka"), ("Markíza", "https://voyo.markiza.sk/", "free", r"mark[íi]za"), ("Dajto", "https://voyo.markiza.sk/", "free", r"dajto"), ("TV JOJ", "https://videoportal.joj.sk/", "free", r"\b(?:tv\s*)?joj\b(?!\s*[sš]port)")]),
    "bg": ("Bulgaria", [("BNT 1", "https://tv.bnt.bg/bnt1", "free", r"bnt\s*1|бнт\s*1"), ("BNT 2", "https://tv.bnt.bg/bnt2", "free", r"bnt\s*2|бнт\s*2"), ("BNT 3", "https://tv.bnt.bg/bnt3", "free", r"bnt\s*3|бнт\s*3"), ("bTV BG", "https://btvplus.bg/live/", "free", r"^btv\b|бтв"), ("NOVA BG", "https://nova.bg/live", "free", r"\bnova\b|нова"), ("RING BG", "https://btvplus.bg/", "pay", r"\bring(?:\.bg|\s*bg)?\b|ринг"), *[(f"MAX Sport {i}", "https://www.a1.bg/max-sport", "pay", rf"max\s*sport\s*{i}\b") for i in range(1, 5)]]),
    "si": ("Slovenia", [("TV Slovenija 1", "https://www.rtvslo.si/tv/vzivo/tvs1", "free", r"slovenija\s*1|slo\s*1|tvs\s*1"), ("TV Slovenija 2", "https://www.rtvslo.si/tv/vzivo/tvs2", "free", r"slovenija\s*2|slo\s*2|tvs\s*2"), ("Kanal A", "https://www.24ur.com/", "free", r"kanal\s*a"), ("POP TV", "https://www.24ur.com/", "free", r"pop\s*tv")]),
    "ua": ("Ucraina", [("Suspilne Sport", "https://suspilne.media/sport/", "free", r"suspilne\s*sport|суспільне\s*спорт"), ("Pershyi", "https://suspilne.media/", "free", r"pershyi|перший"), ("MEGOGO Sport", "https://megogo.net/", "free", r"megogo\s*sport")]),
    "ru": ("Russia", [("Match TV", "https://matchtv.ru/on-air", "free", r"match\s*tv|матч\s*тв|^match!$|^матч!$")]),
    "lt": ("Lituania", [("LRT Televizija", "https://www.lrt.lt/mediateka/tiesiogiai/lrt-televizija", "free", r"lrt\s*televizija|^lrt$"), ("LRT Plius", "https://www.lrt.lt/mediateka/tiesiogiai/lrt-plius", "free", r"lrt\s*plius"), ("TV3 LT", "https://play.tv3.lt/", "free", r"tv3"), ("TV6 LT", "https://play.tv3.lt/", "pay", r"tv6")]),
    "lv": ("Lettonia", [("LTV1", "https://ltv.lsm.lv/lv/tiesraide/ltv1", "free", r"ltv\s*1"), ("LTV7", "https://ltv.lsm.lv/lv/tiesraide/ltv7", "free", r"ltv\s*7"), ("TV3 LV", "https://play.tv3.lv/", "free", r"tv3"), ("TV6 LV", "https://play.tv3.lv/", "free", r"tv6")]),
    "ee": ("Estonia", [("ETV2", "https://etv2.err.ee/", "free", r"etv\s*2"), ("ETV", "https://etv.err.ee/", "free", r"^etv\b"), ("TV3 EE", "https://play.tv3.ee/", "free", r"tv3")]),
    "is": ("Islanda", [("RÚV 2", "https://www.ruv.is/sjonvarp", "free", r"r[úu]v\s*2"), ("RÚV", "https://www.ruv.is/sjonvarp", "free", r"^r[úu]v\b")]),
    "md": ("Moldavia", [("Moldova 1", "https://moldova1.md/", "free", r"moldova\s*1"), ("Moldova 2", "https://trm.md/", "free", r"moldova\s*2"), ("We Sport", "https://wesport.md/", "free", r"we\s*sport")]),
    "mt": ("Malta", [("TVMsport+", "https://tvmi.mt/live/2", "free", r"tvmsport|tvm\s*sport"), ("TVM+", "https://tvmi.mt/live/3", "free", r"tvm\s*\+|tvm\s*plus|tvm\s*2"), ("TVM", "https://tvmi.mt/live/1", "free", r"^tvm\b")]),
    "il": ("Israele", [("Kan 11", "https://www.kan.org.il/live/", "free", r"kan\s*11|כאן\s*11"), ("Makan 33", "https://www.makan.org.il/", "free", r"makan\s*33"), ("Keshet 12", "https://www.mako.co.il/mako-vod-live-tv/VOD-6540b8dcb64fd31006.htm", "free", r"keshet\s*12|קשת\s*12"), ("Reshet 13", "https://13tv.co.il/live/", "free", r"reshet\s*13|רשת\s*13")]),
    "az": ("Azerbaigian", [("CBC Sport AZ", "https://cbcsport.az/live/", "free", r"cbc\s*sport"), ("İctimai TV", "https://itv.az/canli-yayim", "free", r"ictimai|i̇ctimai|itv\s*az")]),
    "ca": ("Canada", [("CBC Gem", "https://gem.cbc.ca/live", "free", r"cbc\s*(?:gem|sports)"), ("CBC", "https://gem.cbc.ca/live", "free", r"^cbc\b"), ("ICI Télé", "https://ici.tou.tv/", "free", r"ici\s*t[ée]l[ée]|radio-?canada"), ("Sportsnet (YouTube)", "https://www.youtube.com/@Sportsnet", "free", r"sportsnet.*youtube"), ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+|fifa\s+plus")]),
    "au": ("Australia", [("SBS On Demand", "https://www.sbs.com.au/ondemand/live", "free", r"sbs\s*on\s*demand"), ("SBS Viceland", "https://www.sbs.com.au/ondemand/live", "free", r"sbs\s*viceland"), ("SBS", "https://www.sbs.com.au/ondemand/live", "free", r"^sbs\b"), ("NITV", "https://www.sbs.com.au/ondemand/live", "free", r"nitv"), ("ABC TV", "https://iview.abc.net.au/", "free", r"^abc\b"), ("7plus", "https://7plus.com.au/live-tv", "free", r"7plus"), ("7mate", "https://7plus.com.au/live-tv", "free", r"7mate"), ("Channel 7", "https://7plus.com.au/live-tv", "free", r"channel\s*7|^7$"), ("9Now", "https://www.9now.com.au/live-tv", "free", r"9now"), ("9Gem", "https://www.9now.com.au/live-tv", "free", r"9gem"), ("Channel 9", "https://www.9now.com.au/live-tv", "free", r"channel\s*9|^9$"), ("10 Play", "https://10play.com.au/live", "free", r"10\s*play"), ("Network 10", "https://10play.com.au/live", "free", r"network\s*10|^10$")]),
    "nz": ("Nuova Zelanda", [("TVNZ+", "https://www.tvnz.co.nz/livetv", "free", r"tvnz\+|tvnz\s*plus"), ("TVNZ 1", "https://www.tvnz.co.nz/livetv", "free", r"tvnz\s*1|tv1"), ("TVNZ 2", "https://www.tvnz.co.nz/livetv", "free", r"tvnz\s*2|tv2"), ("ThreeNow Sport 1", "https://www.threenow.co.nz/live-tv-guide", "free", r"threenow\s*sport\s*1"), ("Three", "https://www.threenow.co.nz/live-tv-guide", "free", r"^three\b"), ("Sky Open", "https://www.skyopen.co.nz/", "free", r"sky\s*open"), ("Whakaata Māori", "https://www.whakaatamaori.co.nz/", "free", r"whakaata|maori\s*tv")]),
    "jp": ("Giappone", [("ABEMA", "https://abema.tv/", "free", r"\babema\b"), ("TVer", "https://tver.jp/live", "free", r"\btver\b"), ("NHK G", "https://tver.jp/live", "free", r"nhk\s*g|nhk総合"), ("NHK BS", "https://www.nhk.jp/", "free", r"nhk\s*bs"), ("Nippon TV", "https://tver.jp/live", "free", r"nippon\s*tv|\bntv\b|日テレ"), ("TV Asahi", "https://tver.jp/live", "free", r"tv\s*asahi|テレビ朝日"), ("TBS JP", "https://tver.jp/live", "free", r"\btbs\b|tbsテレビ"), ("Fuji TV", "https://tver.jp/live", "free", r"fuji\s*tv|フジテレビ"), ("TV Tokyo", "https://tver.jp/live", "free", r"tv\s*tokyo|テレビ東京")]),
    "cn": ("Cina", [("CCTV-5+", "https://tv.cctv.com/live/cctv5plus/", "free", r"cctv-?5\+|cctv\s*5\s*plus"), ("CCTV-5", "https://tv.cctv.com/live/cctv5/", "free", r"cctv-?5\b")]),
    "kr": ("Corea del Sud", [("KBS1", "https://onair.kbs.co.kr/", "free", r"kbs\s*1"), ("KBS2", "https://onair.kbs.co.kr/", "free", r"kbs\s*2"), ("MBC KR", "https://onair.imbc.com/", "free", r"\bmbc\b"), ("SBS KR", "https://play.sbs.co.kr/", "free", r"\bsbs\b")]),
    "in": ("India", [("ZEE5", "https://www.zee5.com/sports", "free", r"\bzee\s*5\b"), ("DD Sports", "https://prasarbharati.gov.in/", "free", r"dd\s*sports"), ("Waves OTT", "https://wavespb.com/", "free", r"\bwaves\b"), ("YouTube IN", "https://www.youtube.com/", "free", r"youtube"), ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+|fifa\s+plus")]),
    "id": ("Indonesia", [("TVRI Sport", "https://klik.tvri.go.id/", "free", r"tvri\s*sport"), ("TVRI", "https://klik.tvri.go.id/", "free", r"^tvri\b"), ("RCTI", "https://www.rctiplus.com/", "free", r"rcti"), ("MNCTV", "https://www.rctiplus.com/", "free", r"mnctv"), ("GTV ID", "https://www.rctiplus.com/", "free", r"\bgtv\b"), ("iNews", "https://www.rctiplus.com/", "free", r"inews"), ("Indosiar", "https://www.vidio.com/", "free", r"indosiar"), ("SCTV", "https://www.vidio.com/", "free", r"sctv"), ("MOJI", "https://www.vidio.com/", "free", r"\bmoji\b")]),
    "my": ("Malesia", [("Sukan RTM", "https://rtmklik.rtm.gov.my/", "free", r"sukan\s*rtm|tv\s*sukan"), ("TV1 MY", "https://rtmklik.rtm.gov.my/", "free", r"tv\s*1"), ("TV2 MY", "https://rtmklik.rtm.gov.my/", "free", r"tv\s*2"), ("TV Okey", "https://rtmklik.rtm.gov.my/", "free", r"okey"), ("TV3 MY", "https://www.tonton.com.my/", "free", r"tv\s*3")]),
    "th": ("Thailandia", [("PPTV HD 36", "https://www.pptvhd36.com/live", "free", r"pptv"), ("Thairath TV", "https://www.thairath.co.th/tv/live", "free", r"thairath"), ("Channel 7 TH", "https://www.ch7.com/live.html", "free", r"channel\s*7|ch7|7hd"), ("MCOT 9", "https://www.mcot.net/", "free", r"mcot"), ("T Sports 7", "https://www.tsports7.com/", "free", r"t\s*sports\s*7"), ("True4U", "https://true4u.com/live/", "free", r"true4u")]),
    "hk": ("Hong Kong", [("HOY TV", "https://hoy.tv/live?channel=77", "free", r"hoy\s*tv|^hoy\b"), ("RTHK 32", "https://www.rthk.hk/tv", "free", r"rthk\s*32"), ("ViuTV", "https://viu.tv/ch/99", "free", r"viutv|viu\s*tv")]),
    "sg": ("Singapore", [("Channel 5 SG", "https://www.mewatch.sg/channels/channel-5/97098", "free", r"channel\s*5"), ("Channel 8 SG", "https://www.mewatch.sg/channels/channel-8/97104", "free", r"channel\s*8"), ("Suria", "https://www.mewatch.sg/channels/suria/97084", "free", r"suria")]),
    "kz": ("Kazakistan", [("Qazsport", "https://qazsporttv.kz/ru/live", "free", r"qazsport|kazsport"), ("Qazaqstan", "https://qazaqstan.tv/live", "free", r"qazaqstan|kazakhstan")]),
    "br": ("Brasile", [("TV Globo", "https://globoplay.globo.com/", "free", r"globo(?!play)"), ("SBT", "https://www.sbt.com.br/ao-vivo", "free", r"\bsbt\b"), ("Record", "https://www.playplus.com/", "free", r"\brecord\b"), ("Xsports", "https://www.xsports.com.br/", "free", r"\bxsports\b"), ("TV Brasil", "https://play.ebc.com.br/", "free", r"tv\s*brasil"), ("TV Cultura", "https://cultura.uol.com.br/aovivo/", "free", r"tv\s*cultura"), ("CazéTV (YouTube)", "https://www.youtube.com/@CazeTV", "free", r"caz[ée]\s*tv", "Brasile YouTube"), ("GE TV (YouTube)", "https://www.youtube.com/@getv", "free", r"\bge\s*tv\b", "Brasile YouTube"), ("Canal GOAT (YouTube)", "https://www.youtube.com/@canalgoatbr", "free", r"canal\s*goat", "Brasile YouTube")]),
    "mx": ("Messico", [("Tubi MX", "https://tubitv.com/live", "free", r"\btubi\b|fox\s+(?:deportes\s+)?on\s+tubi"), ("Azteca 7", "https://www.tvazteca.com/azteca7/envivo", "free", r"azteca\s*7"), ("Azteca Deportes", "https://www.tvazteca.com/aztecadeportes", "free", r"azteca\s*deportes"), ("Las Estrellas", "https://www.lasestrellas.tv/", "free", r"las\s*estrellas"), ("Canal 9 MX", "https://www.canal9.mx/", "free", r"canal\s*9|nu9ve"), ("Imagen TV", "https://www.imagentv.com/en-vivo", "free", r"imagen"), ("ViX", "https://vix.com/", "free", r"^vix$|\bvix\s*(?:gratis|free)\b")]),
    "ar": ("Argentina", [("Telefe", "https://mitelefe.com/vivo/", "free", r"telefe"), ("TV Pública AR", "https://www.tvpublica.com.ar/vivo/", "free", r"tv\s*p[úu]blica"), ("El Trece", "https://www.eltrecetv.com.ar/vivo/", "free", r"el\s*trece|eltrece"), ("América TV AR", "https://www.americatv.com.ar/vivo", "free", r"am[ée]rica\s*tv"), ("El Nueve AR", "https://www.elnueve.com.ar/en-vivo", "free", r"el\s*nueve|canal\s*9")]),
    "co": ("Colombia", [("Caracol Play", "https://play.caracoltv.com/", "free", r"caracol\s*play"), ("Caracol TV", "https://www.caracoltv.com/senal-vivo", "free", r"caracol"), ("Canal RCN", "https://www.canalrcn.com/senal-en-vivo", "free", r"\brcn\b"), ("Señal Colombia", "https://www.senalcolombia.tv/senal-en-vivo", "free", r"se[ñn]al\s*colombia")]),
    "cl": ("Cile", [("Chilevisión", "https://www.chilevision.cl/senal-online", "free", r"chilevisi[óo]n|chv"), ("TVN Chile", "https://www.tvn.cl/en-vivo", "free", r"\btvn\b"), ("Canal 13 CL", "https://www.13.cl/en-vivo", "free", r"canal\s*13")]),
    "pe": ("Perù", [("América TV PE", "https://tvgo.americatv.com.pe/", "free", r"am[ée]rica"), ("Latina PE", "https://www.latina.pe/tvenvivo", "free", r"latina")]),
    "ec": ("Ecuador", [("Ecuavisa", "https://www.ecuavisa.com/envivo", "free", r"ecuavisa"), ("Teleamazonas", "https://www.teleamazonas.com/envivo/", "free", r"teleamazonas"), ("TC Televisión", "https://www.tctelevision.com/en-vivo/", "free", r"tc\s*televisi[óo]n")]),
    "uy": ("Uruguay", [("Canal 4 UY", "https://www.canal4.com.uy/en-vivo", "free", r"canal\s*4"), ("Canal 10 UY", "https://www.canal10.com.uy/", "free", r"canal\s*10"), ("Teledoce", "https://www.teledoce.com/en-vivo/", "free", r"teledoce"), ("TV Ciudad", "https://www.tvciudad.uy/envivo/", "free", r"tv\s*ciudad")]),
    "cr": ("Costa Rica", [("Teletica 7", "https://www.teletica.com/en-vivo", "free", r"teletica|canal\s*7"), ("Repretel 6", "https://www.repretel.com/en-vivo/", "free", r"repretel\s*6")]),
    "do": ("Rep. Dominicana", [("Color Visión", "https://colorvision.com.do/en-vivo/", "free", r"color\s*visi[óo]n"), ("Telesistema 11", "https://telesistema11.com.do/", "free", r"telesistema")]),
    "sv": ("El Salvador", [("TCS GO", "https://www.tcsgo.com/", "free", r"tcs\s*go|tcs\s*ahora"), ("Canal 4 SV", "https://www.tcsgo.com/", "free", r"canal\s*4"), ("Canal 2 SV", "https://www.tcsgo.com/", "free", r"canal\s*2"), ("Canal 6 SV", "https://www.tcsgo.com/", "free", r"canal\s*6")]),
    "za": ("Sudafrica", [("SABC Sport", "https://www.sabcsport.com/", "free", r"sabc\s*sport"), ("SABC 1", "https://www.sabcplus.com/", "free", r"sabc\s*1"), ("SABC 2", "https://www.sabcplus.com/", "free", r"sabc\s*2"), ("SABC 3", "https://www.sabcplus.com/", "free", r"sabc\s*3"), ("SportyTV", "https://tvguide.etv.co.za/guide/SportyTV%20SA", "free", r"sporty\s*tv")]),
    "ma": ("Marocco", [("Arryadia", "https://arryadia.snrt.ma/", "free", r"arryadia|arriyadia")]),
    "dz": ("Algeria", [("TV6 DZ", "https://www.entv.dz/", "free", r"\btv6\b|entv\s*6"), ("ENTV", "https://www.entv.dz/", "free", r"entv|programme\s+national")]),
    "tn": ("Tunisia", [("Watania Sports", "https://www.watania1.tn/", "free", r"wataniy?a\s*sports?"), ("Watania 1", "https://www.watania1.tn/", "free", r"wataniy?a\s*1"), ("Watania 2", "https://www.watania2.tn/", "free", r"wataniy?a\s*2")]),
    "ng": ("Nigeria", [("AfroSport TV", "https://afrosport.tv/", "free", r"afrosport"), ("SportyTV", "https://www.sportytv.com/", "free", r"sporty\s*tv"), ("NTA Sports 24", "https://nta.ng/", "free", r"nta\s*sports")]),
    "gh": ("Ghana", [("GTV Sports+", "https://www.gbcghanaonline.com/", "free", r"gtv\s*sports"), ("GTV GH", "https://www.gbcghanaonline.com/", "free", r"^gtv\b"), ("TV3 Ghana", "https://3news.com/", "free", r"tv3")]),
    "ke": ("Kenya", [("KBC Channel 1", "https://www.kbc.co.ke/", "free", r"\bkbc\b")]),
    "sn": ("Senegal", [("RTS 1 SN", "https://www.rts.sn/", "free", r"rts\s*1"), ("RTS 2 SN", "https://www.rts.sn/", "free", r"rts\s*2")]),
    "eg": ("Egitto", [("ON Sport 1", "https://www.youtube.com/@OnTimeSports", "free", r"on\s*(?:time\s*)?sports?\s*1|^on\s*sport$"), ("ON Sport 2", "https://www.youtube.com/@OnTimeSports", "free", r"on\s*(?:time\s*)?sports?\s*2")]),
    "sa": ("Arabia Saudita", [("MBC Action", "https://www.mbc.net/", "free", r"mbc\s*action"), ("MBC 1", "https://www.mbc.net/", "free", r"mbc\s*1\b"), *[(f"KSA Sport {i}", "https://www.google.com/search?q=KSA+Sports+live", "free", rf"ksa\s*sports?\s*{i}\b") for i in range(1, 5)], *[(f"Thmanyah {i}", "https://thmanyah.com/", "free", rf"thmanyah\s*{i}\b") for i in range(1, 9)]]),
    "ae": ("Emirati Arabi", [("AD Sports 1", "https://adsports.ae/", "free", r"(?:ad|abu\s*dhabi)\s*sports?\s*1"), ("AD Sports 2", "https://adsports.ae/", "free", r"(?:ad|abu\s*dhabi)\s*sports?\s*2"), ("Dubai Sports 1", "https://www.awaan.ae/", "free", r"dubai\s*sports?\s*1?"), ("Dubai Sports 2", "https://www.awaan.ae/", "free", r"dubai\s*sports?\s*2"), ("Dubai Sports 3", "https://www.awaan.ae/", "free", r"dubai\s*sports?\s*3"), ("Sharjah Sports", "https://maraya.sba.net.ae/", "free", r"sharjah\s*sports")]),
    "qa": ("Qatar", [("Alkass One", "https://shoof.alkass.net/", "free", r"alkass\s*(?:one|1)|al\s*kass\s*1"), ("Alkass Two", "https://shoof.alkass.net/", "free", r"alkass\s*(?:two|2)|al\s*kass\s*2"), ("beIN Sports News", "https://www.beinsports.com/en-mena/", "free", r"bein\s*sports?\s*news")]),
}


def _scrape_livesoccertv_channel(url, ch_name, paese, ch_link, by_pair_fx, tipo="free"):
    out = []
    if is_channel_blocked(ch_name, paese):
        return out
    r_ls = _safe_get_wm(url, src=f"LSTV/{ch_name}", headers={"Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}, timeout=12)
    if r_ls is None:
        return out
    try:
        mesi_it_en = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12, **MESI_MONDO}
        cur_date = NOW.astimezone(ET_TZ).date()
        for tr in BeautifulSoup(r_ls.text, "html.parser").find_all("tr"):
            row_txt = re.sub(r"\s+", " ", tr.get_text(" ", strip=True)).strip()
            md = re.search(r"\b(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre|january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2})\b", row_txt.lower()) or re.search(r"\b(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\b", row_txt.lower())
            if md and len(row_txt) < 50:
                g1, g2 = md.group(1), md.group(2)
                m_num, d_num = (mesi_it_en[g1], int(g2)) if g1 in mesi_it_en else (mesi_it_en[g2], int(g1))
                try:
                    cur_date = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, d_num).date()
                except Exception:
                    pass
                continue
            dt_it = None
            ts_el = tr.find(attrs={"dv": True}) or tr.find(class_=re.compile(r"\bts\b"))
            if ts_el:
                raw_ts = (ts_el.get("dv") or ts_el.get("data-timestamp") or ts_el.get("data-ts") or "").strip()
                if raw_ts.isdigit():
                    ts_val = int(raw_ts)
                    if ts_val > 10_000_000_000:
                        ts_val //= 1000
                    if 1_700_000_000 < ts_val < 2_500_000_000:
                        dt_it = datetime.fromtimestamp(ts_val, tz=timezone.utc).astimezone(ROME_TZ)
            if not dt_it:
                mt = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", row_txt.lower())
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3):
                    if mt.group(3) == "pm" and hh != 12:
                        hh += 12
                    elif mt.group(3) == "am" and hh == 12:
                        hh = 0
                dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
            ev_cand = next((re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip() for a in tr.find_all("a") if re.search(r"\s+(?:vs\.?|[-–—])\s+", re.sub(r"\s+", " ", a.get_text(" ", strip=True)), re.I)), row_txt)
            ev_cand = _clean_wm_title(ev_cand)
            if _HARD_REPLAY_WM_RE.search(ev_cand) or _REMOVED_LEAGUES_WM_RE.search(f"{row_txt} {ev_cand}") or _UAE_PRO_LEAGUE_WM_RE.search(f"{row_txt} {ev_cand}"):
                continue
            pair = extract_team_pair_py(ev_cand)
            if not pair or classifica_sport(f"calcio {ev_cand}", f"calcio {ev_cand}", True, paese=paese, canale=ch_name) != "Calcio":
                continue
            if pair in by_pair_fx:
                cand_real = [fx["dt"] for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_it).total_seconds()) <= 36000]
                if cand_real:
                    dt_it = min(cand_real, key=lambda d: abs((d - dt_it).total_seconds()))
            if MIN_DT <= dt_it <= MAX_DT:
                comp, ev_clean = arricchisci_epg(ev_cand, "", "", "", "Calcio", paese, dt=dt_it)
                ev_clean = _clean_wm_title(ev_clean)
                if ev_clean:
                    out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": ch_link, "tipo": tipo, "_live": True, "_raw": ev_cand})
    except Exception as e:
        _log_wm(f"LSTV/{ch_name}", url, f"parse {type(e).__name__}: {e}")
    return out


def scarica_fotmob_multi_e_livesoccertv(real_fixtures=None):
    import threading
    risultati = []
    print("🌍 Controllo FotMob Multi-Paese (ordinati per priorità) & LiveSoccerTV...")
    stop_429 = threading.Event()
    fm_errors = {}

    PRIORITY_CC = [
        "it", "de", "fr", "gb", "es", "pt", "pl", "tr", "gr", "ro",
        "rs", "hr", "ba", "al", "us", "ca", "sa", "ae", "qa", "eg",
        "br", "mx", "ar", "bg", "nl", "be", "ch", "at", "cz", "hu",
        "se", "no", "dk", "fi", "ie", "sk", "si", "ua", "mt", "az",
        "za", "ma", "dz", "tn", "in", "cn", "au", "nz",
    ]
    ordered_ccs = [cc for cc in PRIORITY_CC if cc in FOTMOB_COUNTRY_SPECS] + [cc for cc in FOTMOB_COUNTRY_SPECS if cc not in PRIORITY_CC]

    def fetch_fotmob_url(cc, url):
        if stop_429.is_set():
            return []
        paese, tv_specs = FOTMOB_COUNTRY_SPECS[cc]
        local = []
        try:
            try:
                r = http_get(url, headers={"Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}, timeout=10, impersonate=True, retry_on_403=False)
            except TypeError:
                r = http_get(url, headers={"Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}, timeout=10, impersonate=True)
            if r.status_code == 429:
                fm_errors[cc] = "HTTP 429"
                stop_429.set()
                _log_wm("FotMob", url, "rate-limit 429: stop richieste extra")
                return local
            if r.status_code != 200 or _is_cf_wm(r.text):
                fm_errors[cc] = f"HTTP {r.status_code}"
                return local
            nd = BeautifulSoup(r.text, "html.parser").find("script", id="__NEXT_DATA__")
            if not nd or not nd.string:
                fm_errors[cc] = "no __NEXT_DATA__"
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
                    if re.search(CALCIO_FEMMINILE_REGEX, comp_name, re.I) and not re.search(CALCIO_FEMMINILE_TOP_RE, comp_name, re.I):
                        continue
                    for mt in (lg.get("matches") or []):
                        h_name = _clean_wm_title((mt.get("home") or {}).get("name") or "")
                        a_name = _clean_wm_title((mt.get("away") or {}).get("name") or "")
                        utc_s = (mt.get("utcTime") or "").strip()
                        if not h_name or not a_name or not utc_s:
                            continue
                        try:
                            dt_it = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        except Exception:
                            continue
                        if not (MIN_DT <= dt_it <= MAX_DT):
                            continue
                        ev_title = _clean_wm_title(f"{h_name} - {a_name}")
                        if _HARD_REPLAY_WM_RE.search(f"{comp_name} {ev_title}") or _REMOVED_LEAGUES_WM_RE.search(f"{comp_name} {ev_title}") or _UAE_PRO_LEAGUE_WM_RE.search(f"{comp_name} {ev_title}"):
                            continue
                        if classifica_sport(f"calcio {comp_name} {ev_title}", f"calcio {comp_name} {ev_title}", True, paese=paese) != "Calcio":
                            continue
                        raw_chans = [it if isinstance(it, str) else (it.get("name") or it.get("channelName") or it.get("title") or "") for ck in ("channels", "tv", "tvs", "tvChannels", "tvListings", "broadcasters") if isinstance(mt.get(ck), list) for it in mt.get(ck)]
                        comp, ev_clean = arricchisci_epg(ev_title, comp_name, "", "", "Calcio", paese, dt=dt_it)
                        ev_clean = _clean_wm_title(ev_clean)
                        seen_ch, pay_added = set(), 0
                        max_pay = 14 if cc == "hr" else 5
                        for ch_raw in raw_chans:
                            ch_low = ch_raw.strip().lower()
                            for spec in tv_specs:
                                cname, clink, ctipo, pat = spec[:4]
                                paese_eff = spec[4] if len(spec) > 4 else paese
                                if cname not in seen_ch and re.search(pat, ch_low) and not is_channel_blocked(cname, paese_eff):
                                    if cname == "Prime Video UK" and re.search(r"\b(?:ligue\s*1|bundesliga|ppv)\b", f"{comp_name} {ev_title}".lower()):
                                        break
                                    if cname == "GE TV (YouTube)" and not _getv_allowed_wm(f"{comp_name} {ev_title}"):
                                        break
                                    if cc in ("hr", "rs", "ba", "gr") and ctipo == "pay" and pay_added >= max_pay:
                                        break
                                    seen_ch.add(cname)
                                    if ctipo == "pay":
                                        pay_added += 1
                                    local.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": paese_eff, "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": f"{comp_name} {ev_title}"})
                                    break
        except Exception as e:
            fm_errors[cc] = type(e).__name__
        return local

    tasks = [(cc, f"https://www.fotmob.com/it/tv-guide/{cc}") for cc in ordered_ccs] + [("us", "https://www.fotmob.com/it/tv-guide/us/cbs-sports-golazo")]
    fm_stats = {}
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(fetch_fotmob_url, cc, u): cc for cc, u in tasks}
    done, not_done = concurrent.futures.wait(futs, timeout=120)
    for fut in done:
        try:
            cc, loc = futs[fut], fut.result()
            if loc:
                fm_stats[cc] = fm_stats.get(cc, 0) + len(loc)
                risultati.extend(loc)
        except Exception:
            pass
    if fm_errors:
        print(f"⚠️ Errori FotMob ({len(fm_errors)}): {', '.join(f'{k}:{v}' for k, v in list(sorted(fm_errors.items()))[:15])}")
    if not_done:
        print(f"⚠️ Timeout FotMob Multi ({len(not_done)}): {', '.join(sorted({futs[f] for f in not_done}))}")
    ex.shutdown(wait=False, cancel_futures=True)

    by_pair_fx = {}
    for fx in (real_fixtures or []):
        if fx["sport"] == "Calcio":
            for pk in fx["keys_list"]:
                by_pair_fx.setdefault(pk, []).append(fx)
    ls_targets = [
        ("https://www.livesoccertv.com/it/channels/telemundo-deportes-ahora/", "Telemundo Deportes Ahora", "USA", "https://www.telemundo.com/deportes", "free"),
        ("https://www.livesoccertv.com/it/channels/tubi-mexico/", "Tubi MX", "Messico", "https://tubitv.com/live", "free"),
        ("https://www.livesoccertv.com/it/channels/vix/", "ViX", "Messico", "https://vix.com/", "free"),
        ("https://www.livesoccertv.com/it/channels/como-tv/", "Como TV", "Italia", "https://tv.comofootball.com/", "pay"),
        ("https://www.livesoccertv.com/it/channels/zee5/", "ZEE5", "India", "https://www.zee5.com/sports", "free"),
        ("https://www.livesoccertv.com/it/channels/tabii/", "tabii", "Turchia", "https://www.tabii.com/", "free"),
        ("https://www.livesoccertv.com/it/channels/cbc-gem/", "CBC Gem", "Canada", "https://gem.cbc.ca/live", "free"),
        ("https://www.livesoccertv.com/it/channels/mbc-action/", "MBC Action", "Arabia Saudita", "https://www.mbc.net/", "free"),
        ("https://www.livesoccertv.com/it/channels/persiana-sports/", "Persiana Sports", "Iran", "https://www.persianagroup.tv/", "free"),
        ("https://www.livesoccertv.com/it/channels/rts-1-senegal/", "RTS 1 SN", "Senegal", "https://www.rts.sn/", "free"),
        ("https://www.livesoccertv.com/it/channels/tvri-sport/", "TVRI Sport", "Indonesia", "https://klik.tvri.go.id/", "free"),
        ("https://www.livesoccertv.com/it/channels/max-sport-1/", "MAX Sport 1", "Bulgaria", "https://www.a1.bg/max-sport", "pay"),
        ("https://www.livesoccertv.com/it/channels/max-sport-2/", "MAX Sport 2", "Bulgaria", "https://www.a1.bg/max-sport", "pay"),
    ]
    ls_count = 0
    ex_ls = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    done_ls, _ = concurrent.futures.wait([ex_ls.submit(_scrape_livesoccertv_channel, u, cn, cp, cl, by_pair_fx, ct) for u, cn, cp, cl, ct in ls_targets], timeout=35)
    for fut in done_ls:
        try:
            res_ls = fut.result()
            ls_count += len(res_ls)
            risultati.extend(res_ls)
        except Exception:
            pass
    ex_ls.shutdown(wait=False, cancel_futures=True)
    print(f"✅ FotMob Multi ({len(fm_stats)} paesi) + LiveSoccerTV (+{ls_count}): {len(risultati)} eventi")
    return risultati


def scarica_footyassist_backup(real_fixtures=None):
    return []


def _scarica_telemundo_deportes_direct(real_fixtures=None):
    out, seen = [], set()
    all_fx = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("sport") == "Calcio" and fx.get("t1") and fx.get("t2")]
    texts = []
    for u in ("https://www.telemundo.com/deportes", "https://nbcuniversalnewsgroup.com/telemundo/", "https://nbcuniversalnewsgroup.com/telemundo/feed/"):
        r = _safe_get_wm(u, src="Telemundo", headers={"Accept-Language": "es-US,es;q=0.9,en;q=0.8"}, timeout=10)
        if r is None:
            continue
        try:
            if "<item>" in r.text:
                for it in BeautifulSoup(r.content, "xml").find_all("item")[:10]:
                    t_el, d_el = it.find("title"), it.find("description")
                    texts.append(f"{html_lib.unescape(t_el.get_text() if t_el else '')} {html_lib.unescape(d_el.get_text() if d_el else '')}")
            else:
                texts.append(BeautifulSoup(r.text, "html.parser").get_text("\n")[:15000])
        except Exception as e:
            _log_wm("Telemundo", u, f"parse {type(e).__name__}: {e}")
    q_tm = quote_plus('"Telemundo Deportes Ahora" when:5d')
    rg = _safe_get_wm(f"https://news.google.com/rss/search?q={q_tm}&hl=en-US&gl=US&ceid=US:en", src="Telemundo-RSS", headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=10, impersonate=False)
    if rg is not None and "<item>" in rg.text:
        try:
            for it in BeautifulSoup(rg.content, "xml").find_all("item")[:10]:
                t_el, d_el = it.find("title"), it.find("description")
                texts.append(f"{html_lib.unescape(t_el.get_text() if t_el else '')} {html_lib.unescape(d_el.get_text() if d_el else '')}")
        except Exception as e:
            _log_wm("Telemundo-RSS", "", f"parse {type(e).__name__}: {e}")
    for txt in texts:
        for chunk in re.split(r"[\n.!]+", txt):
            if "telemundo deportes ahora" not in chunk.lower():
                continue
            c_norm, c_words = norm_team_py(chunk), {norm_team_py(w) for w in re.findall(r"[A-Za-zÀ-ÿ0-9]{2,}", chunk)}
            for fx in all_fx:
                k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
                if k1 and k2 and k1 != k2 and (k1 in c_norm if len(k1) >= 4 else k1 in c_words) and (k2 in c_norm if len(k2) >= 4 else k2 in c_words):
                    ev_tit = f"{fx['t1']} - {fx['t2']}"
                    k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_tit.lower())
                    if k not in seen:
                        seen.add(k)
                        out.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": fx.get("comp") or "Calcio", "evento": ev_tit, "paese": "USA", "canale": "Telemundo Deportes Ahora", "link": "https://www.telemundo.com/deportes", "tipo": "free", "_live": True, "_raw": chunk[:200]})
    return out


def scarica_worldsoccertalk_usa(real_fixtures=None):
    risultati, seen = [], set()
    print("🇺🇸 Controllo WorldSoccerTalk & Telemundo Deportes Ahora (USA Nazionali)...")
    by_pair_fx = {}
    for fx in (real_fixtures or []):
        if fx["sport"] == "Calcio":
            for pk in fx["keys_list"]:
                by_pair_fx.setdefault(pk, []).append(fx)
    us_specs = [
        ("Yahoo Sports Network", "https://www.yahoosports.tv/", "free", r"\byahoo\s*sports\b"),
        ("FanDuel TV Extra", "https://www.fanduel.com/watch", "free", r"\bfanduel\s*tv\s*extra\b"),
        ("CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free", r"\bgolazo\b"),
        ("beIN SPORTS XTRA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free", r"\bbein\s+sports\s+xtra\b"),
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"\bfifa\s*\+"),
        ("Telemundo Deportes Ahora", "https://www.telemundo.com/deportes", "free", r"\btelemundo\s+deportes\s+ahora\b"),
        ("Fubo Sports Network", "https://www.fubosportsnetwork.com/", "free", r"\bfubo\s*sports?\s*network\b"),
        ("Roku Sports Channel", "https://therokuchannel.roku.com/", "free", r"\broku\s+sports\b"),
        ("Stadium", "https://watchstadium.com/", "free", r"\bwatch\s+stadium\b|\bstadium\b"),
        ("Pluto TV Sports", "https://pluto.tv/", "free", r"\bpluto\s+tv\b"),
        ("ViX", "https://vix.com/", "free", r"\bvix\s*(?:free|gratis)\b"),
        ("The CW", "https://www.cwtv.com/", "free", r"\bthe\s+cw\b"),
        ("FOX", "https://www.foxsports.com/", "free", r"\bfox\b(?!\s+(?:deportes|sports|soccer|business|news))"),
        ("CBS", "https://www.cbssports.com/", "free", r"\bcbs\b(?!\s+sports)"),
        ("NBC", "https://www.nbcsports.com/", "free", r"\bnbc\b(?!\s+(?:universo|sports\s+now))"),
        ("ABC", "https://abc.com/", "free", r"\babc\b"),
        ("USA Network", "https://www.usanetwork.com/", "pay", r"\busa\s+network\b"),
        ("CBS Sports Network", "https://www.cbssports.com/cbssn/", "pay", r"\bcbs\s+sports\s+network\b|\bcbssn\b"),
        ("Peacock", "https://www.peacocktv.com/sports", "pay", r"\bpeacock\b"),
        ("TNT", "https://www.tntdrama.com/", "pay", r"\btnt\b(?!\s+sports)"),
        ("truTV", "https://www.trutv.com/", "pay", r"\btrutv\b"),
        ("Telemundo", "https://www.telemundo.com/deportes", "pay", r"\btelemundo\b(?!\s+deportes\s+ahora)"),
        ("Universo", "https://www.nbcuniverso.com/", "pay", r"\buniverso\b"),
        ("Univision", "https://www.univision.com/", "pay", r"\bunivision\b"),
        ("UniMás", "https://www.unimas.com/", "pay", r"\bunim[áa]s\b"),
        ("Apple TV", "https://tv.apple.com/", "pay", r"\bapple\s+tv\b|\bmls\s+season\s+pass\b"),
        ("ESPN Deportes", "https://www.espn.com/watch/", "pay", r"\bespn\s+deportes\b"),
        ("ESPN", "https://www.espn.com/watch/", "pay", r"\bespn\b(?![+\s]*(?:2|deportes))"),
        ("ESPN2", "https://www.espn.com/watch/", "pay", r"\bespn\s*2\b"),
        ("FOX Deportes", "https://www.foxdeportes.com/", "pay", r"\bfox\s+deportes\b"),
        ("FS1", "https://www.foxsports.com/", "pay", r"\bfs1\b|\bfox\s+sports\s+1\b"),
        ("FS2", "https://www.foxsports.com/", "pay", r"\bfs2\b|\bfox\s+sports\s+2\b"),
    ]
    r = _safe_get_wm("https://worldsoccertalk.com/wp-json/wp/v2/posts?per_page=10&orderby=date&order=desc", src="WST", timeout=12)
    if r is not None and r.text.strip().startswith("["):
        try:
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True)
                content = BeautifulSoup(p.get("content", {}).get("rendered", ""), "html.parser").get_text("\n")
                pair = extract_team_pair_py(tit)
                fx_list = [fx for fx in by_pair_fx.get(pair, []) if MIN_DT <= fx["dt"] <= MAX_DT] if pair else []
                if not fx_list or classifica_sport(tit, f"{tit} {content[:500]}", True, paese="USA") != "Calcio":
                    continue
                fx0, low_c = fx_list[0], content[:1500].lower()
                for cname, clink, ctipo, pat in us_specs:
                    if re.search(pat, low_c) and not is_channel_blocked(cname, "USA"):
                        k = (fx0["dt"].strftime("%Y-%m-%d"), fx0["dt"].strftime("%H:%M"), cname, f"{fx0['t1']} - {fx0['t2']}".lower())
                        if k not in seen:
                            seen.add(k)
                            risultati.append({"data": fx0["dt"].strftime("%Y-%m-%d"), "ora": fx0["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": fx0["comp"] or "Calcio", "evento": f"{fx0['t1']} - {fx0['t2']}", "paese": "USA", "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": tit})
        except Exception as e:
            _log_wm("WST", "", f"parse {type(e).__name__}: {e}")
    for t_ev in _scarica_telemundo_deportes_direct(real_fixtures):
        k = (t_ev["data"], t_ev["ora"], t_ev["canale"], t_ev["evento"].lower())
        if k not in seen:
            seen.add(k)
            risultati.append(t_ev)
    print(f"✅ WorldSoccerTalk + Telemundo Deportes Ahora USA: {len(risultati)} eventi")
    return risultati


def scarica_sudafrica_free(real_fixtures=None):
    risultati, seen, now_za = [], set(), NOW.astimezone(ZA_TZ)
    print("🇿🇦 Controllo Sudafrica Free (SportyTV SA + SABC Sport via tvguide.etv.co.za)...")
    for url, ch_name, so in (
        ("https://tvguide.etv.co.za/guide/SportyTV%20SA", "SportyTV", True),
        ("https://tvguide.etv.co.za/guide/SABC%20Sport%20HD", "SABC Sport", True),
        ("https://tvguide.etv.co.za/guide/SABC%201", "SABC 1", False),
        ("https://tvguide.etv.co.za/guide/SABC%202%20HD", "SABC 2", False),
        ("https://tvguide.etv.co.za/guide/SABC%203%20HD", "SABC 3", False),
    ):
        r = _safe_get_wm(url, src=f"ZA/{ch_name}", timeout=10)
        if r is None:
            continue
        try:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_d, prev_hh, rollover = now_za.date(), None, 0
            for i, ln in enumerate(lines):
                md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", ln.lower())
                if md and len(ln) < 35:
                    m_n = MESI_MONDO[md.group(2)]
                    try:
                        cur_d = datetime(now_za.year + (1 if now_za.month == 12 and m_n == 1 else 0), m_n, int(md.group(1))).date()
                        prev_hh, rollover = None, 0
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})(?:\s*[-–]\s*\d{1,2}:\d{2})?\s*(.*)$", ln)
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                    rollover += 1
                prev_hh = hh
                body = _clean_wm_title(mt.group(3) or (lines[i + 1] if i + 1 < len(lines) else ""))
                blk = f"{body} {lines[i + 1] if i + 1 < len(lines) else ''}".strip()
                if len(body) < 4 or _HARD_REPLAY_WM_RE.search(blk) or re.search(REPLAY_REGEX, blk.lower()) or re.search(MAGAZINE_ALWAYS_REGEX, blk.lower()):
                    continue
                has_lv = bool(re.search(LIVE_WORDS_REGEX, blk.lower()))
                if not has_lv and extract_team_pair_py(blk) is None:
                    continue
                sport = classifica_sport(body, blk, so, paese="Sudafrica", canale=ch_name)
                if sport and sport != "Match Sconosciuto" and not (sport == "Boxe" and (not has_lv or BOXE_EXCL_RE.search(blk))):
                    d_ev = cur_d + timedelta(days=rollover)
                    dt_it = datetime(d_ev.year, d_ev.month, d_ev.day, hh, mm, tzinfo=ZA_TZ).astimezone(ROME_TZ)
                    if _is_indycar_offseason_wm(dt_it, blk):
                        continue
                    if sport in _WINTER_SPORTS_WM and not _winter_wm_live_ok(dt_it, blk, sport):
                        continue
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(body, "", blk, "", sport, "Sudafrica", dt=dt_it)
                        ev_clean = _clean_wm_title(ev_clean)
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ch_name, ev_clean.lower())
                        if ev_clean and k not in seen:
                            seen.add(k)
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Sudafrica", "canale": ch_name, "link": url, "tipo": "free", "_live": has_lv, "_raw": blk})
        except Exception as e:
            _log_wm(f"ZA/{ch_name}", url, f"parse {type(e).__name__}: {e}")
    print(f"✅ Sudafrica Free (SportyTV + SABC): {len(risultati)} eventi")
    return risultati


def scarica_centroamerica_free(real_fixtures=None):
    risultati, seen = [], set()
    print("🇸🇻🇬🇹 Controllo Centroamerica Free (El Salvador TCS + Guatemala TV Azteca)...")
    by_pair = {}
    for fx in (real_fixtures or []):
        for pk in fx.get("keys_list", []):
            by_pair.setdefault(pk, []).append(fx)
    now_ca = NOW.astimezone(GUATEMALA_TZ)

    for url, ch_name, paese, lk in (
        ("https://www.gatotv.com/canal/2_de_el_salvador", "Canal 2 SV", "El Salvador", "https://www.tcsgo.com/"),
        ("https://www.gatotv.com/canal/4_de_el_salvador", "Canal 4 SV", "El Salvador", "https://www.tcsgo.com/"),
        ("https://www.gatotv.com/canal/6_de_el_salvador", "Canal 6 SV", "El Salvador", "https://www.tcsgo.com/"),
        ("https://tcsahora.com/programacion-tv", "TCS GO", "El Salvador", "https://www.tcsgo.com/"),
        ("https://tvaztecaguate.com/", "TV Azteca Guate", "Guatemala", "https://tvaztecaguate.com/"),
    ):
        r = _safe_get_wm(url, src=f"CA/{ch_name}", timeout=10)
        if r is None:
            continue
        try:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                mt = re.match(r"^(\d{1,2}):(\d{2})\s*(am|pm)?\b(.*)$", ln.lower())
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3) == "pm" and hh != 12:
                    hh += 12
                elif mt.group(3) == "am" and hh == 12:
                    hh = 0
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                blk = " ".join([mt.group(4).strip()] + lines[i + 1:min(len(lines), i + 4)]).strip()
                low_b = blk.lower()
                if len(blk) < 6 or _HARD_REPLAY_WM_RE.search(low_b) or re.search(REPLAY_REGEX, low_b) or re.search(CENTROAMERICA_CALCIO_REGEX, low_b):
                    continue
                if not re.search(r"\b(?:copa\s+del\s+rey|champions|europa\s+league|world\s+cup|mundial|laliga|serie\s+a|premier|nba|nfl|libertadores|f1|motogp|indycar|boxe|ufc|futsal|olimp)\b", low_b):
                    continue
                sport = classifica_sport(blk, blk, False, paese=paese, canale=ch_name)
                if not sport or sport == "Match Sconosciuto" or (sport == "Boxe" and BOXE_EXCL_RE.search(blk)):
                    continue
                dt_it = datetime(now_ca.year, now_ca.month, now_ca.day, hh, mm, tzinfo=GUATEMALA_TZ).astimezone(ROME_TZ)
                if _is_indycar_offseason_wm(dt_it, blk):
                    continue
                pair = extract_team_pair_py(blk)
                if pair and pair in by_pair:
                    cands = [fx for fx in by_pair[pair] if abs((fx["dt"] - dt_it).total_seconds()) <= 43200]
                    if cands:
                        dt_it = cands[0]["dt"]
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(blk, "", blk, "", sport, paese, dt=dt_it)
                    ev_clean = _clean_wm_title(ev_clean)
                    ch_eff = "a más Guate" if ("guate" in url and re.search(r"a\s*m[áa]s", low_b)) else ch_name
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ch_eff, ev_clean.lower())
                    if ev_clean and k not in seen:
                        seen.add(k)
                        risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_eff, "link": lk, "tipo": "free", "_live": True, "_raw": blk})
        except Exception as e:
            _log_wm(f"CA/{ch_name}", url, f"parse {type(e).__name__}: {e}")
    print(f"✅ Centroamerica Free (SV/GT): {len(risultati)} eventi")
    return risultati


def _parse_yt_start_time(txt):
    low = (txt or "").lower()
    m_full = re.search(r"([a-z]{3,9}\s+\d{1,2},\s+202\d,?\s+\d{1,2}:\d{2}(?:\s*(?:am|pm))?)", low)
    if m_full:
        s_f = m_full.group(1).replace(",", "")
        for fmt in ("%b %d %Y %I:%M %p", "%B %d %Y %I:%M %p", "%b %d %Y %H:%M", "%B %d %Y %H:%M"):
            try:
                return datetime.strptime(s_f, fmt).replace(tzinfo=timezone.utc).astimezone(ROME_TZ)
            except Exception:
                pass
    m_num = re.search(r"(\d{1,2}/\d{1,2}/\d{2,4}),?\s+(\d{1,2}:\d{2}(?:\s*(?:am|pm))?)", low)
    if m_num:
        s_n = f"{m_num.group(1)} {m_num.group(2)}"
        for fmt in ("%m/%d/%y %I:%M %p", "%m/%d/%Y %I:%M %p", "%m/%d/%y %H:%M", "%m/%d/%Y %H:%M", "%d/%m/%y %H:%M", "%d/%m/%Y %H:%M"):
            try:
                return datetime.strptime(s_n, fmt).replace(tzinfo=timezone.utc).astimezone(ROME_TZ)
            except Exception:
                pass
    m_rel = re.search(r"in\s+(\d+)\s+(minute|minutes|hour|hours|day|days)", low)
    if m_rel:
        val, unit = int(m_rel.group(1)), m_rel.group(2)
        return (datetime.now(timezone.utc) + (timedelta(minutes=val) if "min" in unit else (timedelta(hours=val) if "hour" in unit else timedelta(days=val)))).astimezone(ROME_TZ)
    return None


def _extract_yt_initial_json(html_text, marker_names):
    for m_name in marker_names:
        pos = 0
        while True:
            idx = html_text.find(m_name, pos)
            if idx == -1:
                break
            brace = html_text.find("{", idx)
            if brace == -1:
                break
            try:
                obj, _ = json.JSONDecoder().raw_decode(html_text, brace)
                # Salta stub vuoti {} — cerca quello con contenuti veri!
                if isinstance(obj, dict) and ("contents" in obj or "videoDetails" in obj or "microformat" in obj):
                    return obj
            except Exception:
                pass
            pos = idx + len(m_name)
    return None


def scarica_youtube_streams():
    risultati = []
    yt_channels = [
        ("LVF - Serie A (YouTube)", "Italia YouTube", "legavolleyfemminile", "https://www.youtube.com/@legavolleyfemminile", True, "Pallavolo"),
        ("Sportsnet (YouTube)", "Canada YouTube", "Sportsnet", "https://www.youtube.com/@Sportsnet", True, "Hockey su ghiaccio"),
        ("FIS TV (YouTube)", "YouTube", "skiandsnowboardworldcup", "https://www.youtube.com/@skiandsnowboardworldcup", True, ""),
        ("IBSF (YouTube)", "YouTube", "IBSFsliding", "https://www.youtube.com/@IBSFsliding", True, "Bob & Skeleton"),
        ("IBU Biathlon (YouTube)", "YouTube", "biathlonworld", "https://www.youtube.com/@biathlonworld", True, "Biathlon & Fondo"),
        ("Skating ISU (YouTube)", "YouTube", "SkatingISU", "https://www.youtube.com/@SkatingISU", True, "Pattinaggio"),
        ("ISSF (YouTube)", "YouTube", "issfchannel", "https://www.youtube.com/@issfchannel", True, "Tiro a Segno"),
        ("FIL Luge (YouTube)", "YouTube", "FILuge", "https://www.youtube.com/@FILuge", True, "Slittino"),
        ("FIE Fencing (YouTube)", "YouTube", "FIEvideo", "https://www.youtube.com/@FIEvideo", True, "Scherma"),
        ("Power Volleyball (YouTube)", "YouTube", "PowerVolleyball", "https://www.youtube.com/@PowerVolleyball", True, "Pallavolo"),
        ("European Volleyball (YouTube)", "Europa", "CEVolleyball", "https://www.youtube.com/@CEVolleyball", True, "Pallavolo"),
        ("Suspilne Sport (YouTube)", "Ucraina", "suspilnesport", "https://www.youtube.com/@suspilnesport", True, ""),
        ("TRT Spor (YouTube)", "Turchia", "trtspor", "https://www.youtube.com/@trtspor", True, ""),
        ("FIBA (YouTube)", "YouTube", "FIBA", "https://www.youtube.com/@FIBA", True, "Basket"),
        ("Basketball Champions League (YouTube)", "YouTube", "BasketballCL", "https://www.youtube.com/@BasketballCL", True, "Basket"),
        ("RCTI Sports (YouTube)", "Indonesia YouTube", "RCTISports", "https://www.youtube.com/@RCTISports", True, "Calcio"),
        ("LiveModeTV (YouTube)", "Portogallo YouTube", "LiveModeTV_PT", "https://www.youtube.com/@LiveModeTV_PT", True, ""),
        ("RTP Desporto (YouTube)", "Portogallo YouTube", "RTPDesporto", "https://www.youtube.com/@RTPDesporto", True, ""),
        ("CayoTV (YouTube)", "Spagna YouTube", "CayoTV", "https://www.youtube.com/@CayoTV", True, ""),
        ("Bundesliga Myanmar (YouTube)", "Myanmar YouTube", "bundesliga", "https://www.youtube.com/@bundesliga", True, "Calcio"),
        ("ON Sport 1", "Egitto", "OnTimeSports", "https://www.youtube.com/@OnTimeSports", True, ""),
        ("SportyTV Africa (YouTube)", "Sudafrica YouTube", "sportytvafrica", "https://www.youtube.com/@sportytvafrica", True, "Calcio"),
        ("CAF TV (YouTube)", "Panafrica YouTube", "CAF_TV", "https://www.youtube.com/@CAF_TV", True, "Calcio"),
        ("OFC Football (YouTube)", "Oceania YouTube", "OFCfootball", "https://www.youtube.com/@OFCfootball", True, "Calcio"),
        ("Telefe (YouTube)", "Argentina YouTube", "telefe", "https://www.youtube.com/@telefe", False, ""),
        ("Gol Caracol (YouTube)", "Colombia YouTube", "golcaracol", "https://www.youtube.com/@golcaracol", True, "Calcio"),
        ("Deportes RCN (YouTube)", "Colombia YouTube", "DeportesRCN", "https://www.youtube.com/@DeportesRCN", True, "Calcio"),
        ("Azteca Deportes (YouTube)", "Messico YouTube", "aztecadeportes", "https://www.youtube.com/@aztecadeportes", True, ""),
        ("Itatiaia Esporte (YouTube)", "Brasile YouTube", "itatiaiaesporte", "https://www.youtube.com/@itatiaiaesporte", True, ""),
        ("CazéTV (YouTube)", "Brasile YouTube", "CazeTV", "https://www.youtube.com/@CazeTV", True, ""),
        ("GE TV (YouTube)", "Brasile YouTube", "getv", "https://www.youtube.com/@getv", True, ""),
        ("SportyNet (YouTube)", "Brasile YouTube", "SportyNetBrasil", "https://www.youtube.com/@SportyNetBrasil", True, ""),
        ("Xsports (YouTube)", "Brasile YouTube", "xsports.brasil", "https://www.youtube.com/@xsports.brasil", True, ""),
        ("Canal GOAT (YouTube)", "Brasile YouTube", "canalgoatbr", "https://www.youtube.com/@canalgoatbr", True, ""),
        ("TNT Sports (YouTube)", "Brasile YouTube", "TNTSportsBR", "https://www.youtube.com/@TNTSportsBR", True, ""),
        ("ESPN Brasil (YouTube)", "Brasile YouTube", "espnbrasil", "https://www.youtube.com/@espnbrasil", True, ""),
        ("CNN Esportes (YouTube)", "Brasile YouTube", "cnnesportes", "https://www.youtube.com/@cnnesportes", True, ""),
        ("SBT Sports (YouTube)", "Brasile YouTube", "SBTSports", "https://www.youtube.com/@SBTSports", True, ""),
        ("Romário TV (YouTube)", "Brasile YouTube", "RomarioTVoficial", "https://www.youtube.com/@RomarioTVoficial", True, ""),
        ("Canal GOL Brasil (YouTube)", "Brasile YouTube", "canalgolbrasil", "https://www.youtube.com/@canalgolbrasil", True, ""),
        ("Desimpedidos (YouTube)", "Brasile YouTube", "desimpedidos", "https://www.youtube.com/@desimpedidos", True, "Calcio"),
        ("CONCACAF (YouTube)", "YouTube", "concacaf", "https://www.youtube.com/@concacaf", True, "Calcio"),
        ("NBA Brasil (YouTube)", "Brasile YouTube", "nbabrasil", "https://www.youtube.com/@nbabrasil", True, "NBA"),
        ("Time Brasil (YouTube)", "Brasile YouTube", "TimeBrasil", "https://www.youtube.com/@TimeBrasil", True, ""),
    ]
    seen_handles = {item[2].lower() for item in yt_channels}
    for g_item in GLOBAL_FREE_YOUTUBE_CHANNELS:
        if g_item[2].lower() not in seen_handles:
            yt_channels.append(g_item)
            seen_handles.add(g_item[2].lower())

    PRIORITY_LIVE_FALLBACK = {
        "legavolleyfemminile", "tntsportsbr", "cazetv", "getv", "sportsnet",
        "biathlonworld", "skatingisu", "skiandsnowboardworldcup", "ibsfsliding",
        "filuge", "powervolleyball", "cevolleyball", "basketballcl", "fiba", "nbabrasil",
    }

    print(f"▶️ Controllo dirette/programmate su {len(yt_channels)} canali YouTube...")
    now_utc_ts = datetime.now(timezone.utc).timestamp()

    def _emit_yt_item(out, ch_name, paese, handle, ch_url, sport_only, default_sport, vid, title, dt_it):
        if _is_indycar_offseason_wm(dt_it, title):
            return
        low_t = title.lower()
        if _HARD_REPLAY_WM_RE.search(low_t) or re.search(r"\b(?:24/7|en\s+vivo\s+todo|ao\s+vivo\s+24|r[áa]dio|podcast|cortes|react|coletiva|highlights|melhores\s+momentos|telefe\s+noticias|gran\s+hermano|masterchef|telediario|noticiero)\b", low_t):
            return
        if handle == "getv" and not _getv_allowed_wm(title):
            return
        if handle == "Sportsnet" and not re.search(r"\b(?:nhl|winter\s+classic|all-?star|stadium\s+series)\b", low_t):
            return
        if handle == "FIBA":
            if not (re.search(r"\b(?:italy|italia|ita)\b", low_t) and re.search(r"\b(?:u-?1[4-9]|u-?2[0-3]|under\s*(?:1[4-9]|2[0-3])|youth)\b", low_t) and estrai_match_da_testo(title)):
                return
            out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Basket", "competizione": "Europei Giovanili" if "euro" in low_t else "Mondiali Giovanili", "evento": traduci_evento_it(estrai_match_da_testo(title) or title), "paese": paese, "canale": ch_name, "link": f"https://www.youtube.com/watch?v={vid}" if vid else ch_url, "tipo": "free", "_live": True, "_raw": title})
            return
        if handle == "itatiaiaesporte" and (not re.search(r"(\bx\b|vs\.?|\s-\s)", low_t) or "com imagens" not in low_t):
            return
        if handle == "OnTimeSports" and not re.search(r"(\bx\b|vs\.?|\s[-–—]\s|ضد)", low_t):
            return
        if handle in ("telefe", "TVPublicaArgentina", "golcaracol", "DeportesRCN", "sportytvafrica", "CAF_TV", "OFCfootball", "RCTISports", "trtspor", "desimpedidos", "concacaf") and not estrai_match_da_testo(title):
            return
        if handle in ("legavolleyfemminile", "BasketballCL", "PowerVolleyball", "CEVolleyball") and not (estrai_match_da_testo(title) or re.search(r"(\bx\b|\bvs\.?\b|\s+[-–—]\s+)", low_t)):
            return
        if handle == "nbabrasil" and not (estrai_match_da_testo(title) or re.search(r"(\bx\b|\bvs\.?\b|\s+[-–—]\s+|crunch\s*time|simulcast)", low_t)):
            return

        clean_yt = re.sub(r"\|\s*(?:cnn\s*esportes|caz[ée]\s*tv|ge\s*tv|canal\s*goat|tnt\s*sports.*|xsports.*|sportynet.*)\s*$", "", title, flags=re.I).strip()
        clean_yt = re.sub(r"\b(?:com\s+imagens.*|e\s+narra[çc][ãa]o\s+em\s+portugu[êe]s)\b.*$", "", clean_yt, flags=re.I).strip()
        clean_yt = re.sub(r"\s+[-–—]\s*\d{1,2}/\d{1,2}(?:/202\d)?\s*$", "", clean_yt).strip()

        if re.search(BASKET_EU_CLUBS_FIX_RE, clean_yt, re.I):
            sport = "Basket"
        else:
            sport = classifica_sport(clean_yt, clean_yt, sport_only, paese=paese, canale=ch_name)
        if (not sport or sport == "Match Sconosciuto") and default_sport:
            sport = classifica_sport(f"{default_sport} {clean_yt}".strip(), f"{default_sport} {clean_yt}".strip(), sport_only, paese=paese, canale=ch_name)
        elif handle == "skiandsnowboardworldcup" and (not sport or sport == "Match Sconosciuto"):
            sport = classifica_sport(f"Sci Alpino {clean_yt}", clean_yt, sport_only, paese=paese, canale=ch_name)
        if handle == "CayoTV" and "nfl" in low_t:
            sport = "Football Americano"
        if not sport or (sport == "Match Sconosciuto" and not extract_team_pair_py(clean_yt)):
            return
        if sport in _WINTER_SPORTS_WM and (not _winter_wm_live_ok(dt_it, clean_yt, sport) or _WINTER_PLACEHOLDER_WM_RE.match(clean_yt.strip())):
            return
        if sport == "Boxe" and (BOXE_EXCL_RE.search(clean_yt) or re.search(REPLAY_REGEX, clean_yt, re.I)):
            return
        comp, ev_clean = arricchisci_epg(clean_yt, "", "", "", sport, paese, dt=dt_it)
        if sport == "Basket" and re.search(BASKET_EU_CLUBS_FIX_RE, clean_yt, re.I):
            comp = _infer_basket_comp_wm(clean_yt)
        ev_clean = _clean_wm_title(ev_clean)
        if ev_clean:
            out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": f"https://www.youtube.com/watch?v={vid}" if vid else ch_url, "tipo": "free", "_live": True, "_raw": title})

    def fetch_yt(item):
        ch_name, paese, handle, ch_url, sport_only, default_sport = item
        out = []
        if is_channel_blocked(ch_name, paese):
            return out
        r = _safe_get_wm(f"https://www.youtube.com/@{handle}/streams?hl=en&ucbcb=1", src=f"YT/{handle}", headers=YT_HEADERS, timeout=12, quiet_404=True)
        items_yt = []
        if r is not None:
            try:
                yt_data = _extract_yt_initial_json(r.text, ("var ytInitialData =", 'window["ytInitialData"] ='))
                if yt_data:
                    def find_videos(obj):
                        if isinstance(obj, dict):
                            if "videoRenderer" in obj:
                                items_yt.append(("vr", obj["videoRenderer"]))
                            elif "gridVideoRenderer" in obj:
                                items_yt.append(("vr", obj["gridVideoRenderer"]))
                            elif "lockupViewModel" in obj:
                                items_yt.append(("lvm", obj["lockupViewModel"]))
                            else:
                                for v in obj.values():
                                    find_videos(v)
                        elif isinstance(obj, list):
                            for v in obj:
                                find_videos(v)
                    find_videos(yt_data)
            except Exception as e:
                _log_wm(f"YT/{handle}", "", f"parse {type(e).__name__}: {e}")

        for kind, node in items_yt[:50]:
            vid, title, acc_lbl, is_live, is_up, start_ts, is_members = "", "", "", False, False, None, False
            if kind == "vr":
                vid = node.get("videoId") or ""
                title = "".join(x.get("text", "") for x in ((node.get("title") or {}).get("runs") or [])).strip() or ((node.get("title") or {}).get("simpleText") or "").strip()
                acc_lbl = (((node.get("title") or {}).get("accessibility") or {}).get("accessibilityData") or {}).get("label", "")
                pub_txt = ((node.get("publishedTimeText") or {}).get("simpleText") or "").lower()
                if "streamed" in pub_txt or "ago" in pub_txt or "watched" in pub_txt:
                    continue
                badges_txt = " ".join((((b.get("metadataBadgeRenderer") or {}).get("label") or "").lower()) for b in node.get("badges", []))
                is_live = bool(re.search(r"\blive\b|\blive now\b", badges_txt))
                is_members = bool(re.search(r"members[\s-]*only|sponsors|abbonati|solo\s+miembros|apenas\s+membros", f"{badges_txt} {acc_lbl.lower()}"))
                is_up = bool(node.get("upcomingEventData"))
                start_ts = (node.get("upcomingEventData") or {}).get("startTime")
                for ov in node.get("thumbnailOverlays", []):
                    st_s = ((ov.get("thumbnailOverlayTimeStatusRenderer") or {}).get("style") or "").upper()
                    if st_s == "LIVE":
                        is_live = True
                    elif st_s == "UPCOMING":
                        is_up = True
                    elif st_s == "DEFAULT":
                        is_live = False
            else:
                vid = node.get("contentId") or ""
                title = (((node.get("metadata") or {}).get("lockupMetadataViewModel") or {}).get("title") or {}).get("content", "").strip()
                dump_s = json.dumps(node, ensure_ascii=False)
                dump_low = dump_s.lower()
                acc_lbl = dump_s
                if re.search(r'streamed\s+\d+|streamed\s+(?:a|an)\s+|watched|\b\d+\s+(?:hours?|days?|weeks?|months?|years?)\s+ago\b', dump_low):
                    continue
                is_live = bool(re.search(
                    r'"badgeStyleType"\s*:\s*"LIVE"|"style"\s*:\s*"(?:BADGE_STYLE_TYPE_LIVE_NOW|LIVE)"|'
                    r'"badgeStyle"\s*:\s*"THUMBNAIL_OVERLAY_BADGE_STYLE_LIVE"|"text"\s*:\s*"(?:LIVE|LIVE NOW)"|'
                    r'"badgeText"\s*:\s*"LIVE"|"iconName"\s*:\s*"LIVE"|"isLive"\s*:\s*true|"accessibilityLabel"\s*:\s*"LIVE"',
                    dump_s, re.I,
                ))
                is_members = bool(re.search(r"members[\s-]*only|members_only|sponsors[\s_]*only|abbonati", dump_low))
                m_ts = re.search(r'"startTime"\s*:\s*"(\d{10})"', dump_s)
                if m_ts:
                    start_ts, is_up = m_ts.group(1), True
                else:
                    is_up = bool(re.search(r'"style"\s*:\s*"UPCOMING"|"badgeStyle"\s*:\s*"THUMBNAIL_OVERLAY_BADGE_STYLE_UPCOMING"|"upcomingEventData"|"scheduled\s+for"', dump_s, re.I))

            if not title or not (is_live or is_up) or is_members:
                continue
            if start_ts and not is_up and (now_utc_ts - int(start_ts)) > 14400:
                continue
            if start_ts and is_up and (int(start_ts) < now_utc_ts - 14400):
                continue
            dt_it = datetime.fromtimestamp(int(start_ts), tz=timezone.utc).astimezone(ROME_TZ) if start_ts else (_parse_yt_start_time(acc_lbl) or (NOW if is_live else None))
            if not dt_it or not (MIN_DT <= dt_it <= MAX_DT):
                continue
            _emit_yt_item(out, ch_name, paese, handle, ch_url, sport_only, default_sport, vid, title, dt_it)

        # Fallback diretto su /live (ytInitialPlayerResponse) se /streams non ha restituito nodi sui canali prioritari!
        if not out and handle.lower() in PRIORITY_LIVE_FALLBACK:
            r_lv = _safe_get_wm(f"https://www.youtube.com/@{handle}/live?hl=en&ucbcb=1", src=f"YT-live/{handle}", headers=YT_HEADERS, timeout=10, quiet_404=True)
            if r_lv is not None:
                pr = _extract_yt_initial_json(r_lv.text, ("var ytInitialPlayerResponse =",))
                if pr:
                    vd = pr.get("videoDetails") or {}
                    lbd = ((pr.get("microformat") or {}).get("playerMicroformatRenderer") or {}).get("liveBroadcastDetails") or {}
                    tit_lv = (vd.get("title") or "").strip()
                    vid_lv = (vd.get("videoId") or "").strip()
                    is_live_now = bool(vd.get("isLive") or lbd.get("isLiveNow"))
                    st_iso = (lbd.get("startTimestamp") or "").strip()
                    if tit_lv and (is_live_now or st_iso):
                        try:
                            dt_lv = datetime.fromisoformat(st_iso.replace("Z", "+00:00")).astimezone(ROME_TZ) if st_iso else NOW
                            if MIN_DT <= dt_lv <= MAX_DT:
                                _emit_yt_item(out, ch_name, paese, handle, ch_url, sport_only, default_sport, vid_lv, tit_lv, dt_lv)
                        except Exception:
                            pass
        return out

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(fetch_yt, item): item[2] for item in yt_channels}
    done, not_done = concurrent.futures.wait(futs, timeout=60)
    for fut in done:
        try:
            risultati.extend(fut.result())
        except Exception:
            pass
    if not_done:
        print(f"⚠️ Timeout YouTube ({len(not_done)}): {', '.join(sorted(futs[f] for f in not_done)[:15])}")
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ YouTube Streams: {len(risultati)} eventi")
    return risultati


BR_TV_SPECS = [
    ("TV Globo", "Brasile", "https://globoplay.globo.com/", "free", r"\b(?:tv\s+)?globo\b(?!\s*play)"),
    ("SBT", "Brasile", "https://www.sbt.com.br/ao-vivo", "free", r"\bsbt\b(?!\s*sports)"),
    ("Record", "Brasile", "https://www.playplus.com/", "free", r"\brecord\b"),
    ("Xsports", "Brasile", "https://www.xsports.com.br/", "free", r"\b(?:x\s*sports|xsports)\b"),
    ("TV Brasil", "Brasile", "https://play.ebc.com.br/", "free", r"\btv\s*brasil\b"),
    ("TV Cultura", "Brasile", "https://cultura.uol.com.br/aovivo/", "free", r"\btv\s*cultura\b"),
    ("RedeTV!", "Brasile", "https://www.redetv.uol.com.br/aovivo", "free", r"\brede\s*tv!?\b"),
]

BR_INLINE_CH_SPLIT_RE = re.compile(r"\s+(?=(?:onde\s+assistir\b|transmiss[ãa]o\b|youtube\b|caz[ée]\s*tv\b|ge\s*tv\b|canal\s*goat\b|xsports\b|x\s*sports\b|sportynet\b|tnt\s*sports\b|espn\b|tv\s*globo\b|globo\b|sbt\b|record\b|tv\s*brasil\b|tv\s*cultura\b|redetv\b|disney\+|sportv\b|premiere\b|onefootball\b|paramount\+|hbo\s*max\b))", re.I)


def risolvi_canali_br(testo, comp_hint="", sport_hint=""):
    t = (testo or "").lower()
    t_clean = re.sub(r"[^,/|]*\b(?:metr[óo]poles|fpef|bandsports|band\s+sports|esporte\s+na\s+band|band(?:\s*tv)?|n\s*sports|premiere|onefootball|ppv|claro\s*sports)\b[^,/|]*", "", t) if re.search(CANALI_BR_ESCLUSI_REGEX, t) else t
    trovati, visti = [], set()
    for nome, link, pats in CANALI_BR_INFO:
        if any(re.search(p, t_clean) for p in pats) and nome not in visti and not is_channel_blocked(nome, "Brasile YouTube"):
            visti.add(nome)
            trovati.append((nome, link))
    if not trovati and sport_hint == "Calcio" and re.search(r"\byoutube\b", t_clean) and re.search(r"\bchampions\s+league\b", (comp_hint or "").lower()):
        trovati.append(("TNT Sports (YouTube)", "https://www.youtube.com/@TNTSportsBR"))
    return trovati


def risolvi_data_post_br(pub_dt, title_text, url=""):
    mesi_pt = {"janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
    low = (title_text or "").lower()
    m_dm = re.search(r"\b(\d{1,2})\s+de\s+(janeiro|fevereiro|mar[çc]o|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)\b", low)
    if m_dm:
        g, m_num = int(m_dm.group(1)), mesi_pt[m_dm.group(2)]
        try:
            return datetime(pub_dt.year + (1 if pub_dt.month == 12 and m_num == 1 else 0), m_num, g, tzinfo=BR_TZ)
        except Exception:
            pass
    m_sl = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(202\d))?\b", title_text or "")
    if m_sl:
        try:
            return datetime(int(m_sl.group(3)) if m_sl.group(3) else pub_dt.year, int(m_sl.group(2)), int(m_sl.group(1)), tzinfo=BR_TZ)
        except Exception:
            pass
    return pub_dt


def normalizza_sez_br(sez):
    s = (sez or "").lower()
    for pat, lbl in (("copa da it", "Coppa Italia"), ("copa do rei", "Coppa del Re"), ("copa da alemanha", "Coppa di Germania"), ("copa da fran", "Coppa di Francia"), ("copa do brasil", "Coppa del Brasile"), ("alem", "Bundesliga"), ("espanh", "LaLiga"), ("laliga", "LaLiga"), ("italian", "Serie A"), ("franc", "Ligue 1"), ("ingl", "Premier League"), ("portug", "Liga Portugal"), ("holand", "Eredivisie"), ("euroliga", "Eurolega"), ("basketball champions", "Basketball Champions League"), ("fiba europe", "FIBA Europe Cup"), ("aba ", "ABA League 2"), ("champions", "Champions League")):
        if pat in s:
            return lbl
    return "Pallavolo" if ("vôlei" in s or "volei" in s) else ("Basket" if "basquete" in s else ("NHL" if ("nhl" in s or "hóquei" in s or "hoquei" in s) else sez))


def estrai_br_html(html_txt, base_dt):
    ris, sez, seen_br = [], "", set()
    sez_keywords = ("futebol", "campeonato", "copa ", "taça", "liga ", "euroliga", "champions", "vôlei", "volei", "basquete", "nba", "tênis", "fórmula 1", "motogp", "nfl", "nhl", "handebol", "rugby", "brasileirão", "laliga", "bundesliga", "premier league", "ligue 1", "mundial", "boxe", "ufc", "futsal")
    sp = BeautifulSoup(html_txt or "", "html.parser")
    raw_lines = [" – ".join(c for c in [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all(["td", "th"])] if c) for tr in sp.find_all("tr")] + sp.get_text("\n").splitlines()
    for rl in raw_lines:
        line = re.sub(r"\s+", " ", rl).strip()
        if not line:
            continue
        if len(line) < 65 and not re.search(r"\d{1,2}[h:]\d{2}\s*[–—\-|.]", line):
            if any(k in line.lower() for k in sez_keywords):
                sez = normalizza_sez_br(line)
            continue
        m_url = re.search(r"https?://(?:www\.)?(?:youtube\.com/watch\?v=[\w-]+|youtu\.be/[\w-]+)", line)
        direct_yt, clean_ln = (m_url.group(0) if m_url else ""), re.sub(r"https?://\S+", "", line).strip()
        m = re.search(r"(\d{1,2})[h:](\d{2})?\s*[–—\-|.]\s*(.+?)\s+[–—\-|]\s+(.+)$", clean_ln)
        if m:
            hh_s, mm_s, corpo, ch_part = m.group(1), m.group(2), m.group(3).strip(), m.group(4).strip()
        else:
            m2 = re.search(r"(\d{1,2})[h:](\d{2})?\s*[–—\-|.]\s*(.+)$", clean_ln)
            parts_inline = BR_INLINE_CH_SPLIT_RE.split(m2.group(3).strip(), maxsplit=1) if m2 else []
            if len(parts_inline) != 2:
                continue
            hh_s, mm_s, corpo, ch_part = m2.group(1), m2.group(2), parts_inline[0].strip(" .,-–—"), parts_inline[1].strip()
        if _HARD_REPLAY_WM_RE.search(corpo):
            continue
        comp, ev = ([x.strip() for x in corpo.split(":", 1)] if ":" in corpo else (sez or "Sport Brasile", corpo))
        sport_src = f"{sez} {comp} {ev}".strip()
        if re.search(BASKET_EU_CLUBS_FIX_RE, sport_src, re.I):
            sport, comp = "Basket", _infer_basket_comp_wm(sport_src)
        else:
            sport = classifica_sport(sport_src, sport_src, True, paese="Brasile YouTube")
        if not sport or sport == "Match Sconosciuto" or (sport == "Boxe" and BOXE_EXCL_RE.search(sport_src)):
            continue
        yt_chans = risolvi_canali_br(ch_part, comp_hint=f"{sez} {corpo}", sport_hint=sport)
        tv_chans = [(cn, cp, cl, ct) for cn, cp, cl, ct, pat in BR_TV_SPECS if re.search(pat, ch_part.lower()) and not is_channel_blocked(cn, cp)]
        if not yt_chans and not tv_chans:
            continue
        dt_it = datetime(base_dt.year, base_dt.month, base_dt.day, int(hh_s), int(mm_s or "0"), tzinfo=BR_TZ).astimezone(ROME_TZ)
        if not (MIN_DT <= dt_it <= MAX_DT):
            continue
        comp_it, ev_it = arricchisci_epg(traduci_evento_it(ev), traduci_testo_it(comp), sport_src, comp, sport, "Brasile YouTube", dt=dt_it)
        if sport == "Basket" and re.search(BASKET_EU_CLUBS_FIX_RE, sport_src, re.I):
            comp_it = _infer_basket_comp_wm(sport_src)
        ev_it = _clean_wm_title(ev_it)
        if not ev_it:
            continue
        for nc, lyt in yt_chans:
            if nc == "GE TV (YouTube)" and not _getv_allowed_wm(sport_src):
                continue
            k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), nc, ev_it.lower())
            if k not in seen_br:
                seen_br.add(k)
                ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp_it, "evento": ev_it, "paese": "Brasile YouTube", "canale": nc, "link": direct_yt or lyt, "tipo": "free", "_live": True, "_raw": sport_src})
        for cn, cp, cl, ct in tv_chans:
            k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_it.lower())
            if k not in seen_br:
                seen_br.add(k)
                ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp_it, "evento": ev_it, "paese": cp, "canale": cn, "link": cl, "tipo": ct, "_live": True, "_raw": sport_src})
    return ris


def scarica_xsports_br():
    risultati, seen, now_br = [], set(), NOW.astimezone(BR_TZ)
    r = _safe_get_wm("https://www.xsports.com.br/", src="XsportsBR", timeout=12)
    if r is not None:
        try:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_br.date()
            for i, ln in enumerate(lines):
                md = re.search(r"\b(\d{2})/(\d{2})\b", ln)
                if md and len(ln) < 35:
                    m_num = int(md.group(2))
                    cur_date = datetime(now_br.year + (1 if now_br.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date()
                    continue
                mt = re.match(r"^(\d{1,2})[h:](\d{2})(?:\s*[-–—]\s*\d{1,2}[h:]\d{2})?$", ln.lower())
                if not mt or i + 1 >= len(lines):
                    continue
                blk = " ".join(lines[i + 1:min(len(lines), i + 4)]).strip()
                if ("ao vivo" not in blk.lower() and "live" not in blk.lower()) or _HARD_REPLAY_WM_RE.search(blk) or re.search(REPLAY_REGEX, blk.lower()):
                    continue
                blk_clean = re.sub(r"\b(?:ao\s+vivo|live|youtube)\b", " ", blk, flags=re.I).strip(" -–—:|•")
                sport = classifica_sport(blk_clean, blk_clean, True, paese="Brasile YouTube", canale="Xsports")
                if sport and not (sport == "Match Sconosciuto" and not extract_team_pair_py(blk_clean)):
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BR_TZ).astimezone(ROME_TZ)
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(blk_clean, "", "", "", sport, "Brasile", dt=dt_it)
                        ev_clean = _clean_wm_title(ev_clean)
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                        if ev_clean and k not in seen:
                            seen.add(k)
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Brasile", "canale": "Xsports", "link": "https://www.xsports.com.br/", "tipo": "free", "_live": True, "_raw": blk_clean})
        except Exception as e:
            _log_wm("XsportsBR", "", f"parse {type(e).__name__}: {e}")
    print(f"✅ Xsports Brasil: {len(risultati)} eventi")
    return risultati


def scarica_auvaromaia_br():
    ris, now_br = [], NOW.astimezone(BR_TZ)
    r = _safe_get_wm("https://auvaromaia.com/wp-json/wp/v2/posts?search=Agenda+esportiva&orderby=date&order=desc&per_page=7", src="AuvaroMaia", timeout=14)
    if r is not None and r.text.strip().startswith("["):
        try:
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text()
                if "agenda esportiva" in tit.lower():
                    target_dt = risolvi_data_post_br(datetime.fromisoformat(p["date"][:19]).replace(tzinfo=BR_TZ), tit)
                    if target_dt.date() >= now_br.date() - timedelta(days=1):
                        ris.extend(estrai_br_html(p.get("content", {}).get("rendered", ""), target_dt))
        except Exception as e:
            _log_wm("AuvaroMaia", "", f"parse {type(e).__name__}: {e}")
    print(f"✅ AuvaroMaia: {len(ris)} eventi")
    return ris


def scarica_futebolnatv_br():
    ris, seen, now_br = [], set(), NOW.astimezone(BR_TZ)
    for url, d_br in (("https://www.futebolnatv.com.br/jogos-hoje/", now_br.date()), ("https://www.futebolnatv.com.br/jogos-amanha/", (now_br + timedelta(days=1)).date())):
        r = _safe_get_wm(url, src="FutebolNaTV", timeout=12)
        if r is None:
            continue
        try:
            sp = BeautifulSoup(r.text, "html.parser")
            for img in sp.find_all("img"):
                img.decompose()
            lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
            cur_comp = "Calcio"
            for i, ln in enumerate(lines):
                if re.search(r"^(?:campeonato|champions|europa|conference|liga|copa|brasileir|premier|laliga|bundesliga|ligue|eredivisie|serie\s*a|supercopa|ta[çc]a)", ln.lower()) and len(ln) < 70:
                    cur_comp = normalizza_sez_br(re.split(r"\s+[-–]\s+Rodada", ln, maxsplit=1, flags=re.I)[0].strip())
                    continue
                mt = re.match(r"^(\d{2}):(\d{2})$", ln)
                if not mt or i + 3 >= len(lines):
                    continue
                t1 = re.sub(r"^(.+?)\s+\1$", r"\1", lines[i + 1]).strip()
                t2, ch_line = (lines[i + 3], lines[i + 4]) if (i + 4 < len(lines) and lines[i + 2].lower() in ("x", "vs", "vs.", "-")) else (lines[i + 2], lines[i + 3])
                t2 = re.sub(r"^(.+?)\s+\1$", r"\1", t2).strip()
                ev_raw = f"{t1} - {t2}"
                if _HARD_REPLAY_WM_RE.search(f"{cur_comp} {ev_raw}"):
                    continue
                if classifica_sport(f"futebol {cur_comp} {ev_raw}", f"futebol {cur_comp} {ev_raw}", True, paese="Brasile YouTube") != "Calcio":
                    continue
                yt_chans = risolvi_canali_br(ch_line, comp_hint=cur_comp, sport_hint="Calcio")
                tv_chans = [(cn, cp, cl, ct) for cn, cp, cl, ct, pat in BR_TV_SPECS if re.search(pat, ch_line.lower()) and not is_channel_blocked(cn, cp)]
                if not yt_chans and not tv_chans:
                    continue
                dt_it = datetime(d_br.year, d_br.month, d_br.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BR_TZ).astimezone(ROME_TZ)
                if not (MIN_DT <= dt_it <= MAX_DT):
                    continue
                comp_it, ev_it = arricchisci_epg(ev_raw, cur_comp, f"{cur_comp} {ev_raw}", cur_comp, "Calcio", "Brasile YouTube", dt=dt_it)
                ev_it = _clean_wm_title(ev_it)
                for nc, lyt in yt_chans:
                    if nc == "GE TV (YouTube)" and not _getv_allowed_wm(f"{cur_comp} {ev_raw}"):
                        continue
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), nc, ev_it.lower())
                    if k not in seen:
                        seen.add(k)
                        ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp_it, "evento": ev_it, "paese": "Brasile YouTube", "canale": nc, "link": lyt, "tipo": "free", "_live": True, "_raw": f"{cur_comp} {ev_raw}"})
                for cn, cp, cl, ct in tv_chans:
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_it.lower())
                    if k not in seen:
                        seen.add(k)
                        ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp_it, "evento": ev_it, "paese": cp, "canale": cn, "link": cl, "tipo": ct, "_live": True, "_raw": f"{cur_comp} {ev_raw}"})
        except Exception as e:
            _log_wm("FutebolNaTV", url, f"parse {type(e).__name__}: {e}")
    print(f"✅ Futebol na TV BR: {len(ris)} eventi")
    return ris


def scarica_cbc_sports_ca():
    risultati, seen, now_et = [], set(), NOW.astimezone(ET_TZ)
    print("🇨🇦 Controllo CBC Gem / CBC Sports Streaming Schedule (Canada free)...")
    r = _safe_get_wm("https://www.cbc.ca/sports/streaming-schedule", src="CBC-Gem", headers={"Accept-Language": "en-CA,en;q=0.9"}, timeout=12)
    if r is not None:
        try:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_et.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                md = re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)\s+(\d{1,2})\b", low) or re.search(r"^(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)\s+(\d{1,2})$", low)
                if md and len(ln) < 35:
                    m_num = MESI_MONDO[md.group(1)]
                    cur_date = datetime(now_et.year + (1 if now_et.month == 12 and m_num == 1 else 0), m_num, int(md.group(2))).date()
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)?\s*(?:et|est|edt)?$", low)
                if not mt or i + 1 >= len(lines):
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3):
                    ampm = mt.group(3).replace(".", "")
                    if ampm == "pm" and hh != 12:
                        hh += 12
                    elif ampm == "am" and hh == 12:
                        hh = 0
                tit = _clean_wm_title(re.sub(r"\b(?:today|tomorrow|live\s+now|streaming\s+now)\b", " ", " ".join(lines[i + 1:min(len(lines), i + 3)]).strip(), flags=re.I).strip(" -–—•"))
                if len(tit) < 5 or _HARD_REPLAY_WM_RE.search(tit) or re.search(REPLAY_REGEX, tit.lower()):
                    continue
                sport = classifica_sport(tit, tit, True, paese="Canada", canale="CBC Gem")
                if sport and sport != "Match Sconosciuto" and not (sport == "Boxe" and BOXE_EXCL_RE.search(tit)):
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                    if _is_indycar_offseason_wm(dt_it, tit):
                        continue
                    if sport in _WINTER_SPORTS_WM and not _winter_wm_live_ok(dt_it, tit, sport):
                        continue
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(tit, "", tit, "", sport, "Canada", dt=dt_it)
                        ev_clean = _clean_wm_title(ev_clean)
                        if ev_clean and not (sport in _WINTER_SPORTS_WM and _WINTER_PLACEHOLDER_WM_RE.match(ev_clean.strip())):
                            k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                            if k not in seen:
                                seen.add(k)
                                risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Canada", "canale": "CBC Gem", "link": "https://gem.cbc.ca/live", "tipo": "free", "_live": True, "_raw": tit})
        except Exception as e:
            _log_wm("CBC-Gem", "", f"parse {type(e).__name__}: {e}")
    print(f"✅ CBC Gem CA (Stream): {len(risultati)} eventi")
    return risultati


def scarica_plus_fifa_free(real_fixtures=None):
    risultati, seen = [], set()
    for fx in (real_fixtures or []):
        if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("sport") in ("Calcio", "Futsal") and fx.get("comp") in ("Mondiali Under 17", "Mondiali Under 20", "FIFA Intercontinental Cup", "Mondiali"):
            if fx.get("sport") == "Calcio" and fx.get("comp") == "Mondiali":
                continue
            ev_tit = f"{fx['t1']} - {fx['t2']}"
            k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_tit.lower())
            if k not in seen:
                seen.add(k)
                risultati.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": fx.get("sport"), "competizione": fx["comp"], "evento": ev_tit, "paese": "Europa", "canale": "FIFA+", "link": "https://www.plus.fifa.com/", "tipo": "free", "_live": True, "_raw": f"{fx['comp']} {ev_tit}"})
    print(f"✅ FIFA+ Free: {len(risultati)} eventi")
    return risultati


def scarica_cricket_fixtures(start_ref):
    out, seen = [], set()

    def add_crk(dt_c, comp_c, t1, t2):
        if not dt_c or not (start_ref <= dt_c <= MAX_DT):
            return
        t1_c, t2_c = re.sub(r"\b(?:women|men|xi)\b", "", t1 or "", flags=re.I).strip(), re.sub(r"\b(?:women|men|xi)\b", "", t2 or "", flags=re.I).strip()
        t1_it, t2_it = traduci_squadra_it(t1_c, True), traduci_squadra_it(t2_c, True)
        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
        if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
            pair = tuple(sorted((k1, k2)))
            uk = (dt_c.strftime("%Y-%m-%d"), pair)
            if uk not in seen:
                seen.add(uk)
                out.append({"dt": dt_c, "sport": "Cricket", "comp": comp_c, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set()})

    for url in ("https://site.api.espn.com/apis/site/v2/sports/cricket/8044/scoreboard",):
        try:
            r = http_get(url, headers={"Accept": "application/json"}, timeout=10, impersonate=True, retry_on_403=False)
            if r is None or r.status_code != 200 or not r.text.strip().startswith("{"):
                continue
            js = r.json()
            for ev in (js.get("events") or []):
                dt_s, comps = ev.get("date") or "", ((ev.get("competitions") or [{}])[0].get("competitors") or [])
                if dt_s and len(comps) >= 2:
                    add_crk(datetime.fromisoformat(dt_s.replace("Z", "+00:00")).astimezone(ROME_TZ), "Big Bash League", ((comps[0].get("team") or {}).get("displayName") or "").strip(), ((comps[1].get("team") or {}).get("displayName") or "").strip())
        except Exception:
            pass
    print(f"✅ Cricket Real Fixtures: {len(out)} partite")
    return out


def scarica_icc_tv_cricket(real_fixtures=None):
    risultati, seen = [], set()
    crk_fx = [fx for fx in (real_fixtures or []) if fx.get("sport") == "Cricket" and MIN_DT <= fx["dt"] <= MAX_DT]
    by_crk = {}
    for fx in crk_fx:
        for pk in fx.get("keys_list", []):
            by_crk.setdefault(pk, []).append(fx)
    for url in ("https://www.icc-cricket.com/icc-tv", "https://www.icc-cricket.com/fixtures-results"):
        r = _safe_get_wm(url, src="ICC.tv", headers={"Accept-Language": "en-US,en;q=0.9"}, timeout=12)
        if r is None:
            continue
        try:
            sp = BeautifulSoup(r.text, "html.parser")
            nd = sp.find("script", id="__NEXT_DATA__")
            if nd and nd.string:
                def walk_icc(obj):
                    if isinstance(obj, dict):
                        dt_raw, teams = obj.get("startDate") or obj.get("matchDate") or obj.get("utcDate") or obj.get("dateTime") or "", obj.get("teams") or obj.get("competitors") or []
                        t1 = t2 = ""
                        if isinstance(teams, list) and len(teams) >= 2 and isinstance(teams[0], dict):
                            t1, t2 = (teams[0].get("name") or teams[0].get("shortName") or (teams[0].get("team") or {}).get("name") or "").strip(), (teams[1].get("name") or teams[1].get("shortName") or (teams[1].get("team") or {}).get("name") or "").strip()
                        if dt_raw and t1 and t2 and "T" in str(dt_raw):
                            try:
                                dt_it = datetime.fromisoformat(str(dt_raw).replace("Z", "+00:00")).astimezone(ROME_TZ)
                                if MIN_DT <= dt_it <= MAX_DT:
                                    t1_it, t2_it = traduci_squadra_it(t1, True), traduci_squadra_it(t2, True)
                                    comp_s = obj.get("seriesName") or obj.get("tournamentName") or "ICC Cricket"
                                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), t1_it, t2_it)
                                    if k not in seen:
                                        seen.add(k)
                                        risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Cricket", "competizione": traduci_testo_it(str(comp_s)), "evento": f"{t1_it} - {t2_it}", "paese": "Europa", "canale": "ICC.tv", "link": "https://www.icc-cricket.com/icc-tv", "tipo": "free", "_live": True, "_raw": f"cricket icc {comp_s} {t1} vs {t2}"})
                            except Exception:
                                pass
                        for v in obj.values():
                            walk_icc(v)
                    elif isinstance(obj, list):
                        for v in obj:
                            walk_icc(v)
                walk_icc(json.loads(nd.string))
            if "icc-tv" in url:
                for ln in sp.get_text("\n").splitlines():
                    m_vs = re.search(r"([A-Za-z\s]{3,28}?)\s+\bv\.?\s+([A-Za-z\s]{3,28})", ln)
                    if m_vs:
                        t1_it, t2_it = traduci_squadra_it(m_vs.group(1).strip(), True), traduci_squadra_it(m_vs.group(2).strip(), True)
                        pair = tuple(sorted((norm_team_py(t1_it), norm_team_py(t2_it))))
                        if pair in by_crk:
                            fx0 = by_crk[pair][0]
                            k = (fx0["dt"].strftime("%Y-%m-%d"), fx0["dt"].strftime("%H:%M"), fx0["t1"], fx0["t2"])
                            if k not in seen:
                                seen.add(k)
                                risultati.append({"data": fx0["dt"].strftime("%Y-%m-%d"), "ora": fx0["dt"].strftime("%H:%M"), "sport": "Cricket", "competizione": fx0.get("comp") or "ICC Cricket", "evento": f"{fx0['t1']} - {fx0['t2']}", "paese": "Europa", "canale": "ICC.tv", "link": "https://www.icc-cricket.com/icc-tv", "tipo": "free", "_live": True, "_raw": f"ICC.tv {ln}"})
        except Exception as e:
            _log_wm("ICC.tv", url, f"parse {type(e).__name__}: {e}")
    for fx in crk_fx:
        if any(k in (fx.get("comp") or "").lower() for k in ("icc", "qualifier", "play-off", "playoff", "league 2", "challenge")):
            k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), fx["t1"], fx["t2"])
            if k not in seen:
                seen.add(k)
                risultati.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Cricket", "competizione": fx.get("comp") or "ICC Cricket", "evento": f"{fx['t1']} - {fx['t2']}", "paese": "Europa", "canale": "ICC.tv", "link": "https://www.icc-cricket.com/icc-tv", "tipo": "free", "_live": True, "_raw": f"ICC.tv {fx['comp']} {fx['t1']} - {fx['t2']}"})
    print(f"✅ ICC.tv Cricket: {len(risultati)} eventi")
    return risultati


def scarica_streamlister_fast(real_fixtures=None): return []
def scarica_abema_e_dazn_jp(real_fixtures=None): return []
def scarica_portal_midia_esporte_br(): return []
def scarica_gfesporte_br(): return []
def scarica_mantosdofutebol_br(): return []
def scarica_futnatv_br(): return []
def scarica_olimpiadatododia_br(): return []
def scarica_sporekrani_tr(): return []
def scarica_azerbaijan(): return []
scarica_azerbaijan_e_armenia = scarica_azerbaijan
def scarica_idman_az(): return []
def scarica_qazsport_kz(): return []
