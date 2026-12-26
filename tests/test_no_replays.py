# tests/test_no_replays.py
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from pipeline.config import AppConfig
from pipeline.matcher import match_and_validate
from pipeline.models import BroadcastSighting, CalendarSlot, Fixture, RunHealth
from pipeline.text_utils import canon_pair, classify_sport, norm_team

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


def test_user_reported_regressions(cfg_christmas: AppConfig) -> None:
    el_utc = datetime(2026, 12, 26, 18, 45, tzinfo=ROME).astimezone(timezone.utc)
    fixtures = [
        Fixture(
            id="basket:2026-12-26:fenerbahce-olimpiamilano",
            sport="Basket",
            competition="Eurolega",
            start_utc=el_utc,
            home="Fenerbahçe",
            away="Olimpia Milano",
            source="euroleague_api",
            pair_keys=[canon_pair("Fenerbahçe", "Olimpia Milano")],  # type: ignore[list-item]
        )
    ]
    sightings = [
        _sighting(dt_rome=datetime(2026, 12, 26, 6, 0, tzinfo=ROME), sport="Basket", title="Eurofighters", channel_id="spagna_m_plus_deportes_1", channel_name="M+ Deportes 1", country="Spagna", has_live_flag=True),
        _sighting(dt_rome=datetime(2026, 12, 26, 19, 30, tzinfo=ROME), sport="Basket", title="Prepartita", channel_id="italia_sky_sport_basket", channel_name="Sky Sport Basket", has_live_flag=True),
        _sighting(dt_rome=datetime(2026, 12, 26, 22, 0, tzinfo=ROME), sport="Basket", title="Postpartita", channel_id="italia_sky_sport_uno", channel_name="Sky Sport Uno", has_live_flag=True),
        _sighting(dt_rome=datetime(2026, 12, 25, 18, 0, tzinfo=ROME), sport="Basket", title="Dunk the Halls", channel_id="usa_espn2", channel_name="ESPN2", country="USA", has_live_flag=True),
        _sighting(dt_rome=datetime(2026, 12, 26, 11, 0, tzinfo=ROME), sport="Basket", title="Denizli - Fenerbahçe", comp="BSL Turchia (Basket)", channel_id="serbia_arena_premium_2_rs", channel_name="Arena Premium 2 RS", country="Serbia", has_live_flag=True, pair=canon_pair("Denizli", "Fenerbahçe")),
        _sighting(dt_rome=datetime(2026, 12, 26, 9, 40, tzinfo=ROME), sport="Calcio", title="Western Sydney Wanderers FC - Newcastle Jets", comp="A-League", channel_id="germania_sportdigital", channel_name="Sportdigital", country="Germania", source_kind="api_trusted", has_live_flag=True, pair=canon_pair("Western Sydney Wanderers FC", "Newcastle Jets")),
        _sighting(dt_rome=datetime(2026, 12, 26, 15, 30, tzinfo=ROME), sport="Cricket", title="Bengaluru Strikers - Srinagar Ke Veer", comp="Indian Street Premier League", channel_id="inghilterra_sky_sports_cricket", channel_name="Sky Sports Cricket", country="Inghilterra", has_live_flag=True),
        # Eurolega Fenerbahçe DEVE passare!
        _sighting(dt_rome=datetime(2026, 12, 26, 18, 45, tzinfo=ROME), sport="Basket", title="Fenerbahçe - Olimpia Milano", comp="Eurolega", channel_id="italia_sky_sport_basket", channel_name="Sky Sport Basket", has_live_flag=True, pair=canon_pair("Fenerbahçe", "Olimpia Milano")),
    ]
    health = RunHealth(started_at_utc=cfg_christmas.now_utc)
    events, rejected = match_and_validate(
        cfg=cfg_christmas, fixtures=fixtures, calendar_slots=[], sightings=sightings,
        history_index={}, manual_added=[], manual_hidden=[], health=health,
    )
    titles = {e.title for e in events}
    assert titles == {"Fenerbahçe - Olimpia Milano"}
    rej_titles = {r["title"] for r in rejected}
    for bad in ("Eurofighters", "Prepartita", "Postpartita", "Dunk the Halls", "Denizli - Fenerbahçe", "Western Sydney Wanderers FC - Newcastle Jets", "Bengaluru Strikers - Srinagar Ke Veer"):
        assert bad in rej_titles

    # NBA TV non deve forzare NBL/BBL in NBA
    assert classify_sport("South East Melbourne - Tasmania JackJumpers", "NBL", True, cfg_christmas.sports, "NBA TV") == "Basket"
    assert classify_sport("Alba Berlin - Veolia Towers Hamburg", "BBL", True, cfg_christmas.sports, "NBA TV") == "Basket"


def test_channel_policies_and_team_norm(cfg_christmas: AppConfig) -> None:
    assert cfg_christmas.is_channel_blocked("Setanta Sports 1 UA", "Ucraina") is True
    assert cfg_christmas.is_channel_blocked("Setanta Sports 1 Eurasia", "Setanta Eurasia") is False
    assert cfg_christmas.is_channel_blocked("TSN 1", "Canada") is False
    assert cfg_christmas.is_channel_blocked("Sportsnet One", "Canada") is False
    assert cfg_christmas.is_channel_blocked("Nova Sports Prime", "Grecia") is False
    assert cfg_christmas.is_channel_blocked("CCTV 5", "Cina") is True
    assert cfg_christmas.is_channel_blocked("4K Digital Mono AR", "MENA") is True

    assert canon_pair("Newcastle", "Manchester City") != canon_pair("Newcastle", "Manchester United")
    assert norm_team("Adelaide United") != norm_team("Adelaide Strikers")
    assert norm_team("Minnesota Golden Gophers") != norm_team("Minnesota Timberwolves")


def test_calendar_subdisc_and_cricket_dedup(cfg_christmas: AppConfig) -> None:
    crk_dt = datetime(2026, 12, 26, 0, 30, tzinfo=ROME).astimezone(timezone.utc)
    fixtures = [
        Fixture(
            id="cricket:2026-12-26:australia-nuovazelanda",
            sport="Cricket",
            competition="New Zealand tour of Australia 2026/27",
            start_utc=crk_dt,
            home="Australia",
            away="Nuova Zelanda",
            source="espn_cricket",
            pair_keys=[canon_pair("Australia", "Nuova Zelanda")],  # type: ignore[list-item]
        )
    ]
    slots = [
        CalendarSlot(
            sport="Cricket",
            competition="New Zealand tour of Australia 2026/27",
            date_local="2026-12-26",
            source="espn_cricket",
            venues={"australia", "nuova zelanda", "new zealand tour of australia 2026/27"},
            start_utc=crk_dt,
            title="Australia - Nuova Zelanda",
        ),
        CalendarSlot(
            sport="Motorsport",
            competition="FIM X-Trial • Pamplona",
            date_local="2026-12-27",
            source="verified_calendar",
            venues={"x-trial", "xtrial", "pamplona"},
            subdisc="xtrial",
            title="FIM X-Trial • Pamplona",
        ),
    ]
    sightings = [
        _sighting(dt_rome=datetime(2026, 12, 26, 0, 30, tzinfo=ROME), sport="Cricket", title="Australia - Nuova Zelanda", channel_id="inghilterra_sky_sports_cricket", channel_name="Sky Sports Cricket", country="Inghilterra", has_live_flag=True, pair=canon_pair("Australia", "Nuova Zelanda")),
        _sighting(dt_rome=datetime(2026, 12, 26, 0, 30, tzinfo=ROME), sport="Cricket", title="New Zealand tour of Australia 2026/27", channel_id="inghilterra_tnt_sports_1", channel_name="TNT Sports 1", country="Inghilterra", has_live_flag=True),
        _sighting(dt_rome=datetime(2026, 12, 27, 1, 0, tzinfo=ROME), sport="Motorsport", title="Formula 1: Gran Premio", channel_id="italia_sky_sport_f1", channel_name="Sky Sport F1", has_live_flag=True),
    ]
    health = RunHealth(started_at_utc=cfg_christmas.now_utc)
    events, rejected = match_and_validate(
        cfg=cfg_christmas, fixtures=fixtures, calendar_slots=slots, sightings=sightings,
        history_index={}, manual_added=[], manual_hidden=[], health=health,
    )
    assert len(events) == 1
    assert events[0].title == "Australia - Nuova Zelanda"
    assert len(events[0].broadcasts) == 2
    assert any(r["title"] == "Formula 1: Gran Premio" and r["reason"] == "venue_or_session_mismatch" for r in rejected)
