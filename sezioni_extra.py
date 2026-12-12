import concurrent.futures
import html as html_lib
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, unquote
from bs4 import BeautifulSoup
from dati_tv import HEADERS, NOW, PAESI_TV, ROME_TZ, YT_HEADERS, http_get

CACHE_TRANSL_FILE = "cache_traduzioni.json"
OLIMPICI_STORICO_FILE = "olimpici_storico.json"

WIKI_HEADERS = {
    "User-Agent": "GuidaTVSportivaBot/1.0 (https://github.com/; python-requests)",
    "Accept-Language": "en-US,en;q=0.9",
}


def _clean_text(s, max_len=240):
    txt = re.sub(r"\s+", " ", BeautifulSoup(html_lib.unescape(s or ""), "html.parser").get_text(" ")).strip()
    if len(txt) > max_len:
        txt = txt[: max_len - 1].rsplit(" ", 1)[0].rstrip(" .,-;:") + "…"
    return txt


def _parse_pub_dt(raw):
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(ROME_TZ)
    except Exception:
        try:
            dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(ROME_TZ)
        except Exception:
            return None


def _fetch_rss_items(url, limit=25, timeout=14):
    items = []
    try:
        r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=timeout, impersonate=True)
        if r.status_code != 200 or ("<item" not in r.text and "<entry" not in r.text):
            return items
        root = ET.fromstring(r.content)
        ns = {"c": "http://purl.org/rss/1.0/modules/content/", "atom": "http://www.w3.org/2005/Atom"}
        rss_items = root.findall("./channel/item")
        if rss_items:
            for it in rss_items[:limit]:
                tit = html_lib.unescape((it.findtext("title") or "").strip())
                lnk = (it.findtext("link") or "").strip()
                pub = (it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date") or "").strip()
                desc = it.findtext("description") or it.findtext("c:encoded", namespaces=ns) or ""
                cats = " ".join((c.text or "") for c in it.findall("category"))
                dt_parsed = _parse_pub_dt(pub)
                if tit and lnk and dt_parsed is not None:
                    items.append({"titolo": tit, "link": lnk, "dt": dt_parsed, "desc": desc, "cats": cats})
        else:
            for ent in root.findall("./atom:entry", ns)[:limit]:
                tit = html_lib.unescape((ent.findtext("atom:title", namespaces=ns) or "").strip())
                lnk_el = ent.find("atom:link", ns)
                lnk = (lnk_el.attrib.get("href") if lnk_el is not None else "") or ""
                pub = (ent.findtext("atom:published", namespaces=ns) or ent.findtext("atom:updated", namespaces=ns) or "").strip()
                desc = ent.findtext("atom:summary", namespaces=ns) or ent.findtext("atom:content", namespaces=ns) or ""
                dt_parsed = _parse_pub_dt(pub)
                if tit and lnk and dt_parsed is not None:
                    items.append({"titolo": tit, "link": lnk, "dt": dt_parsed, "desc": desc, "cats": ""})
    except Exception:
        pass
    return items


# ==============================================================================
# TRADUZIONE AUTOMATICA IN ITALIANO (CON CACHE PERSISTENTE)
# ==============================================================================
def _load_json_dict(path):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:
            pass
    return {}


def _save_json_dict(path, obj):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _translate_to_it(text, cache):
    s = (text or "").strip()
    if not s or len(s) < 4:
        return s
    if s in cache:
        return cache[s]
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=it&dt=t&q={quote_plus(s[:500])}"
        r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=8, impersonate=False)
        if r.status_code == 200 and r.text.strip().startswith("["):
            data = r.json()
            tr = "".join(part[0] for part in (data[0] or []) if isinstance(part, list) and part[0]).strip()
            if tr:
                cache[s] = tr
                return tr
    except Exception:
        pass
    return s


# ==============================================================================
# 1) DIRITTI TV & MEDIA (MIRATO AI CANALI DELLA GUIDA + ANTEPRIME IN ITALIANO)
# ==============================================================================
def _build_guide_channel_patterns():
    return [
        ("Sky Sport", r"\bsky(?:\s*sports?)?\b"),
        ("DAZN", r"\bdazn\b"),
        ("NOW", r"\bnow\s*tv\b"),
        ("Rai", r"\brai(?:\s*sport|\s*play|\s*[123])?\b"),
        ("Mediaset", r"\b(?:mediaset|canale\s*5|italia\s*1|infinity)\b"),
        ("TV8", r"\btv8\b"),
        ("Discovery / Eurosport / HBO Max", r"\b(?:discovery\+?|eurosport|hbo\s*max|warner\s*bros|wbd)\b"),
        ("Prime Video", r"\b(?:prime\s*video|amazon)\b"),
        ("Disney+", r"\bdisney\s*\+"),
        ("Eurovision Sport", r"\b(?:eurovision\s*sport|ebu)\b"),
        ("Sportitalia", r"\bsportitalia\b"),
        ("SuperTennis", r"\bsupertennis\b"),
        ("Como TV", r"\bcomo\s*tv\b"),
        ("Sportface", r"\bsportface\b"),
        ("The Rugby Channel", r"\bthe\s+rugby\s+channel\b"),
        ("Fencing TV", r"\bfencing\s*tv\b"),
        ("Canal+", r"\bcanal\s*\+|\bcanal\s*plus\b"),
        ("L'Équipe", r"\bl['’]?[ée]quipe\b"),
        ("Ligue 1+", r"\bligue\s*1\s*\+"),
        ("beIN Sports", r"\bbein(?:\s*sports?)?\b"),
        ("Movistar Plus+", r"\bmovistar\b"),
        ("RTVE / Teledeporte", r"\b(?:rtve|teledeporte)\b"),
        ("ARD / ZDF", r"\b(?:ard|das\s*erste|zdf)\b"),
        ("RTL / Sat.1 / ProSieben / Sport1", r"\b(?:rtl|sat\.?1|prosieben|sport1|df1)\b"),
        ("BBC / ITV / Channel 4", r"\b(?:bbc|itv|channel\s*[45]|s4c)\b"),
        ("TNT Sports / Premier Sports", r"\b(?:tnt\s*sports?|premier\s*sports?|viaplay)\b"),
        ("Sport TV / RTP", r"\b(?:sport\s*tv|rtp)\b"),
        ("TVP / Polsat / Eleven", r"\b(?:tvp\s*sport|polsat\s*sport|eleven\s*sports)\b"),
        ("Digi / Prima Sport", r"\b(?:digi\s*sport|prima\s*sport)\b"),
        ("Magenta Sport / ERT", r"\b(?:magenta\s*sport|cosmote|ertflix|\bert\b)\b"),
        ("TRT / S Sport", r"\b(?:trt\s*spor|trt\s*1|s\s*sport)\b"),
        ("ČT sport / M4 Sport", r"\b(?:čt\s*sport|ct\s*sport|m4\s*sport)\b"),
        ("SRG / RSI / ORF / ServusTV", r"\b(?:rsi|srf|rts|srg|orf|servus\s*tv)\b"),
        ("SVT / NRK / DR / Yle / RTÉ", r"\b(?:svt|nrk|dr\b|yle|rt[ée])\b"),
        ("Arena / SuperSport", r"\b(?:arena\s*sport|supersport|tring|rtsh)\b"),
        ("ESPN / FOX / Roku", r"\b(?:espn(?:\s*deportes)?|fox(?:\s*sports|\s*deportes)?|fs1|roku|fanduel|cbs\s*sports?\s*golazo|telemundo)\b"),
        ("CBC / ABEMA / Globo / CazéTV", r"\b(?:cbc\s*sports?|abema|globo|caz[ée]\s*tv|xsports|sbt|band|sabc|qazsport|idman|fifa\+)\b"),
    ]


def _has_stale_month_ref(text):
    mesi_it = {
        "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6,
        "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
    }
    low = (text or "").lower()
    for m_name, m_num in mesi_it.items():
        if re.search(rf"\b{m_name}\s+{NOW.year}\b", low) and m_num < NOW.month - 1:
            return True
    return False


def genera_diritti_tv():
    print("📰 Raccolta notizie Diritti TV mirata ai canali della guida (con traduzione IT)...")
    cutoff = NOW - timedelta(days=14)
    rights_kw = re.compile(
        r"\b(?:rights|diritti(?:\s+tv|\s+audiovisiv\w*)?|broadcast\w*|media\s+rights|tv\s+deal|pay[\s-]*tv|free[\s-]*to[\s-]*air|"
        r"in\s+chiaro|accordo|rinnov\w*|acquis\w*|bando|asta|assegnat\w*|emittent\w*|ascolti|audience|"
        r"sublicens\w*|simulcast|extension|renews?|secures?|retains?|lands?|snaps\s+up|deal)\b",
        re.I,
    )
    sport_ctx_kw = re.compile(
        r"\b(?:sport\w*|calcio|football|soccer|serie\s*a|serie\s*b|champions|europa\s+league|conference|premier\s+league|laliga|bundesliga|ligue\s*1|"
        r"nba|nfl|nhl|mlb|formula\s*1|\bf1\b|motogp|tennis|atp|wta|olimp\w*|olympic\w*|fifa|uefa|rugby|volley|ciclismo|golf|ufc|biathlon|ski|sci|winter)\b",
        re.I,
    )
    exclude_kw = re.compile(
        r"\b(?:palinsest\w*|telecronist\w*|guida\s+tv|dove\s+vedere|a\s+che\s+ora|orari\s+e\s+dirette|\d+[ªa°]?\s+giornata|"
        r"diretta\s+rai\s+sport|in\s+tv\s+(?:oggi|stasera)|programma\s+di\s+(?:oggi|domani|luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica)|"
        r"probabili\s+formazioni|pagelle|oroscopo|meteo|gossip|sanremo|grande\s+fratello|isola\s+dei\s+famosi|podcast|promo\s+code|betting)\b",
        re.I,
    )

    guide_patterns = _build_guide_channel_patterns()

    gn_guide = quote_plus('("DAZN" OR "Sky Sport" OR "Rai" OR "Eurosport" OR "Eurovision Sport" OR "Discovery" OR "Canal+" OR "BBC" OR "TNT Sports" OR "Movistar" OR "RTL" OR "ESPN" OR "ABEMA") (rights OR broadcast OR deal OR renewal OR "diritti tv") when:10d')
    gn_sb = quote_plus("site:sportbusiness.com (rights OR broadcast OR deal OR media) when:10d")
    gn_sc = quote_plus("site:sportcal.com (rights OR broadcast OR deal OR media) when:10d")
    gn_sp_at = quote_plus("(site:sportspromedia.com OR site:advanced-television.com) (rights OR broadcast OR deal OR streaming) when:10d")

    sources = [
        ("Calcio e Finanza", "IT", "https://www.calcioefinanza.it/feed/"),
        ("Digital-News", "IT", "https://www.digital-news.it/rss/"),
        ("Broadband TV News", "EN", "https://www.broadbandtvnews.com/feed/"),
        ("SportsPro / AdvTV", "EN", f"https://news.google.com/rss/search?q={gn_sp_at}&hl=en-GB&gl=GB&ceid=GB:en"),
        ("SportBusiness", "EN", "https://www.sportbusiness.com/feed/"),
        ("SportBusiness", "EN", f"https://news.google.com/rss/search?q={gn_sb}&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Sportcal", "EN", "https://www.sportcal.com/feed/"),
        ("Sportcal", "EN", f"https://news.google.com/rss/search?q={gn_sc}&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Media & TV Guide", "EN", f"https://news.google.com/rss/search?q={gn_guide}&hl=en-GB&gl=GB&ceid=GB:en"),
    ]

    def tag_news(txt_low):
        if re.search(r"\b(?:calcio|football|soccer|serie\s*a|serie\s*b|premier|laliga|bundesliga|ligue\s*1|champions|europa\s+league|uefa|fifa|lega)\b", txt_low):
            return "Calcio"
        if re.search(r"\b(?:formula\s*1|\bf1\b|motogp|motorsport)\b", txt_low):
            return "Motori"
        if re.search(r"\b(?:nba|euroleague|eurolega|nfl|nhl|mlb)\b", txt_low):
            return "Sport USA & Basket"
        if re.search(r"\b(?:olimp\w*|olympic|tennis|rugby|golf|cycling|ciclismo|winter|ski|sci|biathlon|isu)\b", txt_low):
            return "Olimpici & Altri"
        return "Media & OTT"

    raw_selected, seen_tit = [], set()
    for src_name, lang, url in sources:
        items = _fetch_rss_items(url, limit=30)
        for it in items:
            if it["dt"] < cutoff:
                continue
            tit_c = _clean_text(it["titolo"], 180)
            desc_c = _clean_text(it["desc"], 240)
            full = f"{tit_c} {desc_c} {it['cats']}"
            if exclude_kw.search(full) or _has_stale_month_ref(tit_c):
                continue
            if not rights_kw.search(full) or not sport_ctx_kw.search(full):
                continue
            matched_chs = [lbl for lbl, pat in guide_patterns if re.search(pat, full, re.I)]
            if not matched_chs:
                continue
            tk = re.sub(r"[^\w]", "", tit_c.lower())[:55]
            if tk in seen_tit:
                continue
            seen_tit.add(tk)
            raw_selected.append({
                "data": it["dt"].strftime("%Y-%m-%d"),
                "ora": it["dt"].strftime("%H:%M"),
                "fonte": src_name,
                "lingua_orig": lang,
                "categoria": tag_news(full.lower()),
                "canali": matched_chs[:4],
                "titolo_orig": tit_c,
                "riassunto_orig": desc_c if desc_c and desc_c.lower() != tit_c.lower() else "",
                "link": it["link"],
                "_ts": int(it["dt"].timestamp()),
            })

    raw_selected.sort(key=lambda x: x["_ts"], reverse=True)
    raw_selected = raw_selected[:55]

    tr_cache = _load_json_dict(CACHE_TRANSL_FILE)
    out = []
    for item in raw_selected:
        lang = item.pop("lingua_orig")
        tit_o = item.pop("titolo_orig")
        desc_o = item.pop("riassunto_orig")
        item.pop("_ts", None)
        if lang != "IT":
            item["titolo"] = _translate_to_it(tit_o, tr_cache)
            item["riassunto"] = _translate_to_it(desc_o, tr_cache) if desc_o else ""
            item["lingua"] = f"{lang} → IT"
        else:
            item["titolo"] = tit_o
            item["riassunto"] = desc_o
            item["lingua"] = "IT"
        out.append(item)

    if len(tr_cache) > 900:
        keys = list(tr_cache.keys())[-900:]
        tr_cache = {k: tr_cache[k] for k in keys}
    _save_json_dict(CACHE_TRANSL_FILE, tr_cache)

    with open("diritti_tv.json", "w", encoding="utf-8") as f:
        json.dump({"aggiornato": NOW.strftime("%d/%m/%Y alle %H:%M"), "items": out}, f, ensure_ascii=False, indent=2)
    print(f"✅ diritti_tv.json salvato: {len(out)} notizie mirate ai canali della guida (in italiano)")
    return out
# ==============================================================================
# 2) SPORT OLIMPICI & INVERNALI (RISULTATI GARE + STORICO STAGIONE + VITTORIE)
# ==============================================================================
COUNTRY_TO_NOC = {
    "italy": "ITA", "italia": "ITA", "norway": "NOR", "norvegia": "NOR", "france": "FRA", "francia": "FRA",
    "germany": "GER", "germania": "GER", "austria": "AUT", "switzerland": "SUI", "svizzera": "SUI",
    "sweden": "SWE", "svezia": "SWE", "finland": "FIN", "finlandia": "FIN",
    "united states": "USA", "usa": "USA", "u.s.": "USA", "canada": "CAN",
    "japan": "JPN", "giappone": "JPN", "china": "CHN", "cina": "CHN", "people's republic of china": "CHN",
    "south korea": "KOR", "republic of korea": "KOR", "korea": "KOR", "corea del sud": "KOR",
    "netherlands": "NED", "olanda": "NED", "the netherlands": "NED",
    "great britain": "GBR", "united kingdom": "GBR", "gran bretagna": "GBR",
    "poland": "POL", "polonia": "POL", "slovenia": "SLO", "czech republic": "CZE", "czechia": "CZE",
    "slovakia": "SVK", "slovak republic": "SVK", "croatia": "CRO", "croazia": "CRO",
    "spain": "ESP", "spagna": "ESP", "belgium": "BEL", "belgio": "BEL", "new zealand": "NZL",
    "australia": "AUS", "brazil": "BRA", "brasile": "BRA", "estonia": "EST", "latvia": "LAT",
    "lithuania": "LTU", "ukraine": "UKR", "ucraina": "UKR", "kazakhstan": "KAZ", "bulgaria": "BUL",
    "romania": "ROU", "georgia": "GEO", "hungary": "HUN", "ungheria": "HUN", "denmark": "DEN",
    "russia": "RUS", "belarus": "BLR", "individual neutral athletes": "AIN", "neutral": "AIN",
    "andorra": "AND", "albania": "ALB", "greece": "GRE", "turkey": "TUR", "türkiye": "TUR", "turkiye": "TUR",
    "bosnia and herzegovina": "BIH", "serbia": "SRB", "liechtenstein": "LIE", "chinese taipei": "TPE",
}
_COUNTRY_ITEMS_SORTED = sorted(COUNTRY_TO_NOC.items(), key=lambda kv: len(kv[0]), reverse=True)

_MONTHS_EN = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_MONTH_RE_PART = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_NON_ATHLETE_RE = re.compile(r"[€$£¥%]|\b(?:\d+(?:st|nd|rd|th)|pts?|points?|eur|usd|chf)\b|^\s*[\d,.\s]+\s*$", re.I)


def _country_to_noc(txt):
    low = re.sub(r"[^a-zà-ü0-9'\s.-]", " ", (txt or "").lower()).strip()
    if not low:
        return ""
    if re.fullmatch(r"[a-z]{3}", low) and low.upper() in COUNTRY_TO_NOC.values():
        return low.upper()
    for k, v in _COUNTRY_ITEMS_SORTED:
        if re.search(rf"(?:^|\b){re.escape(k)}(?:\b|$)", low):
            return v
    return ""


def _infer_season_year(m_num, explicit_yr, season_start_yr):
    if explicit_yr:
        return int(explicit_yr)
    return season_start_yr if m_num >= 8 else (season_start_yr + 1)


def _parse_wiki_date(txt, default_year=None):
    if default_year is None:
        default_year = NOW.year if NOW.month >= 8 else (NOW.year - 1)
    s = re.sub(r"\[[^\]]*\]", "", (txt or "").strip())
    if not s:
        return None
    m_iso = re.search(r"\b(202\d)-(\d{2})-(\d{2})\b", s)
    if m_iso:
        return m_iso.group(0)

    # Intervallo cross-mese EN: "October 30 – November 1, 2026" -> data finale
    m_cm = re.search(rf"\b{_MONTH_RE_PART}\s+\d{{1,2}}\s*[–—-]\s*{_MONTH_RE_PART}\s+(\d{{1,2}})(?:,\s*(202\d))?\b", s, re.I)
    if m_cm:
        try:
            m_num = _MONTHS_EN[m_cm.group(2).lower()[:4] if m_cm.group(2).lower().startswith("sept") else m_cm.group(2).lower()[:3]]
            yr = _infer_season_year(m_num, m_cm.group(4), default_year)
            return datetime(yr, m_num, int(m_cm.group(3))).strftime("%Y-%m-%d")
        except Exception:
            pass

    # Intervallo stesso mese EN: "November 27–29, 2026" -> data finale
    m_sm = re.search(rf"\b{_MONTH_RE_PART}\s+\d{{1,2}}\s*[–—-]\s*(\d{{1,2}})(?:,\s*(202\d))?\b", s, re.I)
    if m_sm:
        try:
            m_num = _MONTHS_EN[m_sm.group(1).lower()[:4] if m_sm.group(1).lower().startswith("sept") else m_sm.group(1).lower()[:3]]
            yr = _infer_season_year(m_num, m_sm.group(3), default_year)
            return datetime(yr, m_num, int(m_sm.group(2))).strftime("%Y-%m-%d")
        except Exception:
            pass

    # Intervallo giorno-mese EU: "27–29 November 2026" o "30 October – 1 November 2026" -> data finale
    m_eucm = re.search(rf"\b\d{{1,2}}\s+{_MONTH_RE_PART}\s*[–—-]\s*(\d{{1,2}})\s+{_MONTH_RE_PART}(?:\s+(202\d))?\b", s, re.I)
    if m_eucm:
        try:
            m_num = _MONTHS_EN[m_eucm.group(3).lower()[:4] if m_eucm.group(3).lower().startswith("sept") else m_eucm.group(3).lower()[:3]]
            yr = _infer_season_year(m_num, m_eucm.group(4), default_year)
            return datetime(yr, m_num, int(m_eucm.group(2))).strftime("%Y-%m-%d")
        except Exception:
            pass

    m_eusm = re.search(rf"\b\d{{1,2}}\s*[–—-]\s*(\d{{1,2}})\s+{_MONTH_RE_PART}(?:\s+(202\d))?\b", s, re.I)
    if m_eusm:
        try:
            m_num = _MONTHS_EN[m_eusm.group(2).lower()[:4] if m_eusm.group(2).lower().startswith("sept") else m_eusm.group(2).lower()[:3]]
            yr = _infer_season_year(m_num, m_eusm.group(3), default_year)
            return datetime(yr, m_num, int(m_eusm.group(1))).strftime("%Y-%m-%d")
        except Exception:
            pass

    # Data singola: "12 December 2026" / "December 12, 2026"
    m1 = re.search(rf"\b(\d{{1,2}})\s+{_MONTH_RE_PART}(?:\s+(202\d))?\b", s, re.I)
    if m1:
        try:
            m_num = _MONTHS_EN[m1.group(2).lower()[:4] if m1.group(2).lower().startswith("sept") else m1.group(2).lower()[:3]]
            yr = _infer_season_year(m_num, m1.group(3), default_year)
            return datetime(yr, m_num, int(m1.group(1))).strftime("%Y-%m-%d")
        except Exception:
            pass
    m2 = re.search(rf"\b{_MONTH_RE_PART}\s+(\d{{1,2}})(?:,\s*(202\d))?\b", s, re.I)
    if m2:
        try:
            m_num = _MONTHS_EN[m2.group(1).lower()[:4] if m2.group(1).lower().startswith("sept") else m2.group(1).lower()[:3]]
            yr = _infer_season_year(m_num, m2.group(3), default_year)
            return datetime(yr, m_num, int(m2.group(2))).strftime("%Y-%m-%d")
        except Exception:
            pass
    return None


def _extract_noc_from_element(el):
    if el is None:
        return ""
    for img in el.find_all("img"):
        alt = (img.get("alt") or "").strip()
        if alt:
            noc = _country_to_noc(alt)
            if noc:
                return noc
        src = unquote(img.get("src") or img.get("data-src") or "")
        m_flag = re.search(r"Flag_of_(?:the_)?([^./()]+?)(?:\.|_\()", src, re.I)
        if m_flag:
            noc = _country_to_noc(m_flag.group(1).replace("_", " "))
            if noc:
                return noc
    for sp in el.find_all(["span", "a"]):
        for attr in ("title", "aria-label"):
            val = (sp.get(attr) or "").strip()
            if val:
                noc = _country_to_noc(val)
                if noc:
                    return noc
        href = unquote(sp.get("href") or "")
        m_hf = re.search(r"File:Flag_of_(?:the_)?([^./()]+)", href, re.I)
        if m_hf:
            noc = _country_to_noc(m_hf.group(1).replace("_", " "))
            if noc:
                return noc
    txt = re.sub(r"\[[^\]]*\]", "", el.get_text(" ", strip=True))
    m_noc = re.search(r"[\[(]([A-Z]{3})[\])]", txt)
    if m_noc and m_noc.group(1) in COUNTRY_TO_NOC.values():
        return m_noc.group(1)
    return _country_to_noc(txt)


def _parse_wiki_athlete_cell(td):
    if td is None:
        return "", "", False
    cell_copy = BeautifulSoup(str(td), "html.parser")
    for sup in cell_copy.find_all(["sup", "style"]):
        sup.decompose()

    noc = _extract_noc_from_element(cell_copy)
    raw_txt = re.sub(r"\s+", " ", cell_copy.get_text(" ", strip=True)).strip()
    if not raw_txt or raw_txt in ("-", "—", "–", "N/A", "TBD", "Cancelled", "Canceled"):
        return "", noc, False
    if _NON_ATHLETE_RE.search(raw_txt):
        return "", "", False

    # Caso team/staffetta con nomi numerati ("Norway I: 1. Lars Heggen 2. Johannes Høsflot Klæbo")
    if re.search(r"\b1\.\s*[A-Z]", raw_txt) and re.search(r"\b2\.\s*[A-Z]", raw_txt):
        players = re.findall(r"\b\d+\.\s*([A-ZÀ-ÖØ-Þ][^\d,;()]{2,35}?)(?=\s+\d+\.|$)", raw_txt)
        team_label = re.split(r"\s*\b1\.", raw_txt, maxsplit=1)[0].strip(" :")
        if players:
            clean_pl = [re.sub(r"\s*\([^)]*\)", "", p).strip() for p in players[:2]]
            lbl = f"{team_label} ({' / '.join(clean_pl)})" if team_label else " / ".join(clean_pl)
            return lbl[:70], noc, True

    links = [
        a for a in cell_copy.find_all("a")
        if a.get_text(strip=True) and "flagicon" not in " ".join(a.parent.get("class", []) if a.parent else [])
    ]
    main_txt = links[0].get_text(" ", strip=True) if links else raw_txt
    name = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", main_txt).strip()
    name = re.sub(r"\s+", " ", name).strip(" ,.-")
    if not name or _NON_ATHLETE_RE.search(name):
        return "", "", False

    is_team = bool(_country_to_noc(re.sub(r"\s+(?:I{1,3}|[12])$", "", name)))
    if not noc and is_team:
        noc = _country_to_noc(re.sub(r"\s+(?:I{1,3}|[12])$", "", name))
    return name, noc, is_team


def _expand_wiki_table(tbl):
    """Espande correttamente rowspan e colspan di una wikitable in una griglia 2D."""
    grid = []
    pending = {}  # (r_idx, c_idx) -> (cell_tag, is_colspan_continuation)
    rows = tbl.find_all("tr")
    for r_idx, tr in enumerate(rows):
        row_cells = []
        c_idx = 0
        cells = tr.find_all(["th", "td"], recursive=False)
        if not cells:
            continue
        it_cells = iter(cells)
        while True:
            if (r_idx, c_idx) in pending:
                tag, _ = pending.pop((r_idx, c_idx))
                row_cells.append(tag)
                c_idx += 1
                continue
            try:
                cell = next(it_cells)
            except StopIteration:
                break
            try:
                rs = max(1, int(cell.get("rowspan") or 1))
            except Exception:
                rs = 1
            try:
                cs = max(1, int(cell.get("colspan") or 1))
            except Exception:
                cs = 1
            for dc in range(cs):
                col_pos = c_idx + dc
                tag_ref = cell if dc == 0 else None
                row_cells.append(tag_ref)
                for dr in range(1, rs):
                    pending[(r_idx + dr, col_pos)] = (tag_ref, dc > 0)
            c_idx += cs
        if row_cells:
            grid.append((tr, row_cells))
    return grid


def _clean_wiki_venue(v_txt, season_start_yr):
    v = re.sub(r"\[[^\]]*\]", "", v_txt or "").strip()
    v = re.sub(r"\([^)]*\d+%[^)]*\)", "", v)
    v = re.sub(r"\s+", " ", v).strip(" ,.-")
    if not v or _parse_wiki_date(v, season_start_yr):
        return ""
    for cname in sorted(COUNTRY_TO_NOC.keys(), key=len, reverse=True):
        if len(cname) >= 4 and v.lower().startswith(cname + " ") and len(v) > len(cname) + 3:
            v = v[len(cname):].strip(" ,.-")
            break
    return v


def _clean_wiki_race_name(ev_txt, default_lbl):
    s = re.sub(r"\[[^\]]*\]", "", ev_txt or "").strip()
    s = re.sub(r"\s+", " ", s)
    if not s:
        return default_lbl
    s = re.sub(r"\b(DH|SL|GS|SG|AC|KB)\s+\d{2,4}\b", r"\1", s, flags=re.I)
    m_code = re.fullmatch(r"(DH|SL|GS|SG|AC|KB)(?:\s*\(([MF])\))?", s, re.I)
    if m_code:
        code_map = {"DH": "Discesa Libera", "SL": "Slalom", "GS": "Slalom Gigante", "SG": "Super-G", "AC": "Combinata", "KB": "Combinata"}
        base = code_map.get(m_code.group(1).upper(), m_code.group(1).upper())
        return f"{base} ({m_code.group(2)})" if m_code.group(2) else base
    return s


def _parse_wiki_season_races(url, sport_name, comp_label):
    out = []
    season_start_yr = NOW.year if NOW.month >= 8 else (NOW.year - 1)
    try:
        r = http_get(url, headers=WIKI_HEADERS, timeout=16, impersonate=False)
        if r.status_code != 200:
            return out
        sp = BeautifulSoup(r.text, "html.parser")
        tables = sp.find_all("table", class_="wikitable")

        # Pass 1: raccoglie mappa Evento -> Data dalle tabelle calendario/tappe (es. Grand Prix)
        event_dates_map = {}
        for tbl in tables:
            grid = _expand_wiki_table(tbl)
            if len(grid) < 2:
                continue
            hdrs = [re.sub(r"\s+", " ", c.get_text(" ", strip=True) if c else "").lower() for c in grid[0][1]]
            c_dt = next((i for i, h in enumerate(hdrs) if "date" in h), -1)
            c_ev = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("event", "competition", "stage", "grand prix", "venue", "location"))), -1)
            if c_dt >= 0 and c_ev >= 0:
                for _, cells in grid[1:]:
                    if c_dt < len(cells) and c_ev < len(cells) and cells[c_dt] and cells[c_ev]:
                        dt_found = _parse_wiki_date(cells[c_dt].get_text(" ", strip=True), season_start_yr)
                        ev_key = re.sub(r"\[[^\]]*\]", "", cells[c_ev].get_text(" ", strip=True)).lower().strip()
                        if dt_found and ev_key and len(ev_key) >= 4:
                            event_dates_map[ev_key] = dt_found
                            ev_key_noyr = re.sub(r"\b202\d(?:[–-]2\d)?\b", "", ev_key).strip()
                            if len(ev_key_noyr) >= 4:
                                event_dates_map.setdefault(ev_key_noyr, dt_found)

        # Pass 2: tabelle podi
        for tbl in tables:
            grid = _expand_wiki_table(tbl)
            if len(grid) < 2:
                continue

            # Controllo doppia riga intestazione se presente rowspan
            has_rs2 = any(int(th.get("rowspan") or 1) >= 2 for th in grid[0][0].find_all("th") if th.get("rowspan"))
            if has_rs2 and len(grid) >= 3:
                hdrs = []
                for idx in range(max(len(grid[0][1]), len(grid[1][1]))):
                    p0 = grid[0][1][idx].get_text(" ", strip=True) if idx < len(grid[0][1]) and grid[0][1][idx] else ""
                    p1 = grid[1][1][idx].get_text(" ", strip=True) if idx < len(grid[1][1]) and grid[1][1][idx] else ""
                    hdrs.append(re.sub(r"\s+", " ", f"{p0} {p1}").strip().lower())
                data_start = 2
            else:
                hdrs = [re.sub(r"\s+", " ", c.get_text(" ", strip=True) if c else "").lower() for c in grid[0][1]]
                data_start = 1

            hdr_joined = " | ".join(hdrs)
            col_date = next((i for i, h in enumerate(hdrs) if "date" in h), -1)
            col_venue = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("venue", "location", "place", "resort", "city", "site"))), -1)
            col_event = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("event", "discipline", "type", "distance", "race", "hill", "competition"))), -1)
            col_1st = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("winner", "1st", "gold", "first"))), -1)
            col_2nd = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("second", "2nd", "silver", "runner-up"))), -1)
            col_3rd = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("third", "3rd", "bronze"))), -1)

            if col_1st == -1 or (col_2nd == -1 and col_3rd == -1):
                continue
            # Esclude tabelle montepremi / distribuzione punti (es. "Prize money", "1st | 2nd | 3rd | 4th | 5th")
            if any(k in hdr_joined for k in ("prize", "payout", "money", "distribution", "points")) or (any("4th" in h or "5th" in h for h in hdrs) and col_date == -1):
                continue

            sec_heading = ""
            prev_h = tbl.find_previous(["h2", "h3", "h4"])
            if prev_h:
                sec_heading = re.sub(r"\[edit\]", "", prev_h.get_text(" ", strip=True)).strip()
            cap = tbl.find("caption")
            cap_txt = cap.get_text(" ", strip=True) if cap else ""
            heading_date = _parse_wiki_date(cap_txt, season_start_yr) or _parse_wiki_date(sec_heading, season_start_yr)
            if not heading_date and sec_heading:
                sec_low = sec_heading.lower()
                heading_date = next((d for k, d in event_dates_map.items() if k in sec_low), None)

            gen_hint = ""
            if re.search(r"\b(?:women|ladies)\b", f"{sec_heading} {cap_txt}", re.I):
                gen_hint = "D"
            elif re.search(r"\b(?:men)\b", f"{sec_heading} {cap_txt}", re.I):
                gen_hint = "U"
            elif re.search(r"\b(?:pair|ice\s*dance|mixed|team)\b", f"{sec_heading} {cap_txt}", re.I):
                gen_hint = "Misto"

            cur_date, cur_venue = heading_date, ""
            for tr, cells in grid[data_start:]:
                # Ignora righe di separazione / cancellazione con colspan largo
                if any(int(td.get("colspan") or 1) >= 4 for td in tr.find_all(["td", "th"], recursive=False)):
                    continue
                if len(cells) <= col_1st:
                    continue

                if col_date >= 0 and col_date < len(cells) and cells[col_date]:
                    d_parsed = _parse_wiki_date(cells[col_date].get_text(" ", strip=True), season_start_yr)
                    if d_parsed:
                        cur_date = d_parsed
                    else:
                        cur_date = heading_date

                if col_venue >= 0 and col_venue < len(cells) and cells[col_venue]:
                    v_cleaned = _clean_wiki_venue(cells[col_venue].get_text(" ", strip=True), season_start_yr)
                    if v_cleaned:
                        cur_venue = v_cleaned

                ev_raw = re.sub(r"\[[^\]]*\]", "", cells[col_event].get_text(" ", strip=True)).strip() if (col_event >= 0 and col_event < len(cells) and cells[col_event]) else ""
                ev_name = _clean_wiki_race_name(ev_raw, sec_heading or sport_name)

                # Se manca col_date, prova a risalire dalla mappa tappe tramite nome evento o luogo
                race_date = cur_date
                if col_date == -1:
                    ev_low = ev_raw.lower()
                    race_date = (
                        event_dates_map.get(ev_low)
                        or next((d for k, d in event_dates_map.items() if k in ev_low or ev_low in k), None)
                        or _parse_wiki_date(ev_raw, season_start_yr)
                        or heading_date
                    )
                if not race_date or race_date > NOW.strftime("%Y-%m-%d"):
                    continue

                w1, n1, team1 = _parse_wiki_athlete_cell(cells[col_1st])
                w2, n2, team2 = _parse_wiki_athlete_cell(cells[col_2nd]) if (col_2nd >= 0 and col_2nd < len(cells)) else ("", "", False)
                w3, n3, team3 = _parse_wiki_athlete_cell(cells[col_3rd]) if (col_3rd >= 0 and col_3rd < len(cells)) else ("", "", False)
                if not w1:
                    continue

                is_team_race = bool(team1 or team2 or team3 or re.search(r"\b(?:team|relay|staffetta|mixed\s+relay|ice\s+dance|pairs)\b", f"{ev_name} {sec_heading}", re.I))
                if gen_hint and not re.search(r"\((?:U|D|Misto)\)|\b(?:Men|Women|Ladies|Uomini|Donne|Pairs|Dance)\b", ev_name, re.I):
                    ev_name = f"{ev_name} ({gen_hint})"

                venue_lbl = cur_venue if cur_venue else (ev_name if "grand prix" in ev_name.lower() else "")
                comp_full = f"{comp_label} • {venue_lbl}" if venue_lbl and venue_lbl.lower() not in comp_label.lower() else comp_label
                has_ita = any(n == "ITA" for n in (n1, n2, n3))
                slug_id = re.sub(r"[^a-z0-9]+", "_", f"{sport_name}_{race_date}_{venue_lbl}_{ev_name}_{w1}".lower()).strip("_")[:95]
                out.append({
                    "id": slug_id,
                    "data": race_date,
                    "sport": sport_name,
                    "competizione": comp_full,
                    "luogo": venue_lbl,
                    "gara": ev_name,
                    "atleta": w1,
                    "naz": n1,
                    "argento": w2,
                    "naz2": n2,
                    "bronzo": w3,
                    "naz3": n3,
                    "has_ita": has_ita,
                    "is_team": is_team_race,
                })
    except Exception:
        pass
    return out


def _format_ibu_name(full_name):
    parts = (full_name or "").strip().split()
    if len(parts) >= 2 and parts[0].isupper():
        return f"{' '.join(parts[1:])} {parts[0].title()}"
    return (full_name or "").strip()


def _parse_biathlon_ibu_api():
    out = []
    season_yr = NOW.year if NOW.month >= 8 else (NOW.year - 1)
    season_id = f"{str(season_yr)[-2:]}{str(season_yr + 1)[-2:]}"
    try:
        r_ev = http_get(f"https://biathlonresults.com/modules/sportapi/api/Events?SeasonId={season_id}&Level=1", headers=HEADERS, timeout=14, impersonate=False)
        if r_ev.status_code != 200:
            return out
        events = [e for e in (r_ev.json() or []) if (e.get("StartDate") or "")[:10] <= NOW.strftime("%Y-%m-%d")]
        for ev in events:
            ev_id = ev.get("EventId")
            venue = (ev.get("ShortDescription") or ev.get("Description") or "").strip()
            r_cp = http_get(f"https://biathlonresults.com/modules/sportapi/api/Competitions?EventId={ev_id}", headers=HEADERS, timeout=14, impersonate=False)
            if r_cp.status_code != 200:
                continue
            for cp in (r_cp.json() or []):
                dt_s = (cp.get("StartTime") or "")[:10]
                if not dt_s or dt_s > NOW.strftime("%Y-%m-%d"):
                    continue
                race_id = cp.get("RaceId")
                desc = (cp.get("ShortDescription") or cp.get("Description") or "Biathlon").strip()
                is_team = bool(re.search(r"\b(?:relay|staffetta|mixed)\b", desc, re.I))
                r_res = http_get(f"https://biathlonresults.com/modules/sportapi/api/Results?RaceId={race_id}", headers=HEADERS, timeout=14, impersonate=False)
                if r_res.status_code != 200:
                    continue
                res_list = (r_res.json() or {}).get("Results") or []
                if len(res_list) < 3:
                    continue
                p1, p2, p3 = res_list[0], res_list[1], res_list[2]
                w1 = _format_ibu_name(p1.get("Name") or p1.get("ShortName"))
                w2 = _format_ibu_name(p2.get("Name") or p2.get("ShortName"))
                w3 = _format_ibu_name(p3.get("Name") or p3.get("ShortName"))
                n1, n2, n3 = (p1.get("Nat") or "").upper(), (p2.get("Nat") or "").upper(), (p3.get("Nat") or "").upper()
                if not w1:
                    continue
                slug_id = re.sub(r"[^a-z0-9]+", "_", f"biathlon_{dt_s}_{venue}_{desc}_{w1}".lower()).strip("_")[:95]
                out.append({
                    "id": slug_id,
                    "data": dt_s,
                    "sport": "Biathlon",
                    "competizione": f"Coppa del Mondo • {venue}" if venue else "Coppa del Mondo",
                    "luogo": venue,
                    "gara": desc,
                    "atleta": w1,
                    "naz": n1,
                    "argento": w2,
                    "naz2": n2,
                    "bronzo": w3,
                    "naz3": n3,
                    "has_ita": any(n == "ITA" for n in (n1, n2, n3)),
                    "is_team": is_team,
                })
    except Exception:
        pass
    return out


def _is_valid_olympic_record(g):
    if not isinstance(g, dict):
        return False
    w1, w2, w3 = (g.get("atleta") or "").strip(), (g.get("argento") or "").strip(), (g.get("bronzo") or "").strip()
    if not w1 or not g.get("data") or not g.get("sport"):
        return False
    if any(_NON_ATHLETE_RE.search(x) for x in (w1, w2, w3) if x):
        return False
    luogo = (g.get("luogo") or "").strip()
    if luogo and _parse_wiki_date(luogo, NOW.year if NOW.month >= 8 else (NOW.year - 1)):
        return False
    # Scarta vecchi record GP pattinaggio con data finta NOW (2026-12-12) se non sono Grand Prix Final
    if g.get("sport") == "Pattinaggio Artistico" and g.get("data") == "2026-12-12" and "final" not in f"{g.get('gara','')} {g.get('luogo','')}".lower():
        return False
    return True


def genera_sport_olimpici():
    print("🏔️ Raccolta risultati gare Sport Olimpici & Invernali (stagione corrente + classifica vittorie)...")
    s_yr = NOW.year if NOW.month >= 8 else (NOW.year - 1)
    season_wiki = f"{s_yr}–{str(s_yr + 1)[-2:]}"

    wiki_sources = [
        (f"https://en.wikipedia.org/wiki/{season_wiki}_FIS_Alpine_Ski_World_Cup", "Sci Alpino", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_FIS_Cross-Country_World_Cup", "Sci di Fondo", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_FIS_Ski_Jumping_World_Cup", "Salto con gli Sci", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_FIS_Nordic_Combined_World_Cup", "Combinata Nordica", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_FIS_Freestyle_Ski_World_Cup", "Sci Freestyle", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_FIS_Snowboard_World_Cup", "Snowboard", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_Bobsleigh_World_Cup", "Bob", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_Skeleton_World_Cup", "Skeleton", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_Luge_World_Cup", "Slittino", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_ISU_Speed_Skating_World_Cup", "Pattinaggio di Velocità", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_ISU_Short_Track_World_Tour", "Short Track", "World Tour"),
        (f"https://en.wikipedia.org/wiki/{season_wiki}_ISU_Grand_Prix_of_Figure_Skating", "Pattinaggio Artistico", "Grand Prix ISU"),
    ]

    nuove_gare = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = {ex.submit(_parse_wiki_season_races, u, sp, cp): sp for u, sp, cp in wiki_sources}
    futs[ex.submit(_parse_biathlon_ibu_api)] = "Biathlon"
    done, not_done = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        try:
            nuove_gare.extend(fut.result())
        except Exception:
            pass
    if not_done:
        skipped = [futs[f] for f in not_done]
        print(f"⚠️ Timeout parziale sport olimpici ({len(skipped)}): {', '.join(skipped)}")
    ex.shutdown(wait=False, cancel_futures=True)

    raw_storico = _load_json_dict(OLIMPICI_STORICO_FILE)
    storico = {k: v for k, v in raw_storico.items() if _is_valid_olympic_record(v)}
    purged = len(raw_storico) - len(storico)
    if purged > 0:
        print(f"🧹 Rimossi {purged} record non validi dallo storico olimpico")

    for g in nuove_gare:
        if _is_valid_olympic_record(g):
            storico[g["id"]] = g

    tutte_gare = sorted(storico.values(), key=lambda x: (x.get("data", ""), x.get("sport", ""), x.get("gara", "")), reverse=True)
    _save_json_dict(OLIMPICI_STORICO_FILE, storico)

    cutoff_14 = (NOW - timedelta(days=14)).strftime("%Y-%m-%d")
    gare_recenti = [g for g in tutte_gare if g.get("data", "") >= cutoff_14]

    wins = {}
    for g in tutte_gare:
        if g.get("is_team"):
            continue
        ath = (g.get("atleta") or "").strip()
        if not ath or _NON_ATHLETE_RE.search(ath) or _country_to_noc(ath):
            continue
        k = (ath, g.get("naz", ""), g.get("sport", ""))
        wins[k] = wins.get(k, 0) + 1
    classifica_vittorie = sorted(
        [{"atleta": k[0], "naz": k[1], "sport": k[2], "vittorie": v} for k, v in wins.items()],
        key=lambda x: (-x["vittorie"], x["atleta"]),
    )

    with open("sport_olimpici.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "aggiornato": NOW.strftime("%d/%m/%Y alle %H:%M"),
                "stagione": f"{s_yr}/{str(s_yr + 1)[-2:]}",
                "totale_gare_stagione": len(tutte_gare),
                "gare_recenti": gare_recenti,
                "classifica_vittorie": classifica_vittorie,
                "gare": tutte_gare,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"✅ sport_olimpici.json salvato: {len(gare_recenti)} gare recenti (14gg), {len(tutte_gare)} totali in stagione, {len(classifica_vittorie)} atleti in classifica")
    return tutte_gare


def main():
    genera_diritti_tv()
    genera_sport_olimpici()


if __name__ == "__main__":
    main()
