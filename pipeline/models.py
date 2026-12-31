# pipeline/models.py
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

SourceKind = Literal["api_trusted", "editorial", "epg_xmltv", "manual"]
ValidationMode = Literal[
    "fixture_exact",
    "calendar_venue",
    "quorum_live",
    "editorial_live",
    "manual",
]


@dataclass
class Fixture:
    """Evento reale verificato (Livello A: match con due squadre/atleti)."""

    id: str
    sport: str
    competition: str
    start_utc: datetime
    home: str
    away: str
    source: str
    duration_min: int = 120
    venue: str = ""
    round_label: str = ""
    pair_keys: list[tuple[str, str]] = field(default_factory=list)
    us_broadcasts: set[str] = field(default_factory=set)
    extra_note: str = ""
    excluded: bool = False  # True per gare di divisioni minori / blocklist esplicita

    @property
    def end_utc_est(self) -> datetime:
        from datetime import timedelta

        return self.start_utc + timedelta(minutes=self.duration_min)


@dataclass
class CalendarSlot:
    """Slot di calendario ufficiale per sport NON a coppie (invernali, ciclocross, motori, golf, snooker, darts, ecc.)."""

    sport: str
    competition: str
    date_local: str               # YYYY-MM-DD in Europe/Rome
    source: str
    venues: set[str] = field(default_factory=set)
    subdisc: str = ""             # es. alpine, biathlon, xc, ski_jump, snowboard, cyclocross, darts, snooker
    session_tag: str = ""         # es. d1, r1, r2, aft, eve, m, w
    start_utc: datetime | None = None
    title: str = ""
    raw: str = ""
    is_rest_day: bool = False     # es. pausa natalizia PDC 24-26 dic


@dataclass
class BroadcastSighting:
    """Segnalazione TV/streaming grezza raccolta da Livello B (aggregatori) o Livello C (XMLTV)."""

    channel_id: str
    channel_name: str
    country: str
    tier: str
    sport_only: bool
    eurosport_strict: bool
    link: str
    start_utc: datetime
    date_local: str
    time_local: str
    sport: str
    competition: str
    title: str
    source_key: str
    source_kind: SourceKind
    raw_text: str = ""
    xmltv_previously_shown: bool = False
    has_live_flag: bool = False
    session_tag: str = ""
    pair: tuple[str, str] | None = None
    venue_tokens: set[str] = field(default_factory=set)
    pre_game_min: int = 0
    extra_note: str = ""


@dataclass(frozen=True)
class BroadcastRef:
    """Singolo canale associato a un evento validato in data/events.json."""

    channel_id: str
    tier: str
    pre_game_min: int = 0
    source_kind: str = "epg_live"

    def to_dict(self) -> dict[str, Any]:
        return {
            "channel_id": self.channel_id,
            "tier": self.tier,
            "pre_game_min": self.pre_game_min,
            "source_kind": self.source_kind,
        }


@dataclass
class ValidatedEvent:
    """Record canonico pubblicato in data/events.json (1 oggetto = 1 evento reale in diretta)."""

    id: str
    start_utc: datetime
    end_utc_est: datetime
    date_rome: str
    time_rome: str
    sport: str
    competition: str
    title: str
    validation: ValidationMode
    home: str = ""
    away: str = ""
    venue: str = ""
    note: str = ""
    broadcasts: dict[str, BroadcastRef] = field(default_factory=dict)

    def add_broadcast(self, ref: BroadcastRef) -> None:
        prev = self.broadcasts.get(ref.channel_id)
        if prev is None:
            self.broadcasts[ref.channel_id] = ref
            return
        prio = {"manual": 0, "fixture_api": 1, "tv_agg": 2, "editorial": 3, "epg_live": 4}
        ref_wins = prio.get(ref.source_kind, 9) < prio.get(prev.source_kind, 9)
        best_src = ref.source_kind if ref_wins else prev.source_kind
        best_tier = ref.tier if ref_wins else prev.tier
        if (ref.tier == "free" and ref.source_kind in ("manual", "tv_agg", "editorial")) or (
            prev.tier == "free" and prev.source_kind in ("manual", "tv_agg", "editorial")
        ):
            best_tier = "free"
        if prev.source_kind == "epg_live" and prev.pre_game_min > 0:
            best_pre = prev.pre_game_min
        elif ref.source_kind == "epg_live" and ref.pre_game_min > 0:
            best_pre = ref.pre_game_min
        else:
            best_pre = max(prev.pre_game_min, ref.pre_game_min)
        self.broadcasts[ref.channel_id] = BroadcastRef(
            channel_id=ref.channel_id,
            tier=best_tier,
            pre_game_min=best_pre,
            source_kind=best_src,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "start_utc": self.start_utc.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "end_utc_est": self.end_utc_est.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "date_rome": self.date_rome,
            "time_rome": self.time_rome,
            "sport": self.sport,
            "competition": self.competition,
            "title": self.title,
            "home": self.home,
            "away": self.away,
            "venue": self.venue,
            "note": self.note,
            "validation": self.validation,
            "broadcasts": [
                self.broadcasts[cid].to_dict() for cid in sorted(self.broadcasts)
            ],
        }


@dataclass
class SourceReport:
    key: str
    kind: str  # fixture | tv_source | epg
    raw_items: int = 0
    matched_items: int = 0
    latency_ms: int = 0
    error: str = ""

    @property
    def status(self) -> str:
        if self.error:
            return "dead"
        if self.raw_items == 0:
            return "warn"
        return "ok"

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "status": self.status,
            "raw_items": self.raw_items,
            "matched_items": self.matched_items,
            "latency_ms": self.latency_ms,
            "error": self.error,
        }


@dataclass
class RunHealth:
    started_at_utc: datetime
    duration_sec: float = 0.0
    sources: dict[str, SourceReport] = field(default_factory=dict)
    rejected_by_reason: Counter[str] = field(default_factory=Counter)
    events_by_sport: Counter[str] = field(default_factory=Counter)
    fixtures_count: int = 0
    calendar_slots_count: int = 0
    events_count: int = 0

    def record_source(self, report: SourceReport | None) -> None:
        if report is None:
            return
        self.sources[report.key] = report

    def to_dict(self) -> dict[str, Any]:
        ok_cnt = sum(1 for s in self.sources.values() if s.status == "ok")
        warn_cnt = sum(1 for s in self.sources.values() if s.status == "warn")
        dead_cnt = sum(1 for s in self.sources.values() if s.status == "dead")
        return {
            "generated_at_utc": self.started_at_utc.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "duration_sec": round(self.duration_sec, 2),
            "fixtures_count": self.fixtures_count,
            "calendar_slots_count": self.calendar_slots_count,
            "events_count": self.events_count,
            "sources_ok": ok_cnt,
            "sources_warn": warn_cnt,
            "sources_dead": dead_cnt,
            "events_by_sport": dict(self.events_by_sport.most_common()),
            "rejected_by_reason": dict(self.rejected_by_reason.most_common()),
            "sources": {k: v.to_dict() for k, v in sorted(self.sources.items())},
        }
