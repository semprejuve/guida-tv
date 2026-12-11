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
from dati_tv import HEADERS, NOW, ROME_TZ, YT_HEADERS, http_get, traduci_squadra_it

CACHE_PLAYERS_FILE = "cache_giocatori.json"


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
# 1) DIRITTI TV & MEDIA SPORTIVI
# ==============================================================================
def genera_diritti_tv():
    print("📰 Raccolta notizie Diritti TV & Media Sportivi...")
    cutoff = NOW - timedelta(days=14)
    rights_kw = re.compile(
        r"\b(?:rights|diritti(?:\s+tv|\s+audiovisiv\w*)?|broadcast\w*|media\s+rights|streaming|tv\s+deal|pay[\s-]*tv|free[\s-]*to[\s-]*air|"
        r"in\s+chiaro|accordo|rinnov\w*|acquis\w*|bando|asta|assegnat\w*|emittent\w*|palinsest\w*|ascolti|audience|"
        r"dazn|sky\s*sport|amazon|prime\s+video|netflix|apple\s+tv|youtube|espn|eurosport|discovery|hbo\s+max|paramount|canal\+|"
        r"viaplay|disney\+|rai|mediaset|la7|tv8|wbd|warner\s+bros|bein|movistar|sublicens\w*|simulcast)\b",
        re.I,
    )
    sport_ctx_kw = re.compile(
        r"\b(?:sport\w*|calcio|football|soccer|serie\s*a|serie\s*b|champions|europa\s+league|premier\s+league|laliga|bundesliga|ligue\s*1|"
        r"nba|nfl|nhl|mlb|formula\s*1|\bf1\b|motogp|tennis|atp|wta|olimp\w*|olympic\w*|fifa|uefa|rugby|volley|ciclismo|golf|ufc|boxe)\b",
        re.I,
    )
    exclude_kw = re.compile(r"\b(?:probabili\s+formazioni|pagelle|oroscopo|meteo|gossip|sanremo|grande\s+fratello|isola\s+dei\s+famosi)\b", re.I)

    gn_sb = quote_plus("site:sportbusiness.com (rights OR broadcast OR deal OR media) when:10d")
    gn_sc = quote_plus("site:sportcal.com (rights OR broadcast OR deal OR media) when:10d")
    sources = [
        ("Broadband TV News", "EN", "https://www.broadbandtvnews.com/feed/"),
        ("Calcio e Finanza", "IT", "https://www.calcioefinanza.it/feed/"),
        ("Digital-News", "IT", "https://www.digital-news.it/rss/"),
        ("SportBusiness", "EN", "https://www.sportbusiness.com/feed/"),
        ("SportBusiness", "EN", f"https://news.google.com/rss/search?q={gn_sb}&hl=en-GB&gl=GB&ceid=GB:en"),
        ("Sportcal", "EN", "https://www.sportcal.com/feed/"),
        ("Sportcal", "EN", f"https://news.google.com/rss/search?q={gn_sc}&hl=en-GB&gl=GB&ceid=GB:en"),
    ]

    def tag_news(txt_low):
        if re.search(r"\b(?:calcio|football|soccer|serie\s*a|premier|laliga|bundesliga|champions|uefa|fifa|lega)\b", txt_low):
            return "Calcio"
        if re.search(r"\b(?:formula\s*1|\bf1\b|motogp|motorsport)\b", txt_low):
            return "Motori"
        if re.search(r"\b(?:nba|euroleague|eurolega|nfl|nhl|mlb)\b", txt_low):
            return "Sport USA & Basket"
        if re.search(r"\b(?:olimp\w*|olympic|tennis|rugby|golf|cycling|ciclismo|winter)\b", txt_low):
            return "Olimpici & Altri"
        return "Media & OTT"

    out, seen_tit = [], set()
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
            tk = re.sub(r"[^\w]", "", tit_c.lower())[:55]
            if tk in seen_tit:
                continue
            seen_tit.add(tk)
            out.append({
                "data": it["dt"].strftime("%Y-%m-%d"),
                "ora": it["dt"].strftime("%H:%M"),
                "fonte": src_name,
                "lingua": lang,
                "categoria": tag_news(full.lower()),
                "titolo": tit_c,
                "riassunto": desc_c if desc_c and desc_c.lower() != tit_c.lower() else "",
                "link": it["link"],
                "_ts": int(it["dt"].timestamp()),
            })

    out.sort(key=lambda x: x["_ts"], reverse=True)
    for x in out:
        x.pop("_ts", None)
    out = out[:60]
    with open("diritti_tv.json", "w", encoding="utf-8") as f:
        json.dump({"aggiornato": NOW.strftime("%d/%m/%Y alle %H:%M"), "items": out}, f, ensure_ascii=False, indent=2)
    print(f"✅ diritti_tv.json salvato: {len(out)} notizie sui diritti sportivi")
    return out


# ==============================================================================
# 2) SPORT OLIMPICI: RISULTATI, RECORD & ITALIANI (VERSO LA 2028)
# ==============================================================================
def genera_sport_olimpici():
    print("🏅 Raccolta riassunti settimanali Sport Olimpici...")
    cutoff = NOW - timedelta(days=8)
    feeds = [
        ("OA Sport", "https://www.oasport.it/feed/"),
        ("OA Sport Nuoto", "https://www.oasport.it/category/nuoto/feed/"),
        ("OA Sport Atletica", "https://www.oasport.it/category/atletica/feed/"),
        ("OA Sport Sci Alpino", "https://www.oasport.it/category/sport-invernali/sci-alpino/feed/"),
        ("OA Sport Biathlon", "https://www.oasport.it/category/sport-invernali/biathlon/feed/"),
        ("OA Sport Sci di Fondo", "https://www.oasport.it/category/sport-invernali/sci-di-fondo/feed/"),
        ("OA Sport Pattinaggio", "https://www.oasport.it/category/sport-invernali/pattinaggio-di-figura/feed/"),
        ("OA Sport Scherma", "https://www.oasport.it/category/scherma/feed/"),
        ("OA Sport Ginnastica", "https://www.oasport.it/category/ginnastica/feed/"),
        ("FISI", "https://fisi.org/feed/"),
        ("Sportface", "https://www.sportface.it/feed/"),
    ]

    skip_re = re.compile(
        r"\b(?:sport\s+in\s+tv|dove\s+vedere|orari\s+tv|programma\s+tv|a\s+che\s+ora|quando\s+gioca|calciomercato|"
        r"pagelle|probabili\s+formazioni|calendario\s+serie\s*a|chi\s+[èe]\s+|stipendio|gossip|infortunio\s+shock)\b",
        re.I,
    )
    result_re = re.compile(
        r"\b(?:oro|argento|bronzo|medagli\w*|podio|vince|trionf\w*|conquista|domina|batte|record|primato|mondial\w*|"
        r"europe\w*|coppa\s+del\s+mondo|classifica|risultat\w*|finale|semifinale|qualific\w*|tempo|crono|punti|"
        r"second[oa]|terz[oa]|quart[oa]|quint[oa]|azzurr\w*|italia\w*|italbasket|italvolley|settebello|setterosa)\b",
        re.I,
    )
    record_re = re.compile(r"\b(?:record\s+(?:del\s+mondo|mondiale|europeo|italiano|olimpico)|primato\s+(?:mondiale|europeo|italiano)|world\s+record)\b", re.I)
    podio_it_re = re.compile(r"\b(?:oro|argento|bronzo|podio|medaglia|trionfo|trionfa|vince)\b", re.I)
    ita_re = re.compile(r"\b(?:itali\w*|azzurr\w*|sinner|paolini|musetti|paltrinieri|ceccon|martinenghi|quadarella|pilato|fabbri|tamberi|jacobs|furlani|battocletti|iapichino|diaz|goggia|brignone|bassino|paris|vinatzer|giacomel|wierer|vittozzi|pellegrino|chanloung|fischnaller|sighel|fontana|lollobrigida|ghiotti|conto|macorini|raffaeli|baldassarri|villa|magrini|d'amato|alice\s+d'amato|esposito|macchi|errigo|volpi|curatoli|samele|ficarra|santarelli|egonu|antropova|michieletto|giannelli|ganna|consonni|paternoster|guazzini|balsamo|longo\s+borghini|bacosi|rossi|pellielo|monna|maldini)\b", re.I)

    disciplines = [
        ("Nuoto & Tuffi", r"\b(?:nuoto|tuffi|vasca|stile\s+libero|dorso|rana|farfalla|delfino|misti|staffetta\s+\d+x|sincro|pallanuoto|settebello|setterosa|federnuoto)\b"),
        ("Atletica", r"\b(?:atletica|100m|200m|400m|800m|1500m|5000m|10000m|marcia|salto\s+in\s+(?:alto|lungo)|triplo|asta|peso|disco|giavellotto|martello|ostacoli|cross|mezza\s+maratona|diamond\s+league|fidal)\b"),
        ("Sci Alpino", r"\b(?:sci\s+alpino|slalom|gigante|super-?g|discesa\s+libera|combinata|val\s+gardena|alta\s+badia|cortina|bormio|val\s+d'is[èe]re|beaver\s+creek|st\.?\s*moritz)\b"),
        ("Biathlon & Sci Nordico", r"\b(?:biathlon|sci\s+di\s+fondo|fondo|salto\s+con\s+gli\s+sci|combinata\s+nordica|inseguimento|mass\s+start|tour\s+de\s+ski|davos|annecy|hochfilzen|anterselva)\b"),
        ("Freestyle, Snowboard & Bob", r"\b(?:snowboard|sci\s+freestyle|ski\s*cross|skicross|moguls|slopestyle|halfpipe|bob|skeleton|slittino|monobob)\b"),
        ("Pattinaggio", r"\b(?:pattinaggio|short\s+track|speed\s+skating|danza\s+sul\s+ghiaccio|programma\s+(?:corto|libero)|isu)\b"),
        ("Scherma", r"\b(?:scherma|fioretto|spada|sciabola|stoccata)\b"),
        ("Ginnastica", r"\b(?:ginnastica|ritmica|artistica|trampolino|trave|parallele|anelli|volteggio|corpo\s+libero)\b"),
        ("Ciclismo", r"\b(?:ciclismo|pista|ciclocross|cronometro|velodromo|inseguimento\s+a\s+squadre|omnium|madison)\b"),
        ("Volley & Basket Olimpico", r"\b(?:pallavolo|volley|italvolley|champions\s+league\s+(?:volley|femminile|maschile)|mondiale\s+per\s+club|pallacanestro|italbasket|fiba)\b"),
        ("Tiro, Canottaggio & Vela", r"\b(?:tiro\s+a\s+(?:segno|volo)|carabina|pistola|skeet|trap|fossa|canottaggio|canoa|kayak|vela|sollevamento\s+pesi|lotta|judo|taekwondo|pugilato|boxe\s+olimpic)\b"),
    ]

    items_out, seen_t = [], set()
    for src_name, url in feeds:
        for it in _fetch_rss_items(url, limit=25):
            if it["dt"] < cutoff:
                continue
            tit_c = _clean_text(it["titolo"], 175)
            desc_c = _clean_text(it["desc"], 240)
            full = f"{tit_c} {desc_c} {it['cats']}"
            if skip_re.search(full) or not result_re.search(full):
                continue
            disc = next((lbl for lbl, pat in disciplines if re.search(pat, full, re.I)), None)
            if not disc:
                continue
            tk = re.sub(r"[^\w]", "", tit_c.lower())[:52]
            if tk in seen_t:
                continue
            seen_t.add(tk)
            is_rec = bool(record_re.search(full))
            has_ita = bool(ita_re.search(full))
            is_podio = has_ita and bool(podio_it_re.search(full))
            items_out.append({
                "data": it["dt"].strftime("%Y-%m-%d"),
                "ora": it["dt"].strftime("%H:%M"),
                "disciplina": disc,
                "fonte": src_name.split()[0],
                "titolo": tit_c,
                "riassunto": desc_c if desc_c and desc_c.lower() != tit_c.lower() else "",
                "link": it["link"],
                "record": is_rec,
                "podio_ita": is_podio,
                "italiani": has_ita,
                "_ts": int(it["dt"].timestamp()),
            })

    items_out.sort(key=lambda x: (x["record"], x["podio_ita"], x["_ts"]), reverse=True)
    for x in items_out:
        x.pop("_ts", None)
    items_out = items_out[:90]

    by_disc = {}
    for x in items_out:
        d = by_disc.setdefault(x["disciplina"], {"disciplina": x["disciplina"], "totale": 0, "podi_ita": 0, "record": 0, "highlights": []})
        d["totale"] += 1
        if x["podio_ita"]:
            d["podi_ita"] += 1
        if x["record"]:
            d["record"] += 1
        if len(d["highlights"]) < 5:
            d["highlights"].append({"titolo": x["titolo"], "riassunto": x["riassunto"], "data": x["data"], "link": x["link"], "record": x["record"], "podio_ita": x["podio_ita"]})

    riassunti = sorted(by_disc.values(), key=lambda z: (z["record"] * 3 + z["podi_ita"] * 2 + z["totale"]), reverse=True)
    with open("sport_olimpici.json", "w", encoding="utf-8") as f:
        json.dump({"aggiornato": NOW.strftime("%d/%m/%Y alle %H:%M"), "riassunti": riassunti, "articoli": items_out}, f, ensure_ascii=False, indent=2)
    print(f"✅ sport_olimpici.json salvato: {len(riassunti)} discipline, {len(items_out)} risultati")
    return items_out


# ==============================================================================
# 3) CALCIO: GIOVANI TALENTI U21 & TOP PERFORMER (FOTMOB API REALE)
# ==============================================================================
def _load_player_cache():
    if os.path.exists(CACHE_PLAYERS_FILE):
        try:
            with open(CACHE_PLAYERS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _save_player_cache(cache):
    try:
        with open(CACHE_PLAYERS_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
    except Exception:
        pass


def _calc_age(birth_str):
    if not birth_str:
        return None
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(birth_str))
    if not m:
        return None
    yr, mo, dy = int(m.group(1)), int(m.group(2)), int(m.group(3))
    age = NOW.year - yr - ((NOW.month, NOW.day) < (mo, dy))
    return age if 15 <= age <= 45 else None


def genera_talenti_calcio():
    print("⚽ Analisi FotMob ultimi 5 giorni (Giovani Talenti U21 & Top Performer)...")
    ALLOWED_LEAGUES = re.compile(
        r"\b(?:serie\s*a|premier\s+league|laliga|bundesliga|ligue\s*1|eredivisie|liga\s+portugal|"
        r"champions\s+league|europa\s+league|conference\s+league|brasileir[ãa]o|serie\s*a\s*brazil|"
        r"liga\s+profesional|libertadores|sudamericana|world\s+cup\s+u-?(?:17|20)|youth\s+league)\b",
        re.I,
    )
    EXCL_LEAGUES = re.compile(r"\b(?:women|femminil|femenil|frauen|2\.\s*bundesliga|serie\s*b|championship|ligue\s*2|segunda)\b", re.I)

    matches_meta = []
    for off in range(0, 5):
        day_str = (NOW - timedelta(days=off)).strftime("%Y%m%d")
        try:
            r = http_get(f"https://www.fotmob.com/api/data/matches?date={day_str}&timezone=UTC", timeout=14, impersonate=True)
            if r.status_code != 200 or not r.text.strip().startswith("{"):
                continue
            for lg in (r.json().get("leagues") or []):
                lg_name = (lg.get("name") or "").strip()
                if not ALLOWED_LEAGUES.search(lg_name) or EXCL_LEAGUES.search(lg_name):
                    continue
                for mt in (lg.get("matches") or []):
                    st = mt.get("status") or {}
                    if not st.get("finished"):
                        continue
                    mid = mt.get("id")
                    h = traduci_squadra_it(((mt.get("home") or {}).get("name") or "").strip())
                    a = traduci_squadra_it(((mt.get("away") or {}).get("name") or "").strip())
                    sc = (st.get("scoreStr") or "").strip()
                    if mid and h and a:
                        matches_meta.append({"id": mid, "comp": lg_name, "match": f"{h} - {a}" + (f" ({sc})" if sc else ""), "data": (NOW - timedelta(days=off)).strftime("%Y-%m-%d")})
        except Exception:
            pass

    def extract_match_players(m_info):
        rows = []
        try:
            r = http_get(f"https://www.fotmob.com/api/data/matchDetails?matchId={m_info['id']}", timeout=14, impersonate=True)
            if r.status_code != 200 or not r.text.strip().startswith("{"):
                return rows
            data = r.json()
            content = data.get("content") or {}
            pstats = content.get("playerStats") or {}
            if not isinstance(pstats, dict):
                return rows
            for pid_s, pdata in pstats.items():
                if not isinstance(pdata, dict):
                    continue
                name = (pdata.get("name") or "").strip()
                team = traduci_squadra_it((pdata.get("teamName") or "").strip())
                if not name:
                    continue
                rating, goals, assists, mins = 0.0, 0, 0, 0
                for grp in (pdata.get("stats") or []):
                    st_dict = (grp.get("stats") or {}) if isinstance(grp, dict) else {}
                    for sk, sv in st_dict.items():
                        val = sv.get("stat", {}).get("value") if isinstance(sv, dict) else None
                        if val is None:
                            continue
                        sk_l = sk.lower()
                        try:
                            if "rating" in sk_l:
                                rating = float(val)
                            elif sk_l == "goals" or "top_stats.goals" in sk_l:
                                goals = int(val)
                            elif sk_l == "assists":
                                assists = int(val)
                            elif "minutes played" in sk_l or sk_l == "minutes_played":
                                mins = int(val)
                        except Exception:
                            pass
                if rating >= 7.5 or (goals + assists) >= 2:
                    rows.append({
                        "pid": str(pdata.get("id") or pid_s),
                        "nome": name,
                        "squadra": team,
                        "competizione": m_info["comp"],
                        "partita": m_info["match"],
                        "data": m_info["data"],
                        "voto": round(rating, 1),
                        "gol": goals,
                        "assist": assists,
                        "minuti": mins,
                    })
        except Exception:
            pass
        return rows

    all_perf = []
    if matches_meta:
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
        futs = [ex.submit(extract_match_players, m) for m in matches_meta[:35]]
        done, _ = concurrent.futures.wait(futs, timeout=40)
        for fut in done:
            try:
                all_perf.extend(fut.result())
            except Exception:
                pass
        ex.shutdown(wait=False, cancel_futures=True)

    all_perf.sort(key=lambda p: (p["voto"], p["gol"] * 2 + p["assist"]), reverse=True)
    cache = _load_player_cache()
    need_lookup = [p["pid"] for p in all_perf[:90] if p["pid"] not in cache]

    def fetch_player_meta(pid):
        try:
            rp = http_get(f"https://www.fotmob.com/api/data/playerData?id={pid}", timeout=10, impersonate=True)
            if rp.status_code == 200 and rp.text.strip().startswith("{"):
                pd = rp.json()
                birth = (pd.get("birthDate") or {}).get("utcTime") or ""
                pos = ((pd.get("positionDescription") or {}).get("primaryPosition") or {}).get("label") or ""
                nat = ((pd.get("meta") or {}).get("person") or {}).get("nationality") or ""
                age = None
                for inf in (pd.get("playerInformation") or []):
                    if str(inf.get("title", "")).lower() in ("age", "età") and isinstance(inf.get("value"), dict):
                        val_n = inf["value"].get("numberValue")
                        if val_n:
                            age = int(val_n)
                return pid, {"birth": birth[:10], "age": age, "pos": pos, "nat": nat}
        except Exception:
            pass
        return pid, None

    if need_lookup:
        ex_p = concurrent.futures.ThreadPoolExecutor(max_workers=8)
        futs_p = [ex_p.submit(fetch_player_meta, pid) for pid in list(dict.fromkeys(need_lookup))[:50]]
        done_p, _ = concurrent.futures.wait(futs_p, timeout=28)
        for fut in done_p:
            try:
                pid, meta = fut.result()
                if meta:
                    cache[pid] = meta
            except Exception:
                pass
        ex_p.shutdown(wait=False, cancel_futures=True)
        _save_player_cache(cache)

    giovani, top_perf = [], []
    seen_p = set()
    for p in all_perf:
        if p["pid"] in seen_p:
            continue
        seen_p.add(p["pid"])
        meta = cache.get(p["pid"]) or {}
        eta = _calc_age(meta.get("birth")) or meta.get("age")
        item = {**p, "eta": eta, "ruolo": meta.get("pos", "")}
        if p["voto"] >= 7.8 or (p["gol"] + p["assist"]) >= 2:
            if len(top_perf) < 25:
                top_perf.append(item)
        if eta is not None and eta <= 21 and (p["voto"] >= 7.3 or (p["gol"] + p["assist"]) >= 1):
            if len(giovani) < 25:
                giovani.append(item)

    scouting = []
    for rss_u in ("https://www.mondoprimavera.com/feed/", "https://www.ultimouomo.com/feed/"):
        for it in _fetch_rss_items(rss_u, limit=10):
            if it["dt"] >= NOW - timedelta(days=10):
                tit_c = _clean_text(it["titolo"], 150)
                if re.search(r"\b(?:talento|gioiello|under|u21|u20|u19|classe\s*200|giovane|prospetto|rivelazione|stella|mvp|gol|assist)\b", f"{tit_c} {it['desc']}", re.I):
                    scouting.append({"data": it["dt"].strftime("%Y-%m-%d"), "titolo": tit_c, "riassunto": _clean_text(it["desc"], 190), "link": it["link"]})

    with open("talenti_calcio.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "aggiornato": NOW.strftime("%d/%m/%Y alle %H:%M"),
                "giovani_talenti": giovani,
                "top_performer": top_perf,
                "scouting_news": scouting[:15],
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"✅ talenti_calcio.json salvato: {len(giovani)} U21 + {len(top_perf)} top performer + {len(scouting[:15])} news")


def main():
    genera_diritti_tv()
    genera_sport_olimpici()
    genera_talenti_calcio()


if __name__ == "__main__":
    main()
