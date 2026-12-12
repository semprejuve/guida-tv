import concurrent.futures
import html as html_lib
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus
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
        return NOW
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
            return NOW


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
                if tit and lnk:
                    items.append({"titolo": tit, "link": lnk, "dt": _parse_pub_dt(pub), "desc": desc, "cats": cats})
        else:
            for ent in root.findall("./atom:entry", ns)[:limit]:
                tit = html_lib.unescape((ent.findtext("atom:title", namespaces=ns) or "").strip())
                lnk_el = ent.find("atom:link", ns)
                lnk = (lnk_el.attrib.get("href") if lnk_el is not None else "") or ""
                pub = (ent.findtext("atom:published", namespaces=ns) or ent.findtext("atom:updated", namespaces=ns) or "").strip()
                desc = ent.findtext("atom:summary", namespaces=ns) or ent.findtext("atom:content", namespaces=ns) or ""
                if tit and lnk:
                    items.append({"titolo": tit, "link": lnk, "dt": _parse_pub_dt(pub), "desc": desc, "cats": ""})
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
    patterns = [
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
    return patterns


def genera_diritti_tv():
    print("📰 Raccolta notizie Diritti TV mirata ai canali della guida (con traduzione IT)...")
    cutoff = NOW - timedelta(days=14)
    rights_kw = re.compile(
        r"\b(?:rights|diritti(?:\s+tv|\s+audiovisiv\w*)?|broadcast\w*|media\s+rights|tv\s+deal|pay[\s-]*tv|free[\s-]*to[\s-]*air|"
        r"in\s+chiaro|accordo|rinnov\w*|acquis\w*|bando|asta|assegnat\w*|emittent\w*|palinsest\w*|ascolti|audience|"
        r"sublicens\w*|simulcast|extension|renews?|secures?|retains?|lands?|snaps\s+up|deal)\b",
        re.I,
    )
    sport_ctx_kw = re.compile(
        r"\b(?:sport\w*|calcio|football|soccer|serie\s*a|serie\s*b|champions|europa\s+league|conference|premier\s+league|laliga|bundesliga|ligue\s*1|"
        r"nba|nfl|nhl|mlb|formula\s*1|\bf1\b|motogp|tennis|atp|wta|olimp\w*|olympic\w*|fifa|uefa|rugby|volley|ciclismo|golf|ufc|biathlon|ski|sci|winter)\b",
        re.I,
    )
    exclude_kw = re.compile(r"\b(?:probabili\s+formazioni|pagelle|oroscopo|meteo|gossip|sanremo|grande\s+fratello|isola\s+dei\s+famosi|podcast|promo\s+code|betting)\b", re.I)

    guide_patterns = _build_guide_channel_patterns()

    gn_guide = quote_plus('("DAZN" OR "Sky Sport" OR "Rai" OR "Eurosport" OR "Eurovision Sport" OR "Discovery" OR "Canal+" OR "BBC" OR "TNT Sports" OR "Movistar" OR "RTL" OR "ESPN" OR "ABEMA") (rights OR broadcast OR deal OR renewal OR "diritti tv") when:10d')
    gn_sb = quote_plus("site:sportbusiness.com (rights OR broadcast OR deal OR media) when:10d")
    gn_sc = quote_plus("site:sportcal.com (rights OR broadcast OR deal OR media) when:10d")

    sources = [
        ("Calcio e Finanza", "IT", "https://www.calcioefinanza.it/feed/"),
        ("Digital-News", "IT", "https://www.digital-news.it/rss/"),
        ("Broadband TV News", "EN", "https://www.broadbandtvnews.com/feed/"),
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
        if not items and src_name == "Digital-News":
            try:
                r = http_get("https://www.digital-news.it/news/", timeout=14, impersonate=True)
                if r.status_code == 200:
                    for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
                        h = a["href"]
                        t = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                        if "/news/" in h and len(t) >= 24:
                            items.append({"titolo": t, "link": h if h.startswith("http") else "https://www.digital-news.it" + h, "dt": NOW, "desc": "", "cats": ""})
            except Exception:
                pass
        for it in items:
            if it["dt"] < cutoff:
                continue
            tit_c = _clean_text(it["titolo"], 180)
            desc_c = _clean_text(it["desc"], 240)
            full = f"{tit_c} {desc_c} {it['cats']}"
            if exclude_kw.search(full):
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
# 2) SPORT OLIMPICI: PODI (TOP 3), NAZIONALITÀ, TEMPI, WR E VITTORIE ANNUALI
# ==============================================================================
COUNTRY_TO_NOC = {
    "italy": "ITA", "switzerland": "SUI", "austria": "AUT", "norway": "NOR", "sweden": "SWE",
    "france": "FRA", "germany": "GER", "united states": "USA", "canada": "CAN", "brazil": "BRA",
    "japan": "JPN", "china": "CHN", "people's republic of china": "CHN", "south korea": "KOR", "republic of korea": "KOR",
    "netherlands": "NED", "finland": "FIN", "slovenia": "SLO", "poland": "POL", "czech republic": "CZE", "czechia": "CZE",
    "great britain": "GBR", "united kingdom": "GBR", "australia": "AUS", "new zealand": "NZL",
    "russia": "AIN", "individual neutral athletes": "AIN", "belarus": "BLR", "albania": "ALB",
    "hungary": "HUN", "belgium": "BEL", "south africa": "RSA", "croatia": "CRO", "spain": "ESP",
    "latvia": "LAT", "estonia": "EST", "bulgaria": "BUL", "romania": "ROU", "slovakia": "SVK",
    "ukraine": "UKR", "kazakhstan": "KAZ", "denmark": "DEN", "turkey": "TUR", "israel": "ISR",
    "georgia": "GEO", "ireland": "IRL", "greece": "GRE", "andorra": "AND", "liechtenstein": "LIE",
    "monaco": "MON", "lithuania": "LTU", "portugal": "POR", "serbia": "SRB", "mexico": "MEX",
    "argentina": "ARG", "chile": "CHI", "colombia": "COL", "jamaica": "JAM", "kenya": "KEN", "ethiopia": "ETH",
    "uganda": "UGA", "botswana": "BOT", "morocco": "MAR", "india": "IND", "chinese taipei": "TPE",
    "hong kong": "HKG", "singapore": "SGP", "uzbekistan": "UZB", "kyrgyzstan": "KGZ",
}

MESI_EN_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def _country_to_noc(txt):
    low = re.sub(r"\s+", " ", (txt or "").strip()).lower()
    if low in COUNTRY_TO_NOC:
        return COUNTRY_TO_NOC[low]
    if re.match(r"^[a-z]{3}$", low):
        return low.upper()
    for k, v in COUNTRY_TO_NOC.items():
        if k in low:
            return v
    return ""


def _parse_wiki_date(txt, default_year):
    s = re.sub(r"\[[^\]]*\]", "", (txt or "")).strip()
    m1 = re.search(r"\b(\d{1,2})\s+(jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december)(?:\s+(202\d))?\b", s, re.I)
    if m1:
        yr = int(m1.group(3)) if m1.group(3) else default_year
        try:
            return datetime(yr, MESI_EN_MAP[m1.group(2).lower()], int(m1.group(1))).strftime("%Y-%m-%d")
        except Exception:
            pass
    m2 = re.search(r"\b(jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december)\s+(\d{1,2})(?:,\s*(202\d))?\b", s, re.I)
    if m2:
        yr = int(m2.group(3)) if m2.group(3) else default_year
        try:
            return datetime(yr, MESI_EN_MAP[m2.group(1).lower()], int(m2.group(2))).strftime("%Y-%m-%d")
        except Exception:
            pass
    return ""


def _parse_wiki_athlete_cell(td):
    if td is None:
        return "", "", "", False
    cell_copy = BeautifulSoup(str(td), "html.parser")
    for sup in cell_copy.find_all("sup"):
        sup.decompose()
    noc = ""
    for img in cell_copy.find_all("img"):
        alt = (img.get("alt") or "").strip()
        if alt:
            noc = _country_to_noc(alt)
            if noc:
                break
    if not noc:
        for sp in cell_copy.find_all("span", class_=re.compile(r"flagicon")):
            a = sp.find("a", title=True)
            if a:
                noc = _country_to_noc(a["title"])
                if noc:
                    break

    raw_txt = re.sub(r"\s+", " ", cell_copy.get_text(" ", strip=True)).strip()
    is_wr = bool(re.search(r"\bWR\b", raw_txt))
    if not noc:
        m_noc = re.search(r"\(([A-Z]{3})\)", raw_txt)
        if m_noc:
            noc = m_noc.group(1)

    tempo = ""
    m_tm = re.search(r"\b(\d{1,2}:\d{2}(?:\.\d{1,2})?|\d{2}\.\d{1,2}|\+\d+(?:\.\d{1,2})?)\b", raw_txt)
    if m_tm:
        tempo = m_tm.group(1)

    # Prefer explicit athlete link when present
    ath_name = ""
    links = [a for a in cell_copy.find_all("a") if a.get_text(strip=True) and not (a.find_parent("span", class_="flagicon")) and not _country_to_noc(a.get_text(strip=True))]
    if links:
        ath_name = re.sub(r"\s+", " ", links[0].get_text(" ", strip=True)).strip()
    if not ath_name:
        ath_name = raw_txt
        if noc:
            ath_name = re.sub(rf"\(\s*{re.escape(noc)}\s*\)", "", ath_name)
        for cname in COUNTRY_TO_NOC:
            if ath_name.lower().startswith(cname + " "):
                ath_name = ath_name[len(cname):].strip()
    ath_name = re.sub(r"\b(?:WR|OR|CR|NR|AR|ER|AM|OC|PB|SB)\b", "", ath_name)
    ath_name = re.sub(r"\b\d{1,2}:\d{2}(?:\.\d{1,2})?\b|\b\d{2}\.\d{1,2}\b|\(\s*\d+\s*\)", "", ath_name)
    ath_name = re.sub(r"\s+", " ", ath_name).strip(" ·,-–—:")
    if len(ath_name) < 3 or re.search(r"\b(?:cancelled|postponed|rescheduled|tbd|none\s+awarded|n/a)\b", ath_name, re.I):
        return "", "", "", False
    return ath_name, noc, tempo, is_wr


def _parse_biathlon_ibu_api():
    races_out = []
    seas_yr = NOW.year if NOW.month >= 9 else NOW.year - 1
    season_id = f"{seas_yr % 100:02d}{(seas_yr + 1) % 100:02d}"
    try:
        r_ev = http_get(f"https://biathlonresults.com/modules/sportapi/api/Events?SeasonId={season_id}&Level=1", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept": "application/json"}, timeout=12, impersonate=True)
        if r_ev.status_code != 200:
            return races_out
        events = r_ev.json()
        if not isinstance(events, list):
            return races_out
        today_str = NOW.strftime("%Y-%m-%d")
        past_events = [e for e in events if str(e.get("StartDate", ""))[:10] <= today_str]
        for ev in past_events[-3:]:
            eid = ev.get("EventId")
            place = (ev.get("ShortDescription") or ev.get("Organizer") or "").strip()
            if not eid:
                continue
            r_cmp = http_get(f"https://biathlonresults.com/modules/sportapi/api/Competitions?EventId={eid}", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept": "application/json"}, timeout=12, impersonate=True)
            if r_cmp.status_code != 200:
                continue
            comps = r_cmp.json()
            if not isinstance(comps, list):
                continue
            for c in comps:
                rid = c.get("RaceId")
                st_dt = str(c.get("StartTime") or "")[:10]
                if not rid or not st_dt or st_dt > today_str:
                    continue
                r_res = http_get(f"https://biathlonresults.com/modules/sportapi/api/Results?RaceId={rid}", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept": "application/json"}, timeout=12, impersonate=True)
                if r_res.status_code != 200 or not r_res.text.strip().startswith("{"):
                    continue
                res_list = (r_res.json().get("Results") or [])
                if len(res_list) < 3:
                    continue
                medals = ("oro", "argento", "bronzo")
                podio = []
                for idx, row in enumerate(res_list[:3]):
                    nm = (row.get("Name") or row.get("ShortName") or "").strip()
                    nat = (row.get("Nat") or "").strip().upper()
                    t_val = (row.get("TotalTime") or row.get("Behind") or "").strip()
                    if not nm:
                        break
                    podio.append({"pos": idx + 1, "medaglia": medals[idx], "atleta": nm, "naz": nat, "tempo": t_val, "wr": False})
                if len(podio) == 3:
                    desc_c = (c.get("ShortDescription") or c.get("Description") or "Gara Biathlon").strip()
                    desc_it = desc_c.replace("Women", "Donne").replace("Men", "Uomini").replace("Pursuit", "Inseguimento").replace("Relay", "Staffetta").replace("Mixed", "Mista").replace("Individual", "Individuale")
                    races_out.append({
                        "id": f"ibu_{rid}",
                        "data": st_dt,
                        "disciplina": "Biathlon",
                        "competizione": f"Coppa del Mondo • {place}" if place else "Coppa del Mondo",
                        "gara": desc_it,
                        "luogo": place,
                        "has_wr": False,
                        "has_ita": any(p["naz"] == "ITA" for p in podio),
                        "podio": podio,
                    })
    except Exception as e:
        print(f"⚠️ Errore API IBU Biathlon: {e}")
    return races_out


def _parse_wiki_season_races(url, disciplina, comp_label):
    races_out = []
    try:
        r = http_get(url, headers=WIKI_HEADERS, timeout=15, impersonate=False)
        if r.status_code != 200:
            return races_out
        sp = BeautifulSoup(r.text, "html.parser")
        today_str = NOW.strftime("%Y-%m-%d")
        season_start_yr = NOW.year if NOW.month >= 8 else NOW.year - 1
        m_yr = re.search(r"(202\d)", url)
        if m_yr:
            season_start_yr = int(m_yr.group(1))

        for tbl in sp.find_all("table", class_=re.compile(r"wikitable")):
            rows = tbl.find_all("tr")
            if len(rows) < 3:
                continue
            hdrs = [re.sub(r"\s+", " ", th.get_text(" ", strip=True)).strip().lower() for th in rows[0].find_all(["th", "td"])]
            col_date = next((i for i, h in enumerate(hdrs) if "date" in h), -1)
            col_venue = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("venue", "location", "place", "host"))), -1)
            col_event = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("event", "discipline", "race", "type", "distance"))), -1)
            col_1 = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("winner", "1st", "gold"))), -1)
            col_2 = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("second", "runner", "2nd", "silver"))), -1)
            col_3 = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("third", "3rd", "bronze"))), -1)
            col_time = next((i for i, h in enumerate(hdrs) if any(k in h for k in ("time", "score", "result"))), -1)
            if col_1 == -1 or col_2 == -1 or col_3 == -1:
                continue

            cur_venue, cur_date = "", ""
            # Handle rowspans simply by tracking active rowspan cells per column
            active_spans = {}
            for tr in rows[1:]:
                cells = []
                raw_cells = tr.find_all(["td", "th"])
                rc_idx = 0
                for c_i in range(max(len(hdrs), len(raw_cells) + len(active_spans))):
                    if c_i in active_spans and active_spans[c_i][0] > 0:
                        rem, saved_td = active_spans[c_i]
                        cells.append(saved_td)
                        active_spans[c_i] = (rem - 1, saved_td)
                    elif rc_idx < len(raw_cells):
                        td = raw_cells[rc_idx]
                        rc_idx += 1
                        cells.append(td)
                        rs = int(td.get("rowspan") or 1)
                        if rs > 1:
                            active_spans[c_i] = (rs - 1, td)
                if len(cells) <= max(col_1, col_2, col_3):
                    continue

                if col_date != -1 and col_date < len(cells):
                    d_txt = re.sub(r"\s+", " ", cells[col_date].get_text(" ", strip=True)).strip()
                    m_guess_yr = season_start_yr + 1 if re.search(r"\b(?:jan|feb|mar|apr)\b", d_txt, re.I) else season_start_yr
                    parsed_d = _parse_wiki_date(d_txt, m_guess_yr)
                    if parsed_d:
                        cur_date = parsed_d
                race_date = cur_date or NOW.strftime("%Y-%m-%d")
                if race_date > today_str:
                    continue

                if col_venue != -1 and col_venue < len(cells):
                    v_txt = re.sub(r"\[[^\]]*\]", "", re.sub(r"\s+", " ", cells[col_venue].get_text(" ", strip=True))).strip()
                    if v_txt and len(v_txt) >= 2:
                        cur_venue = v_txt
                ev_name = ""
                if col_event != -1 and col_event < len(cells):
                    ev_name = re.sub(r"\[[^\]]*\]", "", re.sub(r"\s+", " ", cells[col_event].get_text(" ", strip=True))).strip()
                if not ev_name:
                    ev_name = disciplina

                a1, n1, t1, wr1 = _parse_wiki_athlete_cell(cells[col_1])
                a2, n2, t2, wr2 = _parse_wiki_athlete_cell(cells[col_2])
                a3, n3, t3, wr3 = _parse_wiki_athlete_cell(cells[col_3])
                if not (a1 and a2 and a3):
                    continue
                if col_time != -1 and col_time < len(cells) and not t1:
                    time_txt = re.sub(r"\s+", " ", cells[col_time].get_text(" ", strip=True)).strip()
                    m_t = re.search(r"\b(\d{1,2}:\d{2}(?:\.\d{1,2})?|\d{2,3}\.\d{1,2})\b", time_txt)
                    if m_t:
                        t1 = m_t.group(1)
                    if re.search(r"\bWR\b", time_txt):
                        wr1 = True

                podio = [
                    {"pos": 1, "medaglia": "oro", "atleta": a1, "naz": n1, "tempo": t1, "wr": wr1},
                    {"pos": 2, "medaglia": "argento", "atleta": a2, "naz": n2, "tempo": t2, "wr": wr2},
                    {"pos": 3, "medaglia": "bronzo", "atleta": a3, "naz": n3, "tempo": t3, "wr": wr3},
                ]
                uid = re.sub(r"[^a-z0-9]+", "_", f"{disciplina}_{race_date}_{cur_venue}_{ev_name}_{a1}".lower())[:80]
                races_out.append({
                    "id": uid,
                    "data": race_date,
                    "disciplina": disciplina,
                    "competizione": f"{comp_label} • {cur_venue}" if cur_venue else comp_label,
                    "gara": ev_name,
                    "luogo": cur_venue,
                    "has_wr": wr1 or wr2 or wr3,
                    "has_ita": any(p["naz"] == "ITA" for p in podio),
                    "podio": podio,
                })
    except Exception:
        pass
    return races_out


def _translate_race_name(gara_en, disciplina):
    s = (gara_en or "").strip()
    reps = [
        (r"\bMen'?s\b", "Uomini"), (r"\bWomen'?s\b", "Donne"), (r"\bMixed\b", "Misto"),
        (r"\bDownhill\b", "Discesa Libera"), (r"\bGiant [Ss]lalom\b", "Slalom Gigante"),
        (r"\bCross[- ]country\b", "Sci di Fondo"), (r"\bSkiathlon\b", "Skiathlon"),
        (r"\bMass start\b", "Mass Start"), (r"\bPursuit\b", "Inseguimento"),
        (r"\bIndividual\b", "Individuale"), (r"\bRelay\b", "Staffetta"),
        (r"\bFreestyle\b", "Stile Libero"), (r"\bBackstroke\b", "Dorso"),
        (r"\bBreaststroke\b", "Rana"), (r"\bButterfly\b", "Farfalla"),
        (r"\bMedley\b", "Misti"), (r"\bSingles?\b", "Singolo"), (r"\bDoubles?\b", "Doppio"),
        (r"\bPairs?\b", "Coppie"), (r"\bIce dance\b", "Danza"),
        (r"\bLarge hill\b", "Trampolino Lungo"), (r"\bNormal hill\b", "Trampolino Normale"),
        (r"\bSki flying\b", "Volo con gli Sci"), (r"\bMonobob\b", "Monobob"),
        (r"\bTwo-man\b", "Bob a 2"), (r"\bFour-man\b", "Bob a 4"), (r"\bTwo-woman\b", "Bob a 2 Donne"),
    ]
    for pat, repl in reps:
        s = re.sub(pat, repl, s)
    return re.sub(r"\s+", " ", s).strip() or disciplina


def genera_sport_olimpici():
    print("🏅 Raccolta podi reali Sport Olimpici (Top 3 + Nazionalità + Tempi + WR + Contatore Annuale)...")
    yr_cur = NOW.year
    seas_start = yr_cur if NOW.month >= 8 else yr_cur - 1
    seas_slug = f"{seas_start}%E2%80%93{(seas_start + 1) % 100:02d}"

    wiki_sources = [
        (f"https://en.wikipedia.org/wiki/{seas_slug}_FIS_Alpine_Ski_World_Cup", "Sci Alpino", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_FIS_Cross-Country_World_Cup", "Sci di Fondo", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_FIS_Ski_Jumping_World_Cup", "Salto con gli Sci", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_FIS_Nordic_Combined_World_Cup", "Combinata Nordica", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_FIS_Freestyle_Ski_World_Cup", "Sci Freestyle", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_FIS_Snowboard_World_Cup", "Snowboard", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_Luge_World_Cup", "Slittino", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_Skeleton_World_Cup", "Skeleton", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_Bobsleigh_World_Cup", "Bob", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_ISU_Speed_Skating_World_Cup", "Speed Skating", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_ISU_Short_Track_World_Tour", "Short Track", "World Tour"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_ISU_Grand_Prix_of_Figure_Skating", "Pattinaggio Artistico", "Grand Prix ISU"),
        (f"https://en.wikipedia.org/wiki/{seas_slug}_Grand_Prix_of_Figure_Skating_Final", "Pattinaggio Artistico", "Finale Grand Prix"),
        (f"https://en.wikipedia.org/wiki/{yr_cur}_World_Aquatics_Swimming_Championships_(25_m)", "Nuoto", "Mondiali Vasca Corta"),
        (f"https://en.wikipedia.org/wiki/{yr_cur}_World_Aquatics_Swimming_World_Cup", "Nuoto", "Coppa del Mondo"),
        (f"https://en.wikipedia.org/wiki/{yr_cur}_Diamond_League", "Atletica", "Diamond League"),
    ]

    nuove_gare = []
    nuove_gare.extend(_parse_biathlon_ibu_api())

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = [ex.submit(_parse_wiki_season_races, u, d, c) for u, d, c in wiki_sources]
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        try:
            nuove_gare.extend(fut.result())
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    # Carica e aggiorna storico persistente per il contatore vittorie annuale
    storico = _load_json_dict(OLIMPICI_STORICO_FILE)
    for g in nuove_gare:
        g["gara"] = _translate_race_name(g.get("gara", ""), g["disciplina"])
        storico[g["id"]] = g

    # Conserva storico dell'anno corrente (e anno precedente se siamo a gennaio)
    keep_years = {str(yr_cur)} if NOW.month >= 2 else {str(yr_cur), str(yr_cur - 1)}
    storico = {k: v for k, v in storico.items() if str(v.get("data", ""))[:4] in keep_years}
    _save_json_dict(OLIMPICI_STORICO_FILE, storico)

    tutte_gare = sorted(storico.values(), key=lambda x: (x.get("data", ""), x.get("disciplina", ""), x.get("gara", "")), reverse=True)

    # Contatore annuale delle vittorie (anno solare corrente) per atleta
    wins_map = {}
    for g in tutte_gare:
        if not str(g.get("data", "")).startswith(f"{yr_cur}-"):
            continue
        disc = g.get("disciplina", "")
        for p in g.get("podio", []):
            ath = (p.get("atleta") or "").strip()
            naz = (p.get("naz") or "").strip()
            if not ath or len(ath) < 3:
                continue
            wk = (ath.lower(), naz, disc)
            rec = wins_map.setdefault(wk, {
                "atleta": ath, "naz": naz, "disciplina": disc,
                "vittorie": 0, "argenti": 0, "bronzi": 0, "podi": 0, "wr": 0,
            })
            if p.get("pos") == 1:
                rec["vittorie"] += 1
            elif p.get("pos") == 2:
                rec["argenti"] += 1
            elif p.get("pos") == 3:
                rec["bronzi"] += 1
            rec["podi"] += 1
            if p.get("wr"):
                rec["wr"] += 1

    classifica_vittorie = sorted(
        [v for v in wins_map.values() if v["vittorie"] > 0 or v["podi"] >= 2],
        key=lambda x: (x["vittorie"], x["argenti"], x["bronzi"], x["wr"]),
        reverse=True,
    )[:120]

    payload = {
        "aggiornato": NOW.strftime("%d/%m/%Y alle %H:%M"),
        "anno": yr_cur,
        "gare": tutte_gare[:150],
        "classifica_vittorie": classifica_vittorie,
    }
    with open("sport_olimpici.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"✅ sport_olimpici.json salvato: {len(payload['gare'])} gare con Top 3 + {len(classifica_vittorie)} atleti nel contatore {yr_cur}")
    return payload


def main():
    genera_diritti_tv()
    genera_sport_olimpici()


if __name__ == "__main__":
    main()
