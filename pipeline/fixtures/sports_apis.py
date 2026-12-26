# pipeline/fixtures/sports_apis.py
from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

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

ESPN_DAILY_LEAGUES: list[tuple[str, str, str, str]] = [
    ("soccer/ita.1", "Calcio", "Serie A", ""),
    ("soccer/ita.2", "Calcio", "Serie BKT", ""),
    ("soccer/ita.3", "Calcio", "Serie C NOW", ""),
    ("soccer/ita.coppa_italia", "Calcio", "Coppa Italia", ""),
    ("soccer/eng.1", "Calcio", "Premier League", ""),
    ("soccer/eng.2", "Calcio", "EFL Championship", ""),
    ("soccer/eng.fa", "Calcio", "FA Cup", ""),
    ("soccer/eng.league_cup", "Calcio", "Coppa di Lega Inglese", ""),
    ("soccer/esp.1", "Calcio", "LaLiga", ""),
    ("soccer/esp.copa_del_rey", "Calcio", "Coppa del Re", ""),
    ("soccer/ger.1", "Calcio", "Bundesliga", ""),
    ("soccer/ger.dfb_pokal", "Calcio", "Coppa di Germania", ""),
    ("soccer/fra.1", "Calcio", "Ligue 1", ""),
    ("soccer/fra.coupe_de_france", "Calcio", "Coppa di Francia", ""),
    ("soccer/por.1", "Calcio", "Liga Portugal", ""),
    ("soccer/ned.1", "Calcio", "Eredivisie", ""),
    ("soccer/bel.1", "Calcio", "Jupiler Pro League", ""),
    ("soccer/sco.1", "Calcio", "Scottish Premiership", ""),
    ("soccer/tur.1", "Calcio", "Campionato Turco", ""),
    ("soccer/tur.cup", "Calcio", "Coppa di Turchia", ""),
    ("soccer/uefa.champions", "Calcio", "Champions League", ""),
    ("soccer/uefa.wchampions", "Calcio", "Champions League Femminile", ""),
    ("soccer/uefa.europa", "Calcio", "Europa League", ""),
    ("soccer/uefa.europa.conf", "Calcio", "Conference League", ""),
    ("soccer/uefa.nations", "Calcio", "Nations League", ""),
    ("soccer/bra.1", "Calcio", "Brasileirão", ""),
    ("soccer/arg.1", "Calcio", "Campionato Argentino", ""),
    ("basketball/nba", "NBA", "NBA", ""),
    ("basketball/mens-college-basketball", "Basket", "NCAA Basket", "&groups=50&limit=365"),
    ("football/nfl", "Football Americano", "NFL", ""),
    ("football/college-football", "Football Americano", "NCAA Football", "&groups=80&limit=200"),
    ("hockey/nhl", "Hockey su ghiaccio", "NHL", ""),
    ("baseball/mlb", "Baseball", "MLB", ""),
    ("cricket/8044", "Cricket", "Big Bash League", ""),
    ("rugby/270557", "Rugby", "United Rugby Championship", ""),
    ("rugby/271937", "Rugby", "Champions Cup", ""),
    ("rugby/272073", "Rugby", "Challenge Cup", ""),
    ("rugby/270559", "Rugby", "Top 14", ""),
    ("rugby/267979", "Rugby", "Premiership Rugby", ""),
    ("rugby/180659", "Rugby", "Sei Nazioni", ""),
    ("tennis/atp", "Tennis", "ATP", ""),
    ("tennis/wta", "Tennis", "WTA", ""),
    ("golf/pga", "Golf", "PGA Tour", ""),
    ("golf/lpga", "Golf", "LPGA Tour", ""),
    ("golf/eur", "Golf", "DP World Tour", ""),
    ("mma/ufc", "UFC & MMA", "UFC", ""),
]

_EXCLUDED_SOCCER_DIV_RE = re.compile(
    r"\b(?:primavera|under\s*(?:23|21|20|19|18|17)|u-?(?:23|21|20|19|18|17)|youth\s*league|"
    r"serie\s*d|2\.?\s*bundesliga|3\.?\s*liga|regionalliga|ligue\s*[23]|"
    r"laliga\s*(?:2|hypermotion)|segunda\s+divisi[óo]n|league\s+one|league\s+two|national\s+league|"
    r"eerste\s+divisie|liga\s+portugal\s*2|challenger\s+pro\s+league|a-?league(?:\s+(?:men|women))?)\b",
    re.I,
)

_EXCLUDED_CRICKET_RE = re.compile(r"\b(?:indian\s+street\s+premier\s+league|ispl|street\s+premier)\b", re.I)

_COMP_CONTEXT_IT: dict[str, str] = {
    "Serie A": "Massimo campionato italiano di calcio: punti pesanti per la corsa scudetto, Europa e salvezza.",
    "Serie BKT": "Campionato cadetto italiano, uno dei tornei più equilibrati d'Europa tra promozione diretta e playoff.",
    "Serie C NOW": "Terza serie professionistica italiana, tra piazze storiche e giovani talenti in rampa di lancio.",
    "Coppa Italia": "Sfida a eliminazione diretta del trofeo nazionale italiano.",
    "Premier League": "Il campionato di calcio più seguito al mondo, ritmi altissimi e sfide in stadi sempre gremiti.",
    "EFL Championship": "La combattutissima seconda divisione inglese, famosa per la tradizione del Boxing Day e la corsa alla Premier.",
    "FA Cup": "La competizione calcistica più antica del mondo: eliminazione diretta e fascino delle sfide senza ritorno.",
    "LaLiga": "Massimo campionato spagnolo, qualità tecnica e rivalità storiche.",
    "Bundesliga": "Campionato tedesco ad alta intensità, media gol altissima e stadi sempre pieni.",
    "Ligue 1": "Massimo campionato francese, fucina di giovani campioni.",
    "Scottish Premiership": "Campionato scozzese, tra derby infuocati e grande atmosfera sugli spalti.",
    "Campionato Belga": "Jupiler Pro League: torneo rapido e ricco di giovani prospetti europei.",
    "Liga Portugal": "Massimo campionato portoghese, tecnica e scouting di livello mondiale.",
    "Eredivisie": "Massimo campionato olandese, calcio offensivo e tradizione giovanile.",
    "Champions League": "La massima competizione europea per club: incrocio ad altissimo livello continentale.",
    "Europa League": "Seconda coppa europea per club: sfide decisive nel percorso verso la finale.",
    "Conference League": "Coppa europea ricca di incroci internazionali tra club di tutta Europa.",
    "NBA": "Regular season NBA: talento puro, stelle internazionali e corsa verso i playoff americani.",
    "NCAA Basket": "College Basketball USA: intensità massima tra programmi universitari storici e futuri talenti NBA.",
    "NFL": "NFL: ogni partita pesa enormemente nella corsa ai playoff e verso il Super Bowl.",
    "NCAA Football": "NCAA College Football: tradizione universitaria americana davanti a decine di migliaia di spettatori.",
    "NHL": "NHL: l'hockey su ghiaccio più veloce e spettacolare del mondo, verso i playoff di Stanley Cup.",
    "MLB": "MLB: il grande baseball americano tra statistiche avanzate e duelli sul monte di lancio.",
    "Eurolega": "La massima competizione europea di basket per club: palazzetti infuocati e basket tattico d'élite.",
    "Eurocup": "Seconda coppa europea di basket, trampolino diretto verso l'Eurolega.",
    "United Rugby Championship": "URC: il campionato celtico-sudafricano-italiano con Benetton Treviso e Zebre protagoniste.",
    "Top 14": "Il campionato francese di rugby, considerato il più fisico e ricco al mondo.",
    "Premiership Rugby": "Il massimo campionato inglese di rugby a 15.",
    "Champions Cup": "La massima coppa europea per club di rugby.",
    "Big Bash League": "BBL australiana: cricket T20 spettacolare ad alto punteggio e atmosfera estiva.",
    "UFC": "Evento UFC: arti marziali miste al massimo livello mondiale.",
    "ATP": "Circuito ATP di tennis maschile: sfide valide per il ranking mondiale.",
    "WTA": "Circuito WTA di tennis femminile: sfide valide per il ranking mondiale.",
    "PGA Tour": "Principale circuito professionistico mondiale di golf.",
    "DP World Tour": "Massimo circuito europeo e internazionale di golf.",
    "LPGA Tour": "Massimo circuito femminile mondiale di golf.",
}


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


def _extract_espn_broadcasts(comp0: dict[str, Any]) -> set[str]:
    nets: set[str] = set()
    for br in comp0.get("broadcasts") or []:
        for nm in br.get("names") or []:
            if nm:
                nets.add(str(nm).strip().upper())
    for gb in comp0.get("geoBroadcasts") or []:
        short_nm = ((gb.get("media") or {}).get("shortName") or "").strip().upper()
        if short_nm:
            nets.add(short_nm)
    return nets


def _rank_prefix(comp_entry: dict[str, Any]) -> str:
    rk = (comp_entry.get("curatedRank") or {}).get("current")
    if isinstance(rk, int) and 1 <= rk <= 25:
        return f"#{rk} "
    return ""


def _build_rich_note(
    *,
    comp_lbl: str,
    rnd: str,
    headline: str,
    t1: str,
    t2: str,
    h_rec: str,
    a_rec: str,
    h_rank: str,
    a_rank: str,
    venue: str,
    city: str,
) -> str:
    parts: list[str] = []
    if comp_lbl == "NCAA Football" and rnd == "Bowl / Playoff":
        lbl = f"{headline} — " if headline else ""
        parts.append(
            f"NCAA College Football ({lbl}Bowl/Playoff di fine stagione): sfida tra i migliori programmi universitari americani, spesso davanti a oltre 70.000 spettatori."
        )
    elif headline:
        base = _COMP_CONTEXT_IT.get(comp_lbl, "")
        parts.append(f"{headline}. {base}".strip())
    elif comp_lbl in _COMP_CONTEXT_IT:
        parts.append(_COMP_CONTEXT_IT[comp_lbl])

    if h_rec and a_rec:
        parts.append(f"Record: {h_rank}{t1} ({h_rec}) vs {a_rank}{t2} ({a_rec})")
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
                    keys = _ordered_unique_pairs([
                        canon_pair(p1, p2),
                        canon_pair(p1.split()[-1], p2.split()[-1]),
                    ])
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
                            extra_note=_COMP_CONTEXT_IT.get(comp_lbl, ""),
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
        # Lista ORDINATA: full_name sempre in posizione 0 (elimina ID diversi tra espn_api e nhl_api!)
        keys = _ordered_unique_pairs([
            canon_pair(t1_raw, t2_raw),
            canon_pair(t1_it, t2_it),
            canon_pair(s1_raw, s2_raw),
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
                    venues={norm_team(t1_it), norm_team(t2_it), comp_lbl.lower()},
                    start_utc=dt_ev,
                    title=f"{t1_it} - {t2_it}",
                    raw=f"{comp_lbl} {t1_it} {t2_it}",
                )
            )

        wk_num = (ev.get("week") or {}).get("number")
        season_type = (ev.get("season") or {}).get("type")
        if comp_lbl == "NCAA Football" and season_type == 3:
            rnd = "Bowl / Playoff"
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
        venue = str(v_obj.get("fullName") or "").strip()
        city = str((v_obj.get("address") or {}).get("city") or "").strip()
        extra = _build_rich_note(
            comp_lbl=comp_lbl,
            rnd=rnd,
            headline=headline,
            t1=t1_it,
            t2=t2_it,
            h_rec=h_rec,
            a_rec=a_rec,
            h_rank=_rank_prefix(home),
            a_rank=_rank_prefix(away),
            venue=venue,
            city=city,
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
                us_broadcasts=_extract_espn_broadcasts(c0),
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
    days_ahead = int(cfg.defaults.get("fetch_days_ahead", 3))
    date_tokens = [
        (cfg.window_start_local + timedelta(days=d)).strftime("%Y%m%d")
        for d in range(-1, days_ahead + 1)
    ]

    async def _one(path: str, sport: str, comp_lbl: str, extra_q: str, day_s: str) -> int:
        q = f"dates={day_s}{extra_q}" if "limit=" in extra_q else f"dates={day_s}&limit=200{extra_q}"
        url = f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?{q}"
        data = await client.get_json(url, timeout=9.0)
        if not isinstance(data, dict):
            return 0
        return _parse_espn_payload(data, cfg, sport, comp_lbl, fixtures, slots)

    tasks = [
        _one(p, s, c, eq, d_s)
        for p, s, c, eq in ESPN_DAILY_LEAGUES
        for d_s in date_tokens
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    raw_ok = sum(r for r in results if isinstance(r, int))

    crk_data = await client.get_json(
        "https://site.web.api.espn.com/apis/site/v2/sports/cricket/scorepanel",
        timeout=10.0,
    )
    if isinstance(crk_data, dict):
        for sc in crk_data.get("scores") or []:
            lg_name = str(((sc.get("leagues") or [{}])[0]).get("name") or "Cricket").strip()
            if _EXCLUDED_CRICKET_RE.search(lg_name):
                continue
            for ev in sc.get("events") or []:
                dt_c = _parse_iso_utc(str(ev.get("date") or ""))
                c0 = (ev.get("competitions") or [{}])[0]
                comps = c0.get("competitors") or []
                if not dt_c or not _in_buffer(cfg, dt_c) or len(comps) < 2:
                    continue
                t1 = translate_team_it(str((comps[0].get("team") or {}).get("displayName") or ""), is_cricket=True)
                t2 = translate_team_it(str((comps[1].get("team") or {}).get("displayName") or ""), is_cricket=True)
                pair = canon_pair(t1, t2)
                d_rome = dt_c.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                venue = str((c0.get("venue") or {}).get("fullName") or "").strip()
                slots.append(
                    CalendarSlot(
                        sport="Cricket",
                        competition=lg_name,
                        date_local=d_rome,
                        source="espn_cricket",
                        venues={norm_team(t1), norm_team(t2), lg_name.lower()},
                        session_tag=extract_session_tag(str(ev.get("name") or "")),
                        start_utc=dt_c,
                        title=f"{t1} - {t2}",
                        raw=f"{lg_name} {t1} {t2}",
                    )
                )
                if pair:
                    fixtures.append(
                        Fixture(
                            id=f"cricket:{d_rome}:{pair[0]}-{pair[1]}",
                            sport="Cricket",
                            competition=lg_name,
                            start_utc=dt_c,
                            duration_min=_duration_for(cfg, "Cricket"),
                            home=t1,
                            away=t2,
                            venue=venue,
                            source="espn_cricket",
                            pair_keys=[pair],
                            extra_note=_build_rich_note(
                                comp_lbl=lg_name, rnd="", headline="",
                                t1=t1, t2=t2, h_rec="", a_rec="",
                                h_rank="", a_rank="", venue=venue, city="",
                            ),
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
    )
    return list(uniq.values()), slots, rep


async def fetch_nhl_official(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    out: list[Fixture] = []
    days_ahead = int(cfg.defaults.get("fetch_days_ahead", 3))
    for d in range(-1, days_ahead + 1):
        d_s = (cfg.window_start_local + timedelta(days=d)).strftime("%Y-%m-%d")
        data = await client.get_json(f"https://api-web.nhle.com/v1/schedule/{d_s}", timeout=8.0)
        if not isinstance(data, dict):
            continue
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
                keys = _ordered_unique_pairs([canon_pair(h_name, a_name), canon_pair(h_short, a_short)])
                if not keys:
                    continue
                d_rome = dt_g.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                venue = str((g.get("venue") or {}).get("default") or "")
                nets = {str(b.get("network") or "").strip().upper() for b in (g.get("tvBroadcasts") or []) if b.get("network")}
                out.append(
                    Fixture(
                        id=f"hockey_su_ghiaccio:{d_rome}:{keys[0][0]}-{keys[0][1]}",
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
                        extra_note=_build_rich_note(
                            comp_lbl="NHL", rnd="Regular Season", headline="",
                            t1=h_name, t2=a_name, h_rec="", a_rec="",
                            h_rank="", a_rank="", venue=venue, city="",
                        ),
                    )
                )
    return out, SourceReport(key="nhl_api", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_mlb_official(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    s_d = (cfg.window_start_local - timedelta(days=1)).strftime("%Y-%m-%d")
    e_d = (cfg.window_end_local + timedelta(days=1)).strftime("%Y-%m-%d")
    data = await client.get_json(
        f"https://statsapi.mlb.com/api/v1/schedule?sportId=1&startDate={s_d}&endDate={e_d}",
        timeout=8.0,
    )
    out: list[Fixture] = []
    if isinstance(data, dict):
        for date_blk in data.get("dates") or []:
            for g in date_blk.get("games") or []:
                dt_g = _parse_iso_utc(str(g.get("gameDate") or ""))
                teams = g.get("teams") or {}
                h = str(((teams.get("home") or {}).get("team") or {}).get("name") or "").strip()
                a = str(((teams.get("away") or {}).get("team") or {}).get("name") or "").strip()
                pair = canon_pair(h, a)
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
                            extra_note=_build_rich_note(
                                comp_lbl="MLB", rnd="", headline="",
                                t1=h, t2=a, h_rec="", a_rec="",
                                h_rank="", a_rank="", venue=venue, city="",
                            ),
                        )
                    )
    return out, SourceReport(key="mlb_statsapi", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_euroleague_api(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    seas_yr = cfg.now_local.year if cfg.now_local.month >= 8 else cfg.now_local.year - 1
    out: list[Fixture] = []
    for code, comp_lbl in (("E", "Eurolega"), ("U", "Eurocup")):
        url = f"https://api-live.euroleague.net/v2/competitions/{code}/seasons/{code}{seas_yr}/games?limit=500"
        data = await client.get_json(url, timeout=12.0)
        games = data.get("data", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
        for g in games:
            dt_s = str(g.get("utcDate") or g.get("date") or "").strip()
            dt_g = _parse_iso_utc(dt_s)
            if not dt_g and dt_s:
                try:
                    dt_g = datetime.fromisoformat(dt_s[:19]).replace(tzinfo=cfg.display_tz).astimezone(timezone.utc)
                except ValueError:
                    dt_g = None
            h_raw = str(((g.get("local") or {}).get("club") or {}).get("name") or "").strip()
            a_raw = str(((g.get("road") or {}).get("club") or {}).get("name") or "").strip()
            h_it, a_it = translate_team_it(h_raw), translate_team_it(a_raw)
            keys = _ordered_unique_pairs([canon_pair(h_it, a_it), canon_pair(h_raw, a_raw)])
            if dt_g and _in_buffer(cfg, dt_g) and keys:
                d_rome = dt_g.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                venue = str((g.get("arena") or {}).get("name") or "").strip()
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
                        source="euroleague_api",
                        pair_keys=keys,
                        extra_note=_build_rich_note(
                            comp_lbl=comp_lbl, rnd="", headline="",
                            t1=h_it, t2=a_it, h_rec="", a_rec="",
                            h_rank="", a_rank="", venue=venue, city="",
                        ),
                    )
                )
    return out, SourceReport(key="euroleague_api", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_fotmob_fixtures(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    out: list[Fixture] = []
    days_ahead = int(cfg.defaults.get("fetch_days_ahead", 3))

    async def _one_day(day_dt: datetime) -> list[Fixture]:
        local: list[Fixture] = []
        url = f"https://www.fotmob.com/api/data/matches?date={day_dt.strftime('%Y%m%d')}&timezone=UTC"
        data = await client.get_json(url, timeout=12.0, impersonate=True)
        if not isinstance(data, dict):
            return local
        for lg in data.get("leagues") or []:
            lg_name = str(lg.get("name") or "Calcio").strip()
            ccode = str(lg.get("ccode") or "").upper()
            if ccode == "AUS" or re.search(r"\ba-?league\b", lg_name, re.I):
                continue
            is_ita_b = ccode == "ITA" and bool(re.search(r"\bserie\s*b(?:kt)?\b", lg_name, re.I))
            is_ita_c = ccode == "ITA" and bool(re.search(r"\bserie\s*c\b", lg_name, re.I))
            is_championship = ccode == "ENG" and bool(re.search(r"\bchampionship\b", lg_name, re.I))
            is_excl = (not is_ita_b and not is_ita_c and not is_championship) and bool(_EXCLUDED_SOCCER_DIV_RE.search(lg_name))
            comp_lbl = "Serie BKT" if is_ita_b else ("Serie C NOW" if is_ita_c else ("EFL Championship" if is_championship else lg_name))
            for mt in lg.get("matches") or []:
                dt_m = _parse_iso_utc(str(((mt.get("status") or {}).get("utcTime")) or ""))
                h = translate_team_it(str(((mt.get("home") or {}).get("name")) or ""))
                a = translate_team_it(str(((mt.get("away") or {}).get("name")) or ""))
                pair = canon_pair(h, a)
                if dt_m and _in_buffer(cfg, dt_m) and pair:
                    d_rome = dt_m.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                    local.append(
                        Fixture(
                            id=f"calcio:{d_rome}:{pair[0]}-{pair[1]}",
                            sport="Calcio",
                            competition=comp_lbl,
                            start_utc=dt_m,
                            duration_min=_duration_for(cfg, "Calcio"),
                            home=h,
                            away=a,
                            source="fotmob_fixtures",
                            pair_keys=[pair],
                            excluded=is_excl,
                            extra_note=_COMP_CONTEXT_IT.get(comp_lbl, ""),
                        )
                    )
        return local

    days = [cfg.window_start_local + timedelta(days=d) for d in range(-1, days_ahead + 1)]
    chunks = await asyncio.gather(*(_one_day(d) for d in days), return_exceptions=True)
    for ch in chunks:
        if isinstance(ch, list):
            out.extend(ch)
    return out, SourceReport(key="fotmob_fixtures", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_jolpica_f1(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[CalendarSlot], SourceReport]:
    t0 = time.monotonic()
    slots: list[CalendarSlot] = []
    yr = cfg.now_local.year
    data = await client.get_json(
        f"https://api.jolpi.ca/ergast/f1/{yr}.json",
        timeout=8.0,
        headers={"User-Agent": "GuidaTVSportivaBot/2.0"},
    )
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
    return slots, SourceReport(key="jolpica_f1", kind="fixture", raw_items=len(slots), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_all_sport_apis(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], list[CalendarSlot], list[SourceReport]]:
    espn_task = fetch_espn_all(client, cfg)
    nhl_task = fetch_nhl_official(client, cfg)
    mlb_task = fetch_mlb_official(client, cfg)
    el_task = fetch_euroleague_api(client, cfg)
    fm_task = fetch_fotmob_fixtures(client, cfg)
    f1_task = fetch_jolpica_f1(client, cfg)

    (espn_fx, espn_slots, espn_rep), (nhl_fx, nhl_rep), (mlb_fx, mlb_rep), (el_fx, el_rep), (fm_fx, fm_rep), (f1_slots, f1_rep) = await asyncio.gather(
        espn_task, nhl_task, mlb_task, el_task, fm_task, f1_task
    )

    all_fx = espn_fx + nhl_fx + mlb_fx + el_fx + fm_fx
    all_slots = espn_slots + f1_slots
    reports = [espn_rep, nhl_rep, mlb_rep, el_rep, fm_rep, f1_rep]
    return all_fx, all_slots, reports
