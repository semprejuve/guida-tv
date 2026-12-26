# pipeline/matcher.py
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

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
    detect_subdisc,
    extract_team_pair,
    fuzzy_find_pair,
    has_past_year,
    infer_competition,
    translate_event_title_it,
)

_US_NET_MAP: list[tuple[str, str, str]] = [
    ("ABC", "ABC", "USA"),
    ("NBC", "NBC", "USA"),
    ("CBS", "CBS", "USA"),
    ("FOX", "FOX", "USA"),
    ("ESPN2", "ESPN2", "USA"),
    ("ESPN DEPORTES", "ESPN Deportes", "USA"),
    ("ESPN", "ESPN", "USA"),
    ("TNT", "TNT", "USA"),
    ("PEACOCK", "Peacock", "USA"),
    ("NBA TV", "NBA TV", "USA"),
    ("NFL NETWORK", "NFL Network", "USA"),
    ("NFL NET", "NFL Network", "USA"),
    ("NETFLIX", "Netflix", "Italia"),
    ("PRIME VIDEO", "Prime Video IT", "Italia"),
    ("AMAZON", "Prime Video IT", "Italia"),
]
_ESPN_DISNEY_IT_NETS = {"ABC", "ESPN", "ESPN2", "ESPNU", "ESPN+", "ACC", "SECN"}
_WINTER_SPORTS = {
    "Sci Alpino", "Biathlon & Fondo", "Salto con gli Sci",
    "Snowboard", "Bob & Skeleton", "Pattinaggio",
}
_NA_WINTER_RE = re.compile(r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|lake\s+placid|lake\s+louise|park\s+city|whistler|calgary)\b", re.I)
_ASIA_WINTER_RE = re.compile(r"\b(?:yanqing|pechino|beijing|zhangjiakou|chongli|sapporo|pyeongchang)\b", re.I)
_EXCLUDED_DIV_RE = re.compile(
    r"\b(?:league\s+one|league\s+two|national\s+league|serie\s*d|primavera|"
    r"u-?(?:17|18|19|21|23)|2\.?\s*bundesliga|3\.?\s*liga|ligue\s*[23]|segunda\s+divisi[óo]n|laliga\s*2|"
    r"a-?league(?:\s+(?:men|women))?|indian\s+street\s+premier\s+league|ispl)\b",
    re.I,
)
_CRICKET_LIVE_CHANS = {"Sky Sports Cricket", "Sky Sports+", "7mate", "TVNZ Duke", "TVNZ+", "TNT Sports 1"}
_IT_PRO_SOCCER_COMPS = {"Serie A", "Serie BKT", "Serie C NOW", "Coppa Italia"}
_WJC_TITLE_RE = re.compile(r"\b(?:world\s+juniors?|u-?20|iihf|mondiali\s+hockey|msj|ms\s+u20)\b", re.I)
_SOCCER_WORDS_IN_BOXE_RE = re.compile(r"\b(?:championship|football|soccer|calcio|wanderers|burnley|premier\s+league|bolton)\b", re.I)
_INTL_CUP_RE = re.compile(r"\b(?:champions\s+league|bcl|euroleague|eurocup|champions\s+cup|challenge\s+cup|world\s+cup|mondiali)\b", re.I)

_SPORT_RICH_NOTES: dict[str, str] = {
    "Sci Alpino": "Coppa del Mondo FIS di Sci Alpino: in pista i big del Circo Bianco (Odermatt, Shiffrin, Brignone, Goggia, Paris, Vinatzer). Curiosità: tracciato tecnico ad altissima velocità, frazioni decisive sul muro finale.",
    "Biathlon & Fondo": "Coppa del Mondo tra sci di fondo e poligono di tiro (oppure tappa di fondo/Tour de Ski): per l'Italia riflettori su Giacomel, Vittozzi, Wierer e Pellegrino.",
    "Salto con gli Sci": "Coppa del Mondo FIS di Salto con gli Sci: sfide su trampolini storici dove contano stacco, volo e telemark; grande tradizione austro-tedesca, norvegese e polacca.",
    "Snowboard": "Coppa del Mondo FIS di Snowboard: disciplina spettacolare tra salti, sponde e duelli testa a testa con l'Italia spesso protagonista (Moioli, Fischnaller).",
    "Bob & Skeleton": "Coppa del Mondo IBSF su pista ghiacciata: partenze esplosive e velocità oltre i 130 km/h, dove ogni centesimo conta.",
    "Pattinaggio": "Evento internazionale ISU di pattinaggio su ghiaccio tra tecnica, eleganza e velocità pura sul ghiaccio.",
    "Ciclismo": "Gara UCI di ciclismo/ciclocross: percorsi fangosi e tecnici tipici del periodo invernale europeo, sfida tra specialisti come Van der Poel, Van Aert e gli azzurri (Casasola).",
    "Atletica": "Meeting internazionale di atletica leggera: riflettori su record stagionali, top star mondiali (Duplantis, Warholm, Ingebrigtsen) e gli azzurri (Tamberi, Jacobs, Furlani, Battocletti).",
    "Nuoto": "Grande evento internazionale di nuoto: gare ad alta velocità tra primati mondiali e protagonisti azzurri (Ceccon, Paltrinieri, Martinenghi, Quadarella, Pilato).",
    "Tennis": "Sfida del circuito internazionale di tennis: ritmo, servizi e punti chiave per il ranking (in Italia grande attesa sempre per Sinner, Musetti, Berrettini e Paolini).",
    "Motorsport": "Evento motoristico internazionale in diretta: sfida di strategia, velocità pura e gestione gomme/mezzo.",
    "Snooker & Darts": "Grande appuntamento britannico in diretta: nervi saldi, massima precisione e pubblico calorosissimo.",
    "Golf": "Torneo internazionale di golf: quattro giri decisivi su percorsi tecnici tra birdie, fairway stretti e green velocissimi.",
    "UFC & MMA": "Serata di arti marziali miste: card internazionale ad altissima intensità nell'ottagono.",
    "Boxe": "Riunione di pugilato in diretta: match chiave per ranking e cinture internazionali.",
    "Pallavolo": "Sfida di pallavolo di alto livello: potenza in battuta, muro e difese acrobatiche.",
    "Pallamano": "Sfida di pallamano internazionale ad altissimo ritmo e tanti gol.",
    "Pallanuoto": "Sfida di pallanuoto: intensità fisica costante e superiorità numeriche decisive.",
    "Rugby": "Sfida internazionale di rugby a 15: battaglie in mischia, rimesse laterali e grande atmosfera.",
    "Cricket": "Match di cricket internazionale: duelli tra lanciatori e battitori decisivi inning dopo inning.",
    "Hockey su ghiaccio": "Hockey su ghiaccio ad alta velocità: ritmi serrati, power-play e grandi parate in porta.",
    "Basket": "Sfida cestistica in diretta: intensità difensiva e tiro da tre punti determinanti nel finale.",
}


def _winter_hour_ok(dt_utc: datetime, cfg: AppConfig, text: str) -> bool:
    h = dt_utc.astimezone(cfg.display_tz).hour
    low = text.lower()
    if _ASIA_WINTER_RE.search(low):
        return 1 <= h <= 12
    if _NA_WINTER_RE.search(low):
        return h >= 15 or h <= 3
    return 8 <= h <= 22


def _is_hidden(
    date_s: str,
    sport: str,
    title: str,
    ch_name: str,
    hidden_rules: list[dict[str, Any]],
) -> bool:
    sp_l = sport.lower()
    t_l = title.lower()
    c_l = ch_name.lower()
    for h in hidden_rules:
        if h.get("data") and h["data"] != date_s:
            continue
        if h.get("sport") and h["sport"].lower() != sp_l:
            continue
        if h.get("canale") and h["canale"].lower() not in c_l:
            continue
        ht = str(h.get("evento") or "").strip().lower()
        if ht and (ht in t_l or t_l in ht):
            return True
    return False


def _history_sig(sport: str, title: str, pair: tuple[str, str] | None, session_tag: str) -> str:
    core = f"{pair[0]}-{pair[1]}" if pair else re.sub(r"[^a-z0-9]", "", title.lower())[:42]
    return f"{sport.lower()}|{core}|{session_tag}"


def _is_in_history(
    sig: str,
    start_utc: datetime,
    history_index: dict[str, list[datetime]],
    replay_after_min: int,
) -> bool:
    seen_dts = history_index.get(sig)
    if not seen_dts:
        return False
    for prev_dt in seen_dts:
        if (start_utc - prev_dt).total_seconds() / 60.0 > replay_after_min:
            return True
    return False


def _clean_comp_label(comp: str) -> str:
    if re.search(r"\b(?:first\s+division\s+a|campionato\s+belga)\b", comp or "", re.I):
        return "Jupiler Pro League"
    return comp


def _compose_fixture_note(fx: Fixture) -> str:
    parts: list[str] = []
    if fx.extra_note:
        parts.append(fx.extra_note)
    if fx.venue and "Impianto:" not in fx.extra_note:
        parts.append(f"Impianto: {fx.venue}")
    if fx.competition == "Serie A1 Femminile":
        parts.append("Streaming: tutte le gare gratis su YouTube Lega Volley nel mondo (3 partite gratis a giornata in Italia).")
    return " • ".join(parts)


def _enrich_missing_note(ev: ValidatedEvent) -> None:
    if ev.note:
        return
    low = f"{ev.competition} {ev.title}".lower()
    if ev.sport == "Snooker & Darts":
        if "pdc" in low or "darts" in low or "freccette" in low:
            ev.note = "Mondiali PDC Darts all'Alexandra Palace di Londra: torneo simbolo delle feste, con star come Luke Littler, Luke Humphries e Michael van Gerwen."
            return
        if "snooker" in low or "british seniors" in low:
            ev.note = "Torneo di snooker britannico: sfida di tattica, precisione millimetrale e serie decisive al tavolo verde."
            return
    if ev.sport == "Motorsport":
        if "x-trial" in low:
            ev.note = "Campionato mondiale FIM X-Trial indoor: ostacoli verticali estremi ed equilibrio millimetrico (riferimento assoluto Toni Bou)."
            return
        if "dakar" in low:
            ev.note = "Rally Dakar: la maratona motoristica più dura al mondo tra dune, piste rocciose e navigazione estrema."
            return
    if ev.sport == "Pallavolo" and ev.competition == "Serie A1 Femminile":
        ev.note = "Serie A1 Tigotà Femminile: uno dei campionati più forti al mondo con campionesse olimpiche azzurre e internazionali (Egonu, Antropova, Haak). Streaming: gratis su YouTube Lega Volley (tutte all'estero, 3/giornata in Italia)."
        return
    if ev.sport == "Hockey su ghiaccio" and ("u20" in low or "world juniors" in low):
        ev.note = "Mondiali IIHF Under 20 (World Juniors): sfida tra i migliori prospetti mondiali verso il Draft NHL."
        return
    base = _SPORT_RICH_NOTES.get(ev.sport, "")
    if base:
        ev.note = base


def _seed_events_from_fixtures(
    cfg: AppConfig, fixtures: list[Fixture]
) -> dict[str, ValidatedEvent]:
    events: dict[str, ValidatedEvent] = {}
    for fx in fixtures:
        if fx.excluded or not (cfg.window_start_utc <= fx.start_utc <= cfg.window_end_utc):
            continue
        dt_loc = fx.start_utc.astimezone(cfg.display_tz)
        comp_base = _clean_comp_label(fx.competition)
        comp_lbl = f"{comp_base} • {fx.round_label}" if fx.round_label else comp_base
        ev = ValidatedEvent(
            id=fx.id,
            start_utc=fx.start_utc,
            end_utc_est=fx.end_utc_est,
            date_rome=dt_loc.strftime("%Y-%m-%d"),
            time_rome=dt_loc.strftime("%H:%M"),
            sport=fx.sport,
            competition=comp_lbl,
            title=f"{fx.home} - {fx.away}",
            home=fx.home,
            away=fx.away,
            venue=fx.venue,
            note=_compose_fixture_note(fx),
            validation="fixture_exact",
        )

        nets_u = {n.upper() for n in fx.us_broadcasts}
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


def _deduplicate_events(events: list[ValidatedEvent]) -> list[ValidatedEvent]:
    val_prio = {"manual": 0, "fixture_exact": 1, "editorial_live": 2, "calendar_venue": 3, "quorum_live": 4}
    ordered = sorted(
        events,
        key=lambda e: (val_prio.get(e.validation, 9), -len(e.note), -len(e.broadcasts), e.start_utc),
    )
    kept: list[ValidatedEvent] = []
    kept_meta: list[tuple[ValidatedEvent, tuple[str, str] | None, str]] = []

    for ev in ordered:
        pair = extract_team_pair(ev.title)
        t_norm = re.sub(r"[^a-z0-9]", "", ev.title.lower())
        merged_into: ValidatedEvent | None = None
        for k_ev, k_pair, k_tnorm in kept_meta:
            if k_ev.sport != ev.sport:
                continue
            if abs((ev.start_utc - k_ev.start_utc).total_seconds()) > 25 * 60:
                continue
            if pair and k_pair and pair == k_pair:
                merged_into = k_ev
                break
            if t_norm and k_tnorm and t_norm == k_tnorm:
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
                merged_into.home = ev.home
                merged_into.away = ev.away
        else:
            kept.append(ev)
            kept_meta.append((ev, pair, t_norm))
    return kept


def match_and_validate(
    cfg: AppConfig,
    fixtures: list[Fixture],
    calendar_slots: list[CalendarSlot],
    sightings: list[BroadcastSighting],
    history_index: dict[str, list[datetime]],
    manual_added: list[dict[str, Any]],
    manual_hidden: list[dict[str, Any]],
    health: RunHealth,
) -> tuple[list[ValidatedEvent], list[dict[str, Any]]]:
    fuzzy_thr = int(cfg.defaults.get("fuzzy_team_threshold", 84))
    replay_after_min = int(cfg.defaults.get("history_replay_after_min", 120))
    quorum_min_ch = int(cfg.defaults.get("quorum_min_channels", 2))
    quorum_min_countries = int(cfg.defaults.get("quorum_min_countries", 2))
    quorum_win_min = int(cfg.defaults.get("quorum_window_min", 20))

    fx_by_sport_pair: dict[tuple[str, tuple[str, str]], list[Fixture]] = defaultdict(list)
    pair_list_by_sport: dict[str, list[tuple[str, str]]] = defaultdict(list)
    excluded_by_day_sport_pair: set[tuple[str, str, tuple[str, str]]] = set()
    wjc_fixtures: list[Fixture] = []

    for fx in fixtures:
        d_s = fx.start_utc.astimezone(cfg.display_tz).strftime("%Y-%m-%d")
        if fx.excluded:
            for pk in fx.pair_keys:
                excluded_by_day_sport_pair.add((d_s, fx.sport, pk))
            continue
        if fx.source == "iihf_u20":
            wjc_fixtures.append(fx)
        for pk in fx.pair_keys:
            fx_by_sport_pair[(fx.sport, pk)].append(fx)
            pair_list_by_sport[fx.sport].append(pk)

    # Indice occupazione EPG ufficiale: evita conflitti fantasma (es. Arena Premium 2 RS sui Rangers)
    epg_live_busy: dict[str, list[tuple[datetime, str, tuple[str, str] | None]]] = defaultdict(list)
    for s in sightings:
        if s.source_kind == "epg_xmltv" and (s.has_live_flag or s.pair is not None) and not cfg.global_block_re.search(f"{s.competition} {s.title}"):
            epg_live_busy[s.channel_id].append((s.start_utc, s.sport, s.pair))

    # Mappa temporale per rilevare repliche in loop dello stesso match sullo stesso canale nello stesso giorno (es. Sabah-Rytas 16:00 e 20:00)
    channel_pair_times: dict[tuple[str, str, tuple[str, str]], list[datetime]] = defaultdict(list)
    for s in sightings:
        if s.pair is not None:
            channel_pair_times[(s.date_local, s.channel_id, s.pair)].append(s.start_utc)

    slots_by_day_sport: dict[tuple[str, str], list[CalendarSlot]] = defaultdict(list)
    rest_by_day_sport: dict[tuple[str, str], list[CalendarSlot]] = defaultdict(list)
    for sl in calendar_slots:
        if sl.is_rest_day:
            rest_by_day_sport[(sl.date_local, sl.sport)].append(sl)
        else:
            slots_by_day_sport[(sl.date_local, sl.sport)].append(sl)

    events_map: dict[str, ValidatedEvent] = _seed_events_from_fixtures(cfg, fixtures)
    rejected_log: list[dict[str, Any]] = []
    source_matched: dict[str, int] = defaultdict(int)

    def _reject(s: BroadcastSighting, reason: str) -> None:
        health.rejected_by_reason[reason] += 1
        if len(rejected_log) < 600:
            rejected_log.append({
                "date": s.date_local,
                "time": s.time_local,
                "sport": s.sport,
                "title": s.title,
                "channel": s.channel_name,
                "country": s.country,
                "source": s.source_key,
                "reason": reason,
            })

    def _has_epg_conflict(s: BroadcastSighting, target_sport: str, target_pairs: list[tuple[str, str]]) -> bool:
        if s.source_key != "fotmob_tv":
            return False
        t_set = set(target_pairs)
        for b_dt, b_sp, b_pair in epg_live_busy.get(s.channel_id, []):
            if abs((s.start_utc - b_dt).total_seconds()) <= 50 * 60:
                if b_sp != target_sport:
                    return True
                if b_pair and t_set and b_pair not in t_set:
                    return True
        return False

    def _find_fixture_match(s: BroadcastSighting) -> tuple[Fixture | None, int, str]:
        sp_cfg = cfg.sports.get(s.sport) or {}
        win_b = int(sp_cfg.get("window_min_before", cfg.defaults.get("strict_window_min_before", 45)))
        win_a = int(sp_cfg.get("window_min_after", cfg.defaults.get("strict_window_min_after", 20)))

        # Aggancio diretto per Mondiali Hockey U20 anche se TSN/NHL Network non scrivono i nomi squadre
        if not s.pair:
            if s.sport == "Hockey su ghiaccio" and wjc_fixtures and _WJC_TITLE_RE.search(f"{s.competition} {s.title} {s.raw_text}"):
                hits = []
                for fx in wjc_fixtures:
                    delta = int(round((s.start_utc - fx.start_utc).total_seconds() / 60.0))
                    if -win_b <= delta <= win_a:
                        hits.append((delta, fx))
                if hits:
                    delta_best, fx_best = min(hits, key=lambda x: abs(x[0]))
                    return fx_best, max(0, -delta_best), ""
            return None, 0, ""

        if (s.date_local, s.sport, s.pair) in excluded_by_day_sport_pair:
            return None, 0, "excluded_division"

        cands = fx_by_sport_pair.get((s.sport, s.pair))
        if not cands:
            fp = fuzzy_find_pair(s.pair, pair_list_by_sport.get(s.sport, []), threshold=fuzzy_thr)
            if fp:
                cands = fx_by_sport_pair.get((s.sport, fp))
        if not cands:
            return None, 0, "no_fixture"

        in_win: list[tuple[int, Fixture]] = []
        for fx in cands:
            delta = int(round((s.start_utc - fx.start_utc).total_seconds() / 60.0))
            if -win_b <= delta <= win_a:
                in_win.append((delta, fx))
        if not in_win:
            return None, 0, "outside_fixture_window"
        delta_best, fx_best = min(in_win, key=lambda x: abs(x[0]))
        return fx_best, max(0, -delta_best), ""

    def _attach_to_fixture(fx: Fixture, s: BroadcastSighting, pre_game_min: int) -> None:
        ev = events_map.get(fx.id)
        if ev is None:
            dt_loc = fx.start_utc.astimezone(cfg.display_tz)
            comp_base = _clean_comp_label(fx.competition)
            comp_lbl = f"{comp_base} • {fx.round_label}" if fx.round_label else comp_base
            ev = ValidatedEvent(
                id=fx.id,
                start_utc=fx.start_utc,
                end_utc_est=fx.end_utc_est,
                date_rome=dt_loc.strftime("%Y-%m-%d"),
                time_rome=dt_loc.strftime("%H:%M"),
                sport=fx.sport,
                competition=comp_lbl,
                title=f"{fx.home} - {fx.away}",
                home=fx.home,
                away=fx.away,
                venue=fx.venue,
                note=_compose_fixture_note(fx),
                validation="fixture_exact",
            )
            events_map[fx.id] = ev
        src_kind_out = (
            "tv_agg" if s.source_kind == "api_trusted"
            else "editorial" if s.source_kind == "editorial"
            else "epg_live"
        )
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

        if s.xmltv_previously_shown:
            _reject(s, "xmltv_previously_shown")
            continue
        if cfg.global_block_re.search(f"{s.competition} {s.title}") or (sp_block and sp_block.search(f"{s.competition} {s.title}")):
            _reject(s, "block_keyword")
            continue
        if has_past_year(f"{s.competition} {s.title}", cfg.now_local):
            _reject(s, "past_year")
            continue

        # Protezione anti-falso-positivo Boxe: niente partite di calcio classificate come Boxe
        if s.sport == "Boxe" and _SOCCER_WORDS_IN_BOXE_RE.search(f"{s.competition} {s.title} {s.raw_text}"):
            _reject(s, "wrong_sport_match")
            continue

        if s.sport in ("Calcio", "Cricket") and _EXCLUDED_DIV_RE.search(f"{s.competition} {s.title} {s.raw_text}"):
            _reject(s, "excluded_division")
            continue
        if _is_hidden(s.date_local, s.sport, s.title, s.channel_name, manual_hidden):
            _reject(s, "manual_hidden")
            continue
        if not (cfg.window_start_utc <= s.start_utc <= cfg.window_end_utc):
            _reject(s, "out_of_window")
            continue

        # Rilevamento repliche in loop sullo stesso canale (es. Sabah-Rytas mandato alle 16:00 e alle 20:00)
        if s.pair is not None:
            all_t = channel_pair_times.get((s.date_local, s.channel_id, s.pair), [])
            if len(all_t) > 1 and s.start_utc > min(all_t):
                _reject(s, "same_day_repeat")
                continue

        fx_hit, pre_min, fx_err = _find_fixture_match(s)
        if fx_hit is not None:
            # Sportitalia / SoloCalcio non trasmettono Serie A/B/C in diretta (solo talk/live match in studio!)
            if s.channel_name in ("Sportitalia", "SoloCalcio") and fx_hit.competition in _IT_PRO_SOCCER_COMPS:
                _reject(s, "studio_show_channel")
                continue
            if _has_epg_conflict(s, fx_hit.sport, fx_hit.pair_keys):
                _reject(s, "epg_conflict")
                continue
            _attach_to_fixture(fx_hit, s, pre_min)
            continue
        if fx_err in ("excluded_division", "outside_fixture_window"):
            _reject(s, fx_err)
            continue

        low_all = f"{s.competition} {s.title} {s.raw_text}".lower()

        if s.sport == "Basket" and infer_competition("Basket", s.title, f"{s.competition} {s.raw_text}") == "BSL Turchia (Basket)":
            _reject(s, "excluded_division")
            continue

        # ── POLICY 1: STRICT ────────────────────────────────────────────────
        if policy == "strict":
            allow_specials = [x.lower() for x in (sp_cfg.get("allow_special_titles") or [])]
            if any(sp_t in low_all for sp_t in allow_specials) and s.start_utc.astimezone(cfg.display_tz).weekday() == 6:
                ev_id = f"{s.sport.lower().replace(' ', '_')}:{s.date_local}:special_{re.sub(r'[^a-z0-9]+', '_', s.title.lower())[:20]}"
                ev = events_map.setdefault(
                    ev_id,
                    ValidatedEvent(
                        id=ev_id,
                        start_utc=s.start_utc,
                        end_utc_est=s.start_utc + timedelta(minutes=int(sp_cfg.get("default_duration_min", 200))),
                        date_rome=s.date_local,
                        time_rome=s.time_local,
                        sport=s.sport,
                        competition=s.competition,
                        title=s.title,
                        note="Diretta NFL RedZone: tutti i touchdown e i momenti decisivi delle partite domenicali in contemporanea.",
                        validation="quorum_live",
                    ),
                )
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
            if s.source_kind == "api_trusted" and s.source_key in ("fotmob_tv", "livesportsontv", "liveonsat") and ("fotmob" in trusted or "livesportsontv" in trusted) and s.pair:
                if _has_epg_conflict(s, s.sport, [s.pair]):
                    _reject(s, "epg_conflict")
                    continue
                sig = _history_sig(s.sport, s.title, s.pair, s.session_tag)
                if _is_in_history(sig, s.start_utc, history_index, replay_after_min):
                    _reject(s, "history_replay")
                    continue
                ev_id = f"{s.sport.lower().replace(' ', '_')}:{s.date_local}:{s.pair[0]}-{s.pair[1]}"
                ev = events_map.setdefault(
                    ev_id,
                    ValidatedEvent(
                        id=ev_id,
                        start_utc=s.start_utc,
                        end_utc_est=s.start_utc + timedelta(minutes=int(sp_cfg.get("default_duration_min", 120))),
                        date_rome=s.date_local,
                        time_rome=s.time_local,
                        sport=s.sport,
                        competition=_clean_comp_label(s.competition),
                        title=translate_event_title_it(s.title, s.sport),
                        validation="quorum_live",
                    ),
                )
                ev.add_broadcast(BroadcastRef(channel_id=s.channel_id, tier=s.tier, source_kind="tv_agg"))
                source_matched[s.source_key] += 1
                continue

            _reject(s, "strict_no_fixture")
            continue

        # ── POLICY 2: CALENDAR_VENUE ────────────────────────────────────────
        if policy == "calendar_venue":
            rest_slots = rest_by_day_sport.get((s.date_local, s.sport), [])
            if any(any(v in low_all for v in rs.venues) for rs in rest_slots):
                _reject(s, "calendar_rest_day")
                continue

            active_slots = slots_by_day_sport.get((s.date_local, s.sport), [])
            if not active_slots:
                if s.sport == "Cricket" and s.has_live_flag and s.channel_name in _CRICKET_LIVE_CHANS:
                    sig = _history_sig(s.sport, s.title, s.pair, s.session_tag)
                    bucket = int(s.start_utc.timestamp() // (quorum_win_min * 60))
                    quorum_buckets[(s.date_local, s.sport, sig, bucket)].append(s)
                    continue
                if s.source_kind == "editorial" and not s.eurosport_strict:
                    sig = _history_sig(s.sport, s.title, s.pair, s.session_tag)
                    if _is_in_history(sig, s.start_utc, history_index, replay_after_min):
                        _reject(s, "history_replay")
                        continue
                    ev_id = f"{s.sport.lower().replace(' ', '_')}:{s.date_local}:{sig.split('|')[1]}_{s.session_tag}"
                    ev = events_map.setdefault(
                        ev_id,
                        ValidatedEvent(
                            id=ev_id,
                            start_utc=s.start_utc,
                            end_utc_est=s.start_utc + timedelta(minutes=int(sp_cfg.get("default_duration_min", 120))),
                            date_rome=s.date_local,
                            time_rome=s.time_local,
                            sport=s.sport,
                            competition=_clean_comp_label(s.competition),
                            title=s.title,
                            validation="editorial_live",
                        ),
                    )
                    ev.add_broadcast(BroadcastRef(channel_id=s.channel_id, tier=s.tier, source_kind="editorial"))
                    source_matched[s.source_key] += 1
                    continue
                _reject(s, "no_calendar_slot_today")
                continue

            if s.eurosport_strict and not s.has_live_flag and not s.venue_tokens:
                _reject(s, "eurosport_unverified")
                continue

            s_subdisc = detect_subdisc(s.sport, low_all)
            scored_slots: list[tuple[int, float, CalendarSlot]] = []
            for sl in active_slots:
                if sl.subdisc and s_subdisc and sl.subdisc != s_subdisc:
                    continue
                if s.venue_tokens:
                    venue_ok = bool(s.venue_tokens & sl.venues) or any(v in low_all for v in sl.venues if len(v) >= 4)
                else:
                    venue_ok = any(v in low_all for v in sl.venues if len(v) >= 4)
                if not venue_ok:
                    continue
                if sl.start_utc is not None:
                    delta_m = (s.start_utc - sl.start_utc).total_seconds() / 60.0
                    max_after = 55.0 if sl.subdisc == "cyclocross" else 90.0
                    if not (-60.0 <= delta_m <= max_after):
                        continue
                    time_dist = abs(delta_m)
                else:
                    time_dist = 0.0
                sess_penalty = 0 if (not sl.session_tag or not s.session_tag or sl.session_tag == s.session_tag) else 1
                scored_slots.append((sess_penalty, time_dist, sl))

            if not scored_slots:
                _reject(s, "venue_or_session_mismatch")
                continue

            scored_slots.sort(key=lambda x: (x[0], x[1]))
            matched_slot = scored_slots[0][2]

            if s.sport in _WINTER_SPORTS and matched_slot.start_utc is None and not _winter_hour_ok(s.start_utc, cfg, low_all):
                _reject(s, "winter_off_hours")
                continue

            sig = _history_sig(s.sport, matched_slot.title or s.title, s.pair, matched_slot.session_tag or s.session_tag)
            if matched_slot.start_utc is None and _is_in_history(sig, s.start_utc, history_index, replay_after_min):
                _reject(s, "history_replay")
                continue

            ev_dt = matched_slot.start_utc or s.start_utc
            dt_loc = ev_dt.astimezone(cfg.display_tz)
            ev_id = f"{s.sport.lower().replace(' ', '_')}:{s.date_local}:{re.sub(r'[^a-z0-9]+', '_', (matched_slot.competition + '_' + matched_slot.session_tag).lower()).strip('_')}"
            ev = events_map.setdefault(
                ev_id,
                ValidatedEvent(
                    id=ev_id,
                    start_utc=ev_dt,
                    end_utc_est=ev_dt + timedelta(minutes=int(sp_cfg.get("default_duration_min", 150))),
                    date_rome=dt_loc.strftime("%Y-%m-%d"),
                    time_rome=dt_loc.strftime("%H:%M"),
                    sport=s.sport,
                    competition=matched_slot.competition,
                    title=matched_slot.title or s.title,
                    validation="calendar_venue",
                ),
            )
            ev.add_broadcast(BroadcastRef(channel_id=s.channel_id, tier=s.tier, source_kind="editorial" if s.source_kind == "editorial" else "epg_live"))
            source_matched[s.source_key] += 1
            continue

        # ── POLICY 3: QUORUM_ONLY ───────────────────────────────────────────
        if sp_cfg.get("require_live_tag_on_xmltv") and s.source_kind == "epg_xmltv" and not s.has_live_flag:
            _reject(s, "missing_live_tag")
            continue
        sig = _history_sig(s.sport, s.title, s.pair, s.session_tag)
        bucket = int(s.start_utc.timestamp() // (quorum_win_min * 60))
        quorum_buckets[(s.date_local, s.sport, sig, bucket)].append(s)

    for (d_loc, sp, sig, _bucket), group in quorum_buckets.items():
        uniq_channels = {x.channel_id for x in group}
        uniq_countries = {x.country for x in group}
        has_trusted = any(x.source_kind in ("editorial", "api_trusted") for x in group)
        rep = sorted(group, key=lambda x: (0 if x.source_kind == "editorial" else (1 if x.source_kind == "api_trusted" else 2), x.start_utc))[0]

        # Le coppe internazionali (BCL, Eurolega, Champions Cup) NON possono saltare il quorum su un singolo canale straniero!
        is_intl_cup = bool(_INTL_CUP_RE.search(f"{rep.competition} {rep.title} {rep.raw_text}"))
        known_domestic_live = (
            rep.has_live_flag
            and rep.sport_only
            and rep.pair is not None
            and not is_intl_cup
            and sp in ("Basket", "Pallavolo", "Hockey su ghiaccio", "Pallamano", "Pallanuoto", "Cricket")
        )
        if not has_trusted and not known_domestic_live and (len(uniq_channels) < quorum_min_ch or len(uniq_countries) < quorum_min_countries):
            for x in group:
                _reject(x, "low_quorum")
            continue
        if _is_in_history(sig, rep.start_utc, history_index, replay_after_min):
            for x in group:
                _reject(x, "history_replay")
            continue

        dur = int((cfg.sports.get(sp) or {}).get("default_duration_min", 120))
        ev_id = f"{sp.lower().replace(' ', '_')}:{d_loc}:{sig.split('|')[1]}"
        clean_comp = infer_competition(sp, rep.title, f"{rep.competition} {rep.raw_text}")
        if clean_comp == sp and rep.competition and rep.competition != sp:
            clean_comp = _clean_comp_label(rep.competition)
        clean_title = translate_event_title_it(rep.title, sp)
        ev = events_map.setdefault(
            ev_id,
            ValidatedEvent(
                id=ev_id,
                start_utc=rep.start_utc,
                end_utc_est=rep.start_utc + timedelta(minutes=dur),
                date_rome=rep.date_local,
                time_rome=rep.time_local,
                sport=sp,
                competition=clean_comp,
                title=clean_title,
                validation="editorial_live" if rep.source_kind == "editorial" else "quorum_live",
            ),
        )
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
        sp = str(m.get("sport") or "Altro")
        tit = str(m.get("evento") or "").strip()
        ch_name = str(m.get("canale") or "").strip()
        country = str(m.get("paese") or "Italia").strip()
        if not tit or not ch_name:
            continue
        ch = cfg.resolve_channel(ch_name, country=country) or cfg.register_dynamic_channel(
            name=ch_name, country=country, tz=str(cfg.display_tz), tier=str(m.get("tipo") or "free"),
            sport_only=True, link=str(m.get("link") or ""), xmltv_id=f"manual:{ch_name.lower()}",
        )
        pair = extract_team_pair(tit)
        ev_id = f"manual:{d_s}:{pair[0] + '-' + pair[1] if pair else re.sub(r'[^a-z0-9]+', '_', tit.lower())[:32]}"
        ev = events_map.setdefault(
            ev_id,
            ValidatedEvent(
                id=ev_id,
                start_utc=dt_utc,
                end_utc_est=dt_utc + timedelta(minutes=120),
                date_rome=d_s,
                time_rome=o_s,
                sport=sp,
                competition=_clean_comp_label(str(m.get("competizione") or sp)),
                title=tit,
                note=str(m.get("descrizione") or ""),
                validation="manual",
            ),
        )
        ev.add_broadcast(BroadcastRef(channel_id=ch.id, tier=ch.tier, source_kind="manual"))

    for k, cnt in source_matched.items():
        if k in health.sources:
            health.sources[k].matched_items = cnt

    deduped = _deduplicate_events([ev for ev in events_map.values() if ev.broadcasts])
    for ev in deduped:
        _enrich_missing_note(ev)

    final_events = sorted(deduped, key=lambda e: (e.start_utc, e.sport, e.title))
    for ev in final_events:
        health.events_by_sport[ev.sport] += 1
    health.events_count = len(final_events)
    return final_events, rejected_log
