# pipeline/matcher.py
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml
from rapidfuzz import fuzz

from pipeline.config import AppConfig
from pipeline.models import (
    BroadcastRef,
    BroadcastSighting,
    CalendarSlot,
    Fixture,
    RunHealth,
    ValidatedEvent,
)
from pipeline.text_utils import (
    SPONSOR_STRIP_RE,
    detect_subdisc,
    extract_team_pair,
    fuzzy_find_pair,
    has_past_year,
    infer_competition,
    norm_text_spaced,
    translate_event_title_it,
)

_US_NET_MAP: list[tuple[str, str, str]] = [
    ("ABC", "ABC", "USA"), ("NBC", "NBC", "USA"), ("CBS", "CBS", "USA"), ("FOX", "FOX", "USA"),
    ("ESPN2", "ESPN2", "USA"), ("ESPN+", "ESPN+", "USA"), ("HULU", "ESPN+", "USA"),
    ("ESPN DEPORTES", "ESPN Deportes", "USA"), ("ESPN", "ESPN", "USA"),
    ("TNT", "TNT", "USA"), ("PEACOCK", "Peacock", "USA"), ("NBA TV", "NBA TV", "USA"),
    ("NFL NETWORK", "NFL Network", "USA"), ("NFL NET", "NFL Network", "USA"),
    ("NHL NETWORK", "NHL Network", "USA"), ("TENNIS CHANNEL", "Tennis Channel", "USA"),
    ("TSN 1", "TSN 1", "Canada"), ("TSN 3", "TSN 3", "Canada"), ("TSN+", "TSN+", "Canada"),
    ("RDS2", "RDS2", "Canada"), ("RDS", "RDS", "Canada"),
    ("TVAS2", "TVA Sports 2", "Canada"), ("TVAS", "TVA Sports", "Canada"), ("TVA SPORTS", "TVA Sports", "Canada"),
    ("SN1", "Sportsnet One", "Canada"), ("SN360", "Sportsnet 360", "Canada"),
    ("SNE", "Sportsnet East", "Canada"), ("SNW", "Sportsnet West", "Canada"),
    ("SNP", "Sportsnet Pacific", "Canada"), ("SNO", "Sportsnet Ontario", "Canada"),
    ("SN", "Sportsnet Ontario", "Canada"),
    ("TV4 HOCKEY", "TV4 Hockey", "Svezia"), ("TV4 PLAY", "TV4 Play", "Svezia"),
    ("WILLOW TV", "Willow TV", "USA"), ("NETFLIX", "Netflix", "Italia"),
    ("PRIME VIDEO", "Prime Video IT", "Italia"), ("AMAZON", "Prime Video IT", "Italia"),
    ("MAGENTASPORT DE", "MagentaSport DE", "Germania"),
    ("RSI LA 2", "RSI La 2", "Svizzera"), ("SRF 2", "SRF 2", "Svizzera"), ("RTS 2", "RTS 2", "Svizzera"),
    ("SPORTEUROPE.TV", "Sporteurope.TV", "Austria"),
    ("RAI SPORT", "Rai Sport", "Italia"), ("RAIPLAY", "RaiPlay", "Italia"),
    ("SUPERTENNIS", "SuperTennis", "Italia"), ("COMO TV", "Como TV", "Italia"),
    ("DAZN 1 IT", "DAZN 1 IT", "Italia"), ("DAZN IT", "DAZN IT", "Italia"),
    ("DAZN APP GRATIS IT", "DAZN App Gratis (IT)", "DAZN Free Italia"),
    ("VBTV", "VBTV", "Italia"), ("LVF YT IT", "Lega Volley Femminile (YouTube IT)", "Italia"),
    ("LBA TV", "LBA TV", "Italia"), ("SKY SPORT 4K", "Sky Sport 4K", "Italia"),
    ("SKY SPORT BASKET", "Sky Sport Basket", "Italia"), ("SKY SPORT UNO", "Sky Sport Uno", "Italia"),
    ("CIELO", "Cielo", "Italia"), ("EUROLEAGUE TV", "EuroLeague TV", "Europa"),
    ("SKY SPORTS TENNIS", "Sky Sports Tennis", "Inghilterra"),
    ("SKY SPORTS MAIN EVENT", "Sky Sports Main Event", "Inghilterra"),
    ("SKY SPORT 2 NZ", "Sky Sport 2 NZ", "Nuova Zelanda"),
    ("ELEVEN SPORTS 2 PL", "Eleven Sports 2 PL", "Polonia"),
    ("MAX SPORT 2 BG", "MAX Sport 2", "Bulgaria"),
    ("SPORT 5 PLUS", "Sport 5 Plus", "Israele"),
    ("BEIN SPORTS 2 FR", "beIN SPORTS 2 FR", "Francia"),
    ("DIGI SPORT 2 RO", "Digi Sport 2", "Romania"),
]
_MAJOR_NCAA_BB_NETS = {"ABC", "NBC", "CBS", "FOX", "ESPN", "ESPN2", "TNT", "TRUTV", "PEACOCK", "NBA TV"}
_ESPN_DISNEY_IT_NETS = {"ABC", "ESPN", "ESPN2", "ESPNU", "ESPN+", "ACC", "SECN"}
_WINTER_SPORTS = {"Sci Alpino", "Biathlon", "Sci di Fondo", "Salto con gli Sci", "Snowboard", "Bob & Skeleton", "Pattinaggio"}
_WINTER_GENERIC_FALLBACK_CHANS = {
    "Rai 2", "Rai Sport", "Peacock", "CBC Gem",
    "Eurosport 1 IT", "Eurosport 2 IT", "Eurosport 1 DE", "Eurosport 2 DE",
    "Eurosport 1 AT", "Eurosport 2 AT", "Eurosport 1 NL", "Eurosport 2 NL",
    "Eurosport 1 PL", "Eurosport 2 PL", "Eurosport 1 SK", "Eurosport 2 SK",
    "Eurosport 1 PT", "Eurosport 2 PT", "Eurosport 1 RO", "Eurosport 2 RO",
    "Eurosport 1 ES", "Eurosport 2 ES", "Eurosport 2 DK",
    "ORF 1", "ZDF", "ARD", "RSI La 2", "SRF 2", "SRF Info", "RTS 2",
    "TNT Sports 1", "TNT Sports 2", "TNT Sports 4", "ČT sport", "JOJ Šport",
}
_CX_SERIES_TOKENS = ("superprestige", "x2o", "world cup", "coppa del mondo", "weltcup", "exact cross")
_NA_WINTER_RE = re.compile(r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|lake\s+placid|lake\s+louise|park\s+city|whistler|calgary)\b", re.I)
_ASIA_WINTER_RE = re.compile(r"\b(?:yanqing|pechino|beijing|zhangjiakou|chongli|sapporo|pyeongchang)\b", re.I)
_EXCLUDED_DIV_RE = re.compile(
    r"\b(?:league\s+one(?:\s+volleyball)?|league\s+two|national\s+league|serie\s*d|primavera|"
    r"u-?(?:17|18|19|21|23)|2\.?\s*bundesliga|3\.?\s*liga|ligue\s*[23]|segunda\s+divisi[óo]n|laliga\s*2|"
    r"cymru\s+premier|welsh\s+premier|eihl|elite\s+ice\s+hockey\s+league|\bpwhl\b|"
    r"nba\s+g[\s-]*league|\bg[\s-]*league\b|nifl(?:\s+premiership)?|cyprus\s+(?:league|first\s+division)|"
    r"ligat\s+ha'?al|israeli\s+premier\s+league|leumit\s+league|primera\s+federaci[óo]n|i[\s-]league|"
    r"a-?league(?:\s+(?:men|women))?|indian\s+street\s+premier\s+league|ispl|major\s+arena\s+soccer|\bmasl\b)\b",
    re.I,
)
_EXCLUDED_CLUBS_EXTRA_RE = re.compile(
    r"\b(?:ottawa\s+charge|montr[ée]al\s+victoire|toronto\s+sceptres|boston\s+fleet|minnesota\s+frost|new\s+york\s+sirens|"
    r"anorthosis|apoel|omonia|aek\s+larnaca|pafos|apollon\s+limassol|aris\s+limassol|ael\s+limassol|"
    r"linfield|glentoran|coleraine|larne|crusaders|cliftonville|ballymena|dungannon|glenavon|carrick\s+rangers|portadown|"
    r"hc\s+ajoie|hc\s+davos|ambr[ìi][\s-]*piotta|lausanne\s+hc|ehc\s+kloten|fribourg[\s-]*gott[ée]ron|"
    r"rapperswil[\s-]*jona|hc\s+lugano|ehc\s+biel|scl\s+tigers|zsc\s+lions|ev\s+zug|ev\s+zoug|gen[èe]ve[\s-]*servette|sc\s+bern|cp\s+berne)\b",
    re.I,
)
_EIHL_CLUBS_RE = re.compile(
    r"\b(?:glasgow\s+clan|dundee\s+stars|fife\s+flyers|belfast\s+giants|sheffield\s+steelers|"
    r"cardiff\s+devils|nottingham\s+panthers|coventry\s+blaze|manchester\s+storm|guildford\s+flames)\b",
    re.I,
)
_CYMRU_CLUBS_RE = re.compile(
    r"\b(?:cardiff\s+met|barry\s+town|new\s+saints|penybont|connah'?s\s+quay|caernarfon|"
    r"bala\s+town|haverfordwest|newtown|flint\s+town|colwyn\s+bay|llanelli|briton\s+ferry)\b",
    re.I,
)
_ISRAELI_LEAGUE_CLUBS_RE = re.compile(
    r"\b(?:maccabi\s+haifa|maccabi\s+netanya|maccabi\s+petach\s+tikva|maccabi\s+bnei\s+reineh|"
    r"bnei\s+sakhnin|beitar\s+jerusalem|hapoel\s+haifa|hapoel\s+jerusalem|hapoel\s+beer\s+sheva|"
    r"hapoel\s+hadera|hapoel\s+ironi\s+kiryat\s+shmona|ironi\s+tiberias|hapoel\s+ramat\s+gan|"
    r"ms\s+ashdod|bnei\s+yehuda|hapoel\s+kfar\s+saba|hapoel\s+raanana|hapoel\s+afula|maccabi\s+herzliya)\b",
    re.I,
)
_MULTISTREAM_OTT_RE = re.compile(
    r"(?:vidio|dazn|disney_plus|espn_plus|tsn_plus|peacock|ligue_1_plus|discovery_plus|"
    r"hbo_max|nba_league_pass|tv4_play|viaplay_fi|mtv_katsomo|prime_video|apple_tv)",
    re.I,
)
_CRICKET_LIVE_CHANS = {"Sky Sports Cricket", "Sky Sports+", "Sky Sports Main Event", "Willow TV", "Willow 2", "7mate", "TVNZ Duke", "TVNZ+", "TNT Sports 1"}
_IT_PRO_SOCCER_COMPS = {"Serie A", "Serie BKT", "Serie C NOW", "Coppa Italia"}
_WJC_TITLE_RE = re.compile(r"\b(?:world\s+juniors?|u-?20|iihf|mondiali\s+hockey|msj|ms\s+u20)\b", re.I)
_SPENGLER_TITLE_RE = re.compile(r"\b(?:spengler|coupe\s+spengler|coppa\s+spengler)\b", re.I)
_SPENGLER_NON_FINAL_RE = re.compile(r"\b(?:semi[\s-]?fin\w*|polufinal\w*|quarter\w*|quarti|group|girone|ilves|scl\s*tigers|davos|canada|sparta|hifk)\b", re.I)
_EUROLEAGUE_GENERIC_RE = re.compile(r"\b(?:eurolega|euroleague|evroliga|euroliga|ευρωλίγκα)\b", re.I)
_SOCCER_WORDS_IN_BOXE_RE = re.compile(r"\b(?:championship|football|soccer|calcio|wanderers|burnley|premier\s+league|bolton)\b", re.I)
_GARBAGE_GENERIC_TITLE_RE = re.compile(
    r"^\s*(?:(?:ball|basket(?:ball)?|volley(?:ball)?|pallavolo|pallamano|handball|water\s*polo|pallanuoto|football|soccer|calcio|hockey|tennis|rugby|cricket|sport)\s+)?(?:match|game)\s*$|^\s*premier\s+league\s*$",
    re.I,
)
_INTL_CUP_RE = re.compile(
    r"\b(?:champions\s+league|basketball\s+champions|fiba\s+champions|bcl|"
    r"krep[šs]inio\s+[čc]empion\w*|euroleague|eurocup|champions\s+cup|challenge\s+cup|"
    r"world\s+cup|mondiali|world\s+juniors?|u-?20|iihf|spengler)\b",
    re.I,
)
_GENERIC_TEAM_TOK = {
    "united", "city", "real", "sport", "club", "athletic", "inter", "racing",
    "basket", "volley", "rugby", "liga", "regular", "cup", "final", "finale",
    "endesa", "serie", "super", "league", "women", "men", "femminile", "fc", "bc", "cb",
}
_GENERIC_HISTORY_CORES = {
    "gallagherpremrugby", "premrugby", "premiershiprugby", "seriea", "superlega", "eurolega", "eurocup",
    "premierleague", "laliga", "bundesliga", "ligue1", "nhl", "nba", "nfl", "niflpremiership", "scottishpremiership", "ligaportugal",
}
_TEAM_NEEDLE_STRIP_RE = re.compile(r"\b(?:fc|afc|cf|fk|sc|ac|as|us|ss|cd|ca|sl|cb|bc|c\.d\.|f\.c\.|basket|basketball|baloncesto|volley)\b", re.I)
_TRAILING_NOISE_RE = re.compile(r"[.\-–—\s]+\b(?:diretta\s+streaming|in\s+diretta|live\s+streaming|dazn|nba\s+league\s+pass|m\+\s*basket\s*\d+|catalu[ñn]a)\s*$", re.I)
_LEADING_NOISE_RE = re.compile(r"^(?:en\s+cours\s*|[\u2600-\u27bf\U0001f300-\U0001faff·•⭐✨⚽🏀🏈🏉🏒🎾🏁🏐]+\s*)+", re.I)
_DISPLAY_DUP_PREFIX_RE = re.compile(
    r"^(?:liga\s+endesa\s+liga\s+regular|nba\s+liga\s+regular|nfl\s+liga\s+regular|foot\s*[•·]\s*liga\s+portugal|pallanuoto\s*,\s*)\s*",
    re.I,
)
_REJECT_REASON_ORDER = [
    "low_quorum", "eurosport_unverified", "strict_no_fixture", "venue_or_session_mismatch", "missing_live_tag",
    "excluded_division", "block_keyword", "history_replay", "epg_conflict", "wrong_sport_match",
    "outside_fixture_window", "no_calendar_slot_today", "same_day_repeat",
]
_PDC_NO_AFT_DATES = {"2027-01-02", "2027-01-03"}
_COMP_DESCS_CACHE: list[tuple[str, str]] | None = None


def _is_ncaa_bb_playoff(dt_utc: datetime) -> bool:
    m, d = dt_utc.month, dt_utc.day
    return (m == 3 and d >= 14) or (m == 4 and d <= 12)


def _fix_cross_sport_team_alias(name: str, sport: str) -> str:
    if sport == "Calcio":
        name = re.sub(r"\bdundee\s+stars\b", "Dundee", name or "", flags=re.I)
    if sport == "Basket":
        name = re.sub(r"\bgalatasarai\b", "Galatasaray", name or "", flags=re.I)
    return name


def _get_comp_desc(comp: str) -> str:
    global _COMP_DESCS_CACHE
    if _COMP_DESCS_CACHE is None:
        cfg_path = Path(__file__).resolve().parent.parent / "config" / "competitions.yaml"
        try:
            data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            raw = data.get("competition_descriptions") or {}
            _COMP_DESCS_CACHE = sorted(
                ((str(k).lower(), str(v).strip()) for k, v in raw.items() if k and v),
                key=lambda x: len(x[0]),
                reverse=True,
            )
        except Exception:
            _COMP_DESCS_CACHE = []
    c_low = (comp or "").lower()
    for key, desc in _COMP_DESCS_CACHE:
        if key in c_low:
            return desc
    return ""


def _sport_slug(sport: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (sport or "").lower()).strip("_")


def _clean_display_title(title: str, sport: str) -> str:
    t = _LEADING_NOISE_RE.sub("", title or "")
    t = _DISPLAY_DUP_PREFIX_RE.sub("", t)
    t = re.sub(r"[\u2600-\u27bf\U0001f300-\U0001faff]+", " ", t)
    t = re.sub(r"\s+·\s+", " • ", t)
    t = translate_event_title_it(t, sport)
    t = _fix_cross_sport_team_alias(t, sport)
    t = _TRAILING_NOISE_RE.sub("", t).strip(" -–—.,·")
    return re.sub(r"\s+", " ", t).strip()


def _team_needles(name: str) -> list[str]:
    needles: set[str] = set()
    sp = norm_text_spaced(name)
    if len(sp) >= 4:
        needles.add(sp)
    sp_clean = norm_text_spaced(_TEAM_NEEDLE_STRIP_RE.sub(" ", SPONSOR_STRIP_RE.sub(" ", sp)))
    if len(sp_clean) >= 4 and sp_clean not in _GENERIC_TEAM_TOK:
        needles.add(sp_clean)
    toks = sp_clean.split()
    if len(toks) >= 2 and len(toks[-1]) >= 6 and toks[-1] not in _GENERIC_TEAM_TOK:
        needles.add(toks[-1])
    return sorted(needles, key=len, reverse=True)


def _winter_hour_ok(dt_utc: datetime, cfg: AppConfig, text: str) -> bool:
    h = dt_utc.astimezone(cfg.display_tz).hour
    low = text.lower()
    if _ASIA_WINTER_RE.search(low):
        return 1 <= h <= 12
    if _NA_WINTER_RE.search(low):
        return h >= 15 or h <= 3
    return 8 <= h <= 22


def _is_hidden(ev_id: str, date_s: str, sport: str, title: str, ch_name: str, hidden_rules: list[dict[str, Any]]) -> bool:
    sp_l, t_l, c_l = sport.lower(), title.lower(), ch_name.lower()
    for h in hidden_rules:
        if h.get("id") and ev_id and str(h["id"]) == ev_id:
            return True
        if h.get("data") and h["data"] != date_s:
            continue
        if h.get("sport") and h["sport"].lower() != sp_l:
            continue
        if h.get("canale") and h["canale"].lower() not in c_l:
            continue
        ht = str(h.get("evento") or "").strip().lower()
        if len(ht) >= 3 and (ht in t_l or t_l in ht):
            return True
    return False


def _history_sig(sport: str, title: str, pair: tuple[str, str] | None, session_tag: str) -> str:
    core = f"{pair[0]}-{pair[1]}" if pair else re.sub(r"[^a-z0-9]", "", title.lower())[:42]
    return f"{sport.lower()}|{core}|{session_tag}"


def _is_in_history(sig: str, start_utc: datetime, history_index: dict[str, list[datetime]], replay_after_min: int, has_pair: bool = True, allow_b2b_live: bool = False) -> bool:
    if not has_pair:
        core = sig.split("|")[1] if "|" in sig else ""
        if core in _GENERIC_HISTORY_CORES:
            return False
    seen_dts = history_index.get(sig)
    if not seen_dts:
        return False
    for prev_dt in seen_dts:
        gap_min = (start_utc - prev_dt).total_seconds() / 60.0
        if gap_min > replay_after_min:
            if allow_b2b_live and gap_min >= 20 * 60:
                continue
            return True
    return False


def _clean_comp_label(comp: str) -> str:
    if re.search(r"\b(?:first\s+division\s+a|campionato\s+belga)\b", comp or "", re.I):
        return "Jupiler Pro League"
    if re.search(r"\bserie\s*a\s+unipol\b", comp or "", re.I):
        return "Serie A SisalClub"
    return comp


def _compose_fixture_note(fx: Fixture) -> str:
    parts: list[str] = []
    if fx.extra_note:
        parts.append(fx.extra_note)
    if fx.venue and "Impianto:" not in fx.extra_note:
        parts.append(f"Impianto: {fx.venue}")
    if fx.competition == "Serie A1 Femminile":
        parts.append("Serie A1 Fineco: tutte su DAZN, 3/turno gratis su YouTube LVF.")
    elif fx.competition == "SuperLega":
        parts.append("SuperLega Credem Banca: tutte su VBTV, selezioni su Rai Sport e DAZN.")
    elif fx.competition == "Serie BKT":
        parts.append("In Italia: DAZN / LaB Channel / OneFootball TV • All'estero: 3 gare/turno gratis su Destination Calcio.")
    return " • ".join(parts)


def _enrich_missing_note(ev: ValidatedEvent) -> None:
    desc = _get_comp_desc(ev.competition) or _get_comp_desc(ev.title)
    if not ev.note:
        low_all = f"{ev.competition} {ev.title}".lower()
        if ev.sport == "Pallavolo" and ev.competition == "Serie A1 Femminile":
            ev.note = "Serie A1 Fineco: tutte su DAZN, 3/turno gratis su YouTube LVF."
        elif ev.sport == "Pallavolo" and ev.competition == "SuperLega":
            ev.note = "SuperLega Credem Banca: tutte su VBTV, selezioni su Rai Sport e DAZN."
        elif ev.sport == "Snooker & Darts" and "pdc" in low_all:
            ev.note = desc or "Alexandra Palace, Londra."
        elif ev.sport == "Tennis" and "six kings" in low_all:
            ev.note = "ANB Arena, Riad • Diretta Netflix." if set(ev.broadcasts.keys()) == {"italia_netflix"} else "ANB Arena, Riad."
        elif ev.sport == "Sci Alpino":
            if "bormio" in low_all:
                ev.note = "Coppa del Mondo di Sci Alpino FIS • Pista Stelvio, Bormio (Italia)."
            elif "gosau" in low_all or "dachstein" in low_all:
                ev.note = "Coppa del Mondo di Sci Alpino FIS • Tappa su Dachstein West / Gosau (Austria)."
            else:
                ev.note = desc or f"Coppa del Mondo FIS di Sci Alpino • {ev.competition}."
        elif ev.sport == "Salto con gli Sci":
            if "oberstdorf" in low_all:
                ev.note = "75° Torneo dei 4 Trampolini (Vierschanzentournee) • Schattenbergschanze HS137, Oberstdorf (Germania)."
            elif "garmisch" in low_all:
                ev.note = "75° Torneo dei 4 Trampolini (Vierschanzentournee) • Große Olympiaschanze HS142, Garmisch-Partenkirchen (Germania)."
            elif "innsbruck" in low_all or "bischofshofen" in low_all:
                ev.note = f"75° Torneo dei 4 Trampolini (Vierschanzentournee) • {ev.competition}."
            else:
                ev.note = desc or f"Coppa del Mondo FIS di Salto con gli Sci • {ev.competition}."
        elif ev.sport == "Biathlon":
            ev.note = desc or f"Coppa del Mondo IBU di Biathlon • {ev.competition}."
        elif ev.sport == "Sci di Fondo":
            ev.note = desc or f"Coppa del Mondo FIS di Sci di Fondo • {ev.competition}."
        elif ev.sport == "Ciclismo" and "ciclocross" in low_all:
            ev.note = desc or f"Coppa del Mondo UCI di Ciclocross • {ev.competition} (categoria Élite)."
        elif desc:
            ev.note = desc
        elif ev.sport in _WINTER_SPORTS:
            ev.note = f"Coppa del Mondo FIS • {ev.competition}."
        return

    if desc:
        head_desc = desc.split("•")[0].strip().lower()
        if head_desc and head_desc not in ev.note.lower():
            ev.note = f"{desc} • {ev.note}"


def _apply_confirmed_rights(cfg: AppConfig, ev: ValidatedEvent) -> None:
    c_low = ev.competition.lower()
    if ev.sport == "Calcio" and "saudi pro league" in c_low:
        ch_sa = cfg.resolve_channel("Thmanyah", country="Arabia Saudita")
        if ch_sa:
            ev.add_broadcast(BroadcastRef(channel_id=ch_sa.id, tier="free", source_kind="editorial"))
    elif ev.sport == "Snooker & Darts" and "pdc" in c_low and ev.date_rome <= "2027-01-03":
        ch_dazn = cfg.resolve_channel("DAZN App Gratis (IT)", country="DAZN Free Italia")
        if ch_dazn:
            ev.add_broadcast(BroadcastRef(channel_id=ch_dazn.id, tier="free", source_kind="editorial"))
    elif ev.sport == "Basket" and "liga endesa" in c_low:
        ch = cfg.resolve_channel("DAZN App Gratis (PT)", country="DAZN Free Portogallo")
        if ch:
            ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier="free", source_kind="editorial"))
    elif ev.sport == "Cricket" and "big bash" in c_low:
        ch = cfg.resolve_channel("Willow TV", country="USA")
        if ch:
            ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier="pay", source_kind="editorial"))
    elif ev.sport == "Basket" and ("eurolega" in c_low or "eurocup" in c_low):
        ch = cfg.resolve_channel("EuroLeague TV", country="Europa")
        if ch:
            ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier="pay", source_kind="editorial"))
    elif ev.sport == "Tennis" and "united cup" in c_low:
        for ch_n, ch_c, tr in (
            ("SuperTennis", "Italia", "free"), ("TSN+", "Canada", "pay"),
            ("Tennis Channel", "USA", "pay"), ("Sky Sports Tennis", "Inghilterra", "pay"),
            ("Sky Sports Main Event", "Inghilterra", "pay"), ("Sky Sport 2 NZ", "Nuova Zelanda", "pay"),
            ("Eleven Sports 2 PL", "Polonia", "pay"), ("MAX Sport 2", "Bulgaria", "pay"),
            ("Sport 5 Plus", "Israele", "pay"), ("beIN SPORTS 2 FR", "Francia", "pay"),
            ("Digi Sport 2", "Romania", "free"),
        ):
            ch_u = cfg.resolve_channel(ch_n, country=ch_c)
            if ch_u:
                ev.add_broadcast(BroadcastRef(channel_id=ch_u.id, tier=tr, source_kind="editorial"))


def _prune_unconfirmed_arena_clusters(ev: ValidatedEvent) -> None:
    for prefix in ("serbia_arena_", "croazia_arena_sport_", "bosnia_arena_", "slovenia_arena_sport_", "israele_sport_5"):
        cluster = [(cid, ref) for cid, ref in ev.broadcasts.items() if cid.startswith(prefix)]
        if len(cluster) <= 1:
            continue
        has_epg = any(ref.source_kind == "epg_live" for _, ref in cluster)
        if has_epg:
            for cid, ref in cluster:
                if ref.source_kind == "tv_agg":
                    ev.broadcasts.pop(cid, None)
        else:
            tv_agg_items = [cid for cid, ref in cluster if ref.source_kind == "tv_agg"]
            if len(tv_agg_items) >= 2:
                for cid in tv_agg_items:
                    ev.broadcasts.pop(cid, None)


def _seed_events_from_fixtures(cfg: AppConfig, fixtures: list[Fixture]) -> dict[str, ValidatedEvent]:
    events: dict[str, ValidatedEvent] = {}
    for fx in fixtures:
        if fx.excluded or not (cfg.window_start_utc <= fx.start_utc <= cfg.window_end_utc):
            continue
        if fx.competition == "SHL" and fx.start_utc.astimezone(cfg.display_tz).hour < 10:
            continue
        if fx.competition == "NBA G League":
            continue
        nets_u = {n.upper() for n in fx.us_broadcasts}
        if fx.competition in ("NCAA Basket", "NCAA Basket Femminile"):
            if not _is_ncaa_bb_playoff(fx.start_utc) or not (nets_u & _MAJOR_NCAA_BB_NETS):
                continue

        dt_loc = fx.start_utc.astimezone(cfg.display_tz)
        h_clean = _fix_cross_sport_team_alias(fx.home, fx.sport)
        a_clean = _fix_cross_sport_team_alias(fx.away, fx.sport)
        comp_base = _clean_comp_label(fx.competition)
        comp_lbl = f"{comp_base} • {fx.round_label}" if fx.round_label else comp_base
        ev = ValidatedEvent(
            id=fx.id, start_utc=fx.start_utc, end_utc_est=fx.end_utc_est,
            date_rome=dt_loc.strftime("%Y-%m-%d"), time_rome=dt_loc.strftime("%H:%M"),
            sport=fx.sport, competition=comp_lbl, title=f"{h_clean} - {a_clean}",
            home=h_clean, away=a_clean, venue=fx.venue,
            note=_compose_fixture_note(fx).replace(fx.home, h_clean).replace(fx.away, a_clean),
            validation="fixture_exact",
        )
        for net_key, ch_name, ch_country in _US_NET_MAP:
            if any(net_key == n or (net_key in ("PRIME VIDEO", "AMAZON", "NETFLIX") and net_key in n) for n in nets_u):
                ch = cfg.resolve_channel(ch_name, country=ch_country)
                if ch:
                    ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier=ch.tier, pre_game_min=0, source_kind="fixture_api"))

        if fx.competition == "NBA":
            ch = cfg.resolve_channel("NBA League Pass", country="Italia")
            if ch:
                ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier="pay", pre_game_min=0, source_kind="fixture_api"))
        elif fx.competition == "NFL":
            ch = cfg.resolve_channel("DAZN NFL Game Pass", country="Italia")
            if ch:
                ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier="pay", pre_game_min=0, source_kind="fixture_api"))
        elif fx.competition == "Serie BKT":
            for ch_n in ("LaB Channel (Prime Video)", "DAZN IT", "OneFootball TV"):
                ch = cfg.resolve_channel(ch_n, country="Italia")
                if ch:
                    ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier="pay", pre_game_min=0, source_kind="fixture_api"))
        elif fx.competition in ("Serie A", "Bundesliga"):
            ch_z = cfg.resolve_channel("ZEE5", country="India")
            if ch_z:
                ev.add_broadcast(BroadcastRef(channel_id=ch_z.id, tier="free", pre_game_min=0, source_kind="fixture_api"))
        elif fx.competition == "Saudi Pro League":
            ch_sa = cfg.resolve_channel("Thmanyah", country="Arabia Saudita")
            if ch_sa:
                ev.add_broadcast(BroadcastRef(channel_id=ch_sa.id, tier="free", pre_game_min=0, source_kind="fixture_api"))
        elif fx.competition == "NHL" or (fx.competition == "NCAA Football" and (nets_u & _ESPN_DISNEY_IT_NETS)):
            ch = cfg.resolve_channel("Disney+ IT", country="Italia")
            if ch:
                ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier="pay", pre_game_min=0, source_kind="fixture_api"))
        elif fx.source == "iihf_u20":
            for ch_n, ch_c in (("ČT sport Plus (iVysílání)", "Rep. Ceca"), ("TSN 1", "Canada"), ("NHL Network", "USA")):
                ch = cfg.resolve_channel(ch_n, country=ch_c)
                if ch:
                    ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier=ch.tier, pre_game_min=0, source_kind="fixture_api"))

        if ev.broadcasts:
            events[ev.id] = ev
    return events


def _fuzzy_title_matches_pair(pair_ev: ValidatedEvent, other_ev: ValidatedEvent) -> bool:
    if pair_ev.home and pair_ev.away:
        t1, t2 = pair_ev.home.strip().lower(), pair_ev.away.strip().lower()
    else:
        p_split = re.split(r"\s+[-–—]\s+|\s+vs\.?\s+", pair_ev.title, maxsplit=1, flags=re.I)
        if len(p_split) != 2:
            return False
        t1, t2 = p_split[0].strip().lower(), p_split[1].strip().lower()

    def _core(name: str) -> str:
        toks = [w for w in re.findall(r"[a-z0-9]+", name) if len(w) >= 4 and w not in _GENERIC_TEAM_TOK]
        return " ".join(toks) if toks else name

    c1, c2 = _core(t1), _core(t2)
    other_l = re.sub(r"\s+", " ", other_ev.title.lower())
    if len(c1) < 4 or len(c2) < 4:
        return False
    s1, s2 = fuzz.partial_ratio(c1, other_l), fuzz.partial_ratio(c2, other_l)
    return max(s1, s2) >= 88 and min(s1, s2) >= 55


def _deduplicate_events(events: list[ValidatedEvent]) -> list[ValidatedEvent]:
    val_prio = {"manual": 0, "fixture_exact": 1, "editorial_live": 2, "calendar_venue": 3, "quorum_live": 4}
    ordered = sorted(events, key=lambda e: (val_prio.get(e.validation, 9), -len(e.note), -len(e.broadcasts), e.start_utc))
    kept: list[ValidatedEvent] = []
    kept_meta: list[tuple[ValidatedEvent, tuple[str, str] | None, str]] = []

    for ev in ordered:
        pair = extract_team_pair(ev.title, ev.sport)
        t_norm = re.sub(r"[^a-z0-9]", "", ev.title.lower())
        merged_into: ValidatedEvent | None = None
        for k_ev, k_pair, k_tnorm in kept_meta:
            if k_ev.sport != ev.sport or abs((ev.start_utc - k_ev.start_utc).total_seconds()) > 25 * 60:
                continue
            if pair and k_pair and (pair == k_pair or fuzzy_find_pair(pair, [k_pair], threshold=88)):
                merged_into = k_ev
                break
            if t_norm and k_tnorm and t_norm == k_tnorm:
                merged_into = k_ev
                break
            if (pair and not k_pair and _fuzzy_title_matches_pair(ev, k_ev)) or (k_pair and not pair and _fuzzy_title_matches_pair(k_ev, ev)):
                merged_into = k_ev
                break
        if merged_into is not None:
            for ref in ev.broadcasts.values():
                merged_into.add_broadcast(ref)
            if not merged_into.note and ev.note:
                merged_into.note = ev.note
            if not merged_into.venue and ev.venue:
                merged_into.venue = ev.venue
            if not merged_into.home and ev.home:
                merged_into.home, merged_into.away = ev.home, ev.away
        elif ev.validation == "editorial_live" and ev.sport == "Tennis" and set(ev.broadcasts.keys()) == {"italia_netflix"} and any(
            k_ev.sport == "Tennis" and k_ev.validation == "fixture_exact" and "six kings" in k_ev.competition.lower() and abs((ev.start_utc - k_ev.start_utc).total_seconds()) <= 120 * 60
            for k_ev, _, _ in kept_meta
        ):
            continue
        elif (
            ev.validation == "editorial_live" and not pair
            and any(k_ev.sport == ev.sport and k_ev.validation == "fixture_exact" and abs((ev.start_utc - k_ev.start_utc).total_seconds()) <= 20 * 60 and bool(set(k_ev.broadcasts.keys()) & set(ev.broadcasts.keys())) for k_ev, _, _ in kept_meta)
        ):
            continue
        else:
            kept.append(ev)
            kept_meta.append((ev, pair, t_norm))
    return kept


def match_and_validate(
    cfg: AppConfig, fixtures: list[Fixture], calendar_slots: list[CalendarSlot], sightings: list[BroadcastSighting],
    history_index: dict[str, list[datetime]], manual_added: list[dict[str, Any]], manual_hidden: list[dict[str, Any]], health: RunHealth,
) -> tuple[list[ValidatedEvent], list[dict[str, Any]]]:
    fuzzy_thr = int(cfg.defaults.get("fuzzy_team_threshold", 84))
    replay_after_min = int(cfg.defaults.get("history_replay_after_min", 120))
    quorum_min_ch = int(cfg.defaults.get("quorum_min_channels", 2))
    quorum_min_countries = int(cfg.defaults.get("quorum_min_countries", 2))
    quorum_win_min = int(cfg.defaults.get("quorum_window_min", 20))

    for s in sightings:
        sp_pair = extract_team_pair(s.title, s.sport)
        if sp_pair is not None:
            s.pair = sp_pair

    fx_by_sport_pair: dict[tuple[str, tuple[str, str]], list[Fixture]] = defaultdict(list)
    fx_by_sport: dict[str, list[Fixture]] = defaultdict(list)
    pair_list_by_sport: dict[str, list[tuple[str, str]]] = defaultdict(list)
    excluded_by_day_sport_pair: set[tuple[str, str, tuple[str, str]]] = set()
    wjc_fixtures: list[Fixture] = []
    spengler_fixtures: list[Fixture] = []

    for fx in fixtures:
        if fx.competition == "SHL" and fx.start_utc.astimezone(cfg.display_tz).hour < 10:
            continue
        if fx.competition in ("NCAA Basket", "NCAA Basket Femminile") and not _is_ncaa_bb_playoff(fx.start_utc):
            for pk in fx.pair_keys:
                excluded_by_day_sport_pair.add((fx.start_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d"), fx.sport, pk))
            continue
        d_s = fx.start_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        if fx.excluded or fx.competition == "NBA G League":
            for pk in fx.pair_keys:
                excluded_by_day_sport_pair.add((d_s, fx.sport, pk))
            continue
        fx_by_sport[fx.sport].append(fx)
        if fx.source == "iihf_u20":
            wjc_fixtures.append(fx)
        if "spengler" in f"{fx.id} {fx.competition}".lower():
            spengler_fixtures.append(fx)
        for pk in fx.pair_keys:
            fx_by_sport_pair[(fx.sport, pk)].append(fx)
            pair_list_by_sport[fx.sport].append(pk)

    epg_live_busy: dict[str, list[tuple[datetime, str, tuple[str, str] | None, str]]] = defaultdict(list)
    for s in sightings:
        if s.source_kind == "epg_xmltv" and s.has_live_flag and not cfg.global_block_re.search(f"{s.competition} {s.title}"):
            epg_live_busy[s.channel_id].append((s.start_utc, s.sport, s.pair, s.title))

    channel_pair_times: dict[tuple[str, str, tuple[str, str]], list[datetime]] = defaultdict(list)
    for s in sightings:
        if s.pair is not None:
            channel_pair_times[(s.date_local, s.channel_id, s.pair)].append(s.start_utc)

    slots_by_day_sport: dict[tuple[str, str], list[CalendarSlot]] = defaultdict(list)
    rest_by_day_sport: dict[tuple[str, str], list[CalendarSlot]] = defaultdict(list)
    for sl in calendar_slots:
        if sl.sport == "Snooker & Darts" and sl.date_local in _PDC_NO_AFT_DATES and sl.session_tag == "aft" and "pdc" in f"{sl.competition} {sl.title}".lower():
            continue
        (rest_by_day_sport if sl.is_rest_day else slots_by_day_sport)[(sl.date_local, sl.sport)].append(sl)

    events_map: dict[str, ValidatedEvent] = _seed_events_from_fixtures(cfg, fixtures)
    rejected_per_reason: dict[str, list[dict[str, Any]]] = defaultdict(list)
    rejected_seen: set[tuple[str, str, str, str]] = set()
    _MAX_PER_REASON = 25
    source_matched: dict[str, int] = defaultdict(int)

    def _reject(s: BroadcastSighting, reason: str, detail: str = "") -> None:
        health.rejected_by_reason[reason] += 1
        dedup_k = (reason, s.date_local, norm_text_spaced(s.title), s.channel_name)
        if dedup_k in rejected_seen or len(rejected_per_reason[reason]) >= _MAX_PER_REASON:
            return
        rejected_seen.add(dedup_k)
        row = {"date": s.date_local, "time": s.time_local, "sport": s.sport, "title": s.title, "channel": s.channel_name, "country": s.country, "source": s.source_key, "reason": reason}
        if detail:
            row["detail"] = detail
        rejected_per_reason[reason].append(row)

    def _has_epg_conflict(s: BroadcastSighting, target_sport: str, target_pairs: list[tuple[str, str]]) -> str:
        if s.source_key != "fotmob_tv" or _MULTISTREAM_OTT_RE.search(s.channel_id):
            return ""
        t_list = list(set(target_pairs))
        thr = 40 if s.country == "Grecia" else 75
        for b_dt, b_sp, b_pair, b_title in epg_live_busy.get(s.channel_id, []):
            if abs((s.start_utc - b_dt).total_seconds()) <= 20 * 60:
                if b_sp != target_sport:
                    return f"{b_sp}: {b_title}"
                if b_pair and t_list and not fuzzy_find_pair(b_pair, t_list, threshold=thr):
                    return f"{b_sp}: {b_title}"
        return ""

    def _match_fixture_in_title(s: BroadcastSighting, win_b: int, win_a: int) -> tuple[Fixture | None, int]:
        t_spaced = f" {norm_text_spaced(s.title)} "
        if len(t_spaced) < 10:
            return None, 0
        best_txt: tuple[int, int, int, Fixture] | None = None
        for fx in fx_by_sport.get(s.sport, []):
            delta = int(round((s.start_utc - fx.start_utc).total_seconds() / 60.0))
            if not (-win_b <= delta <= win_a):
                continue
            h_hit = next((n for n in _team_needles(fx.home) if f" {n} " in t_spaced), "")
            if not h_hit:
                continue
            a_hit = next((n for n in _team_needles(fx.away) if f" {n} " in t_spaced.replace(f" {h_hit} ", " ", 1)), "")
            if not a_hit:
                continue
            cand = (len(h_hit) + len(a_hit), -abs(delta), delta, fx)
            if best_txt is None or cand[:2] > best_txt[:2]:
                best_txt = cand
        return (best_txt[3], max(0, -best_txt[2])) if best_txt is not None else (None, 0)

    def _find_fixture_match(s: BroadcastSighting) -> tuple[Fixture | None, int, str]:
        sp_cfg = cfg.sports.get(s.sport) or {}
        win_b = int(sp_cfg.get("window_min_before", cfg.defaults.get("strict_window_min_before", 45)))
        win_a = int(sp_cfg.get("window_min_after", cfg.defaults.get("strict_window_min_after", 20)))

        if s.sport == "Hockey su ghiaccio" and spengler_fixtures and _SPENGLER_TITLE_RE.search(f"{s.competition} {s.title} {s.raw_text}") and not _SPENGLER_NON_FINAL_RE.search(f"{s.title} {s.raw_text}".lower()):
            sp_hits = [(int(round((s.start_utc - fx.start_utc).total_seconds() / 60.0)), fx) for fx in spengler_fixtures if -win_b <= int(round((s.start_utc - fx.start_utc).total_seconds() / 60.0)) <= win_a]
            if sp_hits:
                d_b, fx_b = min(sp_hits, key=lambda x: abs(x[0]))
                return fx_b, max(0, -d_b), ""

        if not s.pair:
            if s.sport == "Hockey su ghiaccio" and wjc_fixtures and _WJC_TITLE_RE.search(f"{s.competition} {s.title} {s.raw_text}"):
                hits = [(int(round((s.start_utc - fx.start_utc).total_seconds() / 60.0)), fx) for fx in wjc_fixtures if -win_b <= int(round((s.start_utc - fx.start_utc).total_seconds() / 60.0)) <= win_a]
                if hits:
                    d_b, fx_b = min(hits, key=lambda x: abs(x[0]))
                    return fx_b, max(0, -d_b), ""
            if s.sport == "Basket" and _EUROLEAGUE_GENERIC_RE.search(f"{s.competition} {s.title} {s.raw_text}"):
                el_hits = [(int(round((s.start_utc - fx.start_utc).total_seconds() / 60.0)), fx) for fx in fx_by_sport.get("Basket", []) if fx.competition == "Eurolega" and -30 <= (s.start_utc - fx.start_utc).total_seconds() / 60.0 <= 20]
                if len(el_hits) == 1:
                    return el_hits[0][1], max(0, -el_hits[0][0]), ""
            fx_t, pre_t = _match_fixture_in_title(s, win_b, win_a)
            return (fx_t, pre_t, "") if fx_t is not None else (None, 0, "")

        if (s.date_local, s.sport, s.pair) in excluded_by_day_sport_pair:
            return None, 0, "excluded_division"
        cands = fx_by_sport_pair.get((s.sport, s.pair))
        if not cands:
            fp = fuzzy_find_pair(s.pair, pair_list_by_sport.get(s.sport, []), threshold=fuzzy_thr)
            if fp:
                cands = fx_by_sport_pair.get((s.sport, fp))
        if not cands:
            fx_t, pre_t = _match_fixture_in_title(s, win_b, win_a)
            return (fx_t, pre_t, "") if fx_t is not None else (None, 0, "no_fixture")

        in_win = [(int(round((s.start_utc - fx.start_utc).total_seconds() / 60.0)), fx) for fx in cands if -win_b <= int(round((s.start_utc - fx.start_utc).total_seconds() / 60.0)) <= win_a]
        if not in_win:
            return None, 0, "outside_fixture_window"
        d_b, fx_b = min(in_win, key=lambda x: abs(x[0]))
        return fx_b, max(0, -d_b), ""

    def _attach_to_fixture(fx: Fixture, s: BroadcastSighting, pre_game_min: int) -> None:
        ev = events_map.get(fx.id)
        if ev is None:
            dt_loc = fx.start_utc.astimezone(cfg.display_tz)
            h_clean = _fix_cross_sport_team_alias(fx.home, fx.sport)
            a_clean = _fix_cross_sport_team_alias(fx.away, fx.sport)
            comp_base = _clean_comp_label(fx.competition)
            ev = ValidatedEvent(
                id=fx.id, start_utc=fx.start_utc, end_utc_est=fx.end_utc_est,
                date_rome=dt_loc.strftime("%Y-%m-%d"), time_rome=dt_loc.strftime("%H:%M"),
                sport=fx.sport, competition=f"{comp_base} • {fx.round_label}" if fx.round_label else comp_base,
                title=f"{h_clean} - {a_clean}", home=h_clean, away=a_clean,
                venue=fx.venue, note=_compose_fixture_note(fx).replace(fx.home, h_clean).replace(fx.away, a_clean),
                validation="fixture_exact",
            )
            events_map[fx.id] = ev
        src_kind_out = "tv_agg" if s.source_kind == "api_trusted" else ("editorial" if s.source_kind == "editorial" else "epg_live")
        ev.add_broadcast(BroadcastRef(channel_id=s.channel_id, tier=s.tier, pre_game_min=pre_game_min, source_kind=src_kind_out))
        source_matched[s.source_key] += 1

    quorum_buckets: dict[tuple[str, str, str, int], list[BroadcastSighting]] = defaultdict(list)

    for s in sightings:
        if cfg.is_channel_blocked(s.channel_name, s.country):
            _reject(s, "blocked_channel")
            continue
        sp_cfg = cfg.sports.get(s.sport) or {}
        policy = str(sp_cfg.get("policy") or "quorum_only")
        sp_block = cfg.sport_block_res.get(s.sport)
        comb_ct = f"{s.competition} {s.title}"

        if s.xmltv_previously_shown:
            _reject(s, "xmltv_previously_shown")
            continue
        if cfg.global_block_re.search(comb_ct) or (sp_block and sp_block.search(comb_ct)):
            _reject(s, "block_keyword")
            continue
        if has_past_year(comb_ct, cfg.now_local):
            _reject(s, "past_year")
            continue
        if s.title.strip().lower() in ("femminile", "maschile", ""):
            _reject(s, "block_keyword")
            continue
        if _GARBAGE_GENERIC_TITLE_RE.match(s.title) and not (s.sport == "Calcio" and re.match(r"^\s*premier\s+league\s*$", s.title.strip(), re.I)):
            _reject(s, "strict_no_fixture" if policy == "strict" else "block_keyword")
            continue
        if s.sport == "Boxe" and _SOCCER_WORDS_IN_BOXE_RE.search(f"{comb_ct} {s.raw_text}"):
            _reject(s, "wrong_sport_match")
            continue
        if _EXCLUDED_DIV_RE.search(comb_ct) or _EXCLUDED_CLUBS_EXTRA_RE.search(f"{comb_ct} {s.raw_text}"):
            _reject(s, "excluded_division")
            continue
        if s.sport == "Hockey su ghiaccio" and _EIHL_CLUBS_RE.search(f"{comb_ct} {s.raw_text}"):
            _reject(s, "excluded_division")
            continue
        if s.sport == "Calcio" and (_CYMRU_CLUBS_RE.search(comb_ct) or _ISRAELI_LEAGUE_CLUBS_RE.search(comb_ct)):
            _reject(s, "excluded_division")
            continue
        if _is_hidden("", s.date_local, s.sport, s.title, s.channel_name, manual_hidden):
            _reject(s, "manual_hidden")
            continue
        if not (cfg.window_start_utc <= s.start_utc <= cfg.window_end_utc):
            _reject(s, "out_of_window")
            continue

        fx_hit, pre_min, fx_err = _find_fixture_match(s)
        if fx_hit is not None:
            if s.channel_name in ("Sportitalia", "SoloCalcio") and fx_hit.competition in _IT_PRO_SOCCER_COMPS:
                _reject(s, "studio_show_channel")
                continue
            conflict = _has_epg_conflict(s, fx_hit.sport, fx_hit.pair_keys)
            if conflict:
                _reject(s, "epg_conflict", conflict)
                continue
            _attach_to_fixture(fx_hit, s, pre_min)
            continue
        if fx_err in ("excluded_division", "outside_fixture_window"):
            _reject(s, fx_err)
            continue

        if s.pair is not None:
            all_t = channel_pair_times.get((s.date_local, s.channel_id, s.pair), [])
            if len(all_t) > 1 and (s.start_utc - min(all_t)).total_seconds() >= 90 * 60:
                _reject(s, "same_day_repeat")
                continue

        low_all = f"{s.competition} {s.title} {s.raw_text}".lower()
        if s.sport == "Calcio" and infer_competition("Calcio", s.title, f"{s.competition} {s.raw_text}") in ("NIFL Premiership", "Cymru Premier (Galles)", "Ligat ha'Al"):
            _reject(s, "excluded_division")
            continue
        if s.sport in ("NBA", "Basket") and infer_competition(s.sport, s.title, f"{s.competition} {s.raw_text}") in ("BSL Turchia (Basket)", "BBL Germania (Basket)", "NBA G League"):
            _reject(s, "excluded_division")
            continue
        if s.sport == "Basket" and re.search(r"\b(?:ncaa|college\s+basketball|men'?s\s+college\s+basketball|women'?s\s+college\s+basketball)\b", low_all) and not _is_ncaa_bb_playoff(s.start_utc):
            _reject(s, "excluded_division")
            continue

        if policy == "strict":
            allow_specials = [x.lower() for x in (sp_cfg.get("allow_special_titles") or [])]
            if any(sp_t in low_all for sp_t in allow_specials) and s.start_utc.astimezone(cfg.display_tz).weekday() == 6:
                is_rz = bool(re.search(r"\bred\s*zone\b", low_all))
                spec_slug = "nfl_redzone" if is_rz else re.sub(r"[^a-z0-9]+", "_", s.title.lower())[:20]
                ev_id = f"{_sport_slug(s.sport)}:{s.date_local}:special_{spec_slug}"
                ev = events_map.setdefault(ev_id, ValidatedEvent(id=ev_id, start_utc=s.start_utc, end_utc_est=s.start_utc + timedelta(minutes=int(sp_cfg.get("default_duration_min", 200))), date_rome=s.date_local, time_rome=s.time_local, sport=s.sport, competition="NFL • RedZone" if is_rz else s.competition, title="NFL RedZone" if is_rz else _clean_display_title(s.title, s.sport), note="Diretta NFL RedZone (tutti i touchdown della domenica)." if is_rz else "", validation="quorum_live"))
                ev.add_broadcast(BroadcastRef(channel_id=s.channel_id, tier=s.tier, source_kind="tv_agg" if s.source_kind == "api_trusted" else "epg_live"))
                source_matched[s.source_key] += 1
                continue

            sub_quorum = [x.lower() for x in (sp_cfg.get("allow_sub_competitions_quorum") or [])]
            if sub_quorum and any(sq in low_all for sq in sub_quorum):
                if s.pair is None:
                    _reject(s, "strict_no_fixture")
                    continue
                sig = _history_sig(s.sport, s.title, s.pair, s.session_tag)
                bucket = int(s.start_utc.timestamp() // (quorum_win_min * 60))
                quorum_buckets[(s.date_local, s.sport, sig, bucket)].append(s)
                continue

            trusted = set(sp_cfg.get("trusted_tv_sources") or [])
            if s.source_kind == "api_trusted" and s.source_key in ("fotmob_tv", "livesportsontv", "liveonsat", "live_footballontv_uk") and ("fotmob" in trusted or "livesportsontv" in trusted or s.source_key == "live_footballontv_uk") and s.pair:
                conflict = _has_epg_conflict(s, s.sport, [s.pair])
                if conflict:
                    _reject(s, "epg_conflict", conflict)
                    continue
                sig = _history_sig(s.sport, s.title, s.pair, s.session_tag)
                is_intl_s = bool(_INTL_CUP_RE.search(low_all))
                if _is_in_history(sig, s.start_utc, history_index, replay_after_min, has_pair=True, allow_b2b_live=bool(s.has_live_flag and s.pair and not is_intl_s)):
                    _reject(s, "history_replay")
                    continue
                ev_id = f"{_sport_slug(s.sport)}:{s.date_local}:{s.pair[0]}-{s.pair[1]}"
                clean_comp = infer_competition(s.sport, s.title, f"{s.competition} {s.raw_text}")
                if clean_comp == s.sport and s.competition and s.competition != s.sport:
                    clean_comp = _clean_comp_label(s.competition)
                ev = events_map.setdefault(ev_id, ValidatedEvent(id=ev_id, start_utc=s.start_utc, end_utc_est=s.start_utc + timedelta(minutes=int(sp_cfg.get("default_duration_min", 120))), date_rome=s.date_local, time_rome=s.time_local, sport=s.sport, competition=clean_comp, title=_clean_display_title(s.title, s.sport), validation="quorum_live"))
                ev.add_broadcast(BroadcastRef(channel_id=s.channel_id, tier=s.tier, source_kind="tv_agg"))
                source_matched[s.source_key] += 1
                continue

            if s.source_kind == "editorial" and s.source_key in ("it_extra_guides", "oasport_rss", "bolanatv_pt", "futbolenlatv_es", "tvsports_fr", "tv_sports_fr") and s.pair:
                existing_ev = None
                for ev_c in events_map.values():
                    if ev_c.sport != s.sport or abs((ev_c.start_utc - s.start_utc).total_seconds()) > 20 * 60:
                        continue
                    ev_p = extract_team_pair(ev_c.title, ev_c.sport)
                    if ev_p and (ev_p == s.pair or fuzzy_find_pair(s.pair, [ev_p], threshold=86)):
                        existing_ev = ev_c
                        break
                if existing_ev is not None:
                    if not (s.channel_name in ("Sportitalia", "SoloCalcio") and any(c in existing_ev.competition for c in _IT_PRO_SOCCER_COMPS)):
                        existing_ev.add_broadcast(BroadcastRef(channel_id=s.channel_id, tier=s.tier, source_kind="editorial"))
                        source_matched[s.source_key] += 1
                        continue

            _reject(s, "strict_no_fixture")
            continue

        if policy == "calendar_venue":
            s_subdisc = detect_subdisc(s.sport, low_all)
            is_rest = any((not rs.subdisc or not s_subdisc or rs.subdisc == s_subdisc) and any(v in low_all for v in rs.venues) for rs in rest_by_day_sport.get((s.date_local, s.sport), []))
            if is_rest:
                _reject(s, "calendar_rest_day")
                continue

            active_slots = slots_by_day_sport.get((s.date_local, s.sport), [])
            if not active_slots:
                if s.sport == "Cricket" and s.has_live_flag and s.channel_name in _CRICKET_LIVE_CHANS:
                    sig = _history_sig(s.sport, s.title, s.pair, s.session_tag)
                    bucket = int(s.start_utc.timestamp() // (quorum_win_min * 60))
                    quorum_buckets[(s.date_local, s.sport, sig, bucket)].append(s)
                    continue
                if s.source_kind == "editorial" and s.source_key != "ertflix_gr" and not s.eurosport_strict:
                    if not s.pair and len(re.findall(r"[a-zA-Z0-9À-ÿ]{3,}", s.title)) < 2:
                        _reject(s, "no_calendar_slot_today")
                        continue
                    sig = _history_sig(s.sport, s.title, s.pair, s.session_tag)
                    if _is_in_history(sig, s.start_utc, history_index, replay_after_min, has_pair=(s.pair is not None)):
                        _reject(s, "history_replay")
                        continue
                    ev_id = f"{_sport_slug(s.sport)}:{s.date_local}:{sig.split('|')[1]}_{s.session_tag}"
                    ev = events_map.setdefault(ev_id, ValidatedEvent(id=ev_id, start_utc=s.start_utc, end_utc_est=s.start_utc + timedelta(minutes=int(sp_cfg.get("default_duration_min", 120))), date_rome=s.date_local, time_rome=s.time_local, sport=s.sport, competition=_clean_comp_label(s.competition), title=_clean_display_title(s.title, s.sport), validation="editorial_live"))
                    ev.add_broadcast(BroadcastRef(channel_id=s.channel_id, tier=s.tier, source_kind="editorial"))
                    source_matched[s.source_key] += 1
                    continue
                _reject(s, "no_calendar_slot_today")
                continue

            cx_exact_ok = (
                s.sport == "Ciclismo" and s_subdisc == "cyclocross"
                and any(
                    sl.subdisc == "cyclocross" and sl.start_utc is not None
                    and -15.0 <= (s.start_utc - sl.start_utc).total_seconds() / 60.0 <= 10.0
                    and any(ser in low_all and ser in f"{sl.competition} {sl.raw}".lower() for ser in _CX_SERIES_TOKENS)
                    for sl in active_slots
                )
            )
            if s.eurosport_strict and not s.has_live_flag and not s.venue_tokens and not cx_exact_ok:
                _reject(s, "eurosport_unverified")
                continue

            scored_slots: list[tuple[int, float, CalendarSlot]] = []
            for sl in active_slots:
                if sl.subdisc and s_subdisc and sl.subdisc != s_subdisc:
                    continue
                if sl.source == "espn_cricket_test":
                    venue_ok = all(any(alias in low_all for alias in grp.split("|") if len(alias) >= 4) for grp in sl.venues)
                elif s.venue_tokens:
                    venue_ok = bool(s.venue_tokens & sl.venues) or any(v in low_all for v in sl.venues if len(v) >= 4)
                elif cx_exact_ok:
                    cx_comp_low = f"{sl.competition} {sl.raw}".lower()
                    venue_ok = any(ser in low_all and ser in cx_comp_low for ser in _CX_SERIES_TOKENS) and sl.start_utc is not None and -15.0 <= (s.start_utc - sl.start_utc).total_seconds() / 60.0 <= 10.0
                else:
                    venue_ok = any(v in low_all for v in sl.venues if len(v) >= 4)
                if not venue_ok:
                    continue
                if sl.start_utc is not None:
                    delta_m = (s.start_utc - sl.start_utc).total_seconds() / 60.0
                    max_before = 105.0 if s.sport in ("Sci di Fondo", "Biathlon") else (90.0 if sl.source == "espn_cricket_test" else 60.0)
                    max_after = 55.0 if sl.subdisc == "cyclocross" else (120.0 if sl.source == "espn_cricket_test" else 90.0)
                    if not (-max_before <= delta_m <= max_after):
                        continue
                    time_dist = abs(delta_m)
                else:
                    time_dist = 0.0
                sess_penalty = 0 if (not sl.session_tag or not s.session_tag or sl.session_tag == s.session_tag) else 1
                scored_slots.append((sess_penalty, time_dist, sl))

            if not scored_slots and not s.venue_tokens and s.sport in _WINTER_SPORTS | {"Ciclismo"} and s.channel_name in _WINTER_GENERIC_FALLBACK_CHANS:
                gen_ok = [
                    sl for sl in active_slots
                    if (not sl.subdisc or not s_subdisc or sl.subdisc == s_subdisc)
                    and (not sl.start_utc or -105.0 <= (s.start_utc - sl.start_utc).total_seconds() / 60.0 <= 90.0)
                    and _winter_hour_ok(s.start_utc, cfg, f"{sl.competition} {sl.title} {s.title}")
                    and (s.has_live_flag or s.channel_name in ("Rai 2", "Rai Sport", "Peacock", "CBC Gem"))
                    and re.search(r"\b(?:coppa\s+del\s+mondo|world\s+cup|slalom|downhill|super[\s-]?g|discesa|gigante|salto|ski\s+jumping|ciclocross|tour\s+de\s+ski|biathlon)\b", low_all)
                ]
                if len(gen_ok) > 1:
                    if re.search(r"\b(?:donne|femminile|women|ladies)\b", low_all):
                        gen_ok = [sl for sl in gen_ok if sl.session_tag in ("w", "run1", "run2") or re.search(r"\b(?:gosau|semering|kranjska|donne|women|femminile)\b", f"{sl.competition} {sl.title} {sl.raw}".lower())] or gen_ok
                    elif re.search(r"\b(?:uomini|maschile|men)\b", low_all):
                        gen_ok = [sl for sl in gen_ok if sl.session_tag in ("m", "m_qual") or re.search(r"\b(?:bormio|adelboden|wengen|uomini|men|maschile)\b", f"{sl.competition} {sl.title} {sl.raw}".lower())] or gen_ok
                if len({sl.competition for sl in gen_ok}) == 1 and gen_ok:
                    best_g = min(gen_ok, key=lambda sl: (0 if (not sl.session_tag or not s.session_tag or sl.session_tag == s.session_tag) else 1, abs((s.start_utc - sl.start_utc).total_seconds()) if sl.start_utc else 0.0))
                    scored_slots = [(0, 0.0, best_g)]

            if not scored_slots:
                _reject(s, "venue_or_session_mismatch")
                continue

            scored_slots.sort(key=lambda x: (x[0], x[1]))
            matched_slot = scored_slots[0][2]
            if s.sport in _WINTER_SPORTS and matched_slot.start_utc is None and not _winter_hour_ok(s.start_utc, cfg, f"{matched_slot.competition} {matched_slot.title} {s.title}"):
                _reject(s, "winter_off_hours")
                continue
            sig = _history_sig(s.sport, matched_slot.title or s.title, s.pair, matched_slot.session_tag or s.session_tag)
            if matched_slot.start_utc is None and _is_in_history(sig, s.start_utc, history_index, replay_after_min, has_pair=(s.pair is not None)):
                _reject(s, "history_replay")
                continue
            ev_dt = matched_slot.start_utc or s.start_utc
            dt_loc = ev_dt.astimezone(cfg.display_tz)
            id_seed = f"{matched_slot.title}_{matched_slot.session_tag}" if matched_slot.source in ("espn_cricket_test", "verified_winter") else f"{matched_slot.competition}_{matched_slot.session_tag}"
            ev_id = f"{_sport_slug(s.sport)}:{s.date_local}:{re.sub(r'[^a-z0-9]+', '_', id_seed.lower()).strip('_')}"
            ev = events_map.setdefault(ev_id, ValidatedEvent(id=ev_id, start_utc=ev_dt, end_utc_est=ev_dt + timedelta(minutes=450 if matched_slot.source == "espn_cricket_test" else int(sp_cfg.get("default_duration_min", 150))), date_rome=dt_loc.strftime("%Y-%m-%d"), time_rome=dt_loc.strftime("%H:%M"), sport=s.sport, competition=matched_slot.competition, title=matched_slot.title or _clean_display_title(s.title, s.sport), validation="calendar_venue"))
            ev.add_broadcast(BroadcastRef(channel_id=s.channel_id, tier=s.tier, source_kind="editorial" if s.source_kind == "editorial" else "epg_live"))
            source_matched[s.source_key] += 1
            continue

        if sp_cfg.get("require_live_tag_on_xmltv") and s.source_kind == "epg_xmltv" and not s.has_live_flag:
            _reject(s, "missing_live_tag")
            continue
        sig = _history_sig(s.sport, s.title, s.pair, s.session_tag)
        bucket = int(s.start_utc.timestamp() // (quorum_win_min * 60))
        quorum_buckets[(s.date_local, s.sport, sig, bucket)].append(s)

    for (d_loc, sp, sig, _bucket), group in quorum_buckets.items():
        uniq_channels = {x.channel_id for x in group}
        uniq_countries = {x.country for x in group}
        has_trusted = any(x.source_kind in ("editorial", "api_trusted") and x.source_key != "ertflix_gr" for x in group)
        rep = sorted(group, key=lambda x: (0 if (x.source_kind == "editorial" and x.source_key != "ertflix_gr") else (1 if x.source_kind == "api_trusted" else 2), x.start_utc))[0]
        is_intl_cup = bool(_INTL_CUP_RE.search(f"{rep.competition} {rep.title} {rep.raw_text}"))
        rep_hour_it = rep.start_utc.astimezone(cfg.display_tz).hour
        is_eu_night_replay = (sp != "Cricket") and (0 <= rep_hour_it <= 9)
        known_domestic_live = rep.has_live_flag and rep.sport_only and rep.pair is not None and not is_intl_cup and not is_eu_night_replay and sp in ("Basket", "Pallavolo", "Hockey su ghiaccio", "Pallamano", "Pallanuoto", "Cricket")
        if not has_trusted and not known_domestic_live and (len(uniq_channels) < quorum_min_ch or len(uniq_countries) < quorum_min_countries):
            for x in group:
                _reject(x, "low_quorum")
            continue
        allow_b2b = bool(rep.has_live_flag and rep.pair and not is_intl_cup)
        if _is_in_history(sig, rep.start_utc, history_index, replay_after_min, has_pair=(rep.pair is not None), allow_b2b_live=allow_b2b):
            for x in group:
                _reject(x, "history_replay")
            continue

        dur = int((cfg.sports.get(sp) or {}).get("default_duration_min", 120))
        ev_id = f"{_sport_slug(sp)}:{d_loc}:{sig.split('|')[1]}"
        clean_comp = infer_competition(sp, rep.title, f"{rep.competition} {rep.raw_text}")
        if clean_comp == sp and rep.competition and rep.competition != sp:
            clean_comp = _clean_comp_label(rep.competition)
        ev = events_map.setdefault(ev_id, ValidatedEvent(id=ev_id, start_utc=rep.start_utc, end_utc_est=rep.start_utc + timedelta(minutes=dur), date_rome=rep.date_local, time_rome=rep.time_local, sport=sp, competition=clean_comp, title=_clean_display_title(rep.title, sp), validation="editorial_live" if (rep.source_kind == "editorial" and rep.source_key != "ertflix_gr") else "quorum_live"))
        for x in group:
            ev.add_broadcast(BroadcastRef(channel_id=x.channel_id, tier=x.tier, source_kind="editorial" if x.source_kind == "editorial" else ("tv_agg" if x.source_kind == "api_trusted" else "epg_live")))
            source_matched[x.source_key] += 1

    for m in manual_added:
        try:
            d_s, o_s = str(m["data"]), str(m["ora"])
            dt_utc = datetime.strptime(f"{d_s} {o_s}", "%Y-%m-%d %H:%M").replace(tzinfo=cfg.display_tz).astimezone(timezone.utc)
        except Exception:
            continue
        if not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
            continue
        sp, tit, ch_name, country = str(m.get("sport") or "Altro"), str(m.get("evento") or "").strip(), str(m.get("canale") or "").strip(), str(m.get("paese") or "Italia").strip()
        if not tit or not ch_name:
            continue
        ch = cfg.resolve_channel(ch_name, country=country) or cfg.register_dynamic_channel(name=ch_name, country=country, tz=str(cfg.display_tz), tier=str(m.get("tipo") or "free"), sport_only=True, link=str(m.get("link") or ""), xmltv_id=f"manual:{ch_name.lower()}")
        pair = extract_team_pair(tit, sp)
        ev_id = f"manual:{d_s}:{pair[0] + '-' + pair[1] if pair else re.sub(r'[^a-z0-9]+', '_', tit.lower())[:32]}"
        ev = events_map.setdefault(ev_id, ValidatedEvent(id=ev_id, start_utc=dt_utc, end_utc_est=dt_utc + timedelta(minutes=int((cfg.sports.get(sp) or {}).get("default_duration_min", 120))), date_rome=d_s, time_rome=o_s, sport=sp, competition=_clean_comp_label(str(m.get("competizione") or sp)), title=tit, note=str(m.get("descrizione") or m.get("note") or ""), validation="manual"))
        ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier=ch.tier, source_kind="manual"))

    for k, cnt in source_matched.items():
        if k in health.sources:
            health.sources[k].matched_items = cnt

    deduped = _deduplicate_events([ev for ev in events_map.values() if ev.broadcasts])
    final_list: list[ValidatedEvent] = []
    for ev in deduped:
        if _is_hidden(ev.id, ev.date_rome, ev.sport, ev.title, "", manual_hidden):
            continue
        _prune_unconfirmed_arena_clusters(ev)
        _apply_confirmed_rights(cfg, ev)
        _enrich_missing_note(ev)
        final_list.append(ev)

    final_events = sorted(final_list, key=lambda e: (e.start_utc, e.sport, e.title))
    for ev in final_events:
        health.events_by_sport[ev.sport] += 1
    health.events_count = len(final_events)

    rejected_log: list[dict[str, Any]] = []
    for r in _REJECT_REASON_ORDER:
        rejected_log.extend(rejected_per_reason.pop(r, []))
    for rows in rejected_per_reason.values():
        rejected_log.extend(rows)

    return final_events, rejected_log
