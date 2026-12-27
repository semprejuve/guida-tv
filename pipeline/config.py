# pipeline/config.py
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"
CACHE_DIR = ROOT_DIR / ".cache" / "guida_tv"

DATA_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR.mkdir(parents=True, exist_ok=True)

_QUALITY_SFX_RE = re.compile(r"(?:\s*\(\s*(?:hd|fhd|uhd|4k|sd)\s*\)|\s+(?:hd|fhd|uhd|4k|sd))+$", re.I)

_FREE_SUBSTRINGS = (
    "aci sport tv", "abema", "corriere dello sport", "sportface", "pallamanotv",
    "vivo azzurro tv", "fisg tv", "lega volley femminile", "cayotv", "destination calcio",
    "ge tv", "cazétv", "cazetv", "tvnz+", "bbc iplayer", "sportytv",
    "čt sport plus", "ct sport plus", "ivysílání", "ivysilani", "tubi",
    "raiplay", "rtp play", "rtve play", "ertflix", "france.tv",
    "ard mediathek", "zdf mediathek", "joyn", "itvx", "vrt max",
    "rtbf auvio", "npo start", "orf on", "nrk tv", "svt play", "drtv",
    "yle areena", "rté player", "rte player", "tg4 player", "médiaklikk",
    "hrti", "tvr+", "prima tv", "play rsi", "rsi la", "rsi play",
    "suspilne", "tv slo", "rtv 365", "etv", "ltv7", "lrt", "rtl zwee", "rúv", "tvcg",
    "mrt ", "moldova 1", "rtk 1", "1tv georgia", "ictimai", "qazsport",
    "match tv", "pervyj", "rossiya", "rik 1", "rik 2", "ziggo sport free",
    "crtv sports", "la nouvelle chaine", "la nouvelle chaîne", "ortb benin",
    "btv benin", "rts 1 senegal", "rts 2 senegal", "tv miramar", "ytv botswana",
    "ortm mali", "k24 kenya", "rtg guinea", "gtv sports", "grts gambia",
    "gabon 1", "télé congo", "tele congo", "rtnc congo", "rtb burkina",
    "tpa angola", "irib varzesh", "solh tv",
)


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    norm = norm.lower().replace("+", "_plus").replace("&", "_and_")
    norm = re.sub(r"[^a-z0-9]+", "_", norm).strip("_")
    return norm or "item"


def _norm_key(text: str) -> str:
    s = (text or "").replace("’", "'").replace("‘", "'").replace("´", "'")
    return re.sub(r"\s+", " ", s.strip().lower())


def _strip_quality(text: str) -> str:
    return _QUALITY_SFX_RE.sub("", _norm_key(text)).strip()


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Struttura YAML non valida in {path}")
    return data


def _load_json_optional(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


@dataclass(frozen=True)
class ChannelConfig:
    id: str
    name: str
    country: str
    tz: str
    tier: str = "free"
    sport_only: bool = False
    eurosport_strict: bool = False
    link: str = ""
    aliases: tuple[str, ...] = ()
    ids: tuple[str, ...] = ()

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "country": self.country,
            "tz": self.tz,
            "tier": self.tier,
            "sport_only": self.sport_only,
            "eurosport_strict": self.eurosport_strict,
            "link": self.link,
        }


@dataclass(frozen=True)
class AutoMatchRule:
    regex: re.Pattern[str]
    sport_only: bool
    tier: str
    link: str
    country: str
    tz: str


@dataclass
class EpgFeedConfig:
    key: str
    country: str
    tz: str
    epg_url: str
    epg_fallback_url: str = ""
    timeout_sec: int = 25
    channels: list[ChannelConfig] = field(default_factory=list)
    auto_match_rules: list[AutoMatchRule] = field(default_factory=list)


class AppConfig:
    def __init__(self) -> None:
        self.competitions_raw = _load_yaml(CONFIG_DIR / "competitions.yaml")
        self.channels_raw = _load_yaml(CONFIG_DIR / "channels.yaml")
        self.aliases_raw: dict[str, Any] = _load_json_optional(CONFIG_DIR / "aliases.json", {})

        self.defaults: dict[str, Any] = self.competitions_raw.get("defaults", {})
        self.ch_defaults: dict[str, Any] = self.channels_raw.get("defaults", {})
        self.sports: dict[str, dict[str, Any]] = self.competitions_raw.get("sports", {})

        self.display_tz = ZoneInfo(self.defaults.get("display_timezone", "Europe/Rome"))
        self.now_local = datetime.now(self.display_tz)
        self.now_utc = self.now_local.astimezone(timezone.utc)

        days_ahead = int(self.defaults.get("fetch_days_ahead", 3))
        self.window_start_local = self.now_local.replace(hour=0, minute=0, second=0, microsecond=0)
        self.window_end_local = self.window_start_local + timedelta(days=days_ahead) - timedelta(seconds=1)
        self.window_start_utc = self.window_start_local.astimezone(timezone.utc)
        self.window_end_utc = self.window_end_local.astimezone(timezone.utc)

        block_kws = self.competitions_raw.get("global_block_keywords", [])
        live_kws = self.competitions_raw.get("global_live_keywords", [])
        self.global_block_re = self._compile_keywords(block_kws)
        self.global_live_re = self._compile_keywords(live_kws)
        self.multi_session_tokens: tuple[str, ...] = tuple(
            t.lower() for t in self.competitions_raw.get("multi_session_tokens", [])
        )
        self.sport_block_res: dict[str, re.Pattern[str]] = {
            sp: self._compile_keywords(cfg.get("extra_block_keywords", []))
            for sp, cfg in self.sports.items()
        }

        self.blocked_countries: set[str] = set(self.channels_raw.get("blocked_countries", []))
        self.blocked_patterns: list[re.Pattern[str]] = [
            re.compile(p, re.I) for p in self.channels_raw.get("blocked_patterns", [])
        ]
        pay_pat = self.channels_raw.get("pay_network_regex", "")
        self.pay_network_re = re.compile(pay_pat, re.I) if pay_pat else None
        self.cross_border_res: dict[str, re.Pattern[str]] = {
            home: re.compile(pat, re.I)
            for home, pat in (self.channels_raw.get("cross_border_domestic") or {}).items()
        }

        self.channels: dict[str, ChannelConfig] = {}
        self.epg_feeds: list[EpgFeedConfig] = []
        self.by_country_alias: dict[tuple[str, str], ChannelConfig] = {}
        self.by_global_alias: dict[str, ChannelConfig] = {}
        self.by_xmltv_id: dict[str, ChannelConfig] = {}
        self._build_channels()

    @staticmethod
    def _compile_keywords(keywords: list[str]) -> re.Pattern[str]:
        if not keywords:
            return re.compile(r"(?!)")
        escaped = [re.escape(k.strip()) for k in keywords if k and k.strip()]
        return re.compile(r"(?:^|[\s:;,.\-–—(\[/])(?:" + "|".join(escaped) + r")(?:$|[\s:;,.\-–—)\]/])", re.I)

    def _register_channel(self, ch: ChannelConfig) -> ChannelConfig:
        if ch.id in self.channels:
            return self.channels[ch.id]
        self.channels[ch.id] = ch
        raw_names = {_norm_key(ch.name), *(_norm_key(a) for a in ch.aliases if a)}
        names = set(raw_names)
        for n in raw_names:
            stripped = _strip_quality(n)
            if stripped:
                names.add(stripped)
        for n in names:
            self.by_country_alias[(ch.country, n)] = ch
            self.by_global_alias.setdefault(n, ch)
        for xid in ch.ids:
            self.by_xmltv_id[xid.strip().lower()] = ch
        return ch

    def _expand_channel_entry(
        self, country_key: str, default_tz: str, name: str, raw: dict[str, Any]
    ) -> ChannelConfig:
        country_eff = str(raw.get("country_override") or country_key)
        tz_eff = str(raw.get("tz") or default_tz)
        ch_id = slugify(f"{country_eff}_{name}")
        return ChannelConfig(
            id=ch_id,
            name=name,
            country=country_eff,
            tz=tz_eff,
            tier=str(raw.get("tier") or "free"),
            sport_only=bool(raw.get("sport_only", False)),
            eurosport_strict=bool(raw.get("eurosport_strict", False)),
            link=str(raw.get("link") or ""),
            aliases=tuple(raw.get("aliases") or ()),
            ids=tuple(raw.get("ids") or ()),
        )

    def _build_channels(self) -> None:
        default_timeout = int(self.ch_defaults.get("http_timeout_sec", 25))
        countries = self.channels_raw.get("countries") or {}

        for country_key, c_cfg in countries.items():
            if not isinstance(c_cfg, dict) or c_cfg.get("enabled") is False:
                continue
            tz = str(c_cfg.get("tz") or "UTC")
            feed_channels: list[ChannelConfig] = []

            for ch_name, raw in (c_cfg.get("channels") or {}).items():
                ch = self._expand_channel_entry(country_key, tz, ch_name, raw or {})
                if not self.is_channel_blocked(ch.name, ch.country):
                    feed_channels.append(self._register_channel(ch))

            for ser in (c_cfg.get("series") or []):
                start_i, end_i = int(ser["start"]), int(ser["end"])
                raw_link = str(ser.get("link") or "")
                for i in range(start_i, end_i + 1):
                    name = str(ser["name"]).format(i=i)
                    link_i = raw_link.format(i=i) if "{i}" in raw_link else raw_link
                    raw_i = {
                        "tier": ser.get("tier", "pay"),
                        "sport_only": ser.get("sport_only", True),
                        "eurosport_strict": ser.get("eurosport_strict", False),
                        "country_override": ser.get("country_override"),
                        "tz": ser.get("tz", tz),
                        "link": link_i,
                        "aliases": [str(a).format(i=i) for a in (ser.get("aliases") or [])],
                        "ids": [str(x).format(i=i) for x in (ser.get("ids") or [])],
                    }
                    ch = self._expand_channel_entry(country_key, tz, name, raw_i)
                    if not self.is_channel_blocked(ch.name, ch.country):
                        feed_channels.append(self._register_channel(ch))

            auto_rules: list[AutoMatchRule] = []
            for ar in (c_cfg.get("auto_match_xmltv") or []):
                auto_rules.append(
                    AutoMatchRule(
                        regex=re.compile(str(ar["regex"])),
                        sport_only=bool(ar.get("sport_only", True)),
                        tier=str(ar.get("tier", "pay")),
                        link=str(ar.get("link", "")),
                        country=country_key,
                        tz=tz,
                    )
                )

            epg_url = str(c_cfg.get("epg_url") or "").strip()
            if epg_url:
                self.epg_feeds.append(
                    EpgFeedConfig(
                        key=country_key,
                        country=country_key,
                        tz=tz,
                        epg_url=epg_url,
                        epg_fallback_url=str(c_cfg.get("epg_fallback_url") or "").strip(),
                        timeout_sec=int(c_cfg.get("timeout_sec") or default_timeout),
                        channels=feed_channels,
                        auto_match_rules=auto_rules,
                    )
                )

    def register_dynamic_channel(
        self, name: str, country: str, tz: str, tier: str, sport_only: bool, link: str, xmltv_id: str
    ) -> ChannelConfig:
        clean = name.strip()
        ch_id = slugify(f"{country}_{clean}")
        if ch_id in self.channels:
            ch = self.channels[ch_id]
            self.by_xmltv_id[xmltv_id.strip().lower()] = ch
            return ch
        ch = ChannelConfig(
            id=ch_id,
            name=clean,
            country=country,
            tz=tz,
            tier=tier,
            sport_only=sport_only,
            eurosport_strict=("eurosport" in clean.lower()),
            link=link,
            aliases=(clean,),
            ids=(xmltv_id,),
        )
        return self._register_channel(ch)

    def is_channel_blocked(self, name: str, country: str = "") -> bool:
        if country in self.blocked_countries:
            return True
        low = _norm_key(name)
        if not low:
            return True
        if low in ("nba league pass", "dazn nfl game pass"):
            return False
        # Setanta: ammessa esclusivamente la versione Eurasia (NO KZ, NO UA/LV/LT)
        if "setanta" in low:
            if country != "Setanta Eurasia" or re.search(r"\b(?:kz|kazakh\w*)\b", low):
                return True
        if any(rx.search(low) for rx in self.blocked_patterns):
            return True
        for home, rx in self.cross_border_res.items():
            if home != country and not (country or "").startswith(home) and rx.search(low):
                return True
        return False

    def resolve_channel(self, name: str, country: str = "", xmltv_id: str = "") -> ChannelConfig | None:
        if xmltv_id:
            hit = self.by_xmltv_id.get(xmltv_id.strip().lower())
            if hit:
                return hit
        key = _norm_key(name)
        key_nq = _strip_quality(name)
        if country:
            return (
                self.by_country_alias.get((country, key))
                or self.by_country_alias.get((country, key_nq))
            )
        return self.by_global_alias.get(key) or self.by_global_alias.get(key_nq)

    def infer_tier(self, name: str, country: str = "") -> str:
        low = _norm_key(name)
        if any(k in low for k in _FREE_SUBSTRINGS):
            return "free"
        if "dazn free" in (country or "").lower() or "(youtube)" in low:
            return "free"
        if "eurosport" in low and country not in ("Germania", "Austria"):
            return "pay"
        if self.pay_network_re and self.pay_network_re.search(low):
            return "pay"
        return "free"

    def export_channels_json(self, out_path: Path | None = None) -> Path:
        target = out_path or (DATA_DIR / "channels.json")
        payload = {
            "generated_at_utc": self.now_utc.isoformat(),
            "channels": sorted(
                (ch.to_public_dict() for ch in self.channels.values()),
                key=lambda c: (c["country"], c["name"]),
            ),
        }
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, target)
        return target
