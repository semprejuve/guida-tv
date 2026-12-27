# tests/test_no_replays.py
from __future__ import annotations

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from pipeline.config import AppConfig
from pipeline.matcher import match_and_validate
from pipeline.models import BroadcastSighting, CalendarSlot, Fixture, RunHealth
from pipeline.text_utils import (
    canon_pair,
    classify_sport,
    extract_team_pair,
    infer_competition,
    norm_team,
    norm_text_spaced,
)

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
    source_key: str = "epg:test",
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
        source_key=source_key,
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
            subdisc="darts",
            is_rest_day=True,
        ),
        CalendarSlot(
            sport="Snooker & Darts",
            competition="Mondiali PDC Darts",
            date_local="2026-12-27",
            source="pdc_calendar",
            venues={"pdc", "darts", "mondiali pdc"},
            subdisc="darts",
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
        _sighting(dt_rome=datetime(2026, 12, 26, 15, 0, tzinfo=ROME), sport="Basket", title="Alba Berlin - Veolia Towers Hamburg", comp="BBL", channel_id="usa_nba_tv", channel_name="NBA TV", country="USA", has_live_flag=True, pair=canon_pair("Alba Berlin", "Veolia Towers Hamburg")),
        _sighting(dt_rome=datetime(2026, 12, 26, 9, 40, tzinfo=ROME), sport="Calcio", title="Western Sydney Wanderers FC - Newcastle Jets", comp="A-League", channel_id="germania_sportdigital", channel_name="Sportdigital", country="Germania", source_kind="api_trusted", has_live_flag=True, pair=canon_pair("Western Sydney Wanderers FC", "Newcastle Jets")),
        _sighting(dt_rome=datetime(2026, 12, 27, 1, 35, tzinfo=ROME), sport="Calcio", title="San Diego Sockers - Empire Strykers", comp="Major Arena Soccer League", channel_id="usa_cbs_sports_golazo", channel_name="CBS Sports Golazo", country="USA", source_kind="api_trusted", has_live_flag=True, pair=canon_pair("San Diego Sockers", "Empire Strykers")),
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
    for bad in (
        "Eurofighters", "Prepartita", "Postpartita", "Dunk the Halls",
        "Denizli - Fenerbahçe", "Alba Berlin - Veolia Towers Hamburg",
        "Western Sydney Wanderers FC - Newcastle Jets", "San Diego Sockers - Empire Strykers",
        "Bengaluru Strikers - Srinagar Ke Veer",
    ):
        assert bad in rej_titles

    assert classify_sport("South East Melbourne - Tasmania JackJumpers", "NBL", True, cfg_christmas.sports, "NBA TV") == "Basket"
    assert classify_sport("Alba Berlin - Veolia Towers Hamburg", "BBL", True, cfg_christmas.sports, "NBA TV") == "Basket"


def test_sport_classification_regressions(cfg_christmas: AppConfig) -> None:
    assert classify_sport("BASKET (Serie A) – Virtus Bologna-Tortona", "BASKET (Serie A)", True, cfg_christmas.sports, "Sky Sport Uno") == "Basket"
    assert classify_sport("BASKET (Serie A) – Verona-Venezia", "BASKET (Serie A)", True, cfg_christmas.sports, "LBA TV") == "Basket"
    assert classify_sport("Abu Dhabi Championship: Giorno 4", "Golf", True, cfg_christmas.sports, "Sky Sport Golf") == "Golf"
    assert classify_sport("DP World Tour Championship: Giorno 4", "Golf", True, cfg_christmas.sports, "Sky Sport Mix") == "Golf"
    assert classify_sport("Judo – World Judo Masters, Final Block", "Judo", True, cfg_christmas.sports, "Sky Sport Max") is None
    assert classify_sport("Rugby – United Rugby Championship: Zebre-Benetton", "Rugby", True, cfg_christmas.sports, "Sky Sport Arena") == "Rugby"
    assert classify_sport("FREC - IMOLA - G1", "Motorsport", True, cfg_christmas.sports, "ACI Sport TV") == "Motorsport"
    assert classify_sport("Volley femminile, Serie A1: Firenze-Scandicci", "Serie A1", True, cfg_christmas.sports, "Rai Sport") == "Pallavolo"
    assert classify_sport("Tennis, Six Kings Slam: Lorenzo Musetti-Daniil Medvedev", "Six Kings Slam", True, cfg_christmas.sports, "Netflix") == "Tennis"
    assert classify_sport("ICEHL: Bozen - Salzburg", "ICE Hockey League", True, cfg_christmas.sports, "ORF SPORT +") == "Hockey su ghiaccio"
    assert classify_sport("NBA Basketball", "NBA Basketball", True, cfg_christmas.sports, "NBC") == "NBA"
    assert infer_competition("Basket", 'Krepšinio Čempionų lyga. "Unicaja" - "Juventus"', "") == "Basketball Champions League"
    assert infer_competition("Basket", "Buducnost - Trento", "") != "Serie A SisalClub"
    assert infer_competition("Basket", "Umana Reyer Venezia - Tenerife", "") != "Serie A SisalClub"
    assert infer_competition("Basket", "Olimpia Milano - Virtus Bologna", "") == "Serie A SisalClub"


def test_channel_policies_and_team_norm(cfg_christmas: AppConfig) -> None:
    assert cfg_christmas.is_channel_blocked("Setanta Sports 1 UA", "Ucraina") is True
    assert cfg_christmas.is_channel_blocked("Setanta Sports 1 Eurasia", "Setanta Eurasia") is False
    assert cfg_christmas.is_channel_blocked("TSN 1", "Canada") is False
    assert cfg_christmas.is_channel_blocked("Sportsnet One", "Canada") is False
    assert cfg_christmas.is_channel_blocked("Nova Sports Prime", "Grecia") is False
    assert cfg_christmas.is_channel_blocked("CCTV 5", "Cina") is True
    assert cfg_christmas.is_channel_blocked("4K Digital Mono AR", "MENA") is True
    assert cfg_christmas.is_channel_blocked("beIN_SPORTS1_DIGITAL_Mono_AR", "MENA") is True
    assert cfg_christmas.is_channel_blocked("logos-_beINSPORTS8_AR", "MENA") is True

    # Svizzera: RSI, SRF e RTS
    assert cfg_christmas.is_channel_blocked("RSI La 1", "Svizzera") is False
    assert cfg_christmas.is_channel_blocked("RSI La 2", "Svizzera") is False
    assert cfg_christmas.is_channel_blocked("RSI Play", "Svizzera") is False
    assert cfg_christmas.is_channel_blocked("SRF zwei", "Svizzera") is False
    assert cfg_christmas.is_channel_blocked("RTS Deux", "Svizzera") is False

    # Nuovi canali richiesti
    assert cfg_christmas.is_channel_blocked("Willow TV", "USA") is False
    assert cfg_christmas.is_channel_blocked("Tennis Channel", "USA") is False
    assert cfg_christmas.is_channel_blocked("TV3 Sport DK", "Danimarca") is False
    assert cfg_christmas.is_channel_blocked("V Sport Premium", "Svezia") is False
    assert cfg_christmas.is_channel_blocked("TV4 Hockey", "Svezia") is False
    assert cfg_christmas.is_channel_blocked("Canal+ Sport 2 CZ", "Rep. Ceca") is False
    assert cfg_christmas.is_channel_blocked("ZEE5", "India") is False
    assert cfg_christmas.resolve_channel("Netflix", country="Italia") is not None
    assert cfg_christmas.resolve_channel("VBTV", country="Italia") is not None
    assert cfg_christmas.resolve_channel("LaB Channel (Prime Video)", country="Italia") is not None
    assert cfg_christmas.resolve_channel("DAZN IT", country="Italia") is not None
    assert cfg_christmas.resolve_channel("OneFootball TV", country="Italia") is not None

    # Tier free e fix link {i}
    assert cfg_christmas.infer_tier("ESPN Brasil (YouTube)", "Brasile") == "free"
    assert cfg_christmas.infer_tier("TNT Sports Brasil (YouTube)", "Brasile") == "free"
    assert cfg_christmas.infer_tier("Destination Calcio TV", "USA") == "free"
    assert cfg_christmas.infer_tier("beIN SPORTS MENA FTA", "MENA") == "free"
    digi1 = cfg_christmas.resolve_channel("Digi Sport 1", country="Romania")
    assert digi1 is not None and digi1.link == "https://www.digisport.ro/live/digisport-1"

    assert canon_pair("Newcastle", "Manchester City") != canon_pair("Newcastle", "Manchester United")
    assert norm_team("Adelaide United") != norm_team("Adelaide Strikers")
    assert norm_team("Minnesota Golden Gophers") != norm_team("Minnesota Timberwolves")
    assert norm_team("BC Roma") != norm_team("Maxima Roma")
    assert norm_team("Cardiff City", "Calcio") != norm_team("Cardiff", "Rugby")
    assert norm_team("C.D. Nacional", "Calcio") == norm_team("Nacional", "Calcio")


def test_pair_extraction_and_word_boundary() -> None:
    assert extract_team_pair("Volley femminile, Serie A1: Firenze-Scandicci") == canon_pair("Firenze", "Scandicci")
    assert extract_team_pair("BASKET (Serie A) – Virtus Bologna-Tortona") == canon_pair("Virtus Bologna", "Derthona")
    assert extract_team_pair("Tennis, Six Kings Slam: quarti di finale, Lorenzo Musetti-Daniil Medvedev") == canon_pair("Lorenzo Musetti", "Daniil Medvedev")
    assert re.search(r"\binter\b", norm_text_spaced("international news")) is None
    assert re.search(r"\broma\b", norm_text_spaced("programma tv della settimana")) is None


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


def test_snooker_rest_isolation_serbia_prune_and_pregame(cfg_christmas: AppConfig) -> None:
    mc_dt = datetime(2026, 12, 26, 18, 30, tzinfo=ROME).astimezone(timezone.utc)
    pair_mc = canon_pair("Manchester City", "Newcastle")
    assert pair_mc is not None
    fixtures = [
        Fixture(
            id="calcio:2026-12-26:mancity-newcastle",
            sport="Calcio",
            competition="Premier League",
            start_utc=mc_dt,
            home="Manchester City",
            away="Newcastle",
            source="espn_api",
            pair_keys=[pair_mc],
        )
    ]
    slots = [
        CalendarSlot(
            sport="Snooker & Darts",
            competition="Mondiali PDC Darts",
            date_local="2026-12-26",
            source="pdc_calendar",
            venues={"pdc", "darts"},
            subdisc="darts",
            is_rest_day=True,
        ),
        CalendarSlot(
            sport="Snooker & Darts",
            competition="Scottish Open Snooker",
            date_local="2026-12-26",
            source="wst_snooker",
            venues={"scottish open", "snooker"},
            subdisc="snooker",
            title="Scottish Open - Semifinali",
        ),
    ]
    sightings = [
        # Snooker NON deve essere bloccato dal riposo delle freccette PDC!
        _sighting(dt_rome=datetime(2026, 12, 26, 14, 0, tzinfo=ROME), sport="Snooker & Darts", title="Snooker – Scottish Open", comp="Scottish Open Snooker", has_live_flag=True),
        # Pre-partita EPG 18:25 + fotmob 18:30: entrambi ammessi (no same_day_repeat!)
        _sighting(dt_rome=datetime(2026, 12, 26, 18, 25, tzinfo=ROME), sport="Calcio", title="Manchester City - Newcastle", channel_id="italia_sky_sport_calcio", channel_name="Sky Sport Calcio", country="Italia", has_live_flag=True, pair=pair_mc),
        _sighting(dt_rome=datetime(2026, 12, 26, 18, 30, tzinfo=ROME), sport="Calcio", title="Manchester City - Newcastle", channel_id="italia_sky_sport_calcio", channel_name="Sky Sport Calcio", country="Italia", source_key="fotmob_tv", source_kind="api_trusted", has_live_flag=True, pair=pair_mc),
        # Simulcast UK: devono restare ENTRAMBI!
        _sighting(dt_rome=datetime(2026, 12, 26, 18, 30, tzinfo=ROME), sport="Calcio", title="Manchester City - Newcastle", channel_id="inghilterra_sky_sports_main_event", channel_name="Sky Sports Main Event", country="Inghilterra", source_key="fotmob_tv", source_kind="api_trusted", has_live_flag=True, pair=pair_mc),
        _sighting(dt_rome=datetime(2026, 12, 26, 18, 30, tzinfo=ROME), sport="Calcio", title="Manchester City - Newcastle", channel_id="inghilterra_sky_sports_premier_league", channel_name="Sky Sports Premier League", country="Inghilterra", source_key="fotmob_tv", source_kind="api_trusted", has_live_flag=True, pair=pair_mc),
        # Serbia Arena Sport: EPG conferma Premium 1 RS -> deve eliminare Arena Sport 2 RS arrivato solo da fotmob_tv!
        _sighting(dt_rome=datetime(2026, 12, 26, 18, 30, tzinfo=ROME), sport="Calcio", title="Manchester City - Newcastle", channel_id="serbia_arena_premium_1_rs", channel_name="Arena Premium 1 RS", country="Serbia", source_key="epg:Serbia", source_kind="epg_xmltv", has_live_flag=True, pair=pair_mc),
        _sighting(dt_rome=datetime(2026, 12, 26, 18, 30, tzinfo=ROME), sport="Calcio", title="Manchester City - Newcastle", channel_id="serbia_arena_sport_2_rs", channel_name="Arena Sport 2 RS", country="Serbia", source_key="fotmob_tv", source_kind="api_trusted", has_live_flag=True, pair=pair_mc),
    ]
    health = RunHealth(started_at_utc=cfg_christmas.now_utc)
    events, rejected = match_and_validate(
        cfg=cfg_christmas, fixtures=fixtures, calendar_slots=slots, sightings=sightings,
        history_index={}, manual_added=[], manual_hidden=[], health=health,
    )
    by_title = {e.title: e for e in events}
    assert "Scottish Open - Semifinali" in by_title
    assert not any(r["reason"] == "calendar_rest_day" for r in rejected)
    mc_ev = by_title["Manchester City - Newcastle"]
    assert "inghilterra_sky_sports_main_event" in mc_ev.broadcasts
    assert "inghilterra_sky_sports_premier_league" in mc_ev.broadcasts
    assert "serbia_arena_premium_1_rs" in mc_ev.broadcasts
    assert "serbia_arena_sport_2_rs" not in mc_ev.broadcasts
    assert not any(r["reason"] == "same_day_repeat" for r in rejected)
