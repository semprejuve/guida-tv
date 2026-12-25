# tests/test_no_replays.py
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from pipeline.config import AppConfig
from pipeline.matcher import match_and_validate
from pipeline.models import BroadcastSighting, CalendarSlot, Fixture, RunHealth
from pipeline.text_utils import canon_pair

ROME = ZoneInfo("Europe/Rome")


@pytest.fixture()
def cfg_christmas() -> AppConfig:
    cfg = AppConfig()
    cfg.now_local = datetime(2026, 12, 25, 10, 0, tzinfo=ROME)
    cfg.now_utc = cfg.now_local.astimezone(timezone.utc)
    cfg.window_start_local = datetime(2026, 12, 25, 0, 0, tzinfo=ROME)
    cfg.window_end_local = datetime(2026, 12, 27, 23, 59, 59, tzinfo=ROME)
    cfg.window_start_utc = cfg.window_start_local.astimezone(timezone.utc)
    cfg.window_end_utc = cfg.window_end_local.astimezone(timezone.utc)
    return cfg


def _sighting(
    *,
    dt_rome: datetime,
    sport: str,
    title: str,
    comp: str = "",
    channel_id: str = "italia_eurosport_1_it",
    channel_name: str = "Eurosport 1 IT",
    country: str = "Italia",
    source_kind: str = "epg_xmltv",
    eurosport_strict: bool = False,
    has_live_flag: bool = False,
    pair: tuple[str, str] | None = None,
    venue_tokens: set[str] | None = None,
    session_tag: str = "",
) -> BroadcastSighting:
    return BroadcastSighting(
        channel_id=channel_id,
        channel_name=channel_name,
        country=country,
        tier="pay",
        sport_only=True,
        eurosport_strict=eurosport_strict,
        link="https://example.com/",
        start_utc=dt_rome.astimezone(timezone.utc),
        date_local=dt_rome.strftime("%Y-%m-%d"),
        time_local=dt_rome.strftime("%H:%M"),
        sport=sport,
        competition=comp or sport,
        title=title,
        source_key="epg:test",
        source_kind=source_kind,  # type: ignore[arg-type]
        raw_text=f"{comp} {title}",
        has_live_flag=has_live_flag,
        pair=pair,
        venue_tokens=venue_tokens or set(),
        session_tag=session_tag,
    )


def test_blocks_replays_and_accepts_live(cfg_christmas: AppConfig) -> None:
    knicks_spurs_utc = datetime(2026, 12, 25, 18, 0, tzinfo=ROME).astimezone(timezone.utc)
    fixtures = [
        Fixture(
            id="nba:2026-12-25:knicks-spurs",
            sport="NBA",
            competition="NBA",
            start_utc=knicks_spurs_utc,
            home="New York Knicks",
            away="San Antonio Spurs",
            source="espn_api",
            pair_keys=[canon_pair("New York Knicks", "San Antonio Spurs")],  # type: ignore[list-item]
            us_broadcasts={"ABC", "ESPN"},
        )
    ]
    slots = [
        CalendarSlot(
            sport="Snooker & Darts",
            competition="Mondiali PDC Darts",
            date_local="2026-12-25",
            source="pdc_calendar",
            venues={"pdc", "darts"},
            is_rest_day=True,
        ),
        CalendarSlot(
            sport="Snooker & Darts",
            competition="Mondiali PDC Darts",
            date_local="2026-12-27",
            source="pdc_calendar",
            venues={"pdc", "darts", "mondiali pdc"},
            session_tag="eve",
            start_utc=datetime(2026, 12, 27, 20, 0, tzinfo=ROME).astimezone(timezone.utc),
            title="Mondiali PDC • Sessione Serale",
        ),
        CalendarSlot(
            sport="Ciclismo",
            competition="Coppa del Mondo di Ciclocross • Gavere",
            date_local="2026-12-26",
            source="cx_calendar",
            venues={"gavere"},
            title="Ciclocross - Gavere",
        ),
    ]

    sightings = [
        # REPLICHE DA SCARTARE
        _sighting(dt_rome=datetime(2026, 12, 25, 12, 0, tzinfo=ROME), sport="Tennis", title="Roland Garros 2026", eurosport_strict=True),
        _sighting(dt_rome=datetime(2026, 12, 25, 3, 0, tzinfo=ROME), sport="Sci Alpino", title="Slalom Donne - Sölden", venue_tokens={"sölden"}, eurosport_strict=True),
        _sighting(dt_rome=datetime(2026, 12, 25, 21, 30, tzinfo=ROME), sport="Snooker & Darts", title="Mondiali PDC • Sessione Serale", comp="Mondiali PDC Darts"),
        _sighting(dt_rome=datetime(2026, 12, 25, 13, 5, tzinfo=ROME), sport="Motorsport", title="Dakar"),
        _sighting(dt_rome=datetime(2026, 12, 26, 0, 5, tzinfo=ROME), sport="Ciclismo", title="C.S.I.: Las Vegas"),
        _sighting(dt_rome=datetime(2026, 12, 26, 4, 0, tzinfo=ROME), sport="NBA", title="New York Knicks - San Antonio Spurs", pair=canon_pair("New York Knicks", "San Antonio Spurs")),
        _sighting(dt_rome=datetime(2026, 12, 26, 15, 0, tzinfo=ROME), sport="Ciclismo", title="Ciclocross", eurosport_strict=True, has_live_flag=False),
        _sighting(dt_rome=datetime(2026, 12, 26, 19, 15, tzinfo=ROME), sport="Boxe", title="Muhammad Ali - Oscar Bonavena", has_live_flag=False),
        # DIRETTE DA ACCETTARE
        _sighting(dt_rome=datetime(2026, 12, 25, 18, 0, tzinfo=ROME), sport="NBA", title="Knicks - Spurs", channel_id="polonia_tvp_sport", channel_name="TVP Sport", country="Polonia", pair=canon_pair("New York Knicks", "San Antonio Spurs")),
        _sighting(dt_rome=datetime(2026, 12, 27, 20, 0, tzinfo=ROME), sport="Snooker & Darts", title="Mondiali PDC • Sessione Serale", comp="Mondiali PDC Darts", channel_id="inghilterra_sky_sports_f1", channel_name="Sky Sports F1", country="Inghilterra", has_live_flag=True, session_tag="eve"),
        _sighting(dt_rome=datetime(2026, 12, 26, 15, 0, tzinfo=ROME), sport="Ciclismo", title="Ciclocross Uomini Élite - Gavere", channel_id="italia_eurosport_1_it", channel_name="Eurosport 1 IT", country="Italia", eurosport_strict=True, has_live_flag=True, venue_tokens={"gavere"}),
    ]

    health = RunHealth(started_at_utc=cfg_christmas.now_utc)
    events, rejected = match_and_validate(
        cfg=cfg_christmas,
        fixtures=fixtures,
        calendar_slots=slots,
        sightings=sightings,
        history_index={},
        manual_added=[],
        manual_hidden=[],
        health=health,
    )

    event_titles = {e.title for e in events}
    assert "New York Knicks - San Antonio Spurs" in event_titles
    assert "Mondiali PDC • Sessione Serale" in event_titles
    assert "Ciclocross - Gavere" in event_titles
    assert len(events) == 3

    rej_map = {r["title"]: r["reason"] for r in rejected}
    assert rej_map["Roland Garros 2026"] == "no_calendar_slot_today"
    assert rej_map["Slalom Donne - Sölden"] == "no_calendar_slot_today"
    assert rej_map["Dakar"] == "no_calendar_slot_today"
    assert rej_map["C.S.I.: Las Vegas"] == "block_keyword"
    assert rej_map["New York Knicks - San Antonio Spurs"] == "outside_fixture_window"
    assert rej_map["Ciclocross"] == "eurosport_unverified"
    assert rej_map["Muhammad Ali - Oscar Bonavena"] in ("block_keyword", "missing_live_tag")
    assert any(r["reason"] == "calendar_rest_day" for r in rejected)
