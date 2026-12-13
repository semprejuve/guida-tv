import concurrent.futures
import email.utils
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import quote_plus, urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from dati_tv import PAESI_TV, carica_stato_canali, http_get

try:
    import biathlonresults
except ImportError:
    biathlonresults = None

TZ_ROMA = ZoneInfo("Europe/Rome")
NOW = datetime.now(TZ_ROMA)
TODAY_STR = NOW.strftime("%Y-%m-%d")
OLIMPICI_START_DATE = "2026-12-12"
SEAS_START_YR = NOW.year if NOW.month >= 8 else NOW.year - 1
SEAS_END_YR = SEAS_START_YR + 1

OUTPUT_DIRITTI = "diritti_tv.json"
OUTPUT_OLIMPICI = "sport_olimpici.json"
OLIMPICI_STORICO_FILE = "olimpici_storico.json"
CACHE_TRANSL_FILE = "cache_traduzioni.json"

MONTHS_EN_IT = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
    "gennaio": 1, "gen": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5,
    "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "set": 9,
    "ottobre": 10, "ott": 10, "novembre": 11, "dicembre": 12, "dic": 12,
}

WIKI_OLY_HEADERS = {
    "User-Agent": "GuidaTVSportivaBot/1.0 (https://github.com/semprejuve/guida-tv)",
    "Accept-Language": "en-US,en;q=0.9",
}


def _http_text(url, headers=None, timeout=14, impersonate=False):
    try:
        r = http_get(url, headers=headers, timeout=timeout, impersonate=impersonate)
        if r is not None and getattr(r, "status_code", 0) == 200:
            return r.text or ""
    except Exception:
        pass
    return ""


def _load_transl_cache():
    if os.path.exists(CACHE_TRANSL_FILE):
        try:
            with open(CACHE_TRANSL_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, dict):
                    return d
        except Exception:
            pass
    return {}


def _save_transl_cache(cache):
    try:
        if len(cache) > 5000:
            cache = dict(list(cache.items())[-3500:])
        with open(CACHE_TRANSL_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _looks_italian(text):
    low = f" {text.lower()} "
    it_hits = sum(1 for w in (" il ", " la ", " lo ", " gli ", " le ", " della ", " delle ", " per ", " con ", " su ", " in diretta ", " diritti ", " rinnova ", " acquisisce ", " esclusiva ", " fino al ", " campionato ", " stagione ", " trasmetter", " accordo ") if w in low)
    foreign_hits = sum(1 for w in (" the ", " with ", " and ", " rights ", " deal ", " broadcast ", " secures ", " acquires ", " extends ", " pulls out ", " walks away ", " derechos ", " droits ", " rechte ", " sichert ", " für ", " ausstieg ", " verlängert ", " zurück ") if w in low)
    return it_hits >= 2 and foreign_hits == 0


def _translate_rights_text(text, cache):
    txt = re.sub(r"\s+", " ", (text or "")).strip()
    if not txt or _looks_italian(txt):
        return txt
    if txt in cache:
        return cache[txt]
    raw = _http_text(f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=it&dt=t&q={quote_plus(txt[:700])}", timeout=8, impersonate=False)
    if raw:
        try:
            arr = json.loads(raw)
            if isinstance(arr, list) and arr and isinstance(arr[0], list):
                tr = re.sub(r"\s+", " ", "".join(seg[0] for seg in arr[0] if isinstance(seg, list) and seg and seg[0])).strip()
                if tr:
                    cache[txt] = tr
                    return tr
        except Exception:
            pass
    return txt


def _clean_html(txt):
    if not txt:
        return ""
    out = re.sub(r"\s+", " ", BeautifulSoup(txt, "html.parser").get_text(" ", strip=True)).strip()
    return re.sub(r"\s+([,.;:!?])", r"\1", out)


def _parse_pubdate(s):
    if not s:
        return None
    s = s.strip()
    try:
        dt = email.utils.parsedate_to_datetime(s)
        return (dt if dt.tzinfo else dt.replace(tzinfo=TZ_ROMA)).astimezone(TZ_ROMA)
    except Exception:
        pass
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2}))?", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 12), int(m.group(5) or 0), tzinfo=TZ_ROMA)
        except Exception:
            pass
    m_de = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m_de:
        try:
            return datetime(int(m_de.group(3)), int(m_de.group(2)), int(m_de.group(1)), 12, 0, tzinfo=TZ_ROMA)
        except Exception:
            pass
    return None


def _extract_rss_items(xml_text):
    items = []
    if not xml_text or "<" not in xml_text:
        return items
    try:
        root = ET.fromstring(xml_text.strip().encode("utf-8", errors="ignore"))
    except Exception:
        return items
    loc = lambda el: el.tag.split("}", 1)[-1].lower() if isinstance(el.tag, str) else ""
    if loc(root) == "feed":
        for entry in root.iter():
            if loc(entry) != "entry": continue
            title = desc = link = pub = ""
            for ch in entry:
                t = loc(ch)
                if t == "title" and ch.text: title = _clean_html(ch.text)
                elif t in ("summary", "content") and ch.text and not desc: desc = _clean_html(ch.text)
                elif t == "link" and (ch.attrib.get("href") or ch.text) and (not link or ch.attrib.get("rel", "alternate") == "alternate"): link = (ch.attrib.get("href") or ch.text or "").strip()
                elif t in ("published", "updated") and ch.text and not pub: pub = ch.text.strip()
            if title and link: items.append({"title": title, "desc": desc, "url": link, "pub": pub, "source": ""})
    else:
        for it in root.iter():
            if loc(it) != "item": continue
            title = desc = link = pub = source = ""
            for ch in it:
                t = loc(ch)
                if t == "title" and ch.text: title = _clean_html(ch.text)
                elif t in ("description", "encoded") and ch.text and not desc: desc = _clean_html(ch.text)
                elif t == "link" and ch.text and not link: link = ch.text.strip()
                elif t in ("pubdate", "date", "published") and ch.text and not pub: pub = ch.text.strip()
                elif t == "source" and ch.text: source = _clean_html(ch.text)
            if title and link: items.append({"title": title, "desc": desc, "url": link, "pub": pub, "source": source})
    return items


# ==============================================================================
# 1. DIRITTI TV
# ==============================================================================
def _build_guide_channel_patterns():
    patterns = [
        ("DAZN", r"\bdazn\b"), ("Sky Sport", r"\bsky\s*(?:sport|sports|calcio|f1|motogp|tennis|arena|deutschland|italia|uk)?\b"),
        ("NOW", r"\bnow\s*tv\b|\bsu\s+now\b"), ("Rai Sport", r"\brai(?:\s*sport|\s*1|\s*2|\s*3|\s*play)?\b"),
        ("Mediaset", r"\bmediaset(?:\s*infinity)?\b|\bcanale\s*5\b|\bitali[ae]?\s*1\b"), ("TV8", r"\btv8\b"),
        ("Discovery+", r"\bdiscovery\s*\+|\bdiscovery\s+plus\b|\bwbd\b|\bwarner\s+bros\.?\s*discovery\b"),
        ("Eurosport", r"\beurosport\b"), ("HBO Max", r"\bhbo\s*max\b"), ("Prime Video", r"\b(?:amazon\s+)?prime\s+video\b"),
        ("Disney+", r"\bdisney\s*\+|\bdisney\s+plus\b"), ("Sportitalia", r"\bsportitalia\b"), ("SuperTennis", r"\bsupertennis\b"),
        ("LBA TV", r"\blba\s*tv\b"), ("Como TV", r"\bcomo\s*tv\b"), ("PallamanoTV", r"\bpallamano\s*tv\b"),
        ("Fencing TV", r"\bfencing\s*tv\b"), ("Eurovision Sport", r"\beurovision\s*sport\b"),
        ("Sportdigital", r"\bsportdigital(?:\s*(?:fussball|fußball|1\+|2|edge))?\b"),
        ("RTL", r"\brtl(?:\s*(?:deutschland|nitro|up|\+|television))?\b"), ("MagentaSport", r"\bmagentasport\b|\bmagenta\s+sport\b"),
        ("Dyn", r"\bdyn(?:\s+sport|\s+media)?\b"), ("DF1", r"\bdf1\b"), ("Sport1", r"\bsport\s*1\b"),
        ("ProSieben", r"\bprosieben(?:\s*maxx)?\b"), ("SAT.1", r"\bsat\.?\s*1\b"), ("ARD / ZDF", r"\bard\b|\bzdf\b|\bdas\s+erste\b"),
        ("ORF", r"\borf(?:\s*1|\s*sport)?\b"), ("ServusTV", r"\bservus\s*tv\b"), ("SRG / RSI / SRF / RTS", r"\b(?:srg|srf|rsi|rts)\b"),
        ("ESPN", r"\bespn(?:\+| plus| deportes)?\b"), ("FOX Sports", r"\bfox\s+sports?\b"), ("TNT Sports", r"\btnt\s+sports?\b"),
        ("BBC", r"\bbbc(?:\s+sport|\s+one|\s+two|\s+iplayer)?\b"), ("ITV", r"\bitv(?:\s*1|\s*4|\s*x|\s+sport)?\b"),
        ("Canal+", r"\bcanal\s*\+|\bcanal\s+plus\b"), ("beIN Sports", r"\bbein\s*sports?\b"), ("L'Équipe", r"\bl['’]?[eé]quipe\b"),
        ("Movistar+", r"\bmovistar(?:\s*\+|\s+plus)?\b"), ("RTVE / Teledeporte", r"\brtve\b|\btve\b|\bteledeporte\b"),
        ("Digi Sport", r"\bdigi\s*sport\b"), ("Prima Sport", r"\bprima\s*sport\b"), ("Arena Sport", r"\barena\s*sport\b"),
        ("TVP Sport", r"\btvp(?:\s*sport)?\b"), ("ČT sport", r"\b(?:čt|ct)\s*sport\b"), ("ERT", r"\bert(?:\s*flix|\s*[123])?\b"),
        ("TRT Spor", r"\btrt(?:\s*spor|\s*[13])?\b"), ("Globo / GE TV", r"\b(?:tv\s+)?globo\b|\bge\s*tv\b"),
        ("CazéTV", r"\bcaz[eé]\s*tv\b"), ("Xsports", r"\bxsports\b"), ("FIFA+", r"\bfifa\s*\+|\bfifa\s+plus\b"),
    ]
    seen = {p[0].lower() for p in patterns}
    blocked = {"live", "sport", "sports", "tv", "free", "extra", "plus", "play", "uno", "due", "news", "max", "one", "two", "hd", "band"}
    for p_name, p_data in PAESI_TV.items():
        if any(x in p_name for x in ("Free", "Pluto", "Plex", "Roku", "Samsung", "Rakuten")):
            continue
        for ch_lbl in (p_data.get("canali") or {}).keys():
            clean = re.sub(r"\s+(?:\d+|IT|UK|DE|FR|ES|US|BR|PT|PL|RO|GR|RS|HR|HU|CZ|SK|AL|BG|NL|BE|CH|AT|SE|NO|DK|FI|AU|NZ|CA|TR)$", "", re.sub(r"\s*\([^)]*\)", "", ch_lbl)).strip()
            low = clean.lower()
            if len(clean) >= 4 and low not in blocked and low not in seen and not any(low in s or s in low for s in seen):
                seen.add(low); patterns.append((clean, r"\b" + re.escape(low) + r"\b"))
    return patterns


RIGHTS_KW_RE = re.compile(r"\b(?:diritti\s+tv|diritti\s+audiovisivi|diritti\s+sportivi|diritti\s+di\s+trasmissione|diritti\s+media|diritti\s+streaming|esclusiva|sublicenza|acquisisce|acquistat[oiae]|si\s+aggiudica|rinnov[ao]|rinuncia|in\s+chiaro|gratis\s+su|broadcast\s+rights|media\s+rights|tv\s+rights|streaming\s+rights|exclusive\s+rights|acquires?\s+rights|secures?\s+rights|extends?\s+deal|renews?\s+(?:deal|rights)|broadcast\s+deal|pulls?\s+out|walks?\s+away|withdraws?|droits\s+tv|derechos\s+tv|direitos\s+tv|übertragungsrechte|fernsehrechte|medienrechte|tv-rechte|senderechte|ausstieg|bieter\w*|zurückzieh\w*|verlänger\w*|sichert\s+sich)\b|rechte\b", re.I)
SPORT_OR_COMP_RE = re.compile(r"\b(?:serie\s*a|serie\s*b|champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1|coupe\s+de\s+france|coppa\s+italia|copa\s+del\s+rey|fa\s+cup|dfb[\s\-]*pokal|mondiali|world\s+cup|olimpiadi|olympics?|formula\s*1|formel[\s\-]*1|formule\s*1|f1\b|motogp|superbike|nba|eurolega|euroleague|lba\b|legabasket|tennis|atp|wta|volley|pallavolo|superlega|rugby|champions\s+cup|nfl|nhl|sci|biathlon|nuoto|atletica|pallamano|handball|scherma|calcio|football|soccer|fußball|fussball|basket|basketball|sport\s+rights|pokal)\b", re.I)
BAD_NEWS_RE = re.compile(r"\b(?:probabili\s+formazioni|pagelle|voti|moviola|calciomercato|fantacalcio|pronostico|quote\s+scommesse|odds|prediction|how\s+to\s+watch|where\s+to\s+watch|dove\s+veder(?:la|lo|e)\s+in\s+tv|ascolti\s+tv|auditel|coupon|sconto|black\s+friday|recensione)\b", re.I)


def _scarica_sportdigital_presse():
    out, html = [], _http_text("https://www.sportdigital.de/presse", timeout=12, impersonate=True)
    if not html:
        return out
    seen_t = set()
    for blk in BeautifulSoup(html, "html.parser").find_all(["div", "li", "article", "p"]):
        txt = re.sub(r"\s+", " ", blk.get_text(" ", strip=True)).strip()
        m = re.match(r"^(\d{1,2}\.\d{1,2}\.\d{4})\s*[:\-–]?\s*(.+)$", txt) if 25 <= len(txt) <= 360 else None
        if not m: continue
        headline = re.sub(r"\s*PDF-Download.*$", "", m.group(2).strip(), flags=re.I).strip()
        if len(headline) >= 15 and headline.lower() not in seen_t and re.search(r"sportdigital|pokal|cup|liga|rechte|fußball|coupe|türkiye|league|rugby", headline, re.I):
            seen_t.add(headline.lower())
            out.append({"title": f"Sportdigital: {headline}", "desc": "Comunicato ufficiale Sportdigital sui diritti TV acquisiti.", "url": "https://www.sportdigital.de/presse", "pub": m.group(1), "source": "Sportdigital Presse"})
    return out


def aggiorna_diritti_tv():
    print("📰 Aggiorno sezione Diritti TV...")
    guide_patterns, transl_cache = _build_guide_channel_patterns(), _load_transl_cache()
    rss_sources = [
        ("Digital-News", "https://www.digital-news.it/rss/"), ("Calcio e Finanza", "https://www.calcioefinanza.it/feed/"),
        ("OA Sport", "https://www.oasport.it/feed/"), ("Broadband TV News", "https://www.broadbandtvnews.com/feed/"),
        ("World Soccer Talk", "https://worldsoccertalk.com/feed/"), ("SportsPro", "https://www.sportspromedia.com/feed/"),
        ("Digitalfernsehen.de", "https://www.digitalfernsehen.de/feed/"), ("Quotenmeter.de", "https://www.quotenmeter.de/rss/news.xml"),
        ("Motorsport-Total.com", "https://www.motorsport-total.com/rss_f1.xml"), ("MediaSportif FR", "https://www.mediasportif.fr/feed/"),
        ("L'Équipe Médias", "https://www.lequipe.fr/rss/actu_rss_Medias.xml"), ("MKT Esportivo BR", "https://www.mktesportivo.com/feed/"),
    ]
    gn_guide = [
        ("Google News IT", "https://news.google.com/rss/search?q=" + quote_plus('("diritti tv" OR "in chiaro") (DAZN OR Sky OR Rai OR Mediaset OR Prime Video OR Eurosport OR Sportitalia OR "LBA TV" OR "Como TV")') + "&hl=it&gl=IT&ceid=IT:it"),
        ("Google News EN", "https://news.google.com/rss/search?q=" + quote_plus('("broadcast rights" OR "TV rights" OR "pulls out") (DAZN OR Sky OR RTL OR ESPN OR BBC OR TNT OR Formula 1)') + "&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Google News DE", "https://news.google.com/rss/search?q=" + quote_plus('(RTL OR Sky OR DAZN OR Sportdigital) (Übertragungsrechte OR TV-Rechte OR "Formel 1" OR Ausstieg)') + "&hl=de&gl=DE&ceid=DE:de"),
        ("Google News ES", "https://news.google.com/rss/search?q=" + quote_plus('("derechos tv" OR "derechos audiovisuales") (DAZN OR Movistar OR RTVE OR LaLiga)') + "&hl=es&gl=ES&ceid=ES:es"),
        ("Google News FR", "https://news.google.com/rss/search?q=" + quote_plus('("droits tv" OR "droits de diffusion") (Canal+ OR beIN OR DAZN OR L\'Équipe OR TF1)') + "&hl=fr&gl=FR&ceid=FR:fr"),
    ]
    raw_items = []
    for src_name, url in rss_sources + gn_guide:
        txt = _http_text(url, timeout=12, impersonate=False)
        for it in _extract_rss_items(txt):
            it["source"] = it["source"] or src_name
            raw_items.append(it)
    raw_items.extend(_scarica_sportdigital_presse())

    existing_by_url = {}
    if os.path.exists(OUTPUT_DIRITTI):
        try:
            with open(OUTPUT_DIRITTI, "r", encoding="utf-8") as f:
                old_d = json.load(f)
                for n in (old_d.get("notizie") or old_d.get("items") or []):
                    if n.get("url"): existing_by_url[n["url"]] = n
        except Exception:
            pass

    cutoff_dt, results, seen_titles, seen_urls = NOW - timedelta(days=30), [], set(), set()
    for it in raw_items:
        title, desc, url = it["title"], it["desc"], it["url"]
        if not title or not url: continue
        if " - " in title and it["source"].startswith("Google News"):
            p = title.rsplit(" - ", 1)
            if len(p[1]) <= 40: title, it["source"] = p[0].strip(), p[1].strip()
        desc_clean = desc[len(title):].strip(" -–—:.") if desc.lower().startswith(title.lower()[:40]) else desc
        if len(desc_clean) > 220: desc_clean = desc_clean[:217].rsplit(" ", 1)[0] + "..."
        dt = _parse_pubdate(it["pub"]) or NOW
        full = f"{title} {desc_clean}"
        if dt < cutoff_dt or (BAD_NEWS_RE.search(title) and not re.search(r"diritti|rights|ausstieg|sichert", title, re.I)) or not RIGHTS_KW_RE.search(full) or not SPORT_OR_COMP_RE.search(full):
            continue
        matched_chs = list(dict.fromkeys(lbl for lbl, pat in guide_patterns if re.search(pat, full, re.I)))
        t_norm = re.sub(r"[^a-z0-9]", "", title.lower())[:55]
        if not matched_chs or url in seen_urls or t_norm in seen_titles: continue
        seen_urls.add(url); seen_titles.add(t_norm)
        old_item = existing_by_url.get(url)
        titolo_it = old_item["titolo"] if (old_item and _looks_italian(old_item.get("titolo", ""))) else _translate_rights_text(title, transl_cache)
        riassunto_it = old_item.get("riassunto", "") if old_item else (_translate_rights_text(desc_clean, transl_cache) if desc_clean else "")
        results.append({"titolo": titolo_it, "titolo_orig": title if titolo_it != title else "", "riassunto": riassunto_it, "url": url, "fonte": it["source"], "data_str": dt.strftime("%d/%m/%Y"), "ts": int(dt.timestamp()), "canali": matched_chs[:5], "lingua": "IT" if _looks_italian(title) else "Tradotta in IT"})

    results.sort(key=lambda x: x.get("ts", 0), reverse=True)
    results = results[:60]
    _save_transl_cache(transl_cache)
    with open(OUTPUT_DIRITTI, "w", encoding="utf-8") as f:
        json.dump({"aggiornato": NOW.strftime("%Y-%m-%d %H:%M"), "totale": len(results), "notizie": results}, f, ensure_ascii=False, indent=2)
    print(f"📰 Salvate {len(results)} notizie Diritti TV in {OUTPUT_DIRITTI}")


# ==============================================================================
# 2. SPORT OLIMPICI (FONTI UFFICIALI CON TEMPI + WIKI BACKUP DAL 2026-12-12)
# ==============================================================================
BAD_OLY_TEXT_RE = re.compile(r"\b(?:cancelled|canceled|postponed|rescheduled|abandoned|not\s+held|no\s+race|due\s+to|snowfall|lack\s+of\s+snow|strong\s+winds?|tbd|tba|n/a|none|event|date|winner|second|third|notes|venue|location|discipline|val\s+gardena|beaver\s+creek|alta\s+badia|st\.?\s*moritz|cortina|chongqing|titisee)\b", re.I)


def _is_valid_olympic_record(rec):
    if not isinstance(rec, dict): return False
    d_str = (rec.get("data") or "").strip()
    if not re.match(r"^202\d-\d{2}-\d{2}$", d_str) or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR: return False
    gara, podio = (rec.get("gara") or "").strip(), rec.get("podio") or []
    if not gara or not podio or re.search(r"\b(?:cnx|cancelled|canceled|postponed)\b", gara, re.I): return False
    oro = (podio[0].get("atleta") or "").strip()
    return len(oro) >= 3 and not BAD_OLY_TEXT_RE.search(oro) and oro.lower() != (rec.get("luogo") or "").strip().lower()


def _parse_biathlon_ibu():
    out = []
    if biathlonresults is None:
        return out
    ibu_seas = f"{SEAS_START_YR % 100:02d}{SEAS_END_YR % 100:02d}"
    try:
        for ev in (biathlonresults.events(ibu_seas, level=1) or []):
            ev_id, ev_end, ev_start = ev.get("EventId"), str(ev.get("EndDate") or "")[:10], str(ev.get("StartDate") or "")[:10]
            luogo = (ev.get("ShortDescription") or ev.get("Description") or "").strip()
            if not ev_id or (ev_end and ev_end < OLIMPICI_START_DATE) or (ev_start and ev_start > TODAY_STR): continue
            for comp in (biathlonresults.competitions(ev_id) or []):
                race_id, st_str = comp.get("RaceId"), str(comp.get("StartTime") or "")[:10]
                if not race_id or not st_str or st_str < OLIMPICI_START_DATE or st_str > TODAY_STR: continue
                res_d = biathlonresults.results(race_id) or {}
                podio_raw = []
                for r_item in (res_d.get("Results") or []):
                    rk_s = str(r_item.get("Rank") or r_item.get("ResultOrder") or "").strip().rstrip(".")
                    if rk_s.isdigit() and 1 <= int(rk_s) <= 3:
                        rk = int(rk_s)
                        nm, nat = (r_item.get("Name") or r_item.get("ShortName") or "").strip(), (r_item.get("Nat") or "").strip().upper()
                        tm = (r_item.get("TotalTime") or "").strip() if rk == 1 else (r_item.get("Behind") or r_item.get("TotalTime") or "").strip()
                        if nm: podio_raw.append((rk, nm, nat, tm))
                podio_raw.sort(key=lambda x: x[0])
                if len(podio_raw) >= 3:
                    meds = {1: "oro", 2: "argento", 3: "bronzo"}
                    podio = [{"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": tm, "wr": False} for rk, nm, nat, tm in podio_raw[:3]]
                    rec = {"id": f"ibu_{race_id}", "data": st_str, "disciplina": "Biathlon", "competizione": "Coppa del Mondo", "gara": (comp.get("ShortDescription") or comp.get("Description") or "").strip(), "luogo": luogo, "has_ita": any(p["naz"] == "ITA" for p in podio), "has_wr": False, "podio": podio}
                    if _is_valid_olympic_record(rec): out.append(rec)
    except Exception as e:
        print(f"⚠️ Errore IBU Biathlon: {e}")
    return out


def _parse_fis_results():
    """Legge i risultati ufficiali FIS (Sci Alpino, Fondo, Salto, Combinata, Snowboard, Freestyle) con tempi e distacchi."""
    out = []
    sectors = [("AL", "Sci Alpino"), ("CC", "Sci di Fondo"), ("JP", "Salto con gli Sci"), ("NK", "Combinata Nordica"), ("SB", "Snowboard"), ("FS", "Sci Freestyle")]
    months_fis = [f"{NOW.month:02d}-{NOW.year}"]
    if NOW.day <= 7:
        prev_d = NOW.replace(day=1) - timedelta(days=1)
        if prev_d.strftime("%Y-%m") >= OLIMPICI_START_DATE[:7]:
            months_fis.append(f"{prev_d.month:02d}-{prev_d.year}")

    race_urls, seen_ev = [], set()
    for sec, disc in sectors:
        for m_fis in months_fis:
            cal_html = _http_text(f"https://www.fis-ski.com/DB/general/calendar-results.html?sectorcode={sec}&seasoncode={SEAS_END_YR}&categorycode=WC&seasonmonth={m_fis}", timeout=14, impersonate=True)
            if not cal_html: continue
            for a in BeautifulSoup(cal_html, "html.parser").find_all("a", href=True):
                h = urljoin("https://www.fis-ski.com/", a["href"])
                if "event-details.html" in h and h not in seen_ev:
                    seen_ev.add(h)
                    race_urls.append((h, disc, sec))

    indiv_races, seen_r = [], set()
    for ev_u, disc, sec in race_urls[:14]:
        ev_html = _http_text(ev_u, timeout=12, impersonate=True)
        if not ev_html: continue
        sp = BeautifulSoup(ev_html, "html.parser")
        h1 = sp.find("h1")
        luogo = re.sub(r"\s*\([^)]*\)\s*", "", h1.get_text(" ", strip=True) if h1 else "").strip()
        for a in sp.find_all("a", href=True):
            h = urljoin("https://www.fis-ski.com/", a["href"])
            if "results.html" in h and "raceid=" in h and h not in seen_r:
                m_rid = re.search(r"raceid=(\d+)", h)
                if m_rid:
                    seen_r.add(h)
                    indiv_races.append((h, m_rid.group(1), disc, luogo))

    def fetch_fis_race(item):
        r_u, rid, disc, luogo = item
        r_html = _http_text(r_u, timeout=12, impersonate=True)
        if not r_html: return None
        sp = BeautifulSoup(r_html, "html.parser")
        txt_top = sp.get_text(" ", strip=True)[:800]
        d_str = _parse_wiki_date(txt_top)
        if not d_str or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR: return None
        ev_hdr = sp.find(class_=re.compile(r"event-header__kind|heading", re.I))
        gara_raw = ev_hdr.get_text(" ", strip=True) if ev_hdr else disc
        podio = []
        for row in sp.select("#events-info-results .table-row, .table__body .table-row, tr"):
            cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in row.find_all(["div", "td"], recursive=False)]
            if not cols or len(cols) < 3:
                cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in row.find_all(["span", "div", "td"]) if c.get_text(strip=True)]
            if not cols or not cols[0].rstrip(".").isdigit(): continue
            rk = int(cols[0].rstrip("."))
            if not (1 <= rk <= 3): continue
            full_r = " ".join(cols)
            m_noc = re.search(r"\b([A-Z]{3})\b", full_r)
            nat = m_noc.group(1) if m_noc else ""
            tm = next((c for c in reversed(cols) if re.match(r"^(?:[+-]?\d{1,2}:)?\d{1,3}[.,]\d{1,2}$", c)), "")
            atleta = next((c for c in cols[1:] if len(c) >= 4 and not c.isdigit() and c != nat and c != tm and not re.match(r"^\d{4}$", c)), "")
            if atleta:
                meds = {1: "oro", 2: "argento", 3: "bronzo"}
                podio.append({"medaglia": meds[rk], "atleta": atleta, "naz": nat, "tempo": tm, "wr": False})
            if len(podio) >= 3: break
        if len(podio) < 2: return None
        rec = {"id": f"fis_{rid}", "data": d_str, "disciplina": disc, "competizione": "Coppa del Mondo", "gara": _normalize_winter_event_name(gara_raw, disc), "luogo": luogo, "has_ita": any(p["naz"] == "ITA" for p in podio), "has_wr": False, "podio": podio[:3]}
        return rec if _is_valid_olympic_record(rec) else None

    if indiv_races:
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=5)
        futs = [ex.submit(fetch_fis_race, item) for item in indiv_races[:25]]
        done, _ = concurrent.futures.wait(futs, timeout=28)
        for fut in done:
            try:
                res = fut.result()
                if res: out.append(res)
            except Exception:
                pass
        ex.shutdown(wait=False, cancel_futures=True)
    return out


def _parse_isu_speed_api():
    """Legge Speed Skating ufficiale da api.isuresults.eu con tempi e World Record."""
    out = []
    ev_txt = _http_text(f"https://api.isuresults.eu/events/?season={SEAS_END_YR}", headers={"Accept": "application/json"}, timeout=12, impersonate=False)
    if not ev_txt or not ev_txt.strip().startswith(("[", "{")):
        return out
    try:
        evs = json.loads(ev_txt)
        ev_list = evs if isinstance(evs, list) else (evs.get("results") or [])
        for ev in ev_list:
            ev_end, ev_start = str(ev.get("end") or "")[:10], str(ev.get("start") or "")[:10]
            if (ev_end and ev_end < OLIMPICI_START_DATE) or (ev_start and ev_start > TODAY_STR): continue
            ev_id, luogo = ev.get("id") or ev.get("slug"), (ev.get("city") or ev.get("place") or "").strip()
            comp_txt = _http_text(f"https://api.isuresults.eu/events/{ev_id}/competitions/", headers={"Accept": "application/json"}, timeout=10, impersonate=False)
            if not comp_txt or not comp_txt.strip().startswith(("[", "{")): continue
            comps = json.loads(comp_txt)
            for c in (comps if isinstance(comps, list) else (comps.get("results") or [])):
                c_date, c_id = str(c.get("start") or c.get("date") or "")[:10], c.get("id")
                if not c_date or c_date < OLIMPICI_START_DATE or c_date > TODAY_STR or not c_id: continue
                res_txt = _http_text(f"https://api.isuresults.eu/events/{ev_id}/competitions/{c_id}/results/", headers={"Accept": "application/json"}, timeout=10, impersonate=False)
                if not res_txt or not res_txt.strip().startswith(("[", "{")): continue
                rows = json.loads(res_txt)
                podio = []
                for rw in (rows if isinstance(rows, list) else (rows.get("results") or []))[:5]:
                    rk = rw.get("rank")
                    if rk in (1, 2, 3):
                        sk = rw.get("skater") or {}
                        nm = f"{sk.get('lastName', '').upper()} {sk.get('firstName', '')}".strip() or (rw.get("name") or "")
                        nat = (sk.get("country") or rw.get("country") or "").upper()
                        tm = str(rw.get("time") or "").strip()
                        wr = "WR" in str(rw.get("records") or "")
                        meds = {1: "oro", 2: "argento", 3: "bronzo"}
                        if nm: podio.append({"medaglia": meds[rk], "atleta": nm, "naz": nat, "tempo": tm, "wr": wr})
                if len(podio) >= 3:
                    rec = {"id": f"isu_{ev_id}_{c_id}", "data": c_date, "disciplina": "Speed Skating", "competizione": "Coppa del Mondo", "gara": (c.get("name") or c.get("title") or "Speed Skating").strip(), "luogo": luogo, "has_ita": any(p["naz"] == "ITA" for p in podio), "has_wr": any(p["wr"] for p in podio), "podio": podio[:3]}
                    if _is_valid_olympic_record(rec): out.append(rec)
    except Exception:
        pass
    return out


def _clean_wiki_text(el):
    if el is None: return ""
    for sup in el.find_all(["sup", "span"], class_=re.compile(r"reference|sortkey|mw-editsection", re.I)): sup.decompose()
    for sup in el.find_all("sup"): sup.decompose()
    return re.sub(r"\s+", " ", re.sub(r"\[[^\]]+\]", "", el.get_text(" ", strip=True))).strip()


def _extract_athlete_and_noc(cell_el, cell_txt):
    txt = re.sub(r"\s*\(\s*[A-Z]{3}\s*\)\s*", " ", cell_txt or "").strip(" ,;-–—")
    naz = ""
    if cell_el is not None:
        for el in cell_el.find_all(["span", "a", "img"]):
            val = (el.get("alt") if el.name == "img" else el.get_text(" ", strip=True) or "").strip()
            if re.match(r"^[A-Z]{3}$", val): naz = val; break
    if not naz:
        m = re.search(r"\b([A-Z]{3})\b", cell_txt or "")
        if m: naz = m.group(1); txt = re.sub(rf"\b{naz}\b", "", txt).strip(" ()-,")
    txt = re.sub(r"\s+\d{1,2}[:.]\d{2}(?:[:.]\d+)?$", "", re.sub(r"^(?:1\.|2\.|3\.|1st|2nd|3rd)\s+", "", txt)).strip()
    return ("", "") if len(txt) < 2 or BAD_OLY_TEXT_RE.search(txt) else (txt, naz)


def _parse_wiki_date(txt):
    s = re.sub(r"\s+", " ", (txt or "")).strip()
    m_iso = re.search(r"\b(202[5-9])-(\d{2})-(\d{2})\b", s)
    if m_iso: return f"{m_iso.group(1)}-{m_iso.group(2)}-{m_iso.group(3)}"
    m1 = re.search(r"\b(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)(?:\s+(202\d))?\b", s, re.I)
    m2 = None if m1 else re.search(r"\b(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(202\d))?\b", s, re.I)
    m = m1 or m2
    if not m: return None
    d_num = int(m.group(1) if m1 else m.group(2))
    m_num = MONTHS_EN_IT.get((m.group(2) if m1 else m.group(1)).lower())
    yr = int(m.group(3)) if m.group(3) else (SEAS_START_YR if (m_num or 12) >= 10 else SEAS_END_YR)
    try: return datetime(yr, m_num, d_num).strftime("%Y-%m-%d")
    except Exception: return None


def _expand_wiki_table(tbl):
    grid, span_map = [], {}
    for r_idx, tr in enumerate(tbl.find_all("tr")):
        cells, row_cells, c_idx = tr.find_all(["th", "td"]), [], 0
        while True:
            while (r_idx, c_idx) in span_map: row_cells.append(span_map.pop((r_idx, c_idx)))
            if not cells: break
            cell = cells.pop(0)
            cs, rs, item = int(cell.get("colspan", 1) or 1), int(cell.get("rowspan", 1) or 1), (_clean_wiki_text(cell), cell)
            for dc in range(cs):
                row_cells.append(item)
                for dr in range(1, rs): span_map[(r_idx + dr, c_idx + dc)] = item
            c_idx += cs
        while (r_idx, c_idx) in span_map: row_cells.append(span_map.pop((r_idx, c_idx)))
        if row_cells: grid.append(row_cells)
    return grid


def _normalize_winter_event_name(ev_raw, disc):
    s = re.sub(r"\s+", " ", (ev_raw or "")).strip(" -–—:")
    if disc == "Salto con gli Sci" and re.match(r"^[A-ZÀ-ÿ\s-]+HS\d+", s) and not re.search(r"Individual|Team|Super|Mixed", s, re.I):
        m_hs = re.search(r"(HS\d+)", s, re.I)
        s = f"{m_hs.group(1).upper()} Individuale" if m_hs else s
    s = re.sub(r"\b(Men'?s|Men)\b", "(U)", re.sub(r"\b(Women'?s|Women|Ladies)\b", "(D)", re.sub(r"\bMixed\b", "(Misto)", s, flags=re.I), flags=re.I), flags=re.I)
    return re.sub(r"\(\s*\(([UD])\)\s*\)", r"(\1)", s).strip()


def _parse_wiki_season_races(url, disc, comp="Coppa del Mondo"):
    out, html = [], _http_text(url, headers=WIKI_OLY_HEADERS, timeout=16, impersonate=False)
    if not html: return out
    sp = BeautifulSoup(html, "html.parser")
    page_low = sp.find("h1").get_text(" ", strip=True).lower() if sp.find("h1") else ""
    gen_hint = "(D)" if "women" in page_low else ("(U)" if "men" in page_low else "")
    for tbl in sp.find_all("table", class_=re.compile(r"wikitable")):
        grid = _expand_wiki_table(tbl)
        if len(grid) < 2: continue
        hdr = [c[0].lower() for c in grid[0]]
        idx_date = next((i for i, h in enumerate(hdr) if "date" in h), -1)
        idx_venue = next((i for i, h in enumerate(hdr) if any(k in h for k in ("venue", "location", "site", "place", "city"))), -1)
        idx_ev = next((i for i, h in enumerate(hdr) if any(k in h for k in ("event", "discipline", "race", "distance"))), -1)
        idx_1 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("winner", "1st", "gold"))), -1)
        idx_2 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("second", "2nd", "silver"))), -1)
        idx_3 = next((i for i, h in enumerate(hdr) if any(k in h for k in ("third", "3rd", "bronze"))), -1)
        if idx_date == -1 or idx_1 == -1: continue
        for row in grid[1:]:
            if max(idx_date, idx_1) >= len(row): continue
            d_str = _parse_wiki_date(row[idx_date][0])
            if not d_str or d_str < OLIMPICI_START_DATE or d_str > TODAY_STR or re.search(r"\b(?:cancelled|canceled|postponed|cnx)\b", " ".join(c[0].lower() for c in row)): continue
            luogo = re.sub(r"\(\s+", "(", row[idx_venue][0] if 0 <= idx_venue < len(row) else "").strip()
            ev_name = _normalize_winter_event_name(row[idx_ev][0] if 0 <= idx_ev < len(row) else disc, disc)
            if gen_hint and "(U)" not in ev_name and "(D)" not in ev_name and "(Misto)" not in ev_name: ev_name = f"{ev_name} {gen_hint}".strip()
            p1, n1 = _extract_athlete_and_noc(row[idx_1][1], row[idx_1][0])
            if not p1: continue
            p2, n2 = _extract_athlete_and_noc(row[idx_2][1], row[idx_2][0]) if 0 <= idx_2 < len(row) else ("", "")
            p3, n3 = _extract_athlete_and_noc(row[idx_3][1], row[idx_3][0]) if 0 <= idx_3 < len(row) else ("", "")
            podio = [{"medaglia": "oro", "atleta": p1, "naz": n1, "tempo": "", "wr": False}] + ([{"medaglia": "argento", "atleta": p2, "naz": n2, "tempo": "", "wr": False}] if p2 else []) + ([{"medaglia": "bronzo", "atleta": p3, "naz": n3, "tempo": "", "wr": False}] if p3 else [])
            rec = {"id": re.sub(r"[^a-z0-9]+", "_", f"{disc}_{d_str}_{luogo}_{ev_name}_{p1}".lower()).strip("_"), "data": d_str, "disciplina": disc, "competizione": comp, "gara": ev_name, "luogo": luogo, "has_ita": any(p["naz"] == "ITA" for p in podio), "has_wr": False, "podio": podio}
            if _is_valid_olympic_record(rec): out.append(rec)
    return out


def aggiorna_sport_olimpici():
    print(f"🏅 Aggiorno sezione Sport Olimpici (dal {OLIMPICI_START_DATE})...")
    w_tag = f"{SEAS_START_YR}%E2%80%93{SEAS_END_YR % 100:02d}"
    wiki_sources = [
        ("Sci Alpino", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Alpine_Ski_World_Cup"),
        ("Sci di Fondo", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Cross-Country_World_Cup"),
        ("Salto con gli Sci", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Ski_Jumping_World_Cup"),
        ("Combinata Nordica", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Nordic_Combined_World_Cup"),
        ("Snowboard", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Snowboard_World_Cup"),
        ("Sci Freestyle", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_FIS_Freestyle_Ski_World_Cup"),
        ("Biathlon", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Biathlon_World_Cup"),
        ("Speed Skating", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_ISU_Speed_Skating_World_Cup"),
        ("Short Track", "World Tour", f"https://en.wikipedia.org/wiki/{w_tag}_ISU_Short_Track_World_Tour"),
        ("Bob", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Bobsleigh_World_Cup"),
        ("Skeleton", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Skeleton_World_Cup"),
        ("Slittino", "Coppa del Mondo", f"https://en.wikipedia.org/wiki/{w_tag}_Luge_World_Cup"),
    ]
    storico = {}
    if os.path.exists(OLIMPICI_STORICO_FILE):
        try:
            with open(OLIMPICI_STORICO_FILE, "r", encoding="utf-8") as f:
                raw_st = json.load(f)
                if isinstance(raw_st, dict):
                    storico = {k: rec for k, rec in raw_st.items() if _is_valid_olympic_record(rec)}
        except Exception:
            pass

    nuove = _parse_biathlon_ibu() + _parse_fis_results() + _parse_isu_speed_api()
    for disc, comp, w_url in wiki_sources:
        nuove.extend(_parse_wiki_season_races(w_url, disc, comp))

    by_sig = {}
    for rec in list(storico.values()) + nuove:
        if not _is_valid_olympic_record(rec): continue
        sig = (rec["data"], rec["disciplina"], re.sub(r"[^a-z0-9]", "", rec["gara"].lower()))
        has_time = any(p.get("tempo") for p in rec["podio"])
        if sig not in by_sig:
            by_sig[sig] = rec
        else:
            ex = by_sig[sig]
            ex_time = any(p.get("tempo") for p in ex["podio"])
            if (has_time and not ex_time) or (has_time == ex_time and len(rec["podio"]) > len(ex["podio"])):
                by_sig[sig] = rec

    clean_storico = {r["id"]: r for r in by_sig.values()}
    with open(OLIMPICI_STORICO_FILE, "w", encoding="utf-8") as f:
        json.dump(clean_storico, f, ensure_ascii=False, indent=2)

    all_races = sorted(clean_storico.values(), key=lambda x: (x["data"], x["disciplina"], x["gara"]), reverse=True)
    wins = {}
    for r in all_races:
        disc = r["disciplina"]
        for p in (r.get("podio") or []):
            med, naz = p.get("medaglia", ""), p.get("naz", "")
            for nm in [x.strip() for x in p.get("atleta", "").split(" / ") if x.strip()]:
                if not nm or BAD_OLY_TEXT_RE.search(nm): continue
                row = wins.setdefault((nm.lower(), disc), {"atleta": nm, "naz": naz, "disciplina": disc, "vittorie": 0, "argenti": 0, "bronzi": 0, "podi": 0, "wr": 0})
                if not row["naz"] and naz: row["naz"] = naz
                if med == "oro": row["vittorie"] += 1
                elif med == "argento": row["argenti"] += 1
                elif med == "bronzo": row["bronzi"] += 1
                if p.get("wr"): row["wr"] += 1
                row["podi"] += 1

    classifica = sorted(wins.values(), key=lambda x: (-x["vittorie"], -x["argenti"], -x["bronzi"], x["atleta"]))[:120]
    out_olimpici = {"aggiornato": NOW.strftime("%d/%m/%Y %H:%M"), "anno": f"dal {datetime.strptime(OLIMPICI_START_DATE, '%Y-%m-%d').strftime('%d/%m/%Y')}", "totale_gare_stagione": len(all_races), "gare": all_races[:150], "classifica_vittorie": classifica}
    with open(OUTPUT_OLIMPICI, "w", encoding="utf-8") as f:
        json.dump(out_olimpici, f, ensure_ascii=False, indent=2)
    print(f"🏅 Salvate {len(all_races)} gare (dal {OLIMPICI_START_DATE}) e {len(classifica)} atleti in {OUTPUT_OLIMPICI}")


def main():
    t0 = time.monotonic()
    aggiorna_diritti_tv()
    aggiorna_sport_olimpici()
    print(f"✅ Sezioni extra completate in {time.monotonic() - t0:.1f}s")


if __name__ == "__main__":
    main()
