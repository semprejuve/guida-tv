# pipeline/epg/xmltv_stream.py
from __future__ import annotations

import asyncio
import gzip
import io
import re
import time
import unicodedata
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

_TEAM_SPORTS_DESC_PAIR = {
    "Calcio", "NBA", "Basket", "Hockey su ghiaccio", "Football Americano",
    "Rugby", "Pallavolo", "Pallamano", "Pallanuoto", "Cricket", "Baseball",
}

_NON_SPORT_CATS_RE = re.compile(
    r"\b(?:film|movie|cinema|comedy|drama|thriller|horror|serial|series|sitcom|telenovela|sinetron|sinema|"
    r"kids|children|cartoon|animation|bambini|ragazzi|jeunesse|kinder|music|muziek|musik|hiburan|"
    r"docu\w*|reality|cooking|food|travel|shopping|news|berita|infotainment|weather|meteo|talk\s*show|vari[ée]t[ée])\b",
    re.I,
)
_HARD_ARCHIVE_RE = re.compile(
    r"(?:\(\s*[rRdD]\s*\)|\[\s*[rRdD]\s*\]|\b(?:replic[ah]e?|differita|replay|re-?run|reruns?|re-?live|re-?air|"
    r"as-?live|delayed|encore|zeitversetzt|highlights?|sintesi|recap|rediff\w*|reprise|wiederholung|wdh\.?|wh\.|"
    r"powt[óo]rka|herhaling\w*|ism[ée]tl[ée]s|tekrar\w*|reluare|rezumat|repetici[óo]n|diferido|repeti[çc][ãa]o|"
    r"compacto|z[áa]znam\w*|repr[íi]za|επαν[άα]ληψη|μαγνητοσκ[όο]πηση|snimka|repriza|повтор|обзор|"
    r"eurofighters|dunk\s+the\s+halls|pre-?partita|post-?partita|pre-?game|post-?game|pre-?match|post-?match|"
    r"avant-?match|apr[èe]s-?match|vorbericht|nachbericht|classic\s+match\w*|throwback|best\s+of|archive|إعادة|ملخص|再放送|ダイジェスト|재방송)(?![\w]))",
    re.I,
)
_DESC_REPLAY_RE = re.compile(
    r"(?:\(\s*[rRdD]\s*\)|\[\s*[rRdD]\s*\]|\b(?:in\s+replica|replica\s+d[ei]|in\s+differita|differita\s+d[ei]|"
    r"replay|re-?run|re-?air|re-?live|as-?live|delayed|zeitversetzt|wiederhol\w*|wdh\.?|rediff\w*|"
    r"en\s+diff[ée]r[ée]|diferido|repetici[óo]n|repeti[çc][ãa]o|powt[óo]rka|herhaling\w*|ism[ée]tl[ée]s|ism\.|[úu]jra|"
    r"tekrar\w*|reluare|snimka|repriza|z[áa]znam\w*|repr[íi]za|επαν[άα]ληψη|μαγνητοσκ[όο]πηση|повтор|إعادة)(?![\w]))",
    re.I,
)
_DESC_NOT_LIVE_RE = re.compile(r"\b(?:not\s+live|non\s+in\s+diretta|studio\s+live|live\s+from\s+the\s+studio)\b", re.I)
_EXTRA_LIVE_WORDS_RE = re.compile(
    r"\b(?:suora\s+l[äa]hetys|suora|direkts[äa]ndning|direkt|en\s+direct|direct|en\s+vivo|directo|"
    r"ao\s+vivo|direto|în\s+direct|izravno|u\s+[žz]ivo|direktno|na\s+[żz]ywo|live-?[üu]bertragung|"
    r"tie[šs]raide|tiesiogiai|canl[ıi]|élő|на\s+живо|пряко|во\s+живо|наживо|ζωνταν[άα]|"
    r"siaran\s+langsung|שידור\s+חי|ישיר|生中継|생중계|直播)\b",
    re.I,
)
_DESC_PROSE_RE = re.compile(
    r"\b(?:after|aims?|enter|league|play|skid|break|streak|season|record|points|tonight|game|teams?|both|looks?|tries?|hosts?|visits?|two|three|four)\b",
    re.I,
)
_DESC_STRICT_SEP_RE = re.compile(r"\s+(?:vs\.?|@|at|/|-|–|—)\s+", re.I)
_TIMESHIFT_CH_RE = re.compile(r"(?:^|[\s(\[])(?:\+\s*1|plus\s*1|timeshift)(?:$|[\s)\]])", re.I)
_QUALITY_TAIL_RE = re.compile(r"(?:\s*\(\s*(?:hd|fhd|uhd|4k|sd)\s*\)|\s+(?:hd|fhd|uhd|4k|sd))+$", re.I)
_REGION_TAIL_RE = re.compile(r"\s+(?:london|meridian|yorkshire|granada|central|scotland|wales|west|anglia|tyne\s*tees)\b.*$", re.I)
_CC_TAIL_RE = re.compile(r"\.[a-z]{2,3}$", re.I)
_COMPACT_RE = re.compile(r"[^a-z0-9]+")
_TRAILING_DIR_STREAM_RE = re.compile(r"[.\-–—\s]+\b(?:diretta\s+streaming|in\s+diretta|live\s+streaming)\s*$", re.I)


def _norm_alias(text: str) -> str:
    clean = unicodedata.normalize("NFKC", text or "")
    clean = clean.replace("’", "'").replace("‘", "'").replace("´", "'")
    clean = re.sub(r"^\s*\[[^\]]+\]\s*", "", clean)
    return re.sub(r"\s+", " ", clean.strip().lower())


def _compact_key(text: str) -> str:
    return _COMPACT_RE.sub("", _norm_alias(text))


def _clean_dynamic_channel_name(disp: str) -> str:
    s = (disp or "").strip()
    if "_" not in s and ".com" not in s.lower():
        return s
    s = re.sub(r"(?i)\.?bein\.com", "", s)
    s = s.replace("_", " ")
    s = re.sub(r"\b0+(\d+)\b", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip(" -–—")
    s = re.sub(r"\b(ar|en)\s*$", lambda m: f"({m.group(1).upper()})", s, flags=re.I)
    return s.strip()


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


def _extract_pair_from_desc(desc: str, sport: str) -> tuple[str, str] | None:
    if not desc or sport not in _TEAM_SPORTS_DESC_PAIR:
        return None
    head = desc[:160].strip()
    for clause in re.split(r"[.!?;|\n]+", head):
        cl = clause.strip()
        if len(cl) < 7 or len(cl) > 80 or not _DESC_STRICT_SEP_RE.search(cl):
            continue
        if _DESC_PROSE_RE.search(cl):
            continue
        parts = _DESC_STRICT_SEP_RE.split(cl, maxsplit=1)
        if len(parts) != 2 or len(parts[0].split()) > 5 or len(parts[1].split()) > 5:
            continue
        p = extract_team_pair(cl, sport)
        if p is not None:
            return p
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
) -> tuple[list[BroadcastSighting], int, int, int, list[str], list[str]]:
    """Ritorna (sightings, matched_count, skipped_prev_shown, matched_channels_count, sample_ch_ids, sample_prog_titles)."""
    if raw_bytes[:2] != b"\x1f\x8b":
        head = raw_bytes[:300].decode("utf-8", errors="ignore").lstrip()
        if "<tv" not in head.lower() and "<?xml" not in head.lower():
            raise ValueError(f"non-XML ({head[:60].strip()})")

    ids_map: dict[str, ChannelConfig] = {}
    alias_map: dict[str, ChannelConfig] = {}
    compact_map: dict[str, ChannelConfig | None] = {}
    for ch in feed.channels:
        for xid in ch.ids:
            ids_map[xid.strip().lower()] = ch
        for raw_n in (ch.name, *ch.aliases):
            na = _norm_alias(raw_n)
            alias_map[na] = ch
            nq = _QUALITY_TAIL_RE.sub("", na).strip()
            if nq:
                alias_map[nq] = ch
            for cand in (na, nq):
                ck = _compact_key(cand)
                if len(ck) >= 6:
                    prev_c = compact_map.get(ck)
                    if ck not in compact_map:
                        compact_map[ck] = ch
                    elif prev_c is not None and prev_c.id != ch.id:
                        compact_map[ck] = None

    stream_obj: io.BufferedIOBase | io.BytesIO = io.BytesIO(raw_bytes)
    if raw_bytes[:2] == b"\x1f\x8b":
        stream_obj = gzip.GzipFile(fileobj=stream_obj)

    matched_ids: dict[str, ChannelConfig] = {}
    sample_ch_ids: list[str] = []
    sample_prog_titles: list[str] = []
    sightings: list[BroadcastSighting] = []
    seen_idx: dict[tuple[str, str, str], int] = {}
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
                dns = [
                    re.sub(r"\s+", " ", (dn.text or "")).strip()
                    for dn in elem.findall("display-name")
                    if (dn.text or "").strip()
                ]
                if len(sample_ch_ids) < 6 and dns:
                    sample_ch_ids.append(f"{cid}({dns[0][:24]})")

                if _TIMESHIFT_CH_RE.search(cid_low) or any(_TIMESHIFT_CH_RE.search(dn) for dn in dns):
                    _clear_elem(elem, root)
                    continue

                ch_found = ids_map.get(cid_low)
                if ch_found is None:
                    for dn in dns:
                        na = _norm_alias(dn)
                        na_nocc = _CC_TAIL_RE.sub("", na).strip()
                        for cand in (na, na_nocc):
                            if not cand:
                                continue
                            nq = _QUALITY_TAIL_RE.sub("", cand).strip()
                            nr = _REGION_TAIL_RE.sub("", nq).strip()
                            ch_found = alias_map.get(cand) or alias_map.get(nq) or alias_map.get(nr)
                            if ch_found:
                                break
                        if ch_found:
                            break

                if ch_found is None:
                    for cand in (cid_low, *dns):
                        cand_nocc = _CC_TAIL_RE.sub("", _norm_alias(cand)).strip()
                        ck = _compact_key(_QUALITY_TAIL_RE.sub("", cand_nocc).strip())
                        if len(ck) >= 6:
                            c_hit = compact_map.get(ck)
                            if c_hit is not None:
                                ch_found = c_hit
                                break

                if ch_found is None and feed.auto_match_rules:
                    joined = f"{cid} {' '.join(dns)}"
                    for rule in feed.auto_match_rules:
                        if rule.regex.search(joined):
                            disp = dns[0] if dns else cid
                            if cfg.is_channel_blocked(disp, rule.country) or cfg.is_channel_blocked(cid, rule.country):
                                break
                            clean_disp = _clean_dynamic_channel_name(disp)
                            ch_found = cfg.register_dynamic_channel(
                                name=clean_disp or disp,
                                country=rule.country,
                                tz=rule.tz,
                                tier=rule.tier,
                                sport_only=rule.sport_only,
                                link=rule.link,
                                xmltv_id=cid,
                            )
                            break

                if ch_found is not None and not cfg.is_channel_blocked(ch_found.name, ch_found.country):
                    matched_ids[cid_low] = ch_found
                _clear_elem(elem, root)
                continue

            if elem.tag == "programme":
                cid_low = (elem.attrib.get("channel") or "").strip().lower()
                ch = matched_ids.get(cid_low)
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

                if len(sample_prog_titles) < 4 and title:
                    sample_prog_titles.append(f"{ch.name}:{title[:30]}")

                if not title or (_NON_SPORT_CATS_RE.search(cats) and not ch.sport_only):
                    _clear_elem(elem, root)
                    continue

                head_txt = f"{title} {sub} {cats}".strip()
                full_txt = f"{head_txt} {desc}".strip() if ch.sport_only else head_txt
                native_live = (
                    elem.find("new") is not None
                    or elem.find("premiere") is not None
                    or bool(re.search(r"\blive\b", cats, re.I))
                )

                title_hard_bad = bool(_HARD_ARCHIVE_RE.search(title) or cfg.global_block_re.search(f"{title} {sub}"))
                soft_archive_hit = bool(_HARD_ARCHIVE_RE.search(head_txt)) and not native_live
                if (
                    title_hard_bad
                    or soft_archive_hit
                    or (ch.sport_only and desc and not native_live and _DESC_REPLAY_RE.search(desc))
                    or has_past_year(f"{title} {sub}", cfg.now_local)
                ):
                    _clear_elem(elem, root)
                    continue

                sport = classify_sport(f"{title} {sub}", full_txt, ch.sport_only, cfg.sports, ch.name)
                if not sport:
                    _clear_elem(elem, root)
                    continue

                desc_head = desc[:160]
                has_live_tag = (
                    native_live
                    or bool(cfg.global_live_re.search(f"{title} {sub}"))
                    or bool(_EXTRA_LIVE_WORDS_RE.search(f"{title} {sub}"))
                    or (
                        (bool(cfg.global_live_re.search(desc_head)) or bool(_EXTRA_LIVE_WORDS_RE.search(desc_head)))
                        and not _DESC_NOT_LIVE_RE.search(desc_head)
                    )
                )

                ev_raw = f"{title}: {sub}" if sub and sub.lower() not in title.lower() else title
                orig_pair = extract_team_pair(ev_raw, sport)
                ev_title = _TRAILING_DIR_STREAM_RE.sub("", translate_text_it(ev_raw)).strip(" .,-–—:")
                if not ev_title:
                    _clear_elem(elem, root)
                    continue
                pair = orig_pair or extract_team_pair(ev_title, sport) or _extract_pair_from_desc(desc, sport)
                dt_loc = dt_utc.astimezone(cfg.display_tz)

                item = BroadcastSighting(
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
                    pair=pair,
                    venue_tokens=extract_venue_tokens(full_txt, sport),
                )

                dedup_k = (ch.id, dt_utc.isoformat(), ev_title.lower()[:48])
                prev_i = seen_idx.get(dedup_k)
                if prev_i is None:
                    seen_idx[dedup_k] = len(sightings)
                    sightings.append(item)
                else:
                    prev_it = sightings[prev_i]
                    if (item.has_live_flag and not prev_it.has_live_flag) or (
                        item.has_live_flag == prev_it.has_live_flag and len(item.raw_text) > len(prev_it.raw_text)
                    ):
                        sightings[prev_i] = item

                _clear_elem(elem, root)

    return sightings, len(sightings), skipped_prev, len(matched_ids), sample_ch_ids, sample_prog_titles


async def _fetch_one_feed(
    client: AsyncHttpClient,
    feed: EpgFeedConfig,
    cfg: AppConfig,
    parse_sem: asyncio.Semaphore,
) -> tuple[list[BroadcastSighting], SourceReport]:
    urls = list(dict.fromkeys(u for u in (feed.epg_url, feed.epg_fallback_url) if u))
    errs: list[str] = []
    total_ms = 0
    best_sightings: list[BroadcastSighting] = []
    best_ch_cnt = 0

    for url in urls:
        fname = url.split("/")[-1]
        t_fetch = time.monotonic()
        raw_bytes = await client.get_bytes_cached(
            url,
            timeout=max(float(feed.timeout_sec), 30.0),
            max_age_sec=14400,
            max_bytes=60_000_000,
            persist_blob=True,
        )
        fetch_ms = client.last_latency_ms.get(url, int((time.monotonic() - t_fetch) * 1000))
        total_ms += fetch_ms
        if not raw_bytes:
            why = client.last_errors.get(url, "vuoto/timeout")
            errs.append(f"{fname}: {why}")
            continue
        try:
            async with parse_sem:
                t_parse = time.monotonic()
                sightings, matched_cnt, skipped_prev, ch_cnt, samples, prog_samples = await asyncio.to_thread(
                    _parse_feed_bytes, raw_bytes, feed, cfg
                )
                parse_ms = int((time.monotonic() - t_parse) * 1000)
            total_ms += parse_ms
            if ch_cnt > best_ch_cnt:
                best_ch_cnt = ch_cnt
            if matched_cnt > len(best_sightings):
                best_sightings = sightings
            if matched_cnt >= 3:
                return best_sightings, SourceReport(
                    key=f"epg:{feed.key}",
                    kind="epg",
                    raw_items=len(best_sightings),
                    latency_ms=total_ms,
                )
            extra = (
                f" | sample={','.join(samples[:3])}"
                if ch_cnt == 0 and samples
                else (f" | progs={','.join(prog_samples[:3])}" if ch_cnt > 0 and prog_samples else "")
            )
            errs.append(f"{fname}: {matched_cnt} match (ch:{ch_cnt}, prev-shown:{skipped_prev}{extra})")
        except Exception as e:
            errs.append(f"{fname}: {type(e).__name__}: {e}")

    if best_sightings:
        return best_sightings, SourceReport(
            key=f"epg:{feed.key}",
            kind="epg",
            raw_items=len(best_sightings),
            latency_ms=total_ms,
        )

    summary_err = "; ".join(errs)
    if summary_err:
        print(f"🟡 epg:{feed.key} -> {summary_err}")
    return [], SourceReport(
        key=f"epg:{feed.key}",
        kind="epg",
        raw_items=0,
        latency_ms=total_ms,
        error="" if (best_ch_cnt > 0 and all("0 match" in x for x in errs)) else summary_err,
    )


async def fetch_all_xmltv_feeds(
    client: AsyncHttpClient, cfg: AppConfig
) -> tuple[list[BroadcastSighting], list[SourceReport]]:
    parse_sem = asyncio.Semaphore(2)
    tasks = [_fetch_one_feed(client, feed, cfg, parse_sem) for feed in cfg.epg_feeds]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    all_sightings: list[BroadcastSighting] = []
    reports: list[SourceReport] = []
    for res in results:
        if isinstance(res, tuple):
            s_list, rep = res
            all_sightings.extend(s_list)
            reports.append(rep)
    return all_sightings, reports
