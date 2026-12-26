# pipeline/epg/xmltv_stream.py
from __future__ import annotations

import asyncio
import gzip
import io
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from pipeline.config import AppConfig, ChannelConfig, EpgFeedConfig
from pipeline.http_client import AsyncHttpClient
from pipeline.models import BroadcastSighting, SourceReport
from pipeline.text_utils import (
    classify_sport,
    extract_session_tag,
    extract_team_pair,
    extract_venue_tokens,
    has_past_year,
    translate_text_it,
)

try:
    from lxml import etree as LET
except ImportError:
    LET = None

_NON_SPORT_CATS_RE = re.compile(
    r"\b(?:film|movie|cinema|comedy|drama|thriller|horror|serial|series|sitcom|telenovela|"
    r"kids|children|cartoon|animation|bambini|ragazzi|jeunesse|kinder|music|muziek|"
    r"docu\w*|reality|cooking|food|travel|shopping|news|weather|meteo|talk\s*show|vari[ée]t[ée])\b",
    re.I,
)
_HARD_ARCHIVE_RE = re.compile(
    r"(?:\(\s*[rRdD]\s*\)|\[\s*[rRdD]\s*\]|\b(?:replic[ah]e?|differita|replay|re-?run|reruns?|re-?live|re-?air|"
    r"as-?live|delayed|encore|zeitversetzt|highlights?|sintesi|recap|rediff\w*|reprise|wiederholung|wdh\.?|wh\.|"
    r"powt[óo]rka|herhaling\w*|ism[ée]tl[ée]s|tekrar\w*|reluare|rezumat|repetici[óo]n|diferido|repeti[çc][ãa]o|"
    r"compacto|z[áa]znam\w*|repr[íi]za|επαν[άα]ληψη|μαγνητοσκ[όο]πηση|snimka|repriza|повтор|обзор|"
    r"eurofighters|dunk\s+the\s+halls|pre-?partita|post-?partita|pre-?game|post-?game|pre-?match|post-?match|"
    r"avant-?match|apr[èe]s-?match|vorbericht|nachbericht|classic\s+match\w*|throwback|best\s+of|archive|إعادة|ملخص)\b)",
    re.I,
)
_QUALITY_TAIL_RE = re.compile(r"(?:\s*\(\s*(?:hd|fhd|uhd|4k|sd)\s*\)|\s+(?:hd|fhd|uhd|4k|sd))+$", re.I)
_REGION_TAIL_RE = re.compile(r"\s+(?:london|meridian|yorkshire|granada|central|scotland|wales|west|anglia|tyne\s*tees)\b.*$", re.I)


def _norm_alias(text: str) -> str:
    clean = re.sub(r"^\s*\[[^\]]+\]\s*", "", text or "")
    clean = re.sub(r"\s+", " ", clean.strip().lower())
    return clean


def _parse_xmltv_start(raw: str, fallback_tz: ZoneInfo) -> datetime | None:
    s = (raw or "").strip()
    if len(s) < 12:
        return None
    digits = s[:14].ljust(14, "0")
    m_off = re.search(r"([+-]\d{4})$", s)
    try:
        if m_off:
            return datetime.strptime(f"{digits} {m_off.group(1)}", "%Y%m%d%H%M%S %z").astimezone(timezone.utc)
        if s.endswith("Z"):
            return datetime.strptime(digits, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        return datetime.strptime(digits, "%Y%m%d%H%M%S").replace(tzinfo=fallback_tz).astimezone(timezone.utc)
    except ValueError:
        return None


def _clear_elem(elem: object, root: object | None) -> None:
    elem.clear()  # type: ignore[attr-defined]
    if LET is not None:
        parent = elem.getparent()  # type: ignore[attr-defined]
        if parent is not None:
            while elem.getprevious() is not None:  # type: ignore[attr-defined]
                del parent[0]
    elif root is not None:
        root.clear()  # type: ignore[attr-defined]


def _parse_feed_bytes(
    raw_bytes: bytes,
    feed: EpgFeedConfig,
    cfg: AppConfig,
) -> tuple[list[BroadcastSighting], int, int]:
    """Ritorna (sightings, matched_count, skipped_prev_shown)."""
    ids_map: dict[str, ChannelConfig] = {}
    alias_map: dict[str, ChannelConfig] = {}
    for ch in feed.channels:
        for xid in ch.ids:
            ids_map[xid.strip().lower()] = ch
        for raw_n in (ch.name, *ch.aliases):
            na = _norm_alias(raw_n)
            alias_map[na] = ch
            nq = _QUALITY_TAIL_RE.sub("", na).strip()
            if nq:
                alias_map[nq] = ch

    stream_obj: io.BufferedIOBase | io.BytesIO = io.BytesIO(raw_bytes)
    if raw_bytes[:2] == b"\x1f\x8b":
        stream_obj = gzip.GzipFile(fileobj=stream_obj)

    matched_ids: dict[str, ChannelConfig] = {}
    sightings: list[BroadcastSighting] = []
    skipped_prev = 0
    root = None

    with stream_obj as xml_stream:
        if LET is not None:
            xml_iter = (
                ("end", el)
                for _, el in LET.iterparse(
                    xml_stream, events=("end",), tag=("channel", "programme"), recover=True
                )
            )
        else:
            xml_iter = ET.iterparse(xml_stream, events=("start", "end"))

        for ev_xml, elem in xml_iter:
            if ev_xml == "start":
                if root is None:
                    root = elem
                continue

            if elem.tag == "channel":
                cid = (elem.attrib.get("id") or "").strip()
                cid_low = cid.lower()
                ch_found = ids_map.get(cid_low)
                dns = [re.sub(r"\s+", " ", (dn.text or "")).strip() for dn in elem.findall("display-name") if (dn.text or "").strip()]

                if ch_found is None:
                    for dn in dns:
                        na = _norm_alias(dn)
                        nq = _QUALITY_TAIL_RE.sub("", na).strip()
                        nr = _REGION_TAIL_RE.sub("", nq).strip()
                        ch_found = alias_map.get(na) or alias_map.get(nq) or alias_map.get(nr)
                        if ch_found:
                            break

                if ch_found is None and feed.auto_match_rules:
                    joined = f"{cid} {' '.join(dns)}"
                    for rule in feed.auto_match_rules:
                        if rule.regex.search(joined):
                            disp = dns[0] if dns else cid
                            if cfg.is_channel_blocked(disp, rule.country) or cfg.is_channel_blocked(cid, rule.country):
                                break
                            ch_found = cfg.register_dynamic_channel(
                                name=disp,
                                country=rule.country,
                                tz=rule.tz,
                                tier=rule.tier,
                                sport_only=rule.sport_only,
                                link=rule.link,
                                xmltv_id=cid,
                            )
                            break

                if ch_found is not None and not cfg.is_channel_blocked(ch_found.name, ch_found.country):
                    matched_ids[cid] = ch_found
                _clear_elem(elem, root)
                continue

            if elem.tag == "programme":
                cid = (elem.attrib.get("channel") or "").strip()
                ch = matched_ids.get(cid)
                if ch is None:
                    _clear_elem(elem, root)
                    continue

                if elem.find("previously-shown") is not None:
                    skipped_prev += 1
                    _clear_elem(elem, root)
                    continue

                try:
                    fb_tz = ZoneInfo(ch.tz)
                except Exception:
                    fb_tz = cfg.display_tz
                dt_utc = _parse_xmltv_start(elem.attrib.get("start") or "", fb_tz)
                if dt_utc is None or not (cfg.window_start_utc <= dt_utc <= cfg.window_end_utc):
                    _clear_elem(elem, root)
                    continue

                title = (elem.findtext("title") or "").strip()
                sub = (elem.findtext("sub-title") or "").strip()
                desc = (elem.findtext("desc") or "").strip()
                cats = " ".join((c.text or "") for c in elem.findall("category"))

                if not title or (_NON_SPORT_CATS_RE.search(cats) and not ch.sport_only):
                    _clear_elem(elem, root)
                    continue

                full_txt = f"{title} {sub} {cats} {desc}".strip() if ch.sport_only else f"{title} {sub} {cats}".strip()
                if (
                    _HARD_ARCHIVE_RE.search(f"{title} {sub} {cats}")
                    or _HARD_ARCHIVE_RE.search(full_txt)
                    or cfg.global_block_re.search(f"{title} {sub}")
                    or has_past_year(f"{title} {sub}", cfg.now_local)
                ):
                    _clear_elem(elem, root)
                    continue

                sport = classify_sport(f"{title} {sub}", full_txt, ch.sport_only, cfg.sports, ch.name)
                if not sport:
                    _clear_elem(elem, root)
                    continue

                has_live_tag = (
                    elem.find("new") is not None
                    or elem.find("premiere") is not None
                    or bool(re.search(r"\blive\b", cats, re.I))
                    or bool(cfg.global_live_re.search(f"{title} {sub} {desc[:200]}"))
                )

                ev_raw = f"{title}: {sub}" if sub and sub.lower() not in title.lower() else title
                ev_title = translate_text_it(ev_raw)
                dt_loc = dt_utc.astimezone(cfg.display_tz)

                sightings.append(
                    BroadcastSighting(
                        channel_id=ch.id,
                        channel_name=ch.name,
                        country=ch.country,
                        tier=ch.tier,
                        sport_only=ch.sport_only,
                        eurosport_strict=ch.eurosport_strict,
                        link=ch.link,
                        start_utc=dt_utc,
                        date_local=dt_loc.strftime("%Y-%m-%d"),
                        time_local=dt_loc.strftime("%H:%M"),
                        sport=sport,
                        competition=sport,
                        title=ev_title,
                        source_key=f"epg:{feed.key}",
                        source_kind="epg_xmltv",
                        raw_text=full_txt[:280],
                        xmltv_previously_shown=False,
                        has_live_flag=has_live_tag,
                        session_tag=extract_session_tag(full_txt, cfg.multi_session_tokens),
                        pair=extract_team_pair(ev_title),
                        venue_tokens=extract_venue_tokens(full_txt, sport),
                    )
                )
                _clear_elem(elem, root)

    return sightings, len(sightings), skipped_prev


async def _fetch_one_feed(
    client: AsyncHttpClient,
    feed: EpgFeedConfig,
    cfg: AppConfig,
) -> tuple[list[BroadcastSighting], SourceReport]:
    t0 = time.monotonic()
    urls = [u for u in (feed.epg_url, feed.epg_fallback_url) if u]
    errs: list[str] = []
    for url in urls:
        fname = url.split("/")[-1]
        raw_bytes = await client.get_bytes_cached(
            url,
            timeout=max(float(feed.timeout_sec), 45.0),
            max_age_sec=14400,
            max_bytes=40_000_000,
            persist_blob=True,
        )
        if not raw_bytes:
            why = client.last_errors.get(url, "vuoto/timeout")
            errs.append(f"{fname}: {why}")
            continue
        try:
            sightings, matched_cnt, _ = await asyncio.to_thread(_parse_feed_bytes, raw_bytes, feed, cfg)
            if matched_cnt > 0:
                return sightings, SourceReport(
                    key=f"epg:{feed.key}",
                    kind="epg",
                    raw_items=matched_cnt,
                    latency_ms=int((time.monotonic() - t0) * 1000),
                )
            errs.append(f"{fname}: 0 match")
        except Exception as e:
            errs.append(f"{fname}: {type(e).__name__}: {e}")

    summary_err = "; ".join(errs)
    return [], SourceReport(
        key=f"epg:{feed.key}",
        kind="epg",
        raw_items=0,
        latency_ms=int((time.monotonic() - t0) * 1000),
        error=summary_err if not all("0 match" in x for x in errs) else "",
    )


async def fetch_all_xmltv_feeds(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], list[SourceReport]]:
    tasks = [_fetch_one_feed(client, feed, cfg) for feed in cfg.epg_feeds]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    all_sightings: list[BroadcastSighting] = []
    reports: list[SourceReport] = []
    for res in results:
        if isinstance(res, tuple):
            s_list, rep = res
            all_sightings.extend(s_list)
            reports.append(rep)
    return all_sightings, reports
