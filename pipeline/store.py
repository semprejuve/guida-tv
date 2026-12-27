# pipeline/store.py
from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from pipeline.config import DATA_DIR, ROOT_DIR, AppConfig
from pipeline.models import RunHealth, ValidatedEvent
from pipeline.text_utils import extract_session_tag, extract_team_pair

HISTORY_FILE = DATA_DIR / "history.json"
EVENTS_FILE = DATA_DIR / "events.json"
HEALTH_FILE = DATA_DIR / "health.json"
DEBUG_REJECTED_FILE = DATA_DIR / "debug_rejected.json"
MANUAL_FILE = ROOT_DIR / "manual_events.json"


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _sig_for_event(cfg: AppConfig, ev: ValidatedEvent) -> str:
    pair = extract_team_pair(ev.title, ev.sport)
    core = f"{pair[0]}-{pair[1]}" if pair else re.sub(r"[^a-z0-9]", "", ev.title.lower())[:42]
    sess = extract_session_tag(f"{ev.competition} {ev.title}", cfg.multi_session_tokens)
    return f"{ev.sport.lower()}|{core}|{sess}"


def load_history(cfg: AppConfig) -> dict[str, list[datetime]]:
    """Carica lo storico rolling (30 giorni) come mappa firma -> lista timestamp UTC."""
    index: dict[str, list[datetime]] = defaultdict(list)
    if not HISTORY_FILE.exists():
        return index
    retention_days = int(cfg.defaults.get("history_days", 30))
    cutoff = cfg.now_utc - timedelta(days=retention_days)
    try:
        raw = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        entries = raw.get("entries", raw) if isinstance(raw, dict) else []
        if not isinstance(entries, list):
            return index
        for item in entries:
            sig = str(item.get("sig") or "").strip()
            ts_s = str(item.get("start_utc") or "").strip()
            if not sig or not ts_s:
                continue
            try:
                dt = datetime.fromisoformat(ts_s.replace("Z", "+00:00")).astimezone(timezone.utc)
            except ValueError:
                continue
            if cutoff <= dt <= cfg.window_end_utc + timedelta(days=1):
                index[sig].append(dt)
    except Exception as exc:
        print(f"⚠️ Errore lettura {HISTORY_FILE.name} (verrà rigenerato): {exc}")
    return index


def save_history(
    cfg: AppConfig,
    existing: dict[str, list[datetime]],
    validated_events: list[ValidatedEvent],
) -> None:
    """Aggiorna data/history.json mantenendo solo gli ultimi 30 giorni."""
    retention_days = int(cfg.defaults.get("history_days", 30))
    cutoff = cfg.now_utc - timedelta(days=retention_days)
    merged: set[tuple[str, str]] = set()

    for sig, dts in existing.items():
        for dt in dts:
            if dt >= cutoff:
                iso = dt.astimezone(timezone.utc).replace(second=0, microsecond=0).isoformat().replace("+00:00", "Z")
                merged.add((sig, iso))

    for ev in validated_events:
        if ev.start_utc < cutoff:
            continue
        sig = _sig_for_event(cfg, ev)
        iso = ev.start_utc.astimezone(timezone.utc).replace(second=0, microsecond=0).isoformat().replace("+00:00", "Z")
        merged.add((sig, iso))

    entries = [
        {"sig": sig, "start_utc": iso}
        for sig, iso in sorted(merged, key=lambda x: (x[1], x[0]))
    ]
    _atomic_write_json(
        HISTORY_FILE,
        {
            "updated_at_utc": cfg.now_utc.isoformat().replace("+00:00", "Z"),
            "retention_days": retention_days,
            "count": len(entries),
            "entries": entries,
        },
    )


def load_manual_events(cfg: AppConfig) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Legge manual_events.json esistente ({aggiunti: [...], nascosti: [...]})."""
    if not MANUAL_FILE.exists():
        return [], []
    today_s = cfg.window_start_local.strftime("%Y-%m-%d")
    max_s = cfg.window_end_local.strftime("%Y-%m-%d")
    aggiunti: list[dict[str, Any]] = []
    nascosti: list[dict[str, Any]] = []
    try:
        data = json.loads(MANUAL_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return [], []
        for ev in data.get("aggiunti") or []:
            if isinstance(ev, dict) and today_s <= str(ev.get("data") or "") <= max_s:
                aggiunti.append(ev)
        for h in data.get("nascosti") or []:
            if isinstance(h, dict) and (not h.get("data") or str(h["data"]) >= today_s):
                nascosti.append(h)
    except Exception as exc:
        print(f"⚠️ Errore lettura {MANUAL_FILE.name}: {exc}")
    return aggiunti, nascosti


def _sample_rejected(rejected_log: list[dict[str, Any]], per_bucket: int = 25, max_total: int = 600) -> list[dict[str, Any]]:
    counts: dict[tuple[str, str], int] = defaultdict(int)
    sampled: list[dict[str, Any]] = []
    for row in rejected_log:
        key = (str(row.get("source") or ""), str(row.get("reason") or ""))
        if counts[key] < per_bucket:
            counts[key] += 1
            sampled.append(row)
            if len(sampled) >= max_total:
                break
    return sampled


def save_outputs(
    cfg: AppConfig,
    events: list[ValidatedEvent],
    health: RunHealth,
    rejected_log: list[dict[str, Any]],
) -> None:
    """Scrive data/events.json, data/channels.json, data/health.json e data/debug_rejected.json."""
    cfg.export_channels_json(DATA_DIR / "channels.json")

    _atomic_write_json(
        EVENTS_FILE,
        {
            "generated_at_utc": cfg.now_utc.isoformat().replace("+00:00", "Z"),
            "display_timezone": str(cfg.display_tz),
            "window_days": int(cfg.defaults.get("fetch_days_ahead", 3)),
            "count": len(events),
            "events": [ev.to_dict() for ev in events],
        },
    )

    _atomic_write_json(HEALTH_FILE, health.to_dict())

    sampled = _sample_rejected(rejected_log)
    _atomic_write_json(
        DEBUG_REJECTED_FILE,
        {
            "generated_at_utc": cfg.now_utc.isoformat().replace("+00:00", "Z"),
            "sample_count": len(sampled),
            "rejected": sampled,
        },
    )
