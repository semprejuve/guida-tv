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
    NOT_FREE_TV_RE,
    clean_desc,
    dedup_translated,
    detect_lang,
    enrich_missing_summaries,
    extract_rss_items,
    http_text,
    is_italia_news,
    load_transl_cache,
    now_roma,
    parse_pubdate,
    save_transl_cache,
    should_translate,
    strip_outlet_suffix,
    translate_text,
    write_json_atomic,
)

_FR_FTA_RE = re.compile(r"\b(?:en\s+clair|gratuit\w*|quelle\s+cha[îi]ne|france\s*[2-5]|france\.tv|l['’][eé]quipe|w9\b|m6\b|tf1\b|tmc\b|arte\b)\b", re.I)
_IT_GUIDE_RE = re.compile(r"\b(?:sport\s+in\s+tv|in\s+chiaro|su\s+che\s+canale|dove\s+vedere|orari\s+e\s+programma|streaming|palinsesto)\b", re.I)
_IT_FTA_RE = re.compile(r"\b(?:rai\s*(?:1|2|3|sport|play)|raiplay|canale\s*5|italia\s*1|mediaset\s+infinity|tv8\b|cielo\b|nove\b|dmax\b|supertennis|sportitalia|in\s+chiaro|gratis)\b", re.I)
_GUIDE_BLOCK_RE = re.compile(
    r"(?:『|𝐋𝐈𝐕𝐄|𝐍𝐎𝐖|\b(?:helene\s+fischer|vaiana|moana|frozen|miss\s+marple|tatort|heute-?show|tagesschau|schlager|krimi|"
    r"movie|movies|film|series?|cinema|konser|concert|bts\b|free-?scoring|without\s+cable|senza\s+cavo|"
    r"killed|injured|uccis[eioa]|ferit[eioa]|lightning|fulmine|probemonat|prezzi|come\s+risparmiare|ascolti|auditel|"
    r"jogos\s+de\s+hoje|jogos\s+hoje|partidas\s+de\s+hoje|programa[cç][aã]o\s+esportiva|"
    r"steam\b|videogioch\w*|video\s+game|juegos?\s+gratis|pc\s+gamer|ps5|xbox|nintendo|epic\s+games|"
    r"steady\b|awful\s*announcing|front\s*office\s*sports|sports\s*media\s*watch|"
    r"tom['’]s\s+guide|modo\s+subdolo|sneaky\s+way|\bvpn\b|"
    r"most\s+bet\s+on|wagers?|scommess[ea]|politicians?|ex\s+nigerian|scandals?,\s*shocks?|tragedies|"
    r"tempio\s+dello\s+sport|mercato\b|201[0-9])\b|"
    + NOT_FREE_TV_RE.pattern + ")",
    re.I,
)
_REAL_SPORT_GUIDE_RE = re.compile(
    r"(?:\b(?:sport|calcio|football|soccer|futebol|f[úu]tbol|basket|baloncesto|volley|pallavolo|rugby|tennis|sci|"
    r"biathlon|ciclismo|cycling|atletica|athletics|nuoto|swimming|pallanuoto|pallamano|handball|hockey|f1|formula\s*1|motogp|darts|"
    r"snooker|cricket|boxing|boxe|ufc|golf|nfl|nba|nhl|mlb|nwsl|serie\s*[ab]|bundesliga|premier\s+league|laliga|"
    r"ligue\s*1|champions|europa\s+league|conference|coppa\s+italia|tour\s+de\s+ski|boclassic|quattro\s+trampolini|"
    r"4\s+trampolini|six\s+nations|sei\s+nazioni|top\s*14|urc|superlega|lba|eurovision\s+sport|fifa\+)\b|"
    r"αθλητ|ποδόσφαιρο|μπάσκετ|βόλεϊ|τένις|σκι|ποδηλασία|χάντμπολ)",
    re.I,
)


def _build_sport_gratis_guides():
    now = now_roma()
    transl_cache = load_transl_cache()
    print("🆓 Aggiorno Sport Gratis (ripulito da Steam/Steady/2017/mercato/VPN)...")

    direct_rss = [
        ("🇮🇹 Italia Free TV", "https://www.simonesalvador.it/feed/", "TV in chiaro Italia"),
        ("🇫🇷 Francia Free TV", "https://www.mediasportif.fr/feed/", "TV in chiaro Francia"),
    ]
    gn_queries = [
        ("🇮🇹 Italia Free TV", "https://news.google.com/rss/search?q=" + quote_plus('site:oasport.it ("su che canale vedere" OR "dove vedere" OR "sport in tv oggi") (Rai OR RaiPlay OR TV8 OR Cielo OR Nove OR DMAX OR SuperTennis OR Sportitalia OR Mediaset OR "in chiaro") -2017 -2018 -2019 when:7d') + "&hl=it&gl=IT&ceid=IT:it", "TV in chiaro Italia"),
        ("🇪🇺 Eurovision Sport", "https://news.google.com/rss/search?q=" + quote_plus('"Eurovision Sport" (free OR live OR stream OR biathlon OR ski OR swimming OR athletics OR cycling OR rowing OR gymnastics) when:25d') + "&hl=en-GB&gl=GB&ceid=GB:en", "Eurovision Sport"),
        ("🇩🇪 Germania / AT / CH Free", "https://news.google.com/rss/search?q=" + quote_plus('("Das Erste" OR ZDF OR ARD OR DF1 OR "ProSieben MAXX" OR "RTL Nitro" OR Sport1 OR ORF OR ServusTV OR SRF OR "RSI La 2" OR "RTS 2") ("Free-TV" OR "im Free-TV" OR kostenlos OR "live im TV") (Bundesliga OR NFL OR Handball OR Ski OR Biathlon OR Darts OR Tennis OR Fußball OR Eishockey OR Sport) -Vaiana -Frozen -Fischer -Probemonat when:12d') + "&hl=de&gl=DE&ceid=DE:de", "Free-TV DACH"),
        ("🇫🇷 Francia Free TV", "https://news.google.com/rss/search?q=" + quote_plus('("France 2" OR "France 3" OR "France 4" OR "France.tv" OR "L\'Équipe" OR W9 OR M6 OR TF1 OR TMC) ("en clair" OR gratuit OR "quelle chaîne") (football OR rugby OR handball OR basket OR ski OR biathlon OR cyclisme OR tennis OR sport) when:12d') + "&hl=fr&gl=FR&ceid=FR:fr", "TV in chiaro Francia"),
        ("🇪🇸 Spagna Free TV", "https://news.google.com/rss/search?q=" + quote_plus('(Teledeporte OR "RTVE Play" OR "La 1" OR "La 2" OR "GOL PLAY" OR Esport3 OR Cuatro OR "Be Mad") ("dónde ver" OR "en abierto" OR gratis OR directo) (fútbol OR baloncesto OR tenis OR ciclismo OR balonmano OR motor OR deportes) -Steam -videojuego when:12d') + "&hl=es&gl=ES&ceid=ES:es", "TV in chiaro Spagna"),
        ("🇵🇹 Portogallo Free TV", "https://news.google.com/rss/search?q=" + quote_plus('("RTP 1" OR "RTP 2" OR "RTP Play" OR "RTP Desporto" OR "Canal 11") ("em direto" OR "em aberto" OR "onde ver" OR grátis) (futebol OR andebol OR basquetebol OR ciclismo OR desporto) when:14d') + "&hl=pt-PT&gl=PT&ceid=PT:pt-150", "TV in chiaro Portogallo"),
        ("🇬🇷 Grecia Free TV", "https://news.google.com/rss/search?q=" + quote_plus('(ERTFLIX OR "ERT Sports" OR "ERT 2" OR ΕΡΤ OR ΕΡΤFLIX) (ζωντανά OR μετάδοση OR live OR δωρεάν OR free) (ποδόσφαιρο OR μπάσκετ OR βόλεϊ OR τένις OR σπορ OR sports) when:14d') + "&hl=el&gl=GR&ceid=GR:el", "TV in chiaro Grecia"),
        ("🇳🇱🇧🇪 Benelux Free TV", "https://news.google.com/rss/search?q=" + quote_plus('("NPO 1" OR "NPO 2" OR NOS OR "Ziggo Sport Free" OR "VRT" OR Sporza OR Tipik OR Auvio) (live OR gratis OR "waar te zien" OR "en clair" OR vrij) (voetbal OR wielrennen OR ski OR tennis OR schaatsen OR sport OR football) when:14d') + "&hl=nl&gl=NL&ceid=NL:nl", "TV in chiaro Benelux"),
        ("🇬🇧🇮🇪 UK / Irlanda Free", "https://news.google.com/rss/search?q=" + quote_plus('("BBC One" OR "BBC Two" OR "BBC iPlayer" OR ITV1 OR ITV4 OR "Channel 4" OR "Channel 5" OR S4C OR "RTÉ2" OR TG4) ("how to watch" OR "free to air" OR "free-to-air" OR "TV channel") (football OR rugby OR tennis OR snooker OR cycling OR F1 OR athletics OR darts OR cricket OR NFL OR boxing) -"free bets" -VPN when:12d') + "&hl=en-GB&gl=GB&ceid=GB:en", "Free-to-air UK/IE"),
        ("🇸🇪🇳🇴🇩🇰 Nordici Free", "https://news.google.com/rss/search?q=" + quote_plus('(SVT OR "SVT Play" OR NRK OR "NRK TV" OR "DR 1" OR "DR 2" OR "Yle TV2" OR "Yle Areena" OR RÚV) (live OR gratis OR sänds OR sendes OR suora) (skidor OR skidskytte OR ski OR biathlon OR fotboll OR football OR hockey OR handboll OR sport) when:14d') + "&hl=sv&gl=SE&ceid=SE:sv", "TV in chiaro Nordici"),
        ("🇵🇱🇷🇴🇨🇿 Est Europa Free", "https://news.google.com/rss/search?q=" + quote_plus('("TVP Sport" OR "Digi Sport" OR "TVR Sport" OR "M4 Sport" OR "ČT sport" OR "STVR" OR "JOJ Šport" OR "TRT Spor") (transmisja OR "gdzie oglądać" OR live OR gratis OR "canlı" OR "live stream") -site:steady.page when:14d') + "&hl=en-US&gl=US&ceid=US:en", "TV in chiaro Est Europa"),
        ("🌙 MENA & Africa Free", "https://news.google.com/rss/search?q=" + quote_plus('(Thmanyah OR Alkass OR "Abu Dhabi Sports" OR "Dubai Sports" OR "ON Sport" OR "SABC Sport" OR SportyTV) (free OR live OR broadcast OR rights OR stream OR football OR "Serie A" OR rugby) -politicians -wagers when:21d') + "&hl=en-US&gl=US&ceid=US:en", "MENA / Africa Free"),
        ("🇺🇸🇨🇦 USA & CA FAST Free", "https://news.google.com/rss/search?q=" + quote_plus('(Tubi OR "Pluto TV" OR "Roku Sports" OR "CBS Sports Golazo" OR "Destination Calcio" OR "FIFA+" OR "NWSL+" OR "CBC Gem" OR "Fubo Sports") (free OR live OR stream OR broadcast OR sports OR soccer OR "Serie B" OR NFL OR NHL) -site:awfulannouncing.com when:21d') + "&hl=en-US&gl=US&ceid=US:en", "FAST USA / Canada"),
        ("🇦🇺🇳🇿 Oceania Free", "https://news.google.com/rss/search?q=" + quote_plus('("7mate" OR "7plus" OR "Channel 7" OR "9Now" OR "Channel 9" OR SBS OR "TVNZ+" OR "TVNZ Duke") ("how to watch" OR "free to air" OR "free-to-air" OR "live stream" OR free) (cricket OR rugby OR football OR soccer OR tennis OR basketball OR athletics) -"free bets" -VPN -"sneaky way" when:21d') + "&hl=en-AU&gl=AU&ceid=AU:en", "Free-to-air Oceania"),
    ]

    all_calls = [(cat, u, ch, False) for cat, u, ch in direct_rss] + [(cat, u, ch, True) for cat, u, ch in gn_queries]
    raw_items = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(http_text, u, None, 10, not is_gn): (cat, ch, is_gn) for cat, u, ch, is_gn in all_calls}
    done, _ = concurrent.futures.wait(futs, timeout=40)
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
        # Filtro stretto per OA Sport in Italia Free TV (solo vere guide in chiaro, non interviste/archivio!)
        if "oa sport" in src_lbl.lower() and not _IT_GUIDE_RE.search(title):
            continue
        if not it.get("_is_gn") and it["_cat"] == "🇮🇹 Italia Free TV":
            if not (_IT_GUIDE_RE.search(title) and _IT_FTA_RE.search(full)):
                continue
        elif not it.get("_is_gn") and it["_cat"] == "🇫🇷 Francia Free TV":
            if not (_FR_FTA_RE.search(full) and not re.search(r"\b(?:mercato|nantes|sans\s+victoire)\b", full, re.I)):
                continue
        elif not _REAL_SPORT_GUIDE_RE.search(full):
            continue

        lang = detect_lang(title, url=url, source=src_lbl)
        is_eu_priority = it["_cat"].startswith(("🇮🇹", "🇪🇺", "🇩🇪", "🇫🇷", "🇪🇸", "🇵🇹", "🇬🇷"))
        score = (0 if it.get("_is_gn") else 80) + (20 if is_eu_priority else 0) + (20 if len(desc_c) >= 50 else 0) + (10 if lang == "it" else 0)
        candidates.append({
            "titolo": title,
            "titolo_orig": "",
            "riassunto": desc_c,
            "url": url,
            "fonte": src_lbl,
            "categoria": it["_cat"],
            "canali": [it["_ch_hint"]],
            "italia": it["_cat"].startswith("🇮🇹") or is_italia_news(title, strict=True),
            "data_str": dt.strftime("%d/%m/%Y"),
            "ora_str": dt.strftime("%H:%M"),
            "ts": int(dt.timestamp()),
            "lingua": "IT" if lang == "it" else ("EN" if lang == "en" else "Tradotta IT"),
            "_score": score,
            "_is_it_orig": (lang == "it"),
            "_is_gn": it.get("_is_gn", False),
            "_lang": lang,
        })

    candidates.sort(key=lambda x: (0 if x["_is_gn"] else 1, 1 if len(x["riassunto"]) >= 50 else 0, x["_score"], x["ts"]), reverse=True)
    pre, seen_u = [], set()
    for c in candidates:
        if c["url"] in seen_u:
            continue
        seen_u.add(c["url"])
        pre.append(c)
        if len(pre) >= 130:
            break

    def _tr(item):
        if not item.get("_is_it_orig"):
            orig_t = item["titolo"]
            tr_t = translate_text(orig_t, transl_cache, url=item["url"], source=item["fonte"])
            if tr_t != orig_t:
                item["titolo_orig"] = orig_t
                item["titolo"] = tr_t
                item["lingua"] = "Tradotta IT"
            else:
                item["lingua"] = "EN" if item["_lang"] == "en" else "IT"
        if item["riassunto"] and should_translate(item["riassunto"], url=item["url"], source=item["fonte"]):
            item["riassunto"] = translate_text(item["riassunto"], transl_cache, url=item["url"], source=item["fonte"])
        return item

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as tex:
        translated = list(tex.map(_tr, pre))

    deduped = dedup_translated(translated, sim_thr=0.45, window_days=4)

    for path in (asia_free.OUTPUT_FILE, youtube_free.OUTPUT_FILE, fast_americas.OUTPUT_FILE):
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                for it in (json.load(f).get("notizie") or []):
                    t_chk = f"{it.get('titolo', '')} {it.get('titolo_orig', '')} {it.get('fonte', '')}"
                    if _GUIDE_BLOCK_RE.search(t_chk):
                        continue
                    if "gf esporte" in (it.get("fonte") or "").lower():
                        continue
                    if it.get("url") and it["url"] not in seen_u:
                        seen_u.add(it["url"])
                        deduped.append(it)
        except Exception:
            pass

    caps_default = 6
    caps_map = {
        "🇮🇹 Italia Free TV": 10,
        "🇪🇺 Eurovision Sport": 8,
        "🇩🇪 Germania / AT / CH Free": 8,
        "🇫🇷 Francia Free TV": 8,
        "🇪🇸 Spagna Free TV": 8,
        "🇵🇹 Portogallo Free TV": 6,
        "🇬🇷 Grecia Free TV": 6,
        "🇳🇱🇧🇪 Benelux Free TV": 6,
        "🇬🇧🇮🇪 UK / Irlanda Free": 8,
        "🇸🇪🇳🇴🇩🇰 Nordici Free": 6,
        "🇵🇱🇷🇴🇨🇿 Est Europa Free": 6,
        "🌙 MENA & Africa Free": 8,
        "🇺🇸🇨🇦 USA & CA FAST Free": 8,
        "🇦🇺🇳🇿 Oceania Free": 6,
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
    results = picked[:130]

    enrich_missing_summaries(results, max_fetch=45, transl_cache=transl_cache)
    save_transl_cache(transl_cache)
    write_json_atomic(
        "sport_gratis.json",
        {"aggiornato": now.strftime("%d/%m/%Y %H:%M"), "totale": len(results), "notizie": results},
    )
    print(f"🆓 Aggiornato sport_gratis.json: {len(results)} news pulite")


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
