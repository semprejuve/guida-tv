# pipeline/fixtures/calendars.py
from __future__ import annotations

import asyncio
import re
import time
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from pipeline.config import AppConfig
from pipeline.http_client import AsyncHttpClient
from pipeline.models import CalendarSlot, Fixture, SourceReport
from pipeline.text_utils import (
    CX_CALENDAR_26_27,
    canon_pair,
    extract_session_tag,
    extract_team_pair,
    extract_venue_tokens,
    translate_team_it,
)

try:
    import biathlonresults
except ImportError:
    biathlonresults = None

LONDON_TZ = ZoneInfo("Europe/London")
ET_TZ = ZoneInfo("America/New_York")
MESI_EN = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

PDC_WORLD_CH_START = date(2026, 12, 11)
PDC_WORLD_CH_END = date(2027, 1, 3)
PDC_WORLD_CH_REST_DAYS = {
    date(2026, 12, 24),
    date(2026, 12, 25),
    date(2026, 12, 26),
    date(2026, 12, 31),
}

# Calendario ufficiale NHL.com — Mondiali Hockey U20 2027 (Edmonton & Red Deer, orari ET)
WORLD_JUNIORS_2027: list[tuple[int, int, int, int, int, str, str, str, str]] = [
    # (year, month, day, hour_et, min_et, home, away, venue, group_label)
    (2026, 12, 26, 13, 0, "Rep. Ceca", "Norvegia", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 26, 15, 30, "Svezia", "Finlandia", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 26, 18, 0, "Canada", "Svizzera", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 26, 20, 30, "Stati Uniti", "Germania", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 27, 13, 0, "Lettonia", "Rep. Ceca", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 27, 15, 30, "Slovacchia", "Svezia", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 27, 18, 0, "Svizzera", "Norvegia", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 27, 20, 30, "Germania", "Finlandia", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 28, 15, 30, "Slovacchia", "Stati Uniti", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 28, 18, 0, "Canada", "Lettonia", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 29, 13, 0, "Svizzera", "Rep. Ceca", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 29, 15, 30, "Finlandia", "Stati Uniti", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 29, 18, 0, "Norvegia", "Canada", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 29, 20, 30, "Svezia", "Germania", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 30, 14, 0, "Norvegia", "Lettonia", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 30, 17, 30, "Germania", "Slovacchia", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 31, 13, 0, "Lettonia", "Svizzera", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 31, 15, 30, "Finlandia", "Slovacchia", "Marchant Crane Centrium, Red Deer", "Girone A"),
    (2026, 12, 31, 18, 0, "Rep. Ceca", "Canada", "Rogers Place, Edmonton", "Girone B"),
    (2026, 12, 31, 20, 30, "Stati Uniti", "Svezia", "Marchant Crane Centrium, Red Deer", "Girone A"),
]

# (start, end, sport, competition, venues, subdisc)
VERIFIED_SEASONAL_WINDOWS: list[tuple[date, date, str, str, set[str], str]] = [
    (date(2026, 12, 27), date(2026, 12, 28), "Snooker & Darts", "British Seniors Open", {"british seniors", "british seniors open", "derby snooker"}, "snooker"),
    (date(2027, 1, 9), date(2027, 1, 23), "Motorsport", "Dakar 2027", {"dakar", "rally raid"}, "dakar"),
    (date(2026, 12, 27), date(2026, 12, 27), "Motorsport", "FIM X-Trial • Pamplona", {"x-trial", "xtrial", "pamplona"}, "xtrial"),
    (date(2027, 1, 23), date(2027, 1, 23), "Motorsport", "FIM X-Trial • Leeds", {"x-trial", "xtrial", "leeds"}, "xtrial"),
    (date(2027, 1, 30), date(2027, 1, 30), "Motorsport", "FIM X-Trial • Chambéry", {"x-trial", "xtrial", "chambery"}, "xtrial"),
    (date(2027, 2, 7), date(2027, 2, 7), "Motorsport", "FIM X-Trial • Barcelona", {"x-trial", "xtrial", "barcelona"}, "xtrial"),
    (date(2027, 2, 19), date(2027, 2, 19), "Motorsport", "FIM X-Trial • Marseille", {"x-trial", "xtrial", "marseille"}, "xtrial"),
    (date(2027, 3, 5), date(2027, 3, 5), "Motorsport", "FIM X-Trial • Clermont-Ferrand", {"x-trial", "xtrial", "clermont"}, "xtrial"),
    (date(2027, 1, 20), date(2027, 1, 25), "Motorsport", "WRC • Rallye Monte-Carlo", {"wrc", "monte-carlo", "monte carlo"}, "wrc"),
    (date(2027, 2, 17), date(2027, 2, 22), "Motorsport", "WRC • Rally Sweden", {"wrc", "rally sweden", "svezia"}, "wrc"),
    (date(2027, 3, 17), date(2027, 3, 22), "Motorsport", "WRC • Safari Rally Kenya", {"wrc", "safari", "kenya"}, "wrc"),
]

_FISI_SECTOR_MAP = {
    "sci alpino": "Sci Alpino",
    "sci di fondo": "Biathlon & Fondo",
    "biathlon": "Biathlon & Fondo",
    "salto con gli sci": "Salto con gli Sci",
    "salto": "Salto con gli Sci",
    "combinata nordica": "Biathlon & Fondo",
    "snowboard": "Snowboard",
    "freestyle": "Snowboard",
    "slittino": "Bob & Skeleton",
    "bob": "Bob & Skeleton",
    "skeleton": "Bob & Skeleton",
}


def _active_dates(cfg: AppConfig) -> list[date]:
    days_ahead = int(cfg.defaults.get("fetch_days_ahead", 3))
    return [(cfg.window_start_local + timedelta(days=d)).date() for d in range(days_ahead)]


def build_world_juniors_fixtures(cfg: AppConfig) -> list[Fixture]:
    out: list[Fixture] = []
    for yr, mo, dy, hh, mm, home, away, venue, grp in WORLD_JUNIORS_2027:
        dt_utc = datetime(yr, mo, dy, hh, mm, tzinfo=ET_TZ).astimezone(timezone.utc)
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        pair = canon_pair(home, away)
        if not pair:
            continue
        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        note = (
            f"Mondiali IIHF Under 20 2027 ({grp}): i migliori prospetti mondiali verso il Draft NHL. "
            f"Svezia campione in carica (2026). TV principali: USA NHL Network • Canada TSN/RDS • "
            f"Rep. Ceca ČT sport / iVysílání • Slovacchia JOJ Šport. • Impianto: {venue}"
        )
        out.append(
            Fixture(
                id=f"hockey_su_ghiaccio:{d_rome}:{pair[0]}-{pair[1]}",
                sport="Hockey su ghiaccio",
                competition="Mondiali Hockey U20",
                start_utc=dt_utc,
                duration_min=155,
                home=home,
                away=away,
                venue=venue,
                round_label=grp,
                source="iihf_u20",
                pair_keys=[pair],
                us_broadcasts={"NHL NETWORK"},
                extra_note=note,
            )
        )
    return out


def build_verified_static_slots(cfg: AppConfig) -> list[CalendarSlot]:
    slots: list[CalendarSlot] = []
    for d in _active_dates(cfg):
        d_s = d.strftime("%Y-%m-%d")

        if d_s in CX_CALENDAR_26_27:
            city, comp_cx = CX_CALENDAR_26_27[d_s]
            v_tokens = extract_venue_tokens(city, "Ciclismo") | {city.lower()}
            for sess_tag, h_cx, m_cx, gen_lbl in (("w", 13, 30, "Donne Élite"), ("m", 15, 0, "Uomini Élite")):
                dt_cx = datetime(d.year, d.month, d.day, h_cx, m_cx, tzinfo=cfg.display_tz).astimezone(timezone.utc)
                slots.append(
                    CalendarSlot(
                        sport="Ciclismo",
                        competition=f"{comp_cx} • {city}",
                        date_local=d_s,
                        source="cx_calendar",
                        venues=v_tokens,
                        subdisc="cyclocross",
                        session_tag=sess_tag,
                        start_utc=dt_cx,
                        title=f"Ciclocross {gen_lbl} - {city}",
                        raw=f"{comp_cx} {city} {gen_lbl}",
                    )
                )

        if PDC_WORLD_CH_START <= d <= PDC_WORLD_CH_END:
            if d in PDC_WORLD_CH_REST_DAYS:
                slots.append(
                    CalendarSlot(
                        sport="Snooker & Darts",
                        competition="Mondiali PDC Darts",
                        date_local=d_s,
                        source="pdc_calendar",
                        venues={"pdc", "darts", "alexandra palace"},
                        subdisc="darts",
                        is_rest_day=True,
                        raw="Pausa ufficiale PDC",
                    )
                )
            else:
                for sess_tag, hour_uk, minute_uk, label in (
                    ("aft", 12, 30, "Sessione Pomeridiana"),
                    ("eve", 19, 0, "Sessione Serale"),
                ):
                    if d == date(2027, 1, 3) and sess_tag == "aft":
                        continue
                    dt_s = datetime(d.year, d.month, d.day, hour_uk, minute_uk, tzinfo=LONDON_TZ).astimezone(timezone.utc)
                    slots.append(
                        CalendarSlot(
                            sport="Snooker & Darts",
                            competition="Mondiali PDC Darts",
                            date_local=d_s,
                            source="pdc_calendar",
                            venues={"pdc", "darts", "mondiali pdc", "freccette", "alexandra palace"},
                            subdisc="darts",
                            session_tag=sess_tag,
                            start_utc=dt_s,
                            title=f"Mondiali PDC • {label}",
                            raw=f"PDC World Darts Championship {label}",
                        )
                    )

        for d_ini, d_fin, sp, comp, v_toks, sdisc in VERIFIED_SEASONAL_WINDOWS:
            if d_ini <= d <= d_fin:
                if sp == "Motorsport" and sdisc == "dakar" and d == date(2027, 1, 17):
                    continue
                slots.append(
                    CalendarSlot(
                        sport=sp,
                        competition=comp,
                        date_local=d_s,
                        source="verified_calendar",
                        venues=set(v_toks),
                        subdisc=sdisc,
                        title=comp,
                        raw=comp,
                    )
                )
    return slots


async def fetch_ibu_biathlon(cfg: AppConfig) -> tuple[list[CalendarSlot], SourceReport]:
    t0 = time.monotonic()
    slots: list[CalendarSlot] = []
    if biathlonresults is None:
        return slots, SourceReport(key="ibu_biathlon", kind="fixture", error="biathlonresults non installato")

    def _run() -> list[CalendarSlot]:
        out: list[CalendarSlot] = []
        yr0 = cfg.now_local.year if cfg.now_local.month >= 8 else cfg.now_local.year - 1
        season = f"{yr0 % 100:02d}{(yr0 + 1) % 100:02d}"
        win_s = cfg.window_start_local.strftime("%Y-%m-%d")
        win_e = cfg.window_end_local.strftime("%Y-%m-%d")
        for ev in (biathlonresults.events(season, level=1) or []):
            ev_id = ev.get("EventId")
            s_d = str(ev.get("StartDate") or "")[:10]
            e_d = str(ev.get("EndDate") or "")[:10]
            if not ev_id or (e_d and e_d < win_s) or (s_d and s_d > win_e):
                continue
            venue = str(ev.get("ShortDescription") or ev.get("Organizer") or "").strip()
            for comp in (biathlonresults.competitions(ev_id) or []):
                st_raw = str(comp.get("StartTime") or "").strip()
                if not st_raw:
                    continue
                try:
                    dt_utc = datetime.fromisoformat(st_raw.replace("Z", "+00:00")).astimezone(timezone.utc)
                except ValueError:
                    continue
                d_loc = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                if not (win_s <= d_loc <= win_e):
                    continue
                desc = str(comp.get("ShortDescription") or "").strip()
                out.append(
                    CalendarSlot(
                        sport="Biathlon & Fondo",
                        competition=f"Coppa del Mondo Biathlon • {venue}" if venue else "Coppa del Mondo Biathlon",
                        date_local=d_loc,
                        source="ibu_biathlon",
                        venues=extract_venue_tokens(venue, "Biathlon & Fondo") | {venue.lower()},
                        subdisc="biathlon",
                        session_tag=extract_session_tag(desc),
                        start_utc=dt_utc,
                        title=f"Biathlon {desc} - {venue}".strip(" -"),
                        raw=f"Biathlon {desc} {venue}",
                    )
                )
        return out

    err = ""
    try:
        slots = await asyncio.wait_for(asyncio.to_thread(_run), timeout=6.0)
    except Exception as e:
        err = f"{type(e).__name__}: {e}".strip()
    return slots, SourceReport(key="ibu_biathlon", kind="fixture", raw_items=len(slots), latency_ms=int((time.monotonic() - t0) * 1000), error=err)


async def fetch_fisi_db(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[CalendarSlot], SourceReport]:
    t0 = time.monotonic()
    slots: list[CalendarSlot] = []
    html = await client.get_text("https://onlinepubblico.fisi.org/calendario.aspx?vista=tabella", timeout=10.0)
    if not html:
        return slots, SourceReport(key="fisi_db", kind="fixture", error="nessuna risposta")

    win_ini, win_fin = cfg.window_start_local.date(), cfg.window_end_local.date()
    try:
        for tr in BeautifulSoup(html, "html.parser").find_all("tr"):
            cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all("td")]
            if len(cols) < 8:
                continue
            m1 = re.search(r"(\d{2}/\d{2}/202\d)", cols[0])
            m2 = re.search(r"(\d{2}/\d{2}/202\d)", cols[1])
            if not m1:
                continue
            d_ini = datetime.strptime(m1.group(1), "%d/%m/%Y").date()
            d_fin = datetime.strptime(m2.group(1), "%d/%m/%Y").date() if m2 else d_ini
            if d_fin < win_ini or d_ini > win_fin:
                continue
            denom, liv, sett, spec, loc = cols[3], cols[4].lower(), cols[5].lower(), cols[6], cols[7]
            dl_low = f"{denom} {liv} {spec}".lower()
            if not re.search(r"\b(?:coppa\s+del\s+mondo|world\s+cup|tour\s+de\s+ski|quattro\s+trampolini|four\s+hills|\bwc\b)\b", dl_low):
                continue
            if re.search(r"\b(?:prova|training|ricognizion|coppa\s+europa|europa\s+cup|junior|njr|eyof)\b", dl_low):
                continue
            sport_f = _FISI_SECTOR_MAP.get(sett) or _FISI_SECTOR_MAP.get(spec.lower())
            if not sport_f:
                continue
            sdisc = (
                "biathlon" if "biathlon" in sett
                else ("nordic_combined" if "combinata" in sett
                      else ("cross_country" if "fondo" in sett else spec.lower()))
            )
            v_toks = extract_venue_tokens(loc, sport_f) | ({loc.lower()} if len(loc) >= 3 else set())
            cur_d = max(d_ini, win_ini)
            while cur_d <= min(d_fin, win_fin):
                slots.append(
                    CalendarSlot(
                        sport=sport_f,
                        competition=f"Coppa del Mondo • {loc}" if loc else "Coppa del Mondo",
                        date_local=cur_d.strftime("%Y-%m-%d"),
                        source="fisi_db",
                        venues=v_toks,
                        subdisc=sdisc,
                        title=f"{spec} - {loc}".strip(" -"),
                        raw=f"{spec} {denom} {loc}".strip(),
                    )
                )
                cur_d += timedelta(days=1)
    except Exception as e:
        return slots, SourceReport(key="fisi_db", kind="fixture", error=f"{type(e).__name__}: {e}", latency_ms=int((time.monotonic() - t0) * 1000))

    return slots, SourceReport(key="fisi_db", kind="fixture", raw_items=len(slots), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_superlega_ics(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    out: list[Fixture] = []
    ics = await client.get_text(
        "https://calendar.google.com/calendar/ical/7nqd1t2thot1erft82077v19ac@group.calendar.google.com/public/basic.ics",
        timeout=10.0,
    )
    if not ics or "BEGIN:VCALENDAR" not in ics:
        return out, SourceReport(key="superlega_ics", kind="fixture", raw_items=0, latency_ms=int((time.monotonic() - t0) * 1000))

    unfolded = re.sub(r"\r?\n[ \t]", "", ics)
    for blk in unfolded.split("BEGIN:VEVENT")[1:]:
        body = blk.split("END:VEVENT")[0]
        m_dt = re.search(r"DTSTART(?:;([^:\r\n]+))?:([0-9]{8}T[0-9]{6}Z?)", body)
        m_sum = re.search(r"SUMMARY(?:;[^:\r\n]+)?:([^\r\n]+)", body)
        if not m_dt or not m_sum:
            continue
        raw_dt, params = m_dt.group(2), m_dt.group(1) or ""
        try:
            if raw_dt.endswith("Z"):
                dt_utc = datetime.strptime(raw_dt, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            else:
                m_tz = re.search(r"TZID=([^;:]+)", params)
                tz_src = ZoneInfo(m_tz.group(1)) if m_tz else cfg.display_tz
                dt_utc = datetime.strptime(raw_dt, "%Y%m%dT%H%M%S").replace(tzinfo=tz_src).astimezone(timezone.utc)
        except Exception:
            continue
        if not (cfg.window_start_utc - timedelta(hours=6) <= dt_utc <= cfg.window_end_utc + timedelta(hours=6)):
            continue
        parts = re.split(r"\s*(?:[-–—]|\bvs\.?\b|\bv\.?\b)\s*", m_sum.group(1).replace("\\,", ",").strip(), maxsplit=1)
        if len(parts) != 2:
            continue
        t1, t2 = translate_team_it(parts[0].strip()), translate_team_it(parts[1].strip())
        pair = canon_pair(t1, t2)
        if pair:
            d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
            out.append(
                Fixture(
                    id=f"pallavolo:{d_rome}:{pair[0]}-{pair[1]}",
                    sport="Pallavolo",
                    competition="SuperLega",
                    start_utc=dt_utc,
                    duration_min=120,
                    home=t1,
                    away=t2,
                    source="superlega_ics",
                    pair_keys=[pair],
                    extra_note="SuperLega Credem Banca: massimo campionato italiano di pallavolo maschile, il torneo più competitivo al mondo.",
                )
            )
    return out, SourceReport(key="superlega_ics", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_epcr_rugby_bbc(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], SourceReport]:
    t0 = time.monotonic()
    out: list[Fixture] = []
    for url, comp_lbl in (
        ("https://www.bbc.com/sport/rugby-union/european-champions-cup/scores-fixtures", "Champions Cup"),
        ("https://www.bbc.com/sport/rugby-union/european-challenge-cup/scores-fixtures", "Challenge Cup"),
    ):
        html = await client.get_text(url, timeout=10.0, headers={"Accept-Language": "en-GB,en;q=0.9"}, impersonate=True)
        if not html:
            continue
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in BeautifulSoup(html, "html.parser").get_text("\n").splitlines() if ln.strip()]
        cur_d: date | None = None
        for i, ln in enumerate(lines):
            md = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)(?:\s+(202\d))?\b", ln.lower())
            if md and len(ln) < 42:
                m_num = MESI_EN[md.group(2)]
                yr = int(md.group(3)) if md.group(3) else (cfg.now_local.year + (1 if cfg.now_local.month == 12 and m_num == 1 else 0))
                cur_d = date(yr, m_num, int(md.group(1)))
                continue
            mt = re.match(r"^(\d{1,2}):(\d{2})$", ln)
            if cur_d and mt and 1 <= i and i + 1 < len(lines):
                t1 = lines[i - 1]
                t2 = lines[i + 2] if re.match(r"^(?:vs\.?|-)$", lines[i + 1], re.I) and i + 2 < len(lines) else lines[i + 1]
                if 2 <= len(t1) <= 38 and 2 <= len(t2) <= 38 and not re.search(r"\d{1,2}:\d{2}|pool|round|bbc", f"{t1} {t2}".lower()):
                    dt_utc = datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=LONDON_TZ).astimezone(timezone.utc)
                    pair = canon_pair(t1, t2)
                    if pair and cfg.window_start_utc <= dt_utc <= cfg.window_end_utc:
                        d_rome = dt_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
                        out.append(
                            Fixture(
                                id=f"rugby:{d_rome}:{pair[0]}-{pair[1]}",
                                sport="Rugby",
                                competition=comp_lbl,
                                start_utc=dt_utc,
                                duration_min=115,
                                home=translate_team_it(t1),
                                away=translate_team_it(t2),
                                source="bbc_epcr",
                                pair_keys=[pair],
                            )
                        )
    return out, SourceReport(key="bbc_epcr", kind="fixture", raw_items=len(out), latency_ms=int((time.monotonic() - t0) * 1000))


async def enrich_nfl_tv_from_506sports(
    client: AsyncHttpClient, fixtures: list[Fixture]
) -> SourceReport:
    t0 = time.monotonic()
    nfl_fx = [fx for fx in fixtures if fx.sport == "Football Americano" and fx.competition == "NFL"]
    if not nfl_fx:
        return SourceReport(key="506sports_nfl", kind="fixture", raw_items=0, latency_ms=0)

    by_pair: dict[tuple[str, str], list[Fixture]] = {}
    for fx in nfl_fx:
        for pk in fx.pair_keys:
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
    hits = 0
    for url in ("https://506sports.com/nfl.php", "https://www.sportsmediawatch.com/tv-schedules/nfl-tv-schedule/"):
        html = await client.get_text(url, timeout=9.0, headers={"Accept-Language": "en-US,en;q=0.9"}, impersonate=True)
        if not html:
            continue
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in BeautifulSoup(html, "html.parser").get_text("\n").splitlines() if ln.strip()]
        for i, ln in enumerate(lines):
            pair = extract_team_pair(ln)
            if not pair or pair not in by_pair:
                continue
            blk = " ".join(lines[i:min(len(lines), i + 3)]).lower()
            found = {lbl for lbl, pat in net_pats if re.search(pat, blk)}
            if found:
                for fx in by_pair[pair]:
                    fx.us_broadcasts.update(found)
                hits += 1
    return SourceReport(key="506sports_nfl", kind="fixture", raw_items=hits, latency_ms=int((time.monotonic() - t0) * 1000))


async def fetch_all_calendars(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[Fixture], list[CalendarSlot], list[SourceReport]]:
    static_slots = build_verified_static_slots(cfg)
    wjc_fx = build_world_juniors_fixtures(cfg)
    (ibu_slots, ibu_rep), (fisi_slots, fisi_rep), (sl_fx, sl_rep), (epcr_fx, epcr_rep) = await asyncio.gather(
        fetch_ibu_biathlon(cfg),
        fetch_fisi_db(client, cfg),
        fetch_superlega_ics(client, cfg),
        fetch_epcr_rugby_bbc(client, cfg),
    )
    return wjc_fx + sl_fx + epcr_fx, static_slots + ibu_slots + fisi_slots, [
        SourceReport(key="verified_calendars", kind="fixture", raw_items=len(static_slots)),
        SourceReport(key="iihf_u20", kind="fixture", raw_items=len(wjc_fx)),
        ibu_rep,
        fisi_rep,
        sl_rep,
        epcr_rep,
    ]
