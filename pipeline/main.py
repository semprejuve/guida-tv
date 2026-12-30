# pipeline/main.py
from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime, timezone

from pipeline.config import AppConfig
from pipeline.epg.xmltv_stream import fetch_all_xmltv_feeds
from pipeline.fixtures.calendars import enrich_nfl_tv_from_506sports, fetch_all_calendars
from pipeline.fixtures.sports_apis import fetch_all_sport_apis
from pipeline.http_client import AsyncHttpClient
from pipeline.matcher import match_and_validate
from pipeline.models import Fixture, RunHealth
from pipeline.store import load_history, load_manual_events, save_history, save_outputs
from pipeline.text_utils import load_extra_aliases
from pipeline.tv_sources.aggregators import fetch_all_tv_aggregators
from pipeline.tv_sources.eu_guides import fetch_all_eu_guides
from pipeline.tv_sources.free_promos import fetch_free_promos
from pipeline.tv_sources.ott_streams import fetch_all_ott_streams

_SOURCE_PRIORITY = {
    "nhl_api": 0,
    "mlb_statsapi": 0,
    "iihf_u20": 0,
    "spengler_cup": 0,
    "six_kings_slam": 1,
    "united_cup": 1,
    "verified_volley_cups": 1,
    "espn_api": 1,
    "espn_cricket": 1,
    "espn_cricket_test": 1,
    "espn_tennis": 1,
    "euroleague_api": 1,
    "superlega_ics": 1,
    "lvf_a1_html": 1,
    "lba_italy": 1,
    "bbc_epcr": 2,
    "openligadb": 2,
}

_PLACEHOLDER_RE = re.compile(r"\b(?:vincente|winner|1[ªa]|2[ªa]|3[ªa])\b", re.I)


def _has_placeholder(fx: Fixture) -> int:
    return 1 if _PLACEHOLDER_RE.search(f"{fx.home} {fx.away}") else 0


def _absorb_fixture(winner: Fixture, other: Fixture) -> None:
    winner.us_broadcasts.update(other.us_broadcasts)
    for k in other.pair_keys:
        if k not in winner.pair_keys:
            winner.pair_keys.append(k)
    if len(other.extra_note) > len(winner.extra_note):
        winner.extra_note = other.extra_note
    if not winner.venue and other.venue:
        winner.venue = other.venue
    if not winner.round_label and other.round_label:
        winner.round_label = other.round_label
    if other.excluded and _SOURCE_PRIORITY.get(winner.source, 9) >= 3:
        winner.excluded = True


def _merge_fixtures(fixtures: list[Fixture]) -> list[Fixture]:
    ordered = sorted(
        fixtures,
        key=lambda fx: (_has_placeholder(fx), _SOURCE_PRIORITY.get(fx.source, 9), -len(fx.extra_note), -len(fx.venue)),
    )
    by_id: dict[str, Fixture] = {}
    by_sport: dict[str, list[Fixture]] = {}

    for fx in ordered:
        prev = by_id.get(fx.id)
        if prev is None:
            p_set = set(fx.pair_keys)
            if p_set:
                for cand in by_sport.get(fx.sport, []):
                    if abs((fx.start_utc - cand.start_utc).total_seconds()) <= 25 * 60 and (p_set & set(cand.pair_keys)):
                        prev = cand
                        break
        if prev is not None:
            _absorb_fixture(prev, fx)
        else:
            by_id[fx.id] = fx
            by_sport.setdefault(fx.sport, []).append(fx)
    return list(by_id.values())


async def run_pipeline() -> int:
    t0 = time.monotonic()
    started_utc = datetime.now(timezone.utc)
    cfg = AppConfig()
    load_extra_aliases(cfg.aliases_raw)
    health = RunHealth(started_at_utc=started_utc)

    print(
        f"🚀 Avvio pipeline v2 Event-First | finestra: "
        f"{cfg.window_start_local.strftime('%Y-%m-%d')} → {cfg.window_end_local.strftime('%Y-%m-%d')} "
        f"({len(cfg.channels)} canali, {len(cfg.epg_feeds)} feed XMLTV)"
    )

    history_index = load_history(cfg)
    manual_added, manual_hidden = load_manual_events(cfg)

    async with AsyncHttpClient(max_connections=24, max_epgshare=2) as client:
        # Fase 1: API ufficiali, calendari, aggregatori, guide EU e OTT pubblici separati
        (
            (api_fx, api_slots, api_reps),
            (cal_fx, cal_slots, cal_reps),
            (agg_sightings, agg_reps),
            (eu_sightings, eu_reps),
            (ott_sightings, ott_reps),
        ) = await asyncio.gather(
            fetch_all_sport_apis(client, cfg),
            fetch_all_calendars(client, cfg),
            fetch_all_tv_aggregators(client, cfg),
            fetch_all_eu_guides(client, cfg),
            fetch_all_ott_streams(client, cfg),
        )

        fixtures = _merge_fixtures(api_fx + cal_fx)
        nfl_rep, (free_sightings, free_rep) = await asyncio.gather(
            enrich_nfl_tv_from_506sports(client, fixtures),
            fetch_free_promos(client, cfg, fixtures),
        )

        # Fase 2: Feed XMLTV isolati per non saturare la banda delle API
        epg_sightings, epg_reps = await fetch_all_xmltv_feeds(client, cfg)

    for rep in api_reps + cal_reps + [nfl_rep, free_rep] + agg_reps + eu_reps + ott_reps + epg_reps:
        if rep.raw_items == 0 and not rep.error:
            rep.error = "0 item (verifica HTTP/selettori o pausa stagionale)"
        health.record_source(rep)

    calendar_slots = api_slots + cal_slots
    all_sightings = agg_sightings + eu_sightings + ott_sightings + epg_sightings + free_sightings

    health.fixtures_count = sum(1 for f in fixtures if not f.excluded)
    health.calendar_slots_count = len(calendar_slots)

    print(
        f"📦 Raccolti: {health.fixtures_count} fixtures | {health.calendar_slots_count} slot calendario | "
        f"{len(agg_sightings)} aggregatori | {len(eu_sightings)} guide EU | {len(ott_sightings)} OTT streaming | "
        f"{len(epg_sightings)} XMLTV | {len(free_sightings)} DAZN Free"
    )

    validated_events, rejected_log = match_and_validate(
        cfg=cfg,
        fixtures=fixtures,
        calendar_slots=calendar_slots,
        sightings=all_sightings,
        history_index=history_index,
        manual_added=manual_added,
        manual_hidden=manual_hidden,
        health=health,
    )

    health.duration_sec = time.monotonic() - t0
    save_history(cfg, history_index, validated_events)
    save_outputs(cfg, validated_events, health, rejected_log)

    dead = [f"{k} ({v.error})" for k, v in sorted(health.sources.items()) if v.status == "dead"]
    warn = [k for k, v in sorted(health.sources.items()) if v.status == "warn"]
    print(
        f"✅ Completato in {health.duration_sec:.1f}s | "
        f"Eventi diretti verificati: {len(validated_events)} | "
        f"Scarti anti-replica: {sum(health.rejected_by_reason.values())} "
        f"({dict(health.rejected_by_reason.most_common(6))})"
    )
    if health.events_by_sport:
        print(f"🏅 Per sport: {dict(health.events_by_sport.most_common())}")
    if dead:
        print(f"⚠️ Fonti DEAD: {', '.join(dead)}")
    if warn:
        print(f"🟡 Fonti WARN (0 item): {', '.join(warn)}")
    return 0 if validated_events else 1


def main() -> None:
    raise SystemExit(asyncio.run(run_pipeline()))


if __name__ == "__main__":
    main()
