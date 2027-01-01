import concurrent.futures
import html as html_lib
import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import timedelta
from urllib.parse import quote_plus

try:
    import yaml
except ImportError:
    yaml = None

from extra import (
    asia_free,
    calciomercato,
    dazn_abema,
    diritti_tv,
    fantasy_usa,
    fast_americas,
    notizie_sport,
    sport_usa,
    youtube_free,
)
from extra.common import (
    ascii_fold,
    clean_desc,
    dedup_translated,
    detect_lang,
    enrich_missing_summaries,
    extract_rss_items,
    http_text,
    is_italia_news,
    now_roma,
    parse_pubdate,
    strip_outlet_suffix,
    write_json_atomic,
)

# Solo spam, scommesse, pirateria, VPN, videogiochi, intrattenimento non sportivo e OA Sport
_GUIDE_BLOCK_RE = re.compile(
    r"(?:『|𝐋𝐈𝐕𝐄|𝐍𝐎𝐖|\boa\s*sport\b|oasport\.it|betarades|novibet|oficrete|steady\.page|"
    r"36kr|abvmucet|demokratis\.co\.id|beritajejaring|cwibc\.co\.id|懂球帝|"
    r"\b(?:helene\s+fischer|vaiana|moana|frozen|miss\s+marple|tatort|heute-?show|tagesschau|schlager|krimi|"
    r"concert|konser|bts\b|killed|uccis[eioa]|ferit[eioa]|scandals?,\s*shocks?|tragedies|"
    r"ascolti|auditel|probemonat|prezzi|come\s+risparmiare|"
    r"steam\b|videogioch\w*|video\s+game|juegos?\s+gratis|pc\s+gamer|ps5|xbox|nintendo|epic\s+games|"
    r"tom['’]s\s+guide|modo\s+subdolo|sneaky\s+way|\bvpn\b|"
    r"codic[ei]\s+sconto|promo\s+code|coupon|black\s+friday|bonus\s+bet|betting\s+promo|sportsbook|"
    r"parlay|best\s+bets?|most\s+bet\s+on|wagers?|scommess[ea]|casino|bet365|betmgm|bwin|snai|sisal|goldbet|"
    r"draftkings|fanduel|free\s+bets?|free\s+trial|prova\s+gratuit\w*|prueba\s+gratuit\w*|"
    r"essai\s+gratuit|kostenlos\s+testen|rojadirecta|pirlotv|tarjetaroja|streameast|crackstreams|"
    r"vipbox|totalsportek|livetv\.sx|politicians?|ex\s+nigerian)\b)",
    re.I,
)

_REAL_SPORT_GUIDE_RE = re.compile(
    r"(?:\b(?:sport|calcio|football|soccer|futebol|f[úu]tbol|basket|baloncesto|volley|pallavolo|rugby|tennis|sci|"
    r"biathlon|ciclismo|cycling|atletica|athletics|nuoto|swimming|pallanuoto|pallamano|handball|hockey|f1|formula\s*1|"
    r"motogp|darts|snooker|cricket|boxing|boxe|ufc|golf|nfl|nba|nhl|mlb|afl|nrl|gaa|nwsl|serie\s*[ab]|bundesliga|"
    r"premier\s+league|laliga|ligue\s*1|champions|europa\s+league|conference|coppa\s+italia|six\s+nations|sei\s+nazioni|"
    r"top\s*14|urc|superlega|lba|eurovision\s+sport|fifa\+|in\s+chiaro|diretta|streaming|live|free-?to-?air|en\s+clair|"
    r"en\s+abierto|free-?tv|gratis)\b|αθλητ|ποδόσφαιρο|μπάσκετ|βόλεϊ|τένις|σκι|ποδηλασία|χάντμπολ|спорт|футбол|хокей)",
    re.I,
)

_IT_GUIDE_RE = re.compile(r"\b(?:sport\s+in\s+tv|in\s+chiaro|su\s+che\s+canale|dove\s+vedere|orari|streaming|palinsesto|diretta|gratis)\b", re.I)

_COUNTRY_META = {
    "Italia": ("🇮🇹 Italia Free TV", "it", "IT", "IT:it"),
    "San Marino": ("🇮🇹 Italia Free TV", "it", "IT", "IT:it"),
    "Europa": ("🇪🇺 Europa Free", "en-GB", "GB", "GB:en"),
    "Svizzera": ("🇨🇭 Svizzera Free TV", "de", "CH", "CH:de"),
    "Germania": ("🇩🇪 Germania Free TV", "de", "DE", "DE:de"),
    "Austria": ("🇦🇹 Austria Free TV", "de", "AT", "AT:de"),
    "Francia": ("🇫🇷 Francia Free TV", "fr", "FR", "FR:fr"),
    "Monaco": ("🇫🇷 Francia Free TV", "fr", "FR", "FR:fr"),
    "Lussemburgo": ("🇱🇺 Benelux Free TV", "fr", "LU", "LU:fr"),
    "Inghilterra": ("🇬🇧 UK & IE Free TV", "en-GB", "GB", "GB:en"),
    "Irlanda": ("🇬🇧 UK & IE Free TV", "en-IE", "IE", "IE:en"),
    "Spagna": ("🇪🇸 Spagna Free TV", "es", "ES", "ES:es"),
    "Andorra": ("🇪🇸 Spagna Free TV", "es", "ES", "ES:es"),
    "Portogallo": ("🇵🇹 Portogallo Free TV", "pt-PT", "PT", "PT:pt-150"),
    "Grecia": ("🇬🇷 Grecia Free TV", "el", "GR", "GR:el"),
    "Olanda": ("🇳🇱 Benelux Free TV", "nl", "NL", "NL:nl"),
    "Belgio": ("🇧🇪 Benelux Free TV", "fr", "BE", "BE:fr"),
    "Svezia": ("🇸🇪 Nordici Free TV", "sv", "SE", "SE:sv"),
    "Norvegia": ("🇳🇴 Nordici Free TV", "no", "NO", "NO:no"),
    "Danimarca": ("🇩🇰 Nordici Free TV", "da", "DK", "DK:da"),
    "Finlandia": ("🇫🇮 Nordici Free TV", "fi", "FI", "FI:fi"),
    "Islanda": ("🇮🇸 Nordici Free TV", "en-GB", "GB", "GB:en"),
    "Polonia": ("🇵🇱 Est Europa Free TV", "pl", "PL", "PL:pl"),
    "Romania": ("🇷🇴 Est Europa Free TV", "ro", "RO", "RO:ro"),
    "Repubblica Ceca": ("🇨🇿 Est Europa Free TV", "cs", "CZ", "CZ:cs"),
    "Slovacchia": ("🇸🇰 Est Europa Free TV", "sk", "SK", "SK:sk"),
    "Ungheria": ("🇭🇺 Est Europa Free TV", "hu", "HU", "HU:hu"),
    "Bulgaria": ("🇧🇬 Est Europa Free TV", "bg", "BG", "BG:bg"),
    "Turchia": ("🇹🇷 Turchia Free TV", "tr", "TR", "TR:tr"),
    "Ucraina": ("🇺🇦 Ucraina Free TV", "uk", "UA", "UA:uk"),
    "Estonia": ("🇪🇪 Baltici Free TV", "en-US", "US", "US:en"),
    "Lettonia": ("🇱🇻 Baltici Free TV", "lv", "LV", "LV:lv"),
    "Lituania": ("🇱🇹 Baltici Free TV", "lt", "LT", "LT:lt"),
    "MENA": ("🌙 MENA & Africa Free", "en-US", "US", "US:en"),
    "Emirati Arabi": ("🌙 MENA & Africa Free", "en-US", "US", "US:en"),
    "Arabia Saudita": ("🌙 MENA & Africa Free", "en-US", "US", "US:en"),
    "Qatar": ("🌙 MENA & Africa Free", "en-US", "US", "US:en"),
    "Egitto": ("🌙 MENA & Africa Free", "en-US", "US", "US:en"),
    "Marocco": ("🌙 MENA & Africa Free", "fr", "MA", "MA:fr"),
    "Algeria": ("🌙 MENA & Africa Free", "fr", "DZ", "DZ:fr"),
    "Africa": ("🌍 MENA & Africa Free", "en-US", "US", "US:en"),
    "Sudafrica": ("🇿🇦 MENA & Africa Free", "en-ZA", "ZA", "ZA:en"),
    "USA": ("🇺🇸 USA & CA FAST Free", "en-US", "US", "US:en"),
    "Canada": ("🇨🇦 USA & CA FAST Free", "en-CA", "CA", "CA:en"),
    "Australia": ("🇦🇺 Oceania Free TV", "en-AU", "AU", "AU:en"),
    "Nuova Zelanda": ("🇳🇿 Oceania Free TV", "en-NZ", "NZ", "NZ:en"),
}

_LANG_KW = {
    "it": '(sport OR diretta OR "in chiaro" OR streaming OR calcio OR tennis OR volley OR basket OR sci)',
    "fr": '(sport OR direct OR "en clair" OR gratuit OR football OR rugby OR tennis OR basket)',
    "de": '(sport OR live OR "free-tv" OR kostenlos OR bundesliga OR ski OR biathlon OR handball OR nfl)',
    "es": '(deporte OR "en abierto" OR directo OR gratis OR fútbol OR tenis OR baloncesto)',
    "pt-PT": '(desporto OR "em direto" OR grátis OR futebol OR ténis)',
    "el": '(sport OR live OR ζωντανά OR μετάδοση OR δωρεάν)',
    "nl": '(sport OR live OR gratis OR voetbal OR wielrennen OR tennis)',
    "sv": '(sport OR live OR gratis OR skidor OR fotboll OR hockey)',
    "no": '(sport OR live OR gratis OR ski OR fotball)',
    "da": '(sport OR live OR gratis OR fodbold OR håndbold)',
    "fi": '(urheilu OR live OR suora OR jääkiekko OR hiihto)',
    "pl": '(sport OR transmisja OR live OR mecz)',
    "ro": '(sport OR live OR transmisie OR fotbal)',
    "cs": '(sport OR živě OR přenos OR hokej OR fotbal)',
    "sk": '(šport OR live OR prenos OR hokej OR futbal)',
    "hu": '(sport OR élő OR közvetítés OR foci)',
    "bg": '(sport OR live OR пряко)',
    "tr": '(spor OR canlı OR maç OR yayın)',
    "uk": '(спорт OR трансляція OR live OR футбол)',
    "lv": '(sports OR tiešraide OR live)',
    "lt": '(sportas OR tiesiogiai OR live)',
    "en-GB": '(sport OR live OR free OR watch OR football OR rugby OR cricket OR snooker OR tennis)',
    "en-IE": '(sport OR live OR free OR gaa OR rugby OR football)',
    "en-ZA": '(sport OR live OR free OR rugby OR soccer OR cricket)',
    "en-AU": '(sport OR live OR free OR watch OR cricket OR afl OR nrl OR tennis)',
    "en-NZ": '(sport OR live OR free OR rugby OR cricket)',
    "en-CA": '(sport OR live OR free OR hockey OR soccer OR cbc)',
    "en-US": '(sport OR live OR free OR stream OR broadcast OR football OR soccer)',
}

_GENERIC_SKIP = {
    "live", "free", "sport", "sports", "hd", "tv", "plus", "direct", "streaming", "channel", "open",
    "news", "play", "player", "youtube", "red button", "iplayer", "freely", "joyn", "awaan", "adtv",
}
_SHORT_OK = {"m6", "w9", "e4", "l1", "s4c", "tf1", "la1", "la2", "dr1", "dr2", "svt", "nrk", "yle", "rtp", "rai", "tv8", "df1", "ard", "zdf", "rtl", "itv", "bbc", "srf", "rsi", "rts", "tmc", "tbc", "kbc", "zbc", "nos", "vrt", "vtm", "ert", "etv", "lnk", "sbs", "stv", "cbc"}


def _clean_ch_term(name):
    t = re.sub(r"\s*\([^)]*\)", "", str(name or "")).strip()
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _valid_term(term):
    low = ascii_fold(term).replace(" ", "")
    if not low or low in _GENERIC_SKIP:
        return False
    if len(low) >= 4:
        return True
    return low in _SHORT_OK


def _load_yaml_free_config(path="config/channels.yaml"):
    if yaml is None or not os.path.exists(path):
        return [], []
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    blocked_countries = set(cfg.get("blocked_countries") or [])
    grouped = defaultdict(list)
    matchers = []

    for country, info in (cfg.get("countries") or {}).items():
        if country in blocked_countries or not isinstance(info, dict):
            continue
        if info.get("enabled") is False:
            continue
        for ch_name, meta in (info.get("channels") or {}).items():
            if not isinstance(meta, dict) or meta.get("tier") != "free":
                continue
            if "dazn app gratis" in ch_name.lower():
                continue
            eff_country = meta.get("country_override") or country
            if eff_country in blocked_countries:
                continue
            cat, hl, gl, ceid = _COUNTRY_META.get(eff_country, (f"🌍 {eff_country} Free", "en-US", "US", "US:en"))
            sport_only = bool(meta.get("sport_only"))
            term = _clean_ch_term(ch_name)
            if _valid_term(term):
                grouped[(cat, hl, gl, ceid)].append((0 if sport_only else 1, term, ch_name))

            terms_m = [term] + [str(a).strip() for a in (meta.get("aliases") or [])]
            pats = []
            for tm in terms_m:
                tc = _clean_ch_term(tm)
                tf = ascii_fold(tc)
                if len(tf) >= 4 and tf not in _GENERIC_SKIP:
                    pats.append(re.escape(tf))
                elif tf in _SHORT_OK:
                    pats.append(re.escape(tf))
            if pats:
                matchers.append((cat, ch_name, re.compile(r"\b(?:" + "|".join(dict.fromkeys(pats)) + r")\b", re.I)))

    # Genera query brevi (max 5-6 canali per query, sport_only prima!)
    gn_queries = []
    priority_prefixes = ("🇮🇹", "🇪🇺", "🇨🇭", "🇩🇪", "🇦🇹", "🇫🇷", "🇬🇧", "🇪🇸", "🇵🇹", "🇬🇷", "🇳🇱", "🇧🇪", "🇱🇺", "🇸🇪", "🇳🇴", "🇩🇰", "🇫🇮", "🇵🇱", "🇷🇴", "🇨🇿", "🇺🇦", "🌙", "🇺🇸", "🇨🇦", "🇦🇺", "🇳🇿")
    sorted_groups = sorted(
        grouped.items(),
        key=lambda kv: (0 if kv[0][0].startswith(priority_prefixes) else 1, kv[0][0]),
    )
    for (cat, hl, gl, ceid), items in sorted_groups:
        items.sort(key=lambda x: x[0])
        seen_t, terms = set(), []
        for _, tm, _ in items:
            k = ascii_fold(tm)
            if k not in seen_t:
                seen_t.add(k)
                terms.append(tm)
        max_chunks = 4 if cat.startswith(("🇮🇹", "🇬🇧", "🇩🇪", "🇫🇷", "🇪🇸", "🌙", "🇺🇸", "🇨🇦", "🇦🇺")) else 2
        kw = _LANG_KW.get(hl, _LANG_KW["en-US"])
        for i in range(0, min(len(terms), max_chunks * 5), 5):
            chunk = terms[i:i + 5]
            or_part = " OR ".join(f'"{t}"' if " " in t else t for t in chunk)
            q = f"({or_part}) {kw} when:14d"
            url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl={hl}&gl={gl}&ceid={ceid}"
            gn_queries.append((cat, url, cat))
            if len(gn_queries) >= 55:
                return gn_queries, matchers

    return gn_queries, matchers


def _match_yaml_channels(text_fold, cat, matchers):
    same_cat, other_cat = [], []
    seen = set()
    for m_cat, ch_name, rx in matchers:
        if ch_name in seen:
            continue
        if rx.search(text_fold):
            seen.add(ch_name)
            if m_cat == cat:
                same_cat.append(ch_name)
            else:
                other_cat.append(ch_name)
    return (same_cat + other_cat)[:4]


def _build_sport_gratis_guides():
    now = now_roma()
    print("🆓 Aggiorno Sport Gratis dai canali free in config/channels.yaml...")

    direct_rss = [
        ("🇮🇹 Italia Free TV", "https://www.simonesalvador.it/feed/", "TV in chiaro Italia"),
        ("🇫🇷 Francia Free TV", "https://www.mediasportif.fr/feed/", "TV in chiaro Francia"),
    ]
    gn_queries, matchers = _load_yaml_free_config("config/channels.yaml")
    print(f"   → {len(gn_queries)} query generate da {len(matchers)} canali free nel YAML")

    all_calls = [(cat, u, ch, False) for cat, u, ch in direct_rss] + [(cat, u, ch, True) for cat, u, ch in gn_queries]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=12)
    futs = {ex.submit(http_text, u, None, 10, not is_gn): (cat, ch, is_gn) for cat, u, ch, is_gn in all_calls}
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        cat, ch, is_gn = futs[fut]
        try:
            for it in extract_rss_items(fut.result()):
                it["_cat"] = cat
                it["_ch_hint"] = ch
                it["_is_gn"] = is_gn
                raw_items.append(it)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    cutoff_dt, future_limit = now - timedelta(days=21), now + timedelta(days=1)
    candidates = []
    for it in raw_items:
        raw_t, desc, url = it["title"], it["desc"], it["url"]
        if not raw_t or not url:
            continue
        title, tail = strip_outlet_suffix(raw_t, is_gn=it.get("_is_gn", True))
        src_lbl = html_lib.unescape(it.get("source", "") or tail or it["_cat"]).strip().rstrip("-–—|• ")
        if src_lbl.startswith("http"):
            src_lbl = it["_cat"]
        dt = parse_pubdate(it.get("pub"))
        if dt is None or dt < cutoff_dt or dt > future_limit:
            continue
        desc_c = clean_desc(desc, title, src_lbl, max_len=340)
        full = f"{title} {desc_c}".strip()
        if _GUIDE_BLOCK_RE.search(f"{full} {url} {src_lbl}"):
            continue

        matched = _match_yaml_channels(ascii_fold(f"{full} {src_lbl}"), it["_cat"], matchers)
        if not it.get("_is_gn") and it["_cat"] == "🇮🇹 Italia Free TV":
            if not (matched or _IT_GUIDE_RE.search(title)):
                continue
        elif not (matched or _REAL_SPORT_GUIDE_RE.search(full)):
            continue

        lang = detect_lang(title, url=url, source=src_lbl)
        score = (0 if it.get("_is_gn") else 80) + (40 if matched else 0) + (20 if len(desc_c) >= 50 else 0) + (10 if lang == "it" else 0)
        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_c,
            "url": url,
            "fonte": src_lbl,
            "categoria": it["_cat"],
            "canali": matched if matched else [it["_ch_hint"]],
            "italia": it["_cat"].startswith("🇮🇹") or is_italia_news(title, strict=True),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "lingua": lang.upper() if lang in ("it", "en", "fr", "es", "de", "pt") else "EST",
            "_score": score,
        })

    candidates.sort(key=lambda x: (x["_score"], x["ts"]), reverse=True)
    pre, seen_u = [], set()
    for c in candidates:
        if c["url"] in seen_u:
            continue
        seen_u.add(c["url"])
        pre.append(c)
        if len(pre) >= 260:
            break

    deduped = dedup_translated(pre, sim_thr=0.50, window_days=4)

    for path in (asia_free.OUTPUT_FILE, youtube_free.OUTPUT_FILE, fast_americas.OUTPUT_FILE):
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                for it in (json.load(f).get("notizie") or []):
                    t_chk = f"{it.get('titolo', '')} {it.get('titolo_orig', '')} {it.get('fonte', '')} {it.get('url', '')}"
                    if _GUIDE_BLOCK_RE.search(t_chk):
                        continue
                    if it.get("url") and it["url"] not in seen_u:
                        seen_u.add(it["url"])
                        deduped.append(it)
        except Exception:
            pass

    caps_default = 12
    caps_map = {
        "🇮🇹 Italia Free TV": 20, "🇪🇺 Europa Free": 14, "🇩🇪 Germania Free TV": 14,
        "🇫🇷 Francia Free TV": 14, "🇪🇸 Spagna Free TV": 14, "🇬🇧 UK & IE Free TV": 16,
        "🌙 MENA & Africa Free": 16, "🇺🇸 USA & CA FAST Free": 16, "🇦🇺 Oceania Free TV": 12,
    }
    by_cat = defaultdict(list)
    for it in deduped:
        by_cat[it.get("categoria") or "Altro"].append(it)

    picked = []
    for cat, items in by_cat.items():
        items.sort(key=lambda x: x.get("ts", 0), reverse=True)
        picked.extend(items[: caps_map.get(cat, caps_default)])

    picked = [{k: v for k, v in it.items() if not k.startswith("_")} for it in picked]
    picked.sort(key=lambda x: x.get("ts", 0), reverse=True)
    results = picked[:180]

    enrich_missing_summaries(results, max_fetch=35, transl_cache=None)
    write_json_atomic("sport_gratis.json", {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results})
    print(f"🆓 Aggiornato sport_gratis.json: {len(results)} news sui canali YAML")


def main():
    t0 = time.monotonic()
    jobs = [
        ("diritti_tv", diritti_tv.aggiorna),
        ("dazn_abema", dazn_abema.aggiorna),
        ("asia_free", asia_free.aggiorna),
        ("youtube_free", youtube_free.aggiorna),
        ("fast_americas", fast_americas.aggiorna),
        ("sport_gratis_guides", _build_sport_gratis_guides),
        ("notizie_sport", notizie_sport.aggiorna),
        ("calciomercato", calciomercato.aggiorna),
        ("sport_usa", sport_usa.aggiorna),
        ("fantasy_usa", fantasy_usa.aggiorna),
    ]
    failed = []
    for name, fn in jobs:
        try:
            fn()
        except Exception as exc:
            failed.append(f"{name}: {type(exc).__name__}: {exc}")
            print(f"⚠️ Errore nel modulo {name}: {type(exc).__name__}: {exc}")
    elapsed = time.monotonic() - t0
    if failed:
        print(f"⚠️ Sezioni extra completate con errori in {elapsed:.1f}s -> {', '.join(failed)}")
        sys.exit(1)
    print(f"✅ Sezioni extra completate in {elapsed:.1f}s")


if __name__ == "__main__":
    main()
