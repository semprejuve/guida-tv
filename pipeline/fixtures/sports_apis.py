# pipeline/fixtures/sports_apis.py
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from pipeline.config import AppConfig
from pipeline.http_client import AsyncHttpClient
from pipeline.models import CalendarSlot, Fixture, SourceReport
from pipeline.text_utils import (
    canon_pair,
    extract_session_tag,
    extract_venue_tokens,
    norm_team,
    translate_team_it,
)

SE_TZ = ZoneInfo("Europe/Stockholm")
AT_TZ = ZoneInfo("Europe/Vienna")

_ESPN_META: dict[str, tuple[str, str, str]] = {
    "soccer/ita.1": ("Calcio", "Serie A", ""),
    "soccer/ita.2": ("Calcio", "Serie BKT", ""),
    "soccer/ita.3": ("Calcio", "Serie C NOW", ""),
    "soccer/ita.coppa_italia": ("Calcio", "Coppa Italia", ""),
    "soccer/eng.1": ("Calcio", "Premier League", ""),
    "soccer/eng.2": ("Calcio", "EFL Championship", ""),
    "soccer/eng.fa": ("Calcio", "FA Cup", ""),
    "soccer/eng.league_cup": ("Calcio", "Coppa di Lega Inglese", ""),
    "soccer/esp.1": ("Calcio", "LaLiga", ""),
    "soccer/esp.copa_del_rey": ("Calcio", "Coppa del Re", ""),
    "soccer/ger.1": ("Calcio", "Bundesliga", ""),
    "soccer/ger.dfb_pokal": ("Calcio", "Coppa di Germania", ""),
    "soccer/fra.1": ("Calcio", "Ligue 1", ""),
    "soccer/fra.coupe_de_france": ("Calcio", "Coppa di Francia", ""),
    "soccer/por.1": ("Calcio", "Liga Portugal", ""),
    "soccer/ned.1": ("Calcio", "Eredivisie", ""),
    "soccer/bel.1": ("Calcio", "Jupiler Pro League", ""),
    "soccer/sco.1": ("Calcio", "Scottish Premiership", ""),
    "soccer/tur.1": ("Calcio", "Campionato Turco", ""),
    "soccer/tur.cup": ("Calcio", "Coppa di Turchia", ""),
    "soccer/ksa.1": ("Calcio", "Saudi Pro League", ""),
    "soccer/uefa.champions": ("Calcio", "Champions League", ""),
    "soccer/uefa.wchampions": ("Calcio", "Champions League Femminile", ""),
    "soccer/uefa.europa": ("Calcio", "Europa League", ""),
    "soccer/uefa.europa.conf": ("Calcio", "Conference League", ""),
    "soccer/uefa.nations": ("Calcio", "Nations League", ""),
    "soccer/bra.1": ("Calcio", "Brasileirão", ""),
    "soccer/arg.1": ("Calcio", "Campionato Argentino", ""),
    "basketball/nba": ("NBA", "NBA", ""),
    "basketball/mens-college-basketball": ("Basket", "NCAA Basket", "&groups=50&limit=365"),
    "basketball/womens-college-basketball": ("Basket", "NCAA Basket Femminile", "&groups=50&limit=200"),
    "basketball/wnba": ("Basket", "WNBA", ""),
    "football/nfl": ("Football Americano", "NFL", ""),
    "football/college-football": ("Football Americano", "NCAA Football", "&groups=80&limit=200"),
    "hockey/nhl": ("Hockey su ghiaccio", "NHL", ""),
    "baseball/mlb": ("Baseball", "MLB", ""),
    "cricket/8044": ("Cricket", "Big Bash League", ""),
    "rugby-league/3": ("Rugby", "NRL", ""),
    "rugby/270557": ("Rugby", "United Rugby Championship", ""),
    "rugby/271937": ("Rugby", "Champions Cup", ""),
    "rugby/272073": ("Rugby", "Challenge Cup", ""),
    "rugby/270559": ("Rugby", "Top 14", ""),
    "rugby/267979": ("Rugby", "Premiership Rugby", ""),
    "rugby/180659": ("Rugby", "Sei Nazioni", ""),
    "rugby/244293": ("Rugby", "The Rugby Championship", ""),
    "rugby/242041": ("Rugby", "Super Rugby Pacific", ""),
    "tennis/atp": ("Tennis", "ATP", ""),
    "tennis/wta": ("Tennis", "WTA", ""),
    "golf/pga": ("Golf", "PGA Tour", ""),
    "golf/lpga": ("Golf", "LPGA Tour", ""),
    "golf/eur": ("Golf", "DP World Tour", ""),
    "mma/ufc": ("UFC & MMA", "UFC", ""),
}

_OPENLIGA_TARGETS: dict[str, tuple[str, str]] = {
    "del": ("Hockey su ghiaccio", "DEL"),
    "chl": ("Hockey su ghiaccio", "Champions Hockey League"),
    "bl1": ("Calcio", "Bundesliga"),
    "pl": ("Calcio", "Premier League"),
    "eredivisie": ("Calcio", "Eredivisie"),
    "ucl": ("Calcio", "Champions League"),
    "cl": ("Calcio", "Champions League"),
    "uel": ("Calcio", "Europa League"),
    "el": ("Calcio", "Europa League"),
}

_RIVALRY_TRIVIA: dict[tuple[str, str], str] = {
    tuple(sorted(("inter", "juventus"))): "Derby d'Italia: una delle rivalità più storiche e sentite del calcio europeo.",
    tuple(sorted(("inter", "milan"))): "Derby della Madonnina: stracittadina di Milano tra due club che condividono lo stadio.",
    tuple(sorted(("lazio", "roma"))): "Derby della Capitale: una delle stracittadine più accese d'Europa.",
    tuple(sorted(("juventus", "torino"))): "Derby della Mole: sfida cittadina di Torino nata ai primi del Novecento.",
    tuple(sorted(("genoa", "sampdoria"))): "Derby della Lanterna: storica stracittadina ligure.",
    tuple(sorted(("barcellona", "realmadrid"))): "El Clásico: la rivalità sportiva più seguita al mondo.",
    tuple(sorted(("atleticomadrid", "realmadrid"))): "Derby di Madrid.",
    tuple(sorted(("arsenal", "tottenham"))): "North London Derby.",
    tuple(sorted(("liverpool", "manutd"))): "North West Derby: storica rivalità tra i due club più titolati d'Inghilterra.",
    tuple(sorted(("mancity", "manutd"))): "Derby di Manchester.",
    tuple(sorted(("everton", "liverpool"))): "Merseyside Derby.",
    tuple(sorted(("celtic", "rangers"))): "Old Firm: storica rivalità cittadina di Glasgow.",
    tuple(sorted(("hearts", "hibernian"))): "Derby di Edimburgo.",
    tuple(sorted(("benfica", "porto"))): "O Clássico: la sfida regina del calcio portoghese.",
    tuple(sorted(("benfica", "sportinglisbona"))): "Derby di Lisbona.",
    tuple(sorted(("bayernmonaco", "borussiadortmund"))): "Der Klassiker del calcio tedesco.",
    tuple(sorted(("marsiglia", "psg"))): "Le Classique del calcio francese.",
    tuple(sorted(("ajax", "feyenoord"))): "De Klassieker del calcio olandese.",
    tuple(sorted(("alhilal", "alnassr"))): "Derby di Riyadh: la rivalità principale del calcio saudita.",
    tuple(sorted(("alahli", "alittihad"))): "Derby di Gedda: storica stracittadina del calcio saudita.",
    tuple(sorted(("alhilal", "alittihad"))): "El Clásico saudita tra le due squadre più titolate del Paese.",
    tuple(sorted(("benettontreviso", "zebre"))): "Derby italiano di United Rugby Championship.",
    tuple(sorted(("leinster", "munster"))): "Classico derby d'Irlanda nel rugby.",
    tuple(sorted(("bostonceltics", "losangeleslakers"))): "La rivalità più iconica della storia NBA.",
    tuple(sorted(("olimpiamilano", "virtusbologna"))): "Il grande classico del basket italiano.",
}

_EUROLEAGUE_TEAM_PATTERNS: list[tuple[str, str]] = [
    (r"ea7|emporio\s+armani|olimpia\s+milan", "Olimpia Milano"),
    (r"virtus.*bologna", "Virtus Bologna"),
    (r"fenerbah", "Fenerbahçe"),
    (r"panathinaikos", "Panathinaikos"),
    (r"olympiacos", "Olympiacos"),
    (r"anadolu\s+efes|\befes\b", "Anadolu Efes"),
    (r"crvena\s+zvezda|red\s+star", "Stella Rossa"),
    (r"\bpartizan\b", "Partizan"),
    (r"zalgiris", "Zalgiris Kaunas"),
    (r"real\s+madrid", "Real Madrid"),
    (r"\bbarcel", "Barcellona"),
    (r"baskonia", "Baskonia"),
    (r"valencia", "Valencia"),
    (r"\bbayern\b", "Bayern Monaco"),
    (r"\basvel\b|villeurbanne", "ASVEL"),
    (r"as\s+monaco|\bmonaco\b", "Monaco"),
    (r"paris\s+basket", "Paris Basketball"),
    (r"maccabi", "Maccabi Tel Aviv"),
    (r"hapoel.*tel\s+aviv", "Hapoel Tel Aviv"),
    (r"\bdubai\b", "Dubai Basketball"),
    (r"umana\s+reyer|\breyer\b|venice", "Reyer Venezia"),
    (r"dolomiti\s+energia|aquila.*trent|\btrento\b", "Trento"),
    (r"napoli\s+basket", "Napoli"),
    (r"buducnost|budu[ćc]nost", "Buducnost"),
    (r"la\s+laguna\s+tenerife|cb\s+canarias|\btenerife\b", "Tenerife"),
    (r"siauliai|[šs]iauliai", "BC Siauliai"),
    (r"neptunas", "Neptunas Klaipeda"),
    (r"tofas", "Tofas Bursa"),
    (r"slask", "Slask Wroclaw"),
    (r"cedevita", "Cedevita Olimpija"),
    (r"turk\s*telekom", "Turk Telekom"),
    (r"bahcesehir", "Bahcesehir"),
    (r"besiktas", "Besiktas"),
    (r"u-?bt\s+cluj|\bcluj\b", "U-BT Cluj"),
    (r"\bbourg\b", "JL Bourg"),
    (r"london\s+lions", "London Lions"),
    (r"\bulm\b", "Ratiopharm Ulm"),
    (r"chemnitz", "Niners Chemnitz"),
    (r"rostock", "Rostock Seawolves"),
    (r"derthona|tortona", "Derthona"),
    (r"maxima\s+roma|bc\s+roma", "Maxima Roma"),
    (r"\bbosna\b", "Bosna Sarajevo"),
]

_SHL_LEAGUE_RE = re.compile(r"\b(?:swedish\s+hockey\s+league|\bshl\b|svenska\s+hockeyligan)\b", re.I)
_SHL_SKIP_ROW_RE = re.compile(r"\b(?:postponed|cancelled|canceled|uppskjuten|inst[äa]lld|tbd|tba)\b", re.I)
_ICEHL_LEAGUE_RE = re.compile(r"\b(?:icehl|ice\s+hockey\s+league|win2day\s+ice|austrian\s+ice|ebel)\b", re.I)
_ICEHL_CLUB_RE = re.compile(
    r"\b(?:bolzano|s[üu]dtirol|bozen|pustertal|val\s+pusteria|asiago|milano\s+hc|salzburg|red\s+bull\s+salzburg|"
    r"klagenfurt|\bkac\b|vienna\s+capitals|black\s+wings\s+linz|linz|villach|\bvsv\b|innsbruck|graz\s*99ers|"
    r"olimpija\s+ljubljana|feh[ée]rv[áa]r|pioneers\s+vorarlberg|ftc[\s-]*telekom)\b",
    re.I,
)

_SKIP_NA_PRIME_NETS = {"PRIME VIDEO", "AMAZON PRIME VIDEO", "AMAZON", "PRIME"}

_EXCLUDED_CRICKET_RE = re.compile(r"\b(?:indian\s+street\s+premier\s+league|ispl|street\s+premier)\b", re.I)
_LIMITED_OVERS_CRICKET_RE = re.compile(r"\b(?:big\s*bash|bbl|wbbl|super\s+smash|t20i?|odi|cpl|ipl|psl|sa20|ilt20|hundred)\b", re.I)
_COMMON_SURNAMES = {"wang", "chen", "zhang", "zhao", "liu", "wu", "yang", "li", "kim", "park", "lee", "garcia", "lopez", "perez", "diaz", "martinez", "gomez", "silva"}


def _is_ncaa_bb_window(now_local: datetime) -> bool:
    return (now_local.month == 3 and now_local.day >= 13) or (now_local.month == 4 and now_local.day <= 12)


def _canon_euroleague_name(raw_name: str) -> str:
    low = (raw_name or "").lower().strip()
    for pat, label in _EUROLEAGUE_TEAM_PATTERNS:
        if re.search(pat, low, re.I):
            return label
    return translate_team_it(raw_name)


def _active_espn_leagues(cfg: AppConfig) -> list[tuple[str, str, str, str]]:
    out: list[tuple[str, str, str, str]] = []
    seen: set[str] = set()
    cur_month = cfg.now_local.month
    ncaa_bb_ok = _is_ncaa_bb_window(cfg.now_local)
    for sp_cfg in cfg.sports.values():
        for path in (sp_cfg.get("espn_leagues") or []):
            p = str(path).strip()
            if not p or p in seen or p not in _ESPN_META:
                continue
            if p == "baseball/mlb" and cur_month in (12, 1):
                continue
            if p in ("basketball/mens-college-basketball", "basketball/womens-college-basketball") and not ncaa_bb_ok:
                continue
            seen.add(p)
            sp, comp_lbl, eq = _ESPN_META[p]
            out.append((p, sp, comp_lbl, eq))
    if not out:
        for p, (sp, comp_lbl, eq) in _ESPN_META.items():
            if p == "baseball/mlb" and cur_month in (12, 1):
                continue
            if p in ("basketball/mens-college-basketball", "basketball/womens-college-basketball") and not ncaa_bb_ok:
                continue
            out.append((p, sp, comp_lbl, eq))
    return out


def _parse_iso_utc(raw: str) -> datetime | None:
    s = (raw or "").strip()
    if not s or "T" not in s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _duration_for(cfg: AppConfig, sport: str) -> int:
    return int((cfg.sports.get(sport) or {}).get("default_duration_min", 120))


def _in_buffer(cfg: AppConfig, dt_utc: datetime) -> bool:
    return (cfg.window_start_utc - timedelta(hours=12)) <= dt_utc <= (cfg.window_end_utc + timedelta(hours=12))


def _clean_venue(venue: str, comp_lbl: str) -> str:
    v = (venue or "").strip()
    if not v:
        return ""
    if comp_lbl in ("Serie A", "Serie BKT", "Serie C NOW", "Coppa Italia"):
        v = re.sub(r"^Estadio\s+", "Stadio ", v, flags=re.I)
    return v


def _extract_espn_broadcasts(comp0: dict[str, Any], sport: str = "") -> set[str]:
    nets: set[str] = set()
    skip_prime = sport in ("Hockey su ghiaccio", "NBA", "Football Americano", "Basket", "Baseball")
    for br in comp0.get("broadcasts") or []:
        market = str(br.get("market") or "").strip().lower()
        for nm in br.get("names") or []:
            if not nm:
                continue
            u = str(nm).strip().upper()
            if skip_prime and any(p in u for p in _SKIP_NA_PRIME_NETS) and market != "it":
                continue
            nets.add(u)
    for gb in comp0.get("geoBroadcasts") or []:
        short_nm = ((gb.get("media") or {}).get("shortName") or "").strip().upper()
        if not short_nm:
            continue
        mkt_type = str(((gb.get("market") or {}).get("type") or "")).strip().lower()
        if skip_prime and any(p in short_nm for p in _SKIP_NA_PRIME_NETS) and mkt_type != "it":
            continue
        nets.add(short_nm)
    return nets


def _rank_prefix(comp_entry: dict[str, Any]) -> str:
    rk = (comp_entry.get("curatedRank") or {}).get("current")
    if isinstance(rk, int) and 1 <= rk <= 25:
        return f"#{rk} "
    return ""


def _parse_standings_entries(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}

    def _walk(node: dict[str, Any]) -> None:
        st = node.get("standings") or {}
        entries = st.get("entries") or []
        if entries:
            n_teams = len(entries)
            for idx, en in enumerate(entries, start=1):
                team = en.get("team") or {}
                stats = {str(s.get("name") or ""): s.get("value") for s in (en.get("stats") or [])}
                rank = int(stats.get("rank") or idx)
                pts = stats.get("points")
                gp = stats.get("gamesPlayed")
                gd = stats.get("pointDifferential")
                if pts is None:
                    continue
                team_id = str(team.get("id") or team.get("displayName") or idx)
                rec: dict[str, Any] = {
                    "rank": rank,
                    "points": int(round(float(pts))),
                    "played": int(round(float(gp or 0))),
                    "diff": int(round(float(gd or 0))),
                    "size": n_teams,
                    "team_id": team_id,
                }
                for nm in (team.get("displayName"), team.get("shortDisplayName"), team.get("name")):
                    if not nm:
                        continue
                    ex = re.sub(r"[^a-z0-9]+", "", str(nm).lower())
                    if ex:
                        out[f"__ex__:{ex}"] = rec
                    k = norm_team(str(nm), "Calcio")
                    if k:
                        nk = f"__nm__:{k}"
                        prev = out.get(nk)
                        if prev is not None and prev.get("rank", -1) >= 0 and prev.get("team_id") != team_id:
                            out[nk] = {"rank": -1, "points": 0, "played": 0, "diff": 0, "size": n_teams, "team_id": ""}
                        elif prev is None:
                            out[nk] = rec
        for ch in node.get("children") or []:
            if isinstance(ch, dict):
                _walk(ch)

    _walk(data)
    return out


def _format_soccer_standing_note(
    t1_raw: str,
    t2_raw: str,
    t1_it: str,
    t2_it: str,
    standings: dict[str, dict[str, Any]],
) -> str:
    def _lookup(raw: str, it: str) -> dict[str, Any] | None:
        for nm in (raw, it):
            ex = re.sub(r"[^a-z0-9]+", "", (nm or "").lower())
            if ex and f"__ex__:{ex}" in standings:
                return standings[f"__ex__:{ex}"]
        for nm in (raw, it):
            nk = norm_team(nm or "", "Calcio")
            rec = standings.get(f"__nm__:{nk}")
            if rec and rec.get("rank", -1) >= 0:
                return rec
        return None

    s1 = _lookup(t1_raw, t1_it)
    s2 = _lookup(t2_raw, t2_it)
    if not s1 or not s2:
        return ""
    diff1 = f"{s1['diff']:+d}" if s1["played"] > 0 else "0"
    diff2 = f"{s2['diff']:+d}" if s2["played"] > 0 else "0"
    base = f"Classifica: {t1_it} {s1['rank']}ª ({s1['points']} pt, {diff1}) vs {t2_it} {s2['rank']}ª ({s2['points']} pt, {diff2})"
    tag = ""
    if s1["played"] >= 5 and s2["played"] >= 5:
        if s1["rank"] <= 4 and s2["rank"] <= 4:
            tag = "Sfida di vertice"
        elif s1["size"] >= 14 and s1["rank"] >= s1["size"] - 3 and s2["rank"] >= s2["size"] - 3:
            tag = "Scontro salvezza"
        elif abs(s1["points"] - s2["points"]) <= 2:
            tag = "Scontro diretto"
    return f"{base} • {tag}" if tag else base


def _build_rich_note(
    *,
    sport: str,
    comp_lbl: str,
    rnd: str,
    headline: str,
    t1_raw: str,
    t2_raw: str,
    t1: str,
    t2: str,
    h_rec: str,
    a_rec: str,
    h_rank: str,
    a_rank: str,
    venue: str,
    city: str,
    standings: dict[str, dict[str, Any]] | None = None,
    pair_key: tuple[str, str] | None = None,
) -> str:
    parts: list[str] = []

    if pair_key and pair_key in _RIVALRY_TRIVIA:
        parts.append(_RIVALRY_TRIVIA[pair_key])

    if comp_lbl == "NCAA Football" and rnd == "Bowl / Playoff" and headline:
        parts.append(f"Bowl/Playoff: {headline}")
    elif headline:
        parts.append(headline)

    if sport == "Calcio":
        if standings:
            st_txt = _format_soccer_standing_note(t1_raw, t2_raw, t1, t2, standings)
            if st_txt:
                parts.append(st_txt)
    else:
        if h_rec and a_rec:
            is_form = bool(re.fullmatch(r"[WLTD]{3,6}", h_rec.strip().upper()))
            lbl = "Forma" if is_form else "Record"
            parts.append(f"{lbl}: {h_rank}{t1} ({h_rec}) vs {a_rank}{t2} ({a_rec})")
        elif h_rank or a_rank:
            parts.append(f"Ranking: {h_rank}{t1} vs {a_rank}{t2}")

    if venue:
        v_txt = f"{venue} ({city})" if city and city.lower() not in venue.lower() else venue
        parts.append(f"Impianto: {v_txt}")
    return " • ".join(p for p in parts if p)


def _ordered_unique_pairs(cands: list[tuple[str, str] | None]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for k in cands:
        if k is not None and k not in out:
            out.append(k)
    return out


def _parse_espn_payload(
    data: dict[str, Any],
    cfg: AppConfig,
    sport: str,
    comp_lbl: str,
    fixtures_out: list[Fixture],
    slots_out: list[CalendarSlot],
    standings: dict[str, dict[str, Any]] | None = None,
) -> int:
    added = 0
    for ev in data.get("events") or []:
        ev_name = str(ev.get("name") or "").strip()
        dt_ev = _parse_iso_utc(str(ev.get("date") or ""))

        if sport == "Tennis":
            if ev_name and dt_ev and _in_buffer(cfg, dt_ev):
                d_loc = dt_ev.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                slots_out.append(
                    CalendarSlot(
                        sport="Tennis",
                        competition=ev_name,
                        date_local=d_loc,
                        source=f"espn_tennis_{comp_lbl.lower()}",
                        venues=extract_venue_tokens(ev_name, "Tennis") | {ev_name.lower()},
                        start_utc=dt_ev,
                        title=ev_name,
                        raw=ev_name,
                    )
                )
                added += 1
            for grp in ev.get("groupings") or []:
                for comp in grp.get("competitions") or []:
                    dt_c = _parse_iso_utc(str(comp.get("date") or ev.get("date") or ""))
                    comps = comp.get("competitors") or []
                    if not dt_c or not _in_buffer(cfg, dt_c) or len(comps) < 2:
                        continue
                    p1 = str((comps[0].get("athlete") or {}).get("displayName") or "").strip()
                    p2 = str((comps[1].get("athlete") or {}).get("displayName") or "").strip()
                    if not p1 or not p2 or "TBD" in (p1.upper(), p2.upper()):
                        continue
                    s1, s2 = p1.split()[-1], p2.split()[-1]
                    cands = [canon_pair(p1, p2, "Tennis")]
                    if len(s1) >= 4 and len(s2) >= 4 and s1.lower() not in _COMMON_SURNAMES and s2.lower() not in _COMMON_SURNAMES:
                        cands.append(canon_pair(s1, s2, "Tennis"))
                    keys = _ordered_unique_pairs(cands)
                    if not keys:
                        continue
                    d_rome = dt_c.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                    fixtures_out.append(
                        Fixture(
                            id=f"tennis:{d_rome}:{keys[0][0]}-{keys[0][1]}",
                            sport="Tennis",
                            competition=ev_name or comp_lbl,
                            start_utc=dt_c,
                            duration_min=_duration_for(cfg, "Tennis"),
                            home=p1,
                            away=p2,
                            source="espn_tennis",
                            pair_keys=keys,
                        )
                    )
                    added += 1
            continue

        if sport in ("Golf", "UFC & MMA"):
            if dt_ev and _in_buffer(cfg, dt_ev) and ev_name:
                d_loc = dt_ev.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                slots_out.append(
                    CalendarSlot(
                        sport=sport,
                        competition=comp_lbl if sport == "UFC & MMA" else (ev_name or comp_lbl),
                        date_local=d_loc,
                        source="espn_api",
                        venues={ev_name.lower()},
                        start_utc=dt_ev,
                        title=ev_name,
                        raw=ev_name,
                    )
                )
                added += 1
            continue

        season_type = (ev.get("season") or {}).get("type")
        if comp_lbl in ("NCAA Basket", "NCAA Basket Femminile") and season_type != 3:
            continue

        comps = ev.get("competitions") or []
        if not dt_ev or not _in_buffer(cfg, dt_ev) or not comps:
            continue
        c0 = comps[0]
        competitors = c0.get("competitors") or []
        if len(competitors) < 2:
            continue
        home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
        away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
        ht, at = home.get("team") or {}, away.get("team") or {}
        t1_raw = str(ht.get("displayName") or ht.get("name") or "").strip()
        t2_raw = str(at.get("displayName") or at.get("name") or "").strip()
        if not t1_raw or not t2_raw or "TBD" in (t1_raw.upper(), t2_raw.upper()):
            continue

        s1_raw = str(ht.get("shortDisplayName") or t1_raw).strip()
        s2_raw = str(at.get("shortDisplayName") or t2_raw).strip()
        is_crk = sport == "Cricket"
        t1_it = translate_team_it(t1_raw, is_cricket=is_crk)
        t2_it = translate_team_it(t2_raw, is_cricket=is_crk)
        keys = _ordered_unique_pairs([
            canon_pair(t1_raw, t2_raw, sport),
            canon_pair(t1_it, t2_it, sport),
            canon_pair(s1_raw, s2_raw, sport),
        ])
        if not keys:
            continue

        d_rome = dt_ev.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        if is_crk:
            slots_out.append(
                CalendarSlot(
                    sport="Cricket",
                    competition=comp_lbl,
                    date_local=d_rome,
                    source="espn_cricket_bbl",
                    venues={norm_team(t1_it, "Cricket"), norm_team(t2_it, "Cricket"), comp_lbl.lower()},
                    start_utc=dt_ev,
                    title=f"{t1_it} - {t2_it}",
                    raw=f"{comp_lbl} {t1_it} {t2_it}",
                )
            )

        wk_num = (ev.get("week") or {}).get("number")
        if comp_lbl == "NCAA Football" and season_type == 3:
            rnd = "Bowl / Playoff"
        elif comp_lbl in ("NCAA Basket", "NCAA Basket Femminile") and season_type == 3:
            rnd = "Playoff"
        elif wk_num and sport == "Football Americano":
            rnd = f"Week {wk_num}"
        elif sport in ("NBA", "Hockey su ghiaccio", "Baseball"):
            rnd = "Regular Season"
        else:
            rnd = ""

        notes = c0.get("notes") or []
        headline = str((notes[0] or {}).get("headline") or "").strip() if notes else ""
        h_rec = ((home.get("records") or [{}])[0] or {}).get("summary") or ""
        a_rec = ((away.get("records") or [{}])[0] or {}).get("summary") or ""
        v_obj = c0.get("venue") or {}
        venue = _clean_venue(str(v_obj.get("fullName") or ""), comp_lbl)
        city = str((v_obj.get("address") or {}).get("city") or "").strip()
        extra = _build_rich_note(
            sport=sport,
            comp_lbl=comp_lbl,
            rnd=rnd,
            headline=headline,
            t1_raw=t1_raw,
            t2_raw=t2_raw,
            t1=t1_it,
            t2=t2_it,
            h_rec=h_rec,
            a_rec=a_rec,
            h_rank=_rank_prefix(home),
            a_rank=_rank_prefix(away),
            venue=venue,
            city=city,
            standings=standings if sport == "Calcio" else None,
            pair_key=keys[0],
        )

        fixtures_out.append(
            Fixture(
                id=f"{sport.lower().replace(' ', '_')}:{d_rome}:{keys[0][0]}-{keys[0][1]}",
                sport=sport,
                competition=comp_lbl,
                start_utc=dt_ev,
                duration_min=_duration_for(cfg, sport),
                home=t1_it,
                away=t2_it,
                venue=venue,
                round_label=rnd,
                source="espn_api",
                pair_keys=keys,
                us_broadcasts=_extract_espn_broadcasts(c0, sport=sport),
                extra_note=extra,
            )
        )
        added += 1
    return added


async def fetch_espn_all(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], list[CalendarSlot], SourceReport]:
    t0 = time.monotonic()
    fixtures: list[Fixture] = []
    slots: list[CalendarSlot] = []
    leagues = _active_espn_leagues(cfg)
    days_ahead = int(cfg.defaults.get("fetch_days_ahead", 3))
    date_tokens = [
        (cfg.window_start_local + timedelta(days=d)).strftime("%Y%m%d")
        for d in range(-1, days_ahead + 1)
    ]

    payloads: list[tuple[str, str, str, dict[str, Any]]] = []
    active_soccer_paths: set[str] = set()
    errs: list[str] = []

    async def _one(path: str, sport: str, comp_lbl: str, extra_q: str, day_s: str) -> None:
        q = f"dates={day_s}{extra_q}" if "limit=" in extra_q else f"dates={day_s}&limit=200{extra_q}"
        url = f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?{q}"
        data = await client.get_json(url, timeout=9.0)
        if not isinstance(data, dict):
            if url in client.last_errors:
                errs.append(client.last_errors[url])
            return
        if not (data.get("events") or []):
            return
        payloads.append((path, sport, comp_lbl, data))
        if sport == "Calcio" and "uefa." not in path and "coppa" not in comp_lbl.lower() and "cup" not in comp_lbl.lower() and "copa" not in comp_lbl.lower() and "pokal" not in comp_lbl.lower() and "coupe" not in comp_lbl.lower():
            active_soccer_paths.add(path)

    await asyncio.gather(
        *(_one(p, s, c, eq, d_s) for p, s, c, eq in leagues for d_s in date_tokens),
        return_exceptions=True,
    )

    standings_by_path: dict[str, dict[str, dict[str, Any]]] = {}
    if active_soccer_paths:
        async def _st(path: str) -> None:
            url = f"https://site.api.espn.com/apis/v2/sports/{path}/standings"
            data = await client.get_json(url, timeout=8.0)
            if isinstance(data, dict):
                parsed = _parse_standings_entries(data)
                if parsed:
                    standings_by_path[path] = parsed

        await asyncio.gather(*(_st(p) for p in active_soccer_paths), return_exceptions=True)

    raw_ok = 0
    for path, sport, comp_lbl, data in payloads:
        raw_ok += _parse_espn_payload(
            data, cfg, sport, comp_lbl, fixtures, slots, standings_by_path.get(path)
        )

    crk_data = await client.get_json(
        "https://site.web.api.espn.com/apis/site/v2/sports/cricket/scorepanel",
        timeout=10.0,
    )
    if not isinstance(crk_data, dict):
        crk_data = await client.get_json(
            "https://site.api.espn.com/apis/site/v2/sports/cricket/scorepanel",
            timeout=10.0,
        )
    if isinstance(crk_data, dict):
        now_utc = cfg.now_local.astimezone(timezone.utc)
        for sc in crk_data.get("scores") or []:
            lg_name = str(((sc.get("leagues") or [{}])[0]).get("name") or "Cricket").strip()
            if _EXCLUDED_CRICKET_RE.search(lg_name):
                continue
            for ev in sc.get("events") or []:
                c0 = (ev.get("competitions") or [{}])[0]
                dt_c = _parse_iso_utc(str(ev.get("date") or c0.get("date") or ""))
                dt_end = _parse_iso_utc(str(ev.get("endDate") or c0.get("endDate") or ""))
                comps = c0.get("competitors") or []
                if not dt_c or len(comps) < 2:
                    continue
                t1_raw = str((comps[0].get("team") or {}).get("displayName") or "").strip()
                t2_raw = str((comps[1].get("team") or {}).get("displayName") or "").strip()
                if not t1_raw or not t2_raw:
                    continue
                t1 = translate_team_it(t1_raw, is_cricket=True)
                t2 = translate_team_it(t2_raw, is_cricket=True)
                pair = canon_pair(t1, t2, "Cricket")
                venue = str((c0.get("venue") or {}).get("fullName") or "").strip()
                ev_class_txt = str(((ev.get("class") or {}).get("generalClassCard") or (ev.get("class") or {}).get("name") or ""))
                ev_fmt_txt = str(ev.get("matchFormat") or c0.get("format") or "")
                ev_meta_txt = f"{lg_name} {ev_class_txt} {ev_fmt_txt} {ev.get('name') or ''} {ev.get('shortName') or ''} {c0.get('description') or ''} {(c0.get('type') or {}).get('text') or ''}"
                is_test = bool(re.search(r"\btest\b", ev_meta_txt, re.I)) or (
                    not _LIMITED_OVERS_CRICKET_RE.search(ev_meta_txt)
                    and dt_end is not None
                    and (dt_end - dt_c).total_seconds() >= 72 * 3600
                )
                state = str(((c0.get("status") or {}).get("type") or {}).get("state") or "").lower()

                if is_test:
                    num_days = min(5, max(1, (dt_end.date() - dt_c.date()).days + 1)) if dt_end else 5
                    g1 = "|".join(sorted({t1_raw.lower(), t1.lower()}))
                    g2 = "|".join(sorted({t2_raw.lower(), t2.lower()}))
                    for day_off in range(num_days):
                        dt_day = dt_c + timedelta(days=day_off)
                        if not _in_buffer(cfg, dt_day):
                            continue
                        if state == "post" and dt_day > now_utc:
                            continue
                        d_rome = dt_day.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                        day_lbl = f"Test Day {day_off + 1}"
                        slots.append(
                            CalendarSlot(
                                sport="Cricket",
                                competition=f"{lg_name} • {day_lbl}" if "test" not in lg_name.lower() else f"{lg_name} • Day {day_off + 1}",
                                date_local=d_rome,
                                source="espn_cricket_test",
                                venues={g1, g2},
                                start_utc=dt_day,
                                title=f"{t1} - {t2} ({day_lbl})",
                                raw=f"{lg_name} {t1_raw} {t2_raw} {day_lbl}",
                            )
                        )
                        if pair:
                            fixtures.append(
                                Fixture(
                                    id=f"cricket:{d_rome}:{pair[0]}-{pair[1]}",
                                    sport="Cricket",
                                    competition=lg_name,
                                    start_utc=dt_day,
                                    duration_min=450,
                                    home=t1,
                                    away=t2,
                                    venue=venue,
                                    round_label=f"Day {day_off + 1}",
                                    source="espn_cricket_test",
                                    pair_keys=[pair],
                                    extra_note=f"Impianto: {venue}" if venue else "",
                                )
                            )
                            raw_ok += 1
                    continue

                if not _in_buffer(cfg, dt_c):
                    continue
                d_rome = dt_c.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                fmt_lbl = "T20 Internazionale" if re.search(r"\bt20i?\b", ev_meta_txt, re.I) and "big bash" not in lg_name.lower() and "super smash" not in lg_name.lower() else lg_name
                slots.append(
                    CalendarSlot(
                        sport="Cricket",
                        competition=fmt_lbl,
                        date_local=d_rome,
                        source="espn_cricket",
                        venues={norm_team(t1, "Cricket"), norm_team(t2, "Cricket"), lg_name.lower()},
                        session_tag=extract_session_tag(str(ev.get("name") or "")),
                        start_utc=dt_c,
                        title=f"{t1} - {t2}",
                        raw=f"{fmt_lbl} {t1} {t2}",
                    )
                )
                if pair:
                    fixtures.append(
                        Fixture(
                            id=f"cricket:{d_rome}:{pair[0]}-{pair[1]}",
                            sport="Cricket",
                            competition=fmt_lbl,
                            start_utc=dt_c,
                            duration_min=_duration_for(cfg, "Cricket"),
                            home=t1,
                            away=t2,
                            venue=venue,
                            source="espn_cricket",
                            pair_keys=[pair],
                            extra_note=f"Impianto: {venue}" if venue else "",
                        )
                    )
                    raw_ok += 1

    uniq: dict[str, Fixture] = {}
    for fx in fixtures:
        prev = uniq.get(fx.id)
        if prev is None:
            uniq[fx.id] = fx
        else:
            prev.us_broadcasts.update(fx.us_broadcasts)
            for k in fx.pair_keys:
                if k not in prev.pair_keys:
                    prev.pair_keys.append(k)
            if len(fx.extra_note) > len(prev.extra_note):
                prev.extra_note = fx.extra_note

    rep = SourceReport(
        key="espn_api",
        kind="fixture",
        raw_items=raw_ok,
        latency_ms=int((time.monotonic() - t0) * 1000),
        error=errs[0] if raw_ok == 0 and errs else "",
    )
    return list(uniq.values()), slots, rep


async def fetch_nhl_official(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    out: list[Fixture] = []
    seen_ids: set[str] = set()
    start_s = (cfg.window_start_local - timedelta(days=1)).strftime("%Y-%m-%d")
    url = f"https://api-web.nhle.com/v1/schedule/{start_s}"
    data = await client.get_json(url, timeout=8.0)
    err = "" if isinstance(data, dict) else client.last_errors.get(url, "")

    if isinstance(data, dict):
        for week_blk in data.get("gameWeek") or []:
            for g in week_blk.get("games") or []:
                dt_g = _parse_iso_utc(str(g.get("startTimeUTC") or ""))
                if not dt_g or not _in_buffer(cfg, dt_g):
                    continue
                ht = g.get("homeTeam") or {}
                at = g.get("awayTeam") or {}
                h_name = f"{(ht.get('placeName') or {}).get('default', '')} {(ht.get('commonName') or {}).get('default', '')}".strip()
                a_name = f"{(at.get('placeName') or {}).get('default', '')} {(at.get('commonName') or {}).get('default', '')}".strip()
                h_short = str((ht.get("commonName") or {}).get("default") or "").strip()
                a_short = str((at.get("commonName") or {}).get("default") or "").strip()
                keys = _ordered_unique_pairs([
                    canon_pair(h_name, a_name, "Hockey su ghiaccio"),
                    canon_pair(h_short, a_short, "Hockey su ghiaccio"),
                ])
                if not keys:
                    continue
                d_rome = dt_g.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                fx_id = f"hockey_su_ghiaccio:{d_rome}:{keys[0][0]}-{keys[0][1]}"
                if fx_id in seen_ids:
                    continue
                seen_ids.add(fx_id)
                venue = str((g.get("venue") or {}).get("default") or "")
                nets: set[str] = set()
                for b in (g.get("tvBroadcasts") or []):
                    nm = str(b.get("network") or "").strip().upper()
                    cc = str(b.get("countryCode") or "").strip().upper()
                    if not nm:
                        continue
                    if any(p in nm for p in _SKIP_NA_PRIME_NETS) and cc != "IT":
                        continue
                    nets.add(nm)
                out.append(
                    Fixture(
                        id=fx_id,
                        sport="Hockey su ghiaccio",
                        competition="NHL",
                        start_utc=dt_g,
                        duration_min=_duration_for(cfg, "Hockey su ghiaccio"),
                        home=h_name,
                        away=a_name,
                        venue=venue,
                        round_label="Regular Season",
                        source="nhl_api",
                        pair_keys=keys,
                        us_broadcasts=nets,
                        extra_note=f"Impianto: {venue}" if venue else "",
                    )
                )
    return out, SourceReport(key="nhl_api", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=err if not out else "")


async def fetch_shl_swehockey(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    """SHL Svezia: stats.swehockey.se (data STRICT sulla riga) + fallback TheSportsDB."""
    t0 = time.monotonic()
    out: list[Fixture] = []
    seen_ids: set[str] = set()
    home_url = "https://stats.swehockey.se/"
    home_html = await client.get_text(home_url, timeout=10.0, impersonate=True)

    sched_url = ""
    if home_html:
        for a_el in BeautifulSoup(home_html, "html.parser").find_all("a", href=True):
            txt = re.sub(r"\s+", " ", a_el.get_text(" ", strip=True)).strip()
            href = str(a_el["href"]).strip()
            if "/ScheduleAndResults/" not in href:
                continue
            if not (re.search(r"\bshl\b", txt, re.I) or "/shl" in href.lower()):
                continue
            if re.search(r"\b(?:sdhl|u20|j20|j18|u18|play\s*off|kval|hockeyallsvenskan)\b", txt, re.I):
                continue
            cand = urljoin(home_url, href)
            cand = re.sub(r"/(?:Overview|Live/Games|Standings)/", "/Schedule/", cand, flags=re.I)
            sched_url = cand
            break

    if sched_url:
        html = await client.get_text(sched_url, timeout=10.0, impersonate=True)
        if html:
            for tr in BeautifulSoup(html, "html.parser").find_all("tr"):
                row_txt = re.sub(r"\s+", " ", tr.get_text(" ", strip=True)).strip()
                if " - " not in row_txt or _SHL_SKIP_ROW_RE.search(row_txt):
                    continue
                cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all("td")]
                # Data e ora DEVONO essere in celle dedicate della riga (evita qualsiasi bleed da header/tabelle vicine!)
                row_date = next((c for c in cols if re.fullmatch(r"202\d-\d{2}-\d{2}", c)), "")
                time_col = next((c for c in cols if re.fullmatch(r"\d{2}:\d{2}", c)), "")
                if not row_date or not time_col:
                    continue
                hh, mm = int(time_col[:2]), int(time_col[3:])
                if not (11 <= hh <= 22):
                    continue
                match_col = next(
                    (c for c in cols if re.search(r"^[A-Za-zÅÄÖåäöéÉ.\-0-9\s]+\s+-\s+[A-Za-zÅÄÖåäöéÉ.\-0-9\s]+$", c) and len(c) >= 8),
                    "",
                )
                if not match_col:
                    continue
                h_raw, a_raw = [x.strip() for x in match_col.split(" - ", 1)]
                try:
                    dt_utc = datetime.strptime(f"{row_date} {hh:02d}:{mm:02d}", "%Y-%m-%d %H:%M").replace(tzinfo=SE_TZ).astimezone(timezone.utc)
                except ValueError:
                    continue
                if not _in_buffer(cfg, dt_utc):
                    continue
                pair = canon_pair(h_raw, a_raw, "Hockey su ghiaccio")
                if not pair:
                    continue
                d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                fx_id = f"hockey_su_ghiaccio:{d_rome}:shl_{pair[0]}-{pair[1]}"
                if fx_id in seen_ids:
                    continue
                seen_ids.add(fx_id)
                venue = cols[-1] if len(cols) >= 4 and len(cols[-1]) >= 4 and not re.search(r"\d{2}:\d{2}|\(\d+-\d+\)", cols[-1]) else ""
                out.append(
                    Fixture(
                        id=fx_id,
                        sport="Hockey su ghiaccio",
                        competition="SHL",
                        start_utc=dt_utc,
                        duration_min=_duration_for(cfg, "Hockey su ghiaccio"),
                        home=h_raw,
                        away=a_raw,
                        venue=venue,
                        source="shl_swehockey",
                        pair_keys=[pair],
                        us_broadcasts={"TV4 PLAY"},
                        extra_note=f"Impianto: {venue}" if venue else "",
                    )
                )

    if not out:
        days_ahead = int(cfg.defaults.get("fetch_days_ahead", 3))
        dates = [(cfg.window_start_local + timedelta(days=d)).strftime("%Y-%m-%d") for d in range(days_ahead)]
        urls = [f"https://www.thesportsdb.com/api/v1/json/3/eventsday.php?d={d_s}&s=Ice_Hockey" for d_s in dates]
        res = await asyncio.gather(*(client.get_json(u, timeout=8.0) for u in urls), return_exceptions=True)
        for data in res:
            if not isinstance(data, dict):
                continue
            for ev in (data.get("events") or []):
                if not isinstance(ev, dict):
                    continue
                lg = str(ev.get("strLeague") or "").strip()
                if not _SHL_LEAGUE_RE.search(lg):
                    continue
                h_raw = str(ev.get("strHomeTeam") or "").strip()
                a_raw = str(ev.get("strAwayTeam") or "").strip()
                if not h_raw or not a_raw:
                    continue
                dt_s = str(ev.get("strTimestamp") or "").strip()
                if not dt_s and ev.get("dateEvent"):
                    dt_s = f"{ev['dateEvent']}T{str(ev.get('strTime') or '18:00:00')[:8]}Z"
                dt_utc = _parse_iso_utc(dt_s)
                if not dt_utc or not _in_buffer(cfg, dt_utc):
                    continue
                if not (11 <= dt_utc.astimezone(SE_TZ).hour <= 22):
                    continue
                pair = canon_pair(h_raw, a_raw, "Hockey su ghiaccio")
                if not pair:
                    continue
                d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                fx_id = f"hockey_su_ghiaccio:{d_rome}:shl_{pair[0]}-{pair[1]}"
                if fx_id in seen_ids:
                    continue
                seen_ids.add(fx_id)
                venue = str(ev.get("strVenue") or "").strip()
                out.append(
                    Fixture(
                        id=fx_id,
                        sport="Hockey su ghiaccio",
                        competition="SHL",
                        start_utc=dt_utc,
                        duration_min=_duration_for(cfg, "Hockey su ghiaccio"),
                        home=h_raw,
                        away=a_raw,
                        venue=venue,
                        source="shl_swehockey",
                        pair_keys=[pair],
                        us_broadcasts={"TV4 PLAY"},
                        extra_note=f"Impianto: {venue}" if venue else "",
                    )
                )

    return out, SourceReport(key="shl_swehockey", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_icehl_thesportsdb(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport | None]:
    """win2day ICE Hockey League: Game Center ufficiale eishockey.at + fallback TheSportsDB."""
    t0 = time.monotonic()
    out: list[Fixture] = []
    seen_ids: set[str] = set()

    gc_url = "https://www.eishockey.at/game-center/win2day-ice-hockey-league"
    gc_html = await client.get_text(gc_url, timeout=9.0, impersonate=True)
    if gc_html and len(gc_html) >= 500:
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in BeautifulSoup(gc_html, "html.parser").get_text("\n").splitlines() if ln.strip()]
        for i, ln in enumerate(lines):
            mdt = re.search(r"\b(\d{2})\.(\d{2})\.(202\d)\s*[·•,|-]?\s*(\d{2}):(\d{2})\b", ln)
            if not mdt:
                continue
            try:
                dt_utc = datetime(int(mdt.group(3)), int(mdt.group(2)), int(mdt.group(1)), int(mdt.group(4)), int(mdt.group(5)), tzinfo=AT_TZ).astimezone(timezone.utc)
            except ValueError:
                continue
            if not _in_buffer(cfg, dt_utc):
                continue
            blk = lines[max(0, i - 1):min(len(lines), i + 7)]
            teams_cand: list[str] = []
            for c_ln in blk:
                if _ICEHL_CLUB_RE.search(c_ln) and not re.search(r"\d{2}\.\d{2}\.202\d|\b\d{1,2}\s*:\s*\d{1,2}\b", c_ln):
                    if c_ln not in teams_cand:
                        teams_cand.append(c_ln)
                if len(teams_cand) == 2:
                    break
            if len(teams_cand) < 2:
                continue
            h_raw, a_raw = teams_cand[0], teams_cand[1]
            pair = canon_pair(h_raw, a_raw, "Hockey su ghiaccio")
            if not pair:
                continue
            d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
            fx_id = f"hockey_su_ghiaccio:{d_rome}:icehl_{pair[0]}-{pair[1]}"
            if fx_id in seen_ids:
                continue
            seen_ids.add(fx_id)
            out.append(
                Fixture(
                    id=fx_id,
                    sport="Hockey su ghiaccio",
                    competition="ICE Hockey League",
                    start_utc=dt_utc,
                    duration_min=_duration_for(cfg, "Hockey su ghiaccio"),
                    home=h_raw,
                    away=a_raw,
                    source="icehl_api",
                    pair_keys=[pair],
                )
            )

    if not out:
        days_ahead = int(cfg.defaults.get("fetch_days_ahead", 3))
        dates = [(cfg.window_start_local + timedelta(days=d)).strftime("%Y-%m-%d") for d in range(days_ahead)]
        urls = [f"https://www.thesportsdb.com/api/v1/json/3/eventsday.php?d={d_s}&s=Ice_Hockey" for d_s in dates]
        res = await asyncio.gather(*(client.get_json(u, timeout=8.0) for u in urls), return_exceptions=True)
        for data in res:
            if not isinstance(data, dict):
                continue
            for ev in (data.get("events") or []):
                if not isinstance(ev, dict):
                    continue
                lg = str(ev.get("strLeague") or "").strip()
                h_raw = str(ev.get("strHomeTeam") or "").strip()
                a_raw = str(ev.get("strAwayTeam") or "").strip()
                if not h_raw or not a_raw:
                    continue
                if not (_ICEHL_LEAGUE_RE.search(lg) or _ICEHL_CLUB_RE.search(f"{h_raw} {a_raw}")):
                    continue
                dt_s = str(ev.get("strTimestamp") or "").strip()
                if not dt_s and ev.get("dateEvent"):
                    dt_s = f"{ev['dateEvent']}T{str(ev.get('strTime') or '18:15:00')[:8]}Z"
                dt_utc = _parse_iso_utc(dt_s)
                if not dt_utc or not _in_buffer(cfg, dt_utc):
                    continue
                pair = canon_pair(h_raw, a_raw, "Hockey su ghiaccio")
                if not pair:
                    continue
                d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                fx_id = f"hockey_su_ghiaccio:{d_rome}:icehl_{pair[0]}-{pair[1]}"
                if fx_id in seen_ids:
                    continue
                seen_ids.add(fx_id)
                venue = str(ev.get("strVenue") or "").strip()
                out.append(
                    Fixture(
                        id=fx_id,
                        sport="Hockey su ghiaccio",
                        competition="ICE Hockey League",
                        start_utc=dt_utc,
                        duration_min=_duration_for(cfg, "Hockey su ghiaccio"),
                        home=h_raw,
                        away=a_raw,
                        venue=venue,
                        source="icehl_api",
                        pair_keys=[pair],
                        extra_note=f"Impianto: {venue}" if venue else "",
                    )
                )

    if not out:
        return out, None
    return out, SourceReport(key="icehl_api", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_mlb_official(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport | None]:
    if cfg.now_local.month in (12, 1):
        return [], None
    t0 = time.monotonic()
    s_d = (cfg.window_start_local - timedelta(days=1)).strftime("%Y-%m-%d")
    e_d = (cfg.window_end_local + timedelta(days=1)).strftime("%Y-%m-%d")
    url = f"https://statsapi.mlb.com/api/v1/schedule?sportId=1&startDate={s_d}&endDate={e_d}"
    data = await client.get_json(url, timeout=8.0)
    err = "" if isinstance(data, dict) else client.last_errors.get(url, "")
    out: list[Fixture] = []
    if isinstance(data, dict):
        for date_blk in data.get("dates") or []:
            for g in date_blk.get("games") or []:
                dt_g = _parse_iso_utc(str(g.get("gameDate") or ""))
                teams = g.get("teams") or {}
                h = str(((teams.get("home") or {}).get("team") or {}).get("name") or "").strip()
                a = str(((teams.get("away") or {}).get("team") or {}).get("name") or "").strip()
                pair = canon_pair(h, a, "Baseball")
                if dt_g and _in_buffer(cfg, dt_g) and pair:
                    d_rome = dt_g.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                    venue = str((g.get("venue") or {}).get("name") or "")
                    out.append(
                        Fixture(
                            id=f"baseball:{d_rome}:{pair[0]}-{pair[1]}",
                            sport="Baseball",
                            competition="MLB",
                            start_utc=dt_g,
                            duration_min=_duration_for(cfg, "Baseball"),
                            home=h,
                            away=a,
                            venue=venue,
                            source="mlb_statsapi",
                            pair_keys=[pair],
                            extra_note=f"Impianto: {venue}" if venue else "",
                        )
                    )
    return out, SourceReport(key="mlb_statsapi", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error=err if not out else "")


async def fetch_euroleague_api(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    seas_yr = cfg.now_local.year if cfg.now_local.month >= 8 else cfg.now_local.year - 1
    out: list[Fixture] = []
    errs: list[str] = []
    for code, comp_lbl in (("E", "Eurolega"), ("U", "Eurocup")):
        url = f"https://api-live.euroleague.net/v2/competitions/{code}/seasons/{code}{seas_yr}/games?limit=600"
        raw_b = await client.get_bytes_cached(url, timeout=12.0, max_age_sec=21600, persist_blob=True)
        if not raw_b:
            if url in client.last_errors:
                errs.append(f"{code}:{client.last_errors[url]}")
            continue
        try:
            data = json.loads(raw_b.decode("utf-8", errors="replace"))
        except Exception:
            errs.append(f"{code}:JSONDecodeError")
            continue
        games = data.get("data", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
        for g in games:
            dt_s = str(g.get("utcDate") or g.get("date") or "").strip()
            dt_g = _parse_iso_utc(dt_s)
            if not dt_g and dt_s:
                try:
                    dt_g = datetime.fromisoformat(dt_s[:19]).replace(tzinfo=cfg.display_tz).astimezone(timezone.utc)
                except ValueError:
                    dt_g = None
            local_obj = g.get("local") or {}
            road_obj = g.get("road") or {}
            local_club = local_obj.get("club") or {}
            road_club = road_obj.get("club") or {}
            h_raw = str(local_club.get("name") or "").strip()
            a_raw = str(road_club.get("name") or "").strip()
            h_editorial = str(local_club.get("editorialName") or "").strip()
            a_editorial = str(road_club.get("editorialName") or "").strip()
            h_it = _canon_euroleague_name(h_raw or h_editorial)
            a_it = _canon_euroleague_name(a_raw or a_editorial)
            keys = _ordered_unique_pairs([
                canon_pair(h_it, a_it, "Basket"),
                canon_pair(h_raw, a_raw, "Basket"),
                canon_pair(h_editorial, a_editorial, "Basket"),
            ])
            if dt_g and _in_buffer(cfg, dt_g) and keys:
                d_rome = dt_g.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                v_obj = g.get("venue") or g.get("arena") or local_club.get("arena") or {}
                venue = str(v_obj.get("name") or "") if isinstance(v_obj, dict) else str(v_obj or "")
                venue = venue.strip()
                rnd_raw = g.get("round")
                if isinstance(rnd_raw, dict):
                    rnd_lbl = str(rnd_raw.get("name") or "").strip()
                elif rnd_raw not in (None, ""):
                    rnd_lbl = f"Giornata {rnd_raw}"
                else:
                    rnd_lbl = ""
                out.append(
                    Fixture(
                        id=f"basket:{d_rome}:{keys[0][0]}-{keys[0][1]}",
                        sport="Basket",
                        competition=comp_lbl,
                        start_utc=dt_g,
                        duration_min=_duration_for(cfg, "Basket"),
                        home=h_it,
                        away=a_it,
                        venue=venue,
                        round_label=rnd_lbl,
                        source="euroleague_api",
                        pair_keys=keys,
                        extra_note=f"Impianto: {venue}" if venue else "",
                    )
                )
    return out, SourceReport(key="euroleague_api", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000), error="; ".join(errs) if not out and errs else "")


async def fetch_openligadb(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    """OpenLigaDB (100% gratis, zero API key): DEL Hockey, CHL, Bundesliga, Premier, Eredivisie, UEFA."""
    t0 = time.monotonic()
    out: list[Fixture] = []
    seen_ids: set[str] = set()
    errs: list[str] = []

    leagues_url = "https://api.openligadb.de/getavailableleagues"
    raw_lg = await client.get_bytes_cached(leagues_url, timeout=10.0, max_age_sec=43200, persist_blob=True)
    if not raw_lg:
        return out, SourceReport(
            key="openligadb",
            kind="fixture",
            raw_items=0,
            latency_ms=int((time.monotonic() - t0) * 1000),
            error=client.last_errors.get(leagues_url, "nessuna risposta"),
        )

    try:
        all_leagues = json.loads(raw_lg.decode("utf-8", errors="replace"))
    except Exception:
        return out, SourceReport(key="openligadb", kind="fixture", raw_items=0, latency_ms=int((time.monotonic() - t0) * 1000), error="JSONDecodeError")

    seas_yr = cfg.now_local.year if cfg.now_local.month >= 7 else cfg.now_local.year - 1
    chosen: dict[str, tuple[str, str, str, str]] = {}
    for lg in (all_leagues if isinstance(all_leagues, list) else []):
        if not isinstance(lg, dict):
            continue
        sc = str(lg.get("leagueShortcut") or "").strip().lower()
        ls = str(lg.get("leagueSeason") or "").strip()
        if sc not in _OPENLIGA_TARGETS or not ls:
            continue
        m_yr = re.match(r"^(202\d)", ls)
        if not m_yr:
            continue
        yr_n = int(m_yr.group(1))
        if yr_n not in (seas_yr, cfg.now_local.year):
            continue
        sp, comp_lbl = _OPENLIGA_TARGETS[sc]
        prev = chosen.get(comp_lbl)
        if prev is None or ls > prev[1]:
            chosen[comp_lbl] = (sc, ls, sp, comp_lbl)

    async def _one_league(sc: str, ls: str, sp: str, comp_lbl: str) -> None:
        url = f"https://api.openligadb.de/getmatchdata/{sc}/{ls}"
        raw_b = await client.get_bytes_cached(url, timeout=10.0, max_age_sec=21600, persist_blob=True)
        if not raw_b:
            if url in client.last_errors:
                errs.append(f"{sc}:{client.last_errors[url]}")
            return
        try:
            matches = json.loads(raw_b.decode("utf-8", errors="replace"))
        except Exception:
            errs.append(f"{sc}:JSONDecodeError")
            return
        for mt in (matches if isinstance(matches, list) else []):
            if not isinstance(mt, dict):
                continue
            dt_g = _parse_iso_utc(str(mt.get("matchDateTimeUTC") or ""))
            if not dt_g or not _in_buffer(cfg, dt_g):
                continue
            t1_raw = str((mt.get("team1") or {}).get("teamName") or "").strip()
            t2_raw = str((mt.get("team2") or {}).get("teamName") or "").strip()
            if not t1_raw or not t2_raw:
                continue
            t1 = translate_team_it(t1_raw)
            t2 = translate_team_it(t2_raw)
            keys = _ordered_unique_pairs([
                canon_pair(t1, t2, sp),
                canon_pair(t1_raw, t2_raw, sp),
            ])
            if not keys:
                continue
            d_rome = dt_g.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
            fx_id = f"{sp.lower().replace(' ', '_')}:{d_rome}:{keys[0][0]}-{keys[0][1]}"
            if fx_id in seen_ids:
                continue
            seen_ids.add(fx_id)
            loc = mt.get("location") or {}
            venue = str(loc.get("locationStadium") or "").strip()
            city = str(loc.get("locationCity") or "").strip()
            rnd_raw = str((mt.get("group") or {}).get("groupName") or "").strip()
            rnd = re.sub(r"^(\d+)\.\s*Spieltag$", r"Giornata \1", rnd_raw, flags=re.I)
            note_parts = []
            if keys[0] in _RIVALRY_TRIVIA:
                note_parts.append(_RIVALRY_TRIVIA[keys[0]])
            if venue:
                note_parts.append(f"Impianto: {venue} ({city})" if city and city.lower() not in venue.lower() else f"Impianto: {venue}")
            out.append(
                Fixture(
                    id=fx_id,
                    sport=sp,
                    competition=comp_lbl,
                    start_utc=dt_g,
                    duration_min=_duration_for(cfg, sp),
                    home=t1,
                    away=t2,
                    venue=venue,
                    round_label=rnd if rnd and len(rnd) <= 28 else "",
                    source="openligadb",
                    pair_keys=keys,
                    extra_note=" • ".join(note_parts),
                )
            )

    await asyncio.gather(*(_one_league(*vals) for vals in chosen.values()), return_exceptions=True)

    return out, SourceReport(
        key="openligadb",
        kind="fixture",
        raw_items=len(out),
        latency_ms=int((time.monotonic() - t0) * 1000),
        error="; ".join(errs) if not out and errs else "",
    )


async def fetch_jolpica_f1(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[CalendarSlot], SourceReport | None]:
    if cfg.now_local.month in (12, 1):
        return [], None
    t0 = time.monotonic()
    slots: list[CalendarSlot] = []
    yr = cfg.now_local.year
    url = f"https://api.jolpi.ca/ergast/f1/{yr}.json"
    data = await client.get_json(url, timeout=8.0, headers={"User-Agent": "GuidaTVSportivaBot/2.0"})
    err = "" if isinstance(data, dict) else client.last_errors.get(url, "")
    if isinstance(data, dict):
        races = (((data.get("MRData") or {}).get("RaceTable") or {}).get("Races")) or []
        win_start_s = cfg.window_start_local.strftime("%Y-%m-%d")
        win_end_s = cfg.window_end_local.strftime("%Y-%m-%d")
        for race in races:
            r_name = str(race.get("raceName") or "Formula 1").strip()
            r_date = str(race.get("date") or "")[:10]
            if not r_date:
                continue
            try:
                rd = datetime.strptime(r_date, "%Y-%m-%d").date()
            except ValueError:
                continue
            for off in (-2, -1, 0):
                d_s = (rd + timedelta(days=off)).strftime("%Y-%m-%d")
                if win_start_s <= d_s <= win_end_s:
                    slots.append(
                        CalendarSlot(
                            sport="Motorsport",
                            competition=f"Formula 1 • {r_name}",
                            date_local=d_s,
                            source="jolpica_f1",
                            venues={r_name.lower(), "formula 1", "f1", "gp " + r_name.lower().replace(" grand prix", "")},
                            subdisc="f1",
                            title=r_name,
                            raw=r_name,
                        )
                    )
    return slots, SourceReport(key="jolpica_f1", kind="fixture", raw_items=len(slots), latency_ms=int((time.monotonic() - t0) * 1000), error=err if not slots else "")


async def fetch_all_sport_apis(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], list[CalendarSlot], list[SourceReport]]:
    (
        (espn_fx, espn_slots, espn_rep),
        (nhl_fx, nhl_rep),
        (shl_fx, shl_rep),
        (icehl_fx, icehl_rep),
        (mlb_fx, mlb_rep),
        (el_fx, el_rep),
        (oldb_fx, oldb_rep),
        (f1_slots, f1_rep),
    ) = await asyncio.gather(
        fetch_espn_all(client, cfg),
        fetch_nhl_official(client, cfg),
        fetch_shl_swehockey(client, cfg),
        fetch_icehl_thesportsdb(client, cfg),
        fetch_mlb_official(client, cfg),
        fetch_euroleague_api(client, cfg),
        fetch_openligadb(client, cfg),
        fetch_jolpica_f1(client, cfg),
    )

    all_fx = espn_fx + nhl_fx + shl_fx + icehl_fx + mlb_fx + el_fx + oldb_fx
    all_slots = espn_slots + f1_slots
    reports = [r for r in (espn_rep, nhl_rep, shl_rep, icehl_rep, mlb_rep, el_rep, oldb_rep, f1_rep) if r is not None]
    return all_fx, all_slots, reports
