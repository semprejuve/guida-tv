import concurrent.futures
import gzip
import html as html_lib
import io
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urljoin
import requests
from bs4 import BeautifulSoup
from dati_tv import *


def scarica_calendari_reali():
    print("📅 Scarico calendari reali (ESPN -10/+7 gg + OpenLigaDB + SportEventz + UK/US live)...")
    leagues = [
        ("soccer/ita.1", "Calcio", "Serie A"), ("soccer/ita.coppa_italia", "Calcio", "Coppa Italia"),
        ("soccer/eng.1", "Calcio", "Premier League"), ("soccer/eng.fa", "Calcio", "FA Cup"), ("soccer/eng.league_cup", "Calcio", "Coppa di Lega Inglese"),
        ("soccer/esp.1", "Calcio", "LaLiga"), ("soccer/esp.copa_del_rey", "Calcio", "Coppa del Re"),
        ("soccer/ger.1", "Calcio", "Bundesliga"), ("soccer/ger.dfb_pokal", "Calcio", "Coppa di Germania"),
        ("soccer/fra.1", "Calcio", "Ligue 1"), ("soccer/por.1", "Calcio", "Liga Portugal"),
        ("soccer/ned.1", "Calcio", "Eredivisie"), ("soccer/bel.1", "Calcio", "Campionato Belga"), ("soccer/tur.1", "Calcio", "Campionato Turco"),
        ("soccer/uefa.champions", "Calcio", "Champions League"), ("soccer/uefa.europa", "Calcio", "Europa League"),
        ("soccer/uefa.europa.conf", "Calcio", "Conference League"), ("soccer/uefa.nations", "Calcio", "Nations League"),
        ("soccer/bra.1", "Calcio", "Brasileirão"), ("soccer/arg.1", "Calcio", "Campionato Argentino"),
        ("soccer/conmebol.libertadores", "Calcio", "Coppa Libertadores"), ("soccer/conmebol.sudamericana", "Calcio", "Coppa Sudamericana"),
        ("soccer/fifa.world", "Calcio", "Mondiali"),
        ("basketball/nba", "Basket & NBA", "NBA"), ("basketball/mens-college-basketball", "Basket & NBA", "NCAA"),
        ("football/nfl", "Football Americano", "NFL"), ("football/college-football", "College Football", "NCAA Football"),
        ("hockey/nhl", "Hockey su ghiaccio", "NHL"),
        ("tennis/atp", "Tennis", "ATP"), ("tennis/wta", "Tennis", "WTA"),
    ]
    start_ref = MIN_DT - timedelta(days=10)
    months = sorted({(start_ref + timedelta(days=d)).strftime("%Y%m") for d in range(18)})
    fixtures = []
    sess = requests.Session()
    sess.headers.update({"User-Agent": HEADERS["User-Agent"]})

    def parse_espn_events(data, sport, comp_lbl):
        out = []
        for ev in data.get("events", []):
            if sport == "Tennis" and ev.get("groupings"):
                tourn_name = (ev.get("name") or comp_lbl).strip()
                for grp in ev.get("groupings", []):
                    for comp in grp.get("competitions", []):
                        dt_raw = comp.get("date") or ev.get("date") or ""
                        competitors = comp.get("competitors") or []
                        if not dt_raw or len(competitors) < 2: continue
                        t1 = ((competitors[0].get("athlete") or {}).get("displayName") or "").strip()
                        t2 = ((competitors[1].get("athlete") or {}).get("displayName") or "").strip()
                        if not t1 or not t2: continue
                        try: dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        except Exception: continue
                        if start_ref <= dt_rome <= MAX_DT:
                            out.append({"dt": dt_rome, "sport": "Tennis", "comp": tourn_name, "t1": t1, "t2": t2, "keys_list": [tuple(sorted((norm_team_py(t1), norm_team_py(t2))))], "team_keys": set()})
                continue

            dt_raw, comps = ev.get("date") or "", ev.get("competitions") or []
            if not dt_raw or not comps or len(comps[0].get("competitors") or []) < 2: continue
            competitors = comps[0]["competitors"]
            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            ht, at = home.get("team") or {}, away.get("team") or {}
            t1 = (ht.get("displayName") or ht.get("shortDisplayName") or "").strip()
            t2 = (at.get("displayName") or at.get("shortDisplayName") or "").strip()
            if not t1 or not t2: continue
            try: dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
            except Exception: continue
            if start_ref <= dt_rome <= MAX_DT:
                k_full = tuple(sorted((norm_team_py(t1), norm_team_py(t2))))
                s1, s2 = (ht.get("shortDisplayName") or ht.get("name") or t1), (at.get("shortDisplayName") or at.get("name") or t2)
                k_short = tuple(sorted((norm_team_py(s1), norm_team_py(s2))))
                t_keys = {norm_team_py(t1), norm_team_py(t2), norm_team_py(s1), norm_team_py(s2)}
                out.append({"dt": dt_rome, "sport": sport, "comp": comp_lbl, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": list({k_full, k_short}), "team_keys": t_keys})
        return out

    def fetch_espn(path, sport, comp_lbl, ym):
        out = []
        try:
            r = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?dates={ym}&limit=250", timeout=12)
            if r.ok: out.extend(parse_espn_events(r.json(), sport, comp_lbl))
            if not out and ym == NOW.strftime("%Y%m"):
                r2 = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?limit=200", timeout=12)
                if r2.ok: out.extend(parse_espn_events(r2.json(), sport, comp_lbl))
        except Exception:
            pass
        return out

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for fut in concurrent.futures.as_completed([ex.submit(fetch_espn, p, s, c, ym) for p, s, c in leagues for ym in months]):
            fixtures.extend(fut.result())

    for ol_slug, ol_comp in (("bl1", "Bundesliga"), ("dfb", "Coppa di Germania")):
        try:
            r = sess.get(f"https://api.openligadb.de/getmatchdata/{ol_slug}", timeout=12)
            if r.ok:
                for mt in r.json():
                    utc_s, t1, t2 = mt.get("matchDateTimeUTC") or "", ((mt.get("team1") or {}).get("teamName") or "").strip(), ((mt.get("team2") or {}).get("teamName") or "").strip()
                    if not utc_s or not t1 or not t2: continue
                    dt_rome = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                    if start_ref <= dt_rome <= MAX_DT:
                        k1, k2 = norm_team_py(t1), norm_team_py(t2)
                        fixtures.append({"dt": dt_rome, "sport": "Calcio", "comp": ol_comp, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}})
        except Exception:
            pass

    for lfotv_url in ("https://www.live-footballontv.com/live-football-on-tv.html", "https://www.live-footballontv.com/freeview-football-on-tv.html"):
        try:
            r = http_get(lfotv_url, timeout=15)
            if r.status_code != 200: continue
            cur_date = NOW.astimezone(LONDON_TZ).date()
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", raw).strip()
                md = re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(202\d)\b", ln.lower())
                if md:
                    m_uk = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12}[md.group(2)]
                    try: cur_date = datetime(int(md.group(3)), m_uk, int(md.group(1))).date()
                    except Exception: pass
                    continue
                mt = re.match(r"^(\d{2}):(\d{2})\s+(.+?)\s+(?:v|vs)\s+(.+)$", ln, re.I)
                if mt:
                    t1, t2 = mt.group(3).strip(), mt.group(4).strip()
                    dt_r = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                    if start_ref <= dt_r <= MAX_DT:
                        k1, k2 = norm_team_py(t1), norm_team_py(t2)
                        fixtures.append({"dt": dt_r, "sport": "Calcio", "comp": "", "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": set()})
        except Exception:
            pass

    for se_url in ("https://www.sporteventz.com/en/", "https://www.sporteventz.com/en/all-sports"):
        try:
            r = http_get(se_url, timeout=15)
            if r.status_code != 200: continue
            cur_date = NOW.date()
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", raw).strip()
                md = re.search(r"\b(\d{1,2})/(\d{1,2})/(202\d)\b", ln)
                if md and len(ln) < 35:
                    try: cur_date = datetime(int(md.group(3)), int(md.group(2)), int(md.group(1))).date()
                    except Exception: pass
                mt = re.match(r"^(\d{2}):(\d{2})\s+(.+)$", ln)
                if mt:
                    pair = extract_team_pair_py(mt.group(3))
                    if pair:
                        dt_r = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                        parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(mt.group(3)) or "", maxsplit=1)
                        if len(parts) == 2 and start_ref <= dt_r <= MAX_DT:
                            fixtures.append({"dt": dt_r, "sport": "", "comp": "", "t1": traduci_squadra_it(parts[0]), "t2": traduci_squadra_it(parts[1]), "keys_list": [pair], "team_keys": set()})
        except Exception:
            pass

    for day_off in (0, 1, 2):
        target_uk = (NOW.astimezone(LONDON_TZ) + timedelta(days=day_off)).date()
        try:
            r = http_get(f"https://www.wheresthematch.com/live-sport-on-tv/?showdatestart={target_uk.strftime('%Y%m%d')}", timeout=15)
            if r.status_code != 200: continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                mt = re.match(r"^(\d{2}):(\d{2})$", ln)
                if not mt or i == 0: continue
                cand = lines[i - 1]
                pair = extract_team_pair_py(cand)
                if pair:
                    dt_r = datetime(target_uk.year, target_uk.month, target_uk.day, int(mt.group(1)), int(mt.group(2)), tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                    parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(cand) or "", maxsplit=1)
                    if len(parts) == 2 and start_ref <= dt_r <= MAX_DT:
                        fixtures.append({"dt": dt_r, "sport": "", "comp": "", "t1": traduci_squadra_it(parts[0]), "t2": traduci_squadra_it(parts[1]), "keys_list": [pair], "team_keys": set()})
        except Exception:
            pass

    print(f"✅ Calendari reali caricati: {len(fixtures)} partite")
    return fixtures


def _parse_italian_article_date(text, fallback_dt):
    mesi = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12}
    m = re.search(r"\b(\d{1,2})[°º]?\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(202\d))?\b", (text or "").lower())
    if not m: return fallback_dt
    g, mese = int(m.group(1)), mesi[m.group(2)]
    anno = int(m.group(3)) if m.group(3) else fallback_dt.year
    if not m.group(3):
        if fallback_dt.month == 12 and mese == 1: anno += 1
        elif fallback_dt.month == 1 and mese == 12: anno -= 1
    try: return datetime(anno, mese, g, tzinfo=ROME_TZ)
    except Exception: return fallback_dt


def _extract_it_channels_and_delays(canali_txt, default_ora, sport_hint=""):
    low = (canali_txt or "").lower()
    delays, dirette = [], []
    if "tv8" in low:
        if re.search(r"\bdifferita\b|\breplica\b", low):
            m_d = re.search(r"(\d{1,2})[.:](\d{2})\s*(?:in\s+)?(?:differita|replica)\s+(?:su\s+)?tv8", low) or re.search(r"(?:differita|replica)\s+(?:su\s+)?tv8[^0-9]{0,20}(\d{1,2})[.:](\d{2})", low)
            delays.append((sport_hint, f"{int(m_d.group(1)):02d}:{m_d.group(2)}" if m_d else ""))
            if re.search(r"(?:diretta\s+tv\s+su\s+tv8|tv8[^.;,]{0,25}diretta)", low):
                dirette.append(("TV8", "https://tv8.it/streaming", default_ora))
        else:
            dirette.append(("TV8", "https://tv8.it/streaming", default_ora))

    channel_specs = [
        ("RaiPlay Sport 1", "https://www.raiplay.it/dirette/raiplaysport1", r"rai\s*play\s*sport\s*1"),
        ("RaiPlay Sport 2", "https://www.raiplay.it/dirette/raiplaysport2", r"rai\s*play\s*sport\s*2"),
        ("RaiPlay Sport 3", "https://www.raiplay.it/dirette/raiplaysport3", r"rai\s*play\s*sport\s*3"),
        ("Rai Sport", "https://www.raiplay.it/dirette/raisport", r"rai\s*sport(?:\s*hd)?"),
        ("Rai 1", "https://www.raiplay.it/dirette/rai1", r"\brai\s*1(?:\s*hd)?\b"),
        ("Rai 2", "https://www.raiplay.it/dirette/rai2", r"\brai\s*2(?:\s*hd)?\b"),
        ("Rai 3", "https://www.raiplay.it/dirette/rai3", r"\brai\s*3(?:\s*hd)?\b"),
        ("Cielo", "https://www.cielotv.it/streaming.html", r"\bcielo(?:\s*hd)?\b"),
        ("Nove", "https://www.nove.tv/", r"\bnove(?:\s*hd)?\b"),
        ("DMAX", "https://dmax.it/", r"\bdmax(?:\s*hd)?\b"),
        ("SuperTennis", "https://www.supertennis.tv/", r"\bsupertennis\b"),
        ("Sportitalia", "https://www.sportitalia.it/", r"\bsportitalia\b"),
        ("SoloCalcio", "https://www.sportitalia.it/", r"\bsolocalcio\b"),
        ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", r"\bitalia\s*1(?:\s*hd)?\b"),
        ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", r"\bcanale\s*5(?:\s*hd)?\b"),
        ("20 Mediaset", "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", r"\b20\s*mediaset\b|\bcanale\s*20\b"),
    ]
    for ch_name, ch_link, ch_pat in channel_specs:
        for m in re.finditer(ch_pat, low):
            prefix, suffix = low[max(0, m.start() - 55):m.start()], low[m.end():min(len(low), m.end() + 35)]
            if re.search(r"\bdifferita\b|\breplica\b", prefix) or re.search(r"\bdifferita\b|\breplica\b", suffix):
                delays.append((sport_hint, default_ora)); continue
            ora_ch = default_ora
            m_dalle = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", prefix) or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suffix)
            if m_dalle and 0 <= int(m_dalle.group(1)) <= 23 and 0 <= int(m_dalle.group(2)) <= 59:
                ora_ch = f"{int(m_dalle.group(1)):02d}:{m_dalle.group(2)}"
            dirette.append((ch_name, ch_link, ora_ch))
            break

    m_rp = re.search(r"\brai\s*play\b(?!\s*sport)", low)
    if m_rp:
        pref_rp, suff_rp = low[max(0, m_rp.start() - 55):m_rp.start()], low[m_rp.end():min(len(low), m_rp.end() + 35)]
        if not re.search(r"\bdifferita\b|\breplica\b", pref_rp) and not re.search(r"\bdifferita\b|\breplica\b", suff_rp):
            ora_rp = default_ora
            m_rp_t = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", pref_rp) or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suff_rp)
            if m_rp_t and 0 <= int(m_rp_t.group(1)) <= 23 and 0 <= int(m_rp_t.group(2)) <= 59:
                ora_rp = f"{int(m_rp_t.group(1)):02d}:{m_rp_t.group(2)}"
            dirette.append(("RaiPlay", "https://www.raiplay.it/dirette", ora_rp))
    return dirette, delays


def scarica_guide_italiane():
    eventi, tv8_differite, tv8_dirette, it_dates = [], [], [], set()
    print("🇮🇹 Scarico guide sportive italiane (OA Sport + Datasport + Sportface)...")

    def parse_article_lines(art_dt, lines, is_daily_schedule):
        date_str = art_dt.strftime("%Y-%m-%d")
        if is_daily_schedule: it_dates.add(date_str)
        cur_sport = ""
        for line in lines:
            if not is_daily_schedule and "tv8" not in line.lower(): continue
            m_time = re.match(r"^(?:non\s+prima\s+delle\s+|ore\s+|dalle\s+)?(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?\s*[,:]?\s+(.+)$", line, re.I)
            if m_time:
                ora_ev = f"{int(m_time.group(1)):02d}:{m_time.group(2)}"
                rest = m_time.group(3).strip()
                parts = re.split(r"\s+[–—]\s+", rest, maxsplit=1)
                if len(parts) != 2: parts = re.split(r"\s+-\s+", rest, maxsplit=1)
                if len(parts) != 2: continue
                ev_desc, canali_txt = parts[0].strip(), parts[1].strip()
            elif "diretta" in line.lower() and re.search(r"\bore\s+(\d{1,2})[.:](\d{2})", line.lower()):
                m_ds = re.search(r"^(.*?)\bore\s+(\d{1,2})[.:](\d{2})\s*[–—-]?\s*(.+?)\.\s*(diretta\s+.+)$", line, re.I)
                if not m_ds: continue
                ora_ev = f"{int(m_ds.group(2)):02d}:{m_ds.group(3)}"
                ev_desc, canali_txt = f"{m_ds.group(1).strip(' .')} {m_ds.group(4).strip()}".strip(), m_ds.group(5).strip()
            else:
                if re.match(r"^[A-ZÀ-Ÿ\s&]{3,25}\.$", line): cur_sport = line.rstrip(".")
                if "tv8" in line.lower() and re.search(r"\bdifferit", line.lower()):
                    m_tv8 = re.search(r"(\d{1,2})[.:](\d{2})", line)
                    tv8_differite.append((date_str, classifica_sport(line, line, False, paese="Italia") or "", f"{int(m_tv8.group(1)):02d}:{m_tv8.group(2)}" if m_tv8 else "", line.lower()))
                continue

            ev_full = f"{cur_sport} {ev_desc}".strip() if cur_sport and cur_sport.lower() not in ev_desc.lower() else ev_desc
            sport = classifica_sport(ev_full, ev_full, False, paese="Italia")
            if not sport or sport == "Match Sconosciuto":
                if "tv8" in canali_txt.lower() and re.search(r"\bdifferita\b|\breplica\b", canali_txt.lower()):
                    _, delays = _extract_it_channels_and_delays(canali_txt, ora_ev, "")
                    for sp_d, ora_d in delays: tv8_differite.append((date_str, sp_d, ora_d, f"{ev_full} {canali_txt}".lower()))
                continue

            dirette, delays = _extract_it_channels_and_delays(canali_txt, ora_ev, sport)
            for sp_d, ora_d in delays:
                if "tv8" in canali_txt.lower(): tv8_differite.append((date_str, sp_d, ora_d, f"{ev_full} {canali_txt}".lower()))
            if not is_daily_schedule: continue
            comp, ev_clean = arricchisci_epg(ev_full, "", "", "", sport, "Italia")
            for ch_name, ch_link, ora_ch in dirette:
                if ch_name == "TV8": tv8_dirette.append((date_str, sport, ora_ch))
                eventi.append({"data": date_str, "ora": ora_ch, "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "_live": True, "_raw": ev_full})

    oa_urls = set()
    try:
        r_tag = http_get("https://www.oasport.it/tag/sport-in-tv-oggi/", timeout=20)
        if r_tag.status_code == 200:
            for a in BeautifulSoup(r_tag.text, "html.parser").find_all("a", href=True):
                h = a["href"]
                if "oasport.it/" in h and ("sport-in-tv" in h.lower() or "tv8" in h.lower()): oa_urls.add(h)
    except Exception:
        pass

    for u in list(oa_urls)[:6]:
        try:
            rp = http_get(u, timeout=20)
            if rp.status_code != 200: continue
            sp = BeautifulSoup(rp.text, "html.parser")
            tit = (sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else "")
            art_dt = _parse_italian_article_date(tit, NOW)
            if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                lines = [re.sub(r"\s+", " ", x).strip() for x in (sp.find("article") or sp).get_text("\n").splitlines() if x.strip()]
                parse_article_lines(art_dt, lines, "sport in tv" in tit.lower())
        except Exception:
            pass

    if not oa_urls:
        for query in ("Sport+in+tv+oggi", "TV8+differita"):
            try:
                r = http_get(f"https://www.oasport.it/wp-json/wp/v2/posts?search={query}&orderby=date&order=desc&per_page=6", timeout=20)
                if r.status_code == 200 and r.text.strip().startswith("["):
                    for p in r.json():
                        tit = html_lib.unescape(BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True))
                        art_dt = _parse_italian_article_date(tit, NOW)
                        if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(p.get("content", {}).get("rendered", ""), "html.parser").get_text("\n").splitlines() if x.strip()]
                            parse_article_lines(art_dt, lines, "sport in tv" in tit.lower())
            except Exception:
                pass

    for tag_url, kw in (("https://www.datasport.it/sport-in-tv/", "sport-in-tv"), ("https://www.sportface.it/category/sport-in-tv/", "sport-in-tv")):
        try:
            r_t = http_get(tag_url, timeout=20)
            if r_t.status_code != 200: continue
            seen_ds = set()
            for a in BeautifulSoup(r_t.text, "html.parser").find_all("a", href=True):
                h = urljoin(tag_url, a["href"])
                if kw in h.lower() and h != tag_url and h not in seen_ds and not h.endswith("/feed/"):
                    seen_ds.add(h)
                    rp = http_get(h, timeout=18)
                    if rp.status_code == 200:
                        sp = BeautifulSoup(rp.text, "html.parser")
                        tit = (sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else "")
                        art_dt = _parse_italian_article_date(tit, NOW)
                        if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                            lines = [re.sub(r"\s+", " ", x).strip() for x in (sp.find("article") or sp).get_text("\n").splitlines() if x.strip()]
                            parse_article_lines(art_dt, lines, True)
                    if len(seen_ds) >= 3: break
        except Exception:
            pass

    print(f"✅ Guide Italiane: {len(eventi)} eventi diretti IT, {len(tv8_differite)} differite TV8")
    return eventi, tv8_differite, tv8_dirette, it_dates


def scarica_raiplay_sport():
    risultati = []
    print("🇮🇹 Controllo API ufficiali RaiPlay (dirette.json + RaiPlay Sport 1/2/3)...")
    try:
        r_dir = http_get("https://www.raiplay.it/dirette.json", timeout=15)
        if r_dir.status_code == 200 and r_dir.text.strip().startswith("{"):
            for item in r_dir.json().get("contents", []):
                ch_name = (item.get("channel") or item.get("name") or "").strip()
                if not re.search(r"rai\s*play\s*sport\s*[123]|rai\s*sport", ch_name, re.I): continue
                cur = item.get("currentItem") or {}
                tit, desc = (cur.get("name") or "").strip(), (cur.get("description") or "").strip()
                if tit and not re.search(r"palinsesto|nessuna trasmissione", tit, re.I):
                    sport = classifica_sport(tit, f"{tit} {desc}", True, paese="Italia")
                    if sport and sport != "Match Sconosciuto":
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia")
                        risultati.append({"data": NOW.strftime("%Y-%m-%d"), "ora": NOW.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": f"https://www.raiplay.it/dirette/{re.sub(r'\s+', '', ch_name.lower())}", "_live": True, "_raw": f"{tit} {desc}"})
    except Exception:
        pass

    for idx in (1, 2, 3):
        ch_name, ch_link = f"RaiPlay Sport {idx}", f"https://www.raiplay.it/dirette/raiplaysport{idx}"
        for d_off in range(7):
            dt_d = NOW + timedelta(days=d_off)
            d_api, d_iso = dt_d.strftime("%d-%m-%Y"), dt_d.strftime("%Y-%m-%d")
            found_day = False
            for slug in (f"RaiPlaySport{idx}", f"raiplaysport{idx}", f"rai-play-sport-{idx}"):
                if found_day: break
                try:
                    r = http_get(f"https://www.raiplay.it/palinsesto/app/old/{slug}/{d_api}.json", timeout=12)
                    if r.status_code == 200 and r.text.strip().startswith("{"):
                        evs = r.json().get("events", [])
                        if evs: found_day = True
                        for ev in evs:
                            tit = (ev.get("name") or ev.get("title") or "").strip()
                            sub = ((ev.get("program") or {}).get("name") or "").strip() if isinstance(ev.get("program"), dict) else ""
                            desc = (ev.get("description") or "").strip()
                            mt = re.search(r"(\d{2}):(\d{2})", (ev.get("hour") or ev.get("timePublished") or ""))
                            if not tit or not mt: continue
                            sport = classifica_sport(f"{tit} {sub}".strip(), f"{tit} {sub} {desc}".strip(), True, paese="Italia")
                            if sport and sport != "Match Sconosciuto":
                                comp, ev_clean = arricchisci_epg(tit, sub, desc, "", sport, "Italia")
                                risultati.append({"data": d_iso, "ora": f"{mt.group(1)}:{mt.group(2)}", "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "_live": True, "_raw": f"{tit} {sub} {desc}"})
                except Exception:
                    pass
    print(f"✅ RaiPlay Sport ufficiale: {len(risultati)} eventi")
    return risultati


def _is_tv8_differita(date_str, sport, title_low, has_live, dt, tv8_differite, tv8_dirette):
    if re.search(r"\bdifferit|\breplica\b|\bsintesi\b|\bhighlights\b", title_low): return True
    mins = dt.hour * 60 + dt.minute
    for d_str, sp_l, o_l in tv8_dirette:
        if d_str == date_str and (not sp_l or sp_l == sport) and abs(mins - (int(o_l[:2]) * 60 + int(o_l[3:]))) <= 60:
            return False
    for d_str, sp_d, o_d, info_d in tv8_differite:
        if d_str != date_str: continue
        if o_d and abs(mins - (int(o_d[:2]) * 60 + int(o_d[3:]))) <= 75: return True
        if sport in ("Formula 1", "MotoGP") and (sp_d == sport or sport.lower().replace(" ", "") in info_d.replace(" ", "")): return True
        if sport == "Calcio" and ("calcio" in info_d or "europa league" in info_d or "conference" in info_d): return True
    if sport in ("Formula 1", "MotoGP") and not has_live: return True
    if sport == "Calcio" and not has_live and (dt.hour >= 22 or dt.hour < 18): return True
    return False


def scarica_epg_paesi(tv8_differite=None, tv8_dirette=None, it_events=None, it_dates=None):
    risultati, golazo_found = [], 0
    tv8_differite, tv8_dirette = tv8_differite or [], tv8_dirette or []
    it_events, it_dates = it_events or [], it_dates or set()
    rai_sport_it_slots = {(e["data"], int(e["ora"][:2]) * 60 + int(e["ora"][3:])) for e in it_events if e.get("canale") == "Rai Sport"}

    def process_feed(paese_key, cfg):
        nonlocal golazo_found
        paese_base = cfg.get("paese_label", paese_key)
        ids_map, alias_map = {}, {}
        for nome_can, info in cfg["canali"].items():
            val = (nome_can, info["link"], info.get("paese_override", paese_base), info.get("sport_only", False))
            for cid_raw in info.get("ids", []): ids_map[cid_raw.strip().lower()] = val
            for al in info.get("alias", []): alias_map[re.sub(r"\s+", " ", al.strip().lower())] = val

        print(f"📡 Scarico guida TV per {paese_key}...")
        try:
            resp = requests.get(cfg["epg_url"], timeout=90, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
        except Exception as e:
            print(f"⚠️ Errore EPG {paese_key}: {e}")
            return

        matched_ids, count = {}, 0
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(resp.content)) as gz:
                for _, elem in ET.iterparse(gz, events=("end",)):
                    if elem.tag == "channel":
                        cid = elem.attrib.get("id", "")
                        if cid.strip().lower() in ids_map:
                            matched_ids[cid] = ids_map[cid.strip().lower()]
                        else:
                            for dn in elem.findall("display-name"):
                                k = re.sub(r"\s+", " ", (dn.text or "").strip().lower())
                                if k in alias_map: matched_ids[cid] = alias_map[k]; break
                        elem.clear()
                    elif elem.tag == "programme":
                        cid = elem.attrib.get("channel", "")
                        if cid in matched_ids:
                            s = (elem.attrib.get("start") or "").strip()
                            if s and " " not in s: s = s[:14] + " +0000"
                            try: dt = datetime.strptime(s, "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
                            except Exception: dt = None
                            if dt and MIN_DT <= dt <= MAX_DT:
                                title, sub_title, desc = (elem.findtext("title") or "").strip(), (elem.findtext("sub-title") or "").strip(), (elem.findtext("desc") or "").strip()
                                cats = " ".join((c.text or "") for c in elem.findall("category"))
                                if elem.find("previously-shown") is not None or re.search(NON_SPORT_CATS_REGEX, f"{title} {sub_title} {cats} {desc[:200]}".lower()):
                                    elem.clear(); continue

                                nc, lk, paese_eff, sport_only = matched_ids[cid]
                                title_sub, full_text = f"{title} {sub_title}".strip(), f"{title} {sub_title} {cats} {desc}".strip()
                                has_live = bool(re.search(LIVE_WORDS_REGEX, f"{title} {sub_title} {desc[:300]}".lower()))

                                if paese_eff == "Portogallo" and nc.startswith("DAZN ") and not has_live:
                                    elem.clear(); continue
                                if nc == "Das Erste" and "sportschau" in title.lower() and not re.search(r"\blive\b", title.lower()):
                                    elem.clear(); continue
                                if nc == "Eurosport 1 DE" and not has_live:
                                    elem.clear(); continue
                                if nc == "SuperTennis" and (not has_live or dt.hour < 9 or (re.search(r"\bep\.?\s*\d+\b", title.lower()) and not has_live)):
                                    elem.clear(); continue
                                if nc == "Rai Sport" and dt.hour < 13 and not has_live:
                                    elem.clear(); continue

                                mins_day = dt.hour * 60 + dt.minute
                                if mins_day < 510 and not has_live and not re.search(r"\b(?:nfl|nba|ncaa|nhl|mlb|usa|canada|australia|giappone|tokyo|japan|china|cina|copper\s+mountain|killington|beaver\s+creek|aspen|qatar|brasile|argentin|mls)\b", full_text.lower()):
                                    elem.clear(); continue

                                sport = classifica_sport(title_sub, full_text, sport_only, paese=paese_eff, cats_text=cats, canale=nc)
                                if sport and title:
                                    d_str = dt.strftime("%Y-%m-%d")
                                    if nc == "TV8" and _is_tv8_differita(d_str, sport, f"{title} {sub_title} {desc}".lower(), has_live, dt, tv8_differite, tv8_dirette):
                                        elem.clear(); continue
                                    if nc == "Rai Sport" and d_str in it_dates and sport in ("Nuoto", "Atletica", "Pattinaggio", "Sci Alpino", "Snowboard", "Biathlon & Fondo", "Ciclismo"):
                                        if not any(d == d_str and abs(mins_day - m_oa) <= 35 for d, m_oa in rai_sport_it_slots):
                                            elem.clear(); continue
                                    if nc == "Das Erste" and sport in ("Sci Alpino", "Snowboard") and not has_live:
                                        elem.clear(); continue
                                    low_all = full_text.lower()
                                    if sport == "MotoGP" and nc in ("RSI La 1", "RSI La 2", "DF1") and re.search(r"\bmoto\s*3\b", f"{title} {sub_title}".lower()) and dt.hour >= 14:
                                        elem.clear(); continue
                                    if sport == "Calcio" and 0 <= dt.hour < 12 and not has_live and not re.search(r"\b(?:argentin|boca|river|racing|independiente|san lorenzo|brasile|brasil|flamengo|palmeiras|botafogo|corinthians|sao paulo|libertadores|sudamericana|australia|a-league)\b", low_all):
                                        elem.clear(); continue
                                    if nc in ("Sportitalia", "SoloCalcio") and sport == "Calcio" and re.search(r"\b(?:premier\s+league|champions\s+league|europa\s+league|conference\s+league|bundesliga|laliga|la\s+liga|ligue\s*1|eredivisie|serie\s+a|serie\s+b|coppa\s+italia|fa\s+cup|dfb)\b", low_all):
                                        elem.clear(); continue

                                    comp, ev_fin = arricchisci_epg(title, sub_title, desc, cats, sport, paese_eff, dt=dt)
                                    if nc == "CBS Sports Golazo": golazo_found += 1
                                    risultati.append({"data": d_str, "ora": dt.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_fin, "paese": paese_eff, "canale": nc, "link": lk, "_live": has_live, "_raw": full_text})
                                    count += 1
                        elem.clear()
        except Exception as e:
            print(f"⚠️ Errore XML {paese_key}: {e}")
        print(f"✅ {paese_key}: trovati {count} eventi")

    for p_key, cfg in PAESI_TV.items():
        process_feed(p_key, cfg)
    if golazo_found == 0:
        process_feed("USA (Golazo Plex)", {
            "paese_label": "USA",
            "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz",
            "canali": {"CBS Sports Golazo": {"ids": ["cbs.sports.golazo.network.plex", "cbs-sports-golazo-network"], "alias": ["cbs sports golazo network", "cbs sports golazo"], "link": "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "sport_only": True}},
        })
    return risultati


def scarica_livesportsontv_usa():
    risultati = []
    print("🇺🇸 Controllo LiveSportsOnTV (Telemundo / Telemundo Deportes Ahora / Golazo / Fandango)...")
    channels = [
        ("https://www.livesportsontv.com/channel/telemundo-deportes-ahora", "Telemundo Deportes Ahora", "https://www.youtube.com/@deportes"),
        ("https://www.livesportsontv.com/channel/telemundo", "Telemundo", "https://www.telemundodeportes.com/"),
        ("https://www.livesportsontv.com/channel/cbs-sports-golazo-network", "CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/"),
        ("https://www.livesportsontv.com/channel/fandango", "Fandango (USA)", "https://athome.fandango.com/content/browse/uxpage/Bundesliga/244140"),
    ]
    mesi_en = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
    now_et = NOW.astimezone(ET_TZ)
    for url, ch_name, ch_link in channels:
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=20)
            if r.status_code != 200: continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_et.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                if low == "today": cur_date = now_et.date(); continue
                if low == "tomorrow": cur_date = (now_et + timedelta(days=1)).date(); continue
                md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", low)
                if md and len(ln) < 25:
                    m_num = mesi_en[md.group(2)]
                    try: cur_date = datetime(now_et.year + (1 if now_et.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date()
                    except Exception: pass
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s*(am|pm)?$", low)
                if not mt: continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3):
                    if mt.group(3) == "pm" and hh != 12: hh += 12
                    elif mt.group(3) == "am" and hh == 12: hh = 0
                ev_title, comp_hint = "", ""
                for off in range(1, 5):
                    if i + off >= len(lines): break
                    cand = lines[i + off]
                    if re.match(r"^\d{1,2}:\d{2}", cand) or cand.lower() in ("today", "tomorrow", "live"): break
                    if not ev_title and (re.search(r"(\bvs\.?\b|\s-\s|\bx\b)", cand.lower()) or len(cand) >= 5): ev_title = cand
                    elif ev_title and not comp_hint and len(cand) < 45 and ch_name.split()[0].lower() not in cand.lower(): comp_hint = cand; break
                if not ev_title: continue
                sport = classifica_sport(f"{ev_title} {comp_hint}".strip(), f"{ev_title} {comp_hint}".strip(), True, paese="USA", canale=ch_name)
                if not sport: continue
                try: dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                except Exception: continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(ev_title, comp_hint, "", "", sport, "USA", dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "USA", "canale": ch_name, "link": ch_link, "_live": True, "_raw": f"{ev_title} {comp_hint}"})
        except Exception:
            pass
    print(f"✅ LiveSportsOnTV USA: {len(risultati)} eventi")
    return risultati


def scarica_digisport_ro_online():
    risultati = []
    mesi_ro = {"ianuarie": 1, "februarie": 2, "martie": 3, "aprilie": 4, "mai": 5, "iunie": 6, "iulie": 7, "august": 8, "septembrie": 9, "octombrie": 10, "noiembrie": 11, "decembrie": 12, "ian": 1, "feb": 2, "mar": 3, "apr": 4, "iun": 6, "iul": 7, "aug": 8, "sep": 9, "oct": 10, "noi": 11, "dec": 12}
    print("🇷🇴 Controllo Digi Sport RO (Exclusiv online)...")
    for url in ("https://www.digisport.ro/program-tv", "https://www.digisport.ro/program-tv/exclusiv-online", "https://www.digisport.ro/live"):
        try:
            r = http_get(url, timeout=25)
            if r.status_code != 200: continue
            cur_date, in_online = NOW.astimezone(BUCHAREST_TZ).date(), ("exclusiv-online" in url)
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                line = re.sub(r"\s+", " ", raw).strip()
                if not line: continue
                low = line.lower()
                if "exclusiv online" in low or "exclusiv pe digisport.ro" in low or "live video" in low: in_online = True; continue
                if re.match(r"^(?:digi\s*sport\s*[1-4]|programele\s+digi)", low): in_online = ("exclusiv-online" in url)
                md = re.search(r"\b(\d{1,2})\s+(ianuarie|februarie|martie|aprilie|mai|iunie|iulie|august|septembrie|octombrie|noiembrie|decembrie|ian|feb|mar|apr|iun|iul|aug|sep|oct|noi|dec)\b", low)
                if md and len(line) < 45:
                    m_num = mesi_ro[md.group(2)]
                    try: cur_date = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date()
                    except Exception: pass
                if not in_online: continue
                mt = re.search(r"\b(\d{1,2}):(\d{2})\b", line)
                if not mt: continue
                titolo = re.sub(r"\b\d{1,2}:\d{2}\b", "", line).replace("|", " ").strip(" -–—•")
                if len(titolo) < 5: continue
                sport = classifica_sport(titolo, titolo, True, paese="Romania", canale="Digi Sport Online")
                if not sport: continue
                try: dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BUCHAREST_TZ).astimezone(ROME_TZ)
                except Exception: continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(titolo, "", "", "", sport, "Romania", dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Romania", "canale": "Digi Sport Online", "link": "https://www.digisport.ro/live", "_live": True, "_raw": titolo})
        except Exception:
            pass
    print(f"✅ Digi Sport Online: {len(risultati)} eventi")
    return risultati


def scarica_rsi_play():
    risultati, items = [], []
    print("🇨🇭 Controllo RSI Play Svizzera...")
    try:
        r = http_get("https://il.srgssr.ch/integrationlayer/2.0/rsi/mediaList/video/scheduledLivestreams?pageSize=60", headers={"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"}, timeout=25)
        if r.status_code == 200: items.extend(r.json().get("mediaList", []))
    except Exception:
        pass
    if not items:
        try:
            r = http_get("https://www.rsi.ch/play/tv/sport", timeout=25)
            if r.status_code == 200:
                sc = BeautifulSoup(r.text, "html.parser").find("script", id="__NEXT_DATA__")
                if sc and sc.string:
                    def walk(obj):
                        if isinstance(obj, dict):
                            if "title" in obj and ("validFrom" in obj or "date" in obj or "startDate" in obj): items.append(obj)
                            for v in obj.values(): walk(v)
                        elif isinstance(obj, list):
                            for v in obj: walk(v)
                    walk(json.loads(sc.string))
        except Exception:
            pass
    for it in items:
        title, lead = (it.get("title") or "").strip(), (it.get("lead") or it.get("description") or "").strip()
        cat = (it.get("category") or {}).get("title", "") if isinstance(it.get("category"), dict) else ((it.get("show") or {}).get("title", "") if isinstance(it.get("show"), dict) else "")
        raw_dt = it.get("validFrom") or it.get("startDate") or it.get("date") or ""
        if not title or not raw_dt: continue
        try: dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).astimezone(ROME_TZ)
        except Exception: continue
        if not (MIN_DT <= dt <= MAX_DT): continue
        sport = classifica_sport(f"{title} {cat}".strip(), f"{title} {cat} {lead}".strip(), True, paese="Svizzera", canale="RSI Play")
        if sport:
            comp, ev_clean = arricchisci_epg(title, cat, lead, cat, sport, "Svizzera", dt=dt)
            risultati.append({"data": dt.strftime("%Y-%m-%d"), "ora": dt.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Svizzera", "canale": "RSI Play", "link": "https://www.rsi.ch/play/tv/sport", "_live": True, "_raw": f"{title} {cat} {lead}"})
    print(f"✅ RSI Play: {len(risultati)} eventi")
    return risultati


def scarica_khabar_kz():
    risultati, khabar_ok = [], False
    print("🇰🇿 Controllo TV Khabar...")
    try:
        r = requests.get(f"https://galam.server-api.lfstrm.tv/channels/559d1f1278d72701950089d8/programs?period={int(MIN_DT.timestamp())}:{int(MAX_DT.timestamp())}", headers=HEADERS, timeout=20)
        if r.ok:
            for pr in r.json().get("programs", []):
                tit, desc, st_ts = (pr.get("title") or "").strip(), (pr.get("description") or "").strip(), pr.get("startTime")
                if not tit or not st_ts: continue
                khabar_ok = True
                dt_it = datetime.fromtimestamp(int(st_ts), tz=timezone.utc).astimezone(ROME_TZ)
                if MIN_DT <= dt_it <= MAX_DT:
                    sport = classifica_sport(tit, f"{tit} {desc}", False, paese="Kazakistan", canale="TV Khabar")
                    if sport:
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Kazakistan", dt=dt_it)
                        risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Kazakistan", "canale": "TV Khabar", "link": "https://khabar.kz/ru/online", "_live": bool(re.search(LIVE_WORDS_REGEX, f"{tit} {desc}".lower())), "_raw": f"{tit} {desc}"})
    except Exception:
        pass
    if not khabar_ok:
        try:
            r = requests.get("https://khabar.kz/ru/teleprogramma", headers=HEADERS, timeout=20)
            if r.ok:
                today_kz, prev_hh, rollover = NOW.astimezone(ALMATY_TZ).date(), None, 0
                for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                    mt = re.match(r"^(\d{2}):(\d{2})\s+(.+)$", re.sub(r"\s+", " ", raw).strip())
                    if not mt: continue
                    hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                    if prev_hh is not None and hh < prev_hh and hh < 7: rollover += 1
                    prev_hh = hh
                    sport = classifica_sport(tit, tit, False, paese="Kazakistan", canale="TV Khabar")
                    if sport:
                        d_real = today_kz + timedelta(days=rollover)
                        dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=ALMATY_TZ).astimezone(ROME_TZ)
                        if MIN_DT <= dt_it <= MAX_DT:
                            comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Kazakistan", dt=dt_it)
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Kazakistan", "canale": "TV Khabar", "link": "https://khabar.kz/ru/online", "_live": False, "_raw": tit})
        except Exception:
            pass
    print(f"✅ TV Khabar: {len(risultati)} eventi")
    return risultati


def _scarica_epg_pw_channel(channel_id, nome_canale, paese, link, sport_only=False):
    ris = []
    try:
        r = requests.get(f"https://epg.pw/api/epg.xml?channel_id={channel_id}&timezone=None", headers={"User-Agent": "Mozilla/5.0"}, timeout=35)
        if not r.ok or "<programme" not in r.text: return ris
        for elem in ET.fromstring(r.content).findall(".//programme"):
            s = (elem.attrib.get("start") or "").strip()
            if s and " " not in s: s = s[:14] + " +0000"
            try: dt = datetime.strptime(s, "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
            except Exception: dt = None
            if not dt or not (MIN_DT <= dt <= MAX_DT): continue
            title, sub_title, desc = (elem.findtext("title") or "").strip(), (elem.findtext("sub-title") or "").strip(), (elem.findtext("desc") or "").strip()
            cats = " ".join((c.text or "") for c in elem.findall("category"))
            if re.search(NON_SPORT_CATS_REGEX, f"{title} {sub_title} {cats} {desc[:200]}".lower()): continue
            has_live = bool(re.search(LIVE_WORDS_REGEX, f"{title} {sub_title} {desc[:250]}".lower()))
            sport = classifica_sport(f"{title} {sub_title}".strip(), f"{title} {sub_title} {cats} {desc}".strip(), sport_only, paese=paese, cats_text=cats, canale=nome_canale)
            if sport and title:
                comp, ev_clean = arricchisci_epg(title, sub_title, desc, cats, sport, paese, dt=dt)
                ris.append({"data": dt.strftime("%Y-%m-%d"), "ora": dt.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": nome_canale, "link": link, "_live": has_live, "_raw": f"{title} {sub_title} {desc}"})
    except Exception:
        pass
    return ris


def scarica_azerbaijan_e_armenia():
    risultati = []
    print("🇦🇿🇦🇲 Controllo CBC Sport, İctimai TV e Fast Sports Armenia...")
    risultati.extend(_scarica_epg_pw_channel(571303, "İctimai TV", "Azerbaigian", "https://itv.az/live", False) or _scarica_epg_pw_channel(6422, "İctimai TV", "Azerbaigian", "https://itv.az/live", False))
    risultati.extend(_scarica_epg_pw_channel(436515, "Fast Sports", "Armenia", "https://fasttv.am/", True))

    mesi_az = {"yanvar": 1, "fevral": 2, "mart": 3, "aprel": 4, "may": 5, "iyun": 6, "iyul": 7, "avqust": 8, "sentyabr": 9, "oktyabr": 10, "noyabr": 11, "dekabr": 12}
    try:
        r = http_get("https://cbcsport.az/teleproqram/", timeout=25)
        if r.status_code == 200:
            cur_date, prev_hh, rollover = NOW.astimezone(BAKU_TZ).date(), None, 0
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", raw).strip()
                if not ln: continue
                md = re.search(r"\b(\d{1,2})\s+(yanvar|fevral|mart|aprel|may|iyun|iyul|avqust|sentyabr|oktyabr|noyabr|dekabr)\b", ln.lower())
                if md and len(ln) < 40:
                    m_num = mesi_az[md.group(2)]
                    try: cur_date = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date(); prev_hh, rollover = None, 0
                    except Exception: pass
                    continue
                mt = re.match(r"^(\d{2}):(\d{2})\s+(.+)$", ln)
                if not mt: continue
                hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                if prev_hh is not None and hh < prev_hh and hh < 7: rollover += 1
                prev_hh = hh
                has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower()))
                sport = classifica_sport(tit, tit, True, paese="Azerbaigian", canale="CBC Sport")
                if sport:
                    d_real = cur_date + timedelta(days=rollover)
                    dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=BAKU_TZ).astimezone(ROME_TZ)
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Azerbaigian", dt=dt_it)
                        risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Azerbaigian", "canale": "CBC Sport", "link": "https://cbcsport.az/canli/", "_live": has_live, "_raw": tit})
    except Exception:
        pass
    print(f"✅ Azerbaigian & Armenia: {len(risultati)} eventi")
    return risultati


def scarica_tdm_macau():
    risultati = []
    print("🇲🇴 Controllo TDM Macau & TDM Sport...")
    now_macau = NOW.astimezone(MACAU_TZ)
    canali_tdm = [(1, "https://www.tdm.com.mo/zh-hant/live", False), (2, "https://www.tdm.com.mo/pt/live", False), (3, "https://www.tdm.com.mo/zh-hant/live", True), (4, "https://www.tdm.com.mo/zh-hant/live", True), (5, "https://www.tdm.com.mo/zh-hant/live", True)]
    for day_off in (0, 1):
        target_d = (now_macau + timedelta(days=day_off)).date()
        for cid, link, def_sport_only in canali_tdm:
            try:
                r = requests.get(f"https://www.tdm.com.mo/api/v1.0/program-list/{target_d.strftime('%Y-%m-%d')}?channelId={cid}&type=0", headers={"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"}, timeout=15)
                if not r.ok: continue
                payload = r.json()
                items = payload if isinstance(payload, list) else []
                if isinstance(payload, dict):
                    for key in ("data", "list", "programList", "programs", "result"):
                        if isinstance(payload.get(key), list): items = payload[key]; break
                        if isinstance(payload.get(key), dict):
                            for subk in ("list", "programs", "programList"):
                                if isinstance(payload[key].get(subk), list): items = payload[key][subk]; break
                prev_hh, rollover = None, 0
                for it in items:
                    if not isinstance(it, dict): continue
                    tit = (it.get("title") or it.get("programName") or it.get("name") or it.get("program") or "").strip()
                    t_raw = (it.get("startTime") or it.get("start_time") or it.get("time") or it.get("playTime") or "").strip()
                    mt = re.search(r"(\d{1,2}):(\d{2})", t_raw)
                    if not tit or not mt: continue
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if prev_hh is not None and hh < prev_hh and hh < 7: rollover += 1
                    prev_hh = hh
                    ch_raw = (it.get("channelName") or it.get("channel") or "").lower()
                    cname = "TDM Sport" if ("sport" in ch_raw or "desporto" in ch_raw or "體育" in ch_raw or def_sport_only) else "TDM Macau"
                    sport = classifica_sport(tit, tit, cname == "TDM Sport", paese="Macao", canale=cname)
                    if sport:
                        d_real = target_d + timedelta(days=rollover)
                        dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=MACAU_TZ).astimezone(ROME_TZ)
                        if MIN_DT <= dt_it <= MAX_DT:
                            comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Macao", dt=dt_it)
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Macao", "canale": cname, "link": link, "_live": bool(re.search(LIVE_WORDS_REGEX, tit.lower())), "_raw": tit})
            except Exception:
                pass
    print(f"✅ TDM Macau: {len(risultati)} eventi")
    return risultati


def scarica_rtp_play():
    risultati = []
    mesi_pt = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6, "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}
    print("🇵🇹 Controllo RTP Desporto Play...")
    for idx in range(1, 6):
        url = f"https://www.rtp.pt/play/direto/rtpdesporto{idx}"
        try:
            r = http_get(url, timeout=20)
            if r.status_code != 200: continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                md = re.search(r"(\d{1,2})\s+(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\b[^0-9]{0,8}(\d{1,2})[h:](\d{2})", ln.lower())
                if not md: continue
                m_num = mesi_pt[md.group(2)]
                yr = NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)
                tit = re.sub(r"^.*?(\d{1,2})[h:](\d{2})\s*", "", ln).strip() or (lines[i + 1] if i + 1 < len(lines) else "")
                comp_hint = lines[i + 2] if (i + 2 < len(lines) and len(lines[i + 2]) < 50) else ""
                sport = classifica_sport(f"{tit} {comp_hint}".strip(), f"{tit} {comp_hint}".strip(), True, paese="Portogallo", canale=f"RTP Desporto {idx}")
                if not sport: continue
                try: dt_it = datetime(yr, m_num, int(md.group(1)), int(md.group(3)), int(md.group(4)), tzinfo=LISBON_TZ).astimezone(ROME_TZ)
                except Exception: continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(tit, comp_hint, "", "", sport, "Portogallo", dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Portogallo", "canale": f"RTP Desporto {idx}", "link": url, "_live": True, "_raw": f"{tit} {comp_hint}"})
        except Exception:
            pass
    print(f"✅ RTP Desporto Play: {len(risultati)} eventi")
    return risultati


def scarica_fandango_usa(real_fixtures):
    risultati = []
    print("🇺🇸 Controllo Fandango USA (Bundesliga)...")
    try:
        r_bl = http_get("https://www.bundesliga.com/en/bundesliga/matchday", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=25)
        if r_bl.status_code != 200: return risultati
        page_text = BeautifulSoup(r_bl.text, "html.parser").get_text(" ")
        chunks = [page_text[max(0, m.start() - 220):min(len(page_text), m.end() + 220)].lower() for m in re.finditer(r"fandango", page_text, re.I)]
        if not chunks: return risultati

        def short_key(name):
            s = re.sub(r"\b(?:fc|sv|sc|vfb|vfl|tsg|fsv|rb|borussia|bayer|eintracht|1\.?)\b", "", (name or "").lower())
            s = s.replace("münchen", "munich").replace("köln", "cologne").replace("mönchengladbach", "gladbach").replace("st. pauli", "pauli").replace("monaco", "munich").replace("colonia", "cologne").replace("friburgo", "freiburg").replace("magonza", "mainz").replace("stoccarda", "stuttgart").replace("lipsia", "leipzig").replace("francoforte", "frankfurt")
            tokens = re.findall(r"[a-z]{3,}", s)
            return tokens[0] if tokens else ""

        for fx in real_fixtures:
            if fx["comp"] != "Bundesliga" or not (MIN_DT <= fx["dt"] <= MAX_DT): continue
            if any(short_key(fx["t1"]) in ch and short_key(fx["t2"]) in ch for ch in chunks):
                risultati.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": "Bundesliga", "evento": f"{fx['t1']} - {fx['t2']}", "paese": "USA", "canale": "Fandango (USA)", "link": "https://athome.fandango.com/content/browse/uxpage/Bundesliga/244140", "_live": True, "_raw": ""})
    except Exception:
        pass
    print(f"✅ Fandango USA: {len(risultati)} eventi")
    return risultati


def _parse_yt_start_time(txt):
    low = (txt or "").lower()
    m_full = re.search(r"([a-z]{3}\s+\d{1,2},\s+202\d,?\s+\d{1,2}:\d{2}\s*(?:am|pm))", low)
    if m_full:
        for fmt in ("%b %d %Y %I:%M %p", "%B %d %Y %I:%M %p"):
            try: return datetime.strptime(m_full.group(1).replace(",", ""), fmt).replace(tzinfo=timezone.utc).astimezone(ROME_TZ)
            except Exception: pass
    m_num = re.search(r"(\d{1,2}/\d{1,2}/\d{2,4}),?\s+(\d{1,2}:\d{2}\s*(?:am|pm))", low)
    if m_num:
        for fmt in ("%m/%d/%y %I:%M %p", "%m/%d/%Y %I:%M %p"):
            try: return datetime.strptime(f"{m_num.group(1)} {m_num.group(2)}", fmt).replace(tzinfo=timezone.utc).astimezone(ROME_TZ)
            except Exception: pass
    m_rel = re.search(r"in\s+(\d+)\s+(minute|minutes|hour|hours|day|days)", low)
    if m_rel:
        val, unit = int(m_rel.group(1)), m_rel.group(2)
        return (datetime.now(timezone.utc) + (timedelta(minutes=val) if "min" in unit else (timedelta(hours=val) if "hour" in unit else timedelta(days=val)))).astimezone(ROME_TZ)
    return None


def scarica_youtube_streams():
    risultati = []
    yt_channels = [
        ("LVF - Serie A (YouTube)", "Italia YouTube", "legavolleyfemminile", "https://www.youtube.com/@legavolleyfemminile", True, "Pallavolo"),
        ("LiveModeTV (YouTube)", "Portogallo YouTube", "LiveModeTV_PT", "https://www.youtube.com/@LiveModeTV_PT", True, ""),
        ("RTP Desporto (YouTube)", "Portogallo YouTube", "RTPDesporto", "https://www.youtube.com/@RTPDesporto", True, ""),
        ("CayoTV (YouTube)", "Spagna YouTube", "CayoTV", "https://www.youtube.com/@CayoTV", True, ""),
        ("Bundesliga (YouTube)", "Germania YouTube", "bundesliga", "https://www.youtube.com/@bundesliga", True, "Calcio"),
        ("Telemundo Deportes Ahora", "USA", "deportes", "https://www.youtube.com/@deportes", True, ""),
        ("Itatiaia Esporte (YouTube)", "Brasile YouTube", "itatiaiaesporte", "https://www.youtube.com/@itatiaiaesporte", True, ""),
    ]
    print("▶️ Controllo dirette/programmate sui canali YouTube...")
    for ch_name, paese, handle, ch_url, sport_only, default_sport in yt_channels:
        try:
            r = requests.get(f"https://www.youtube.com/@{handle}/streams", headers=YT_HEADERS, timeout=25)
            if not r.ok: continue
            yt_data = None
            for sc in BeautifulSoup(r.text, "html.parser").find_all("script"):
                st = sc.string or sc.get_text() or ""
                idx = st.find("var ytInitialData =")
                if idx != -1:
                    brace = st.find("{", idx)
                    if brace != -1: yt_data, _ = json.JSONDecoder().raw_decode(st, brace); break
            if not yt_data: continue

            renderers = []
            def find_videos(obj):
                if isinstance(obj, dict):
                    if "videoRenderer" in obj: renderers.append(obj["videoRenderer"])
                    else:
                        for v in obj.values(): find_videos(v)
                elif isinstance(obj, list):
                    for v in obj: find_videos(v)
            find_videos(yt_data)

            for vr in renderers[:25]:
                vid = vr.get("videoId") or ""
                title = "".join(x.get("text", "") for x in ((vr.get("title") or {}).get("runs") or [])).strip()
                if not title: continue
                is_live = any("live" in (((b.get("metadataBadgeRenderer") or {}).get("label") or "").lower()) for b in vr.get("badges", []))
                is_up = bool(vr.get("upcomingEventData"))
                for ov in vr.get("thumbnailOverlays", []):
                    st_style = ((ov.get("thumbnailOverlayTimeStatusRenderer") or {}).get("style") or "").upper()
                    if st_style == "LIVE": is_live = True
                    elif st_style == "UPCOMING": is_up = True
                if not (is_live or is_up): continue

                dt_it = None
                start_ts = (vr.get("upcomingEventData") or {}).get("startTime")
                if start_ts:
                    try: dt_it = datetime.fromtimestamp(int(start_ts), tz=timezone.utc).astimezone(ROME_TZ)
                    except Exception: dt_it = None
                if not dt_it:
                    dt_it = _parse_yt_start_time((((vr.get("title") or {}).get("accessibility") or {}).get("accessibilityData") or {}).get("label", "")) or (NOW if is_live else None)
                if not dt_it or not (MIN_DT <= dt_it <= MAX_DT): continue
                if handle == "itatiaiaesporte" and (not re.search(r"(\bx\b|vs\.?|\s-\s)", title.lower()) or not re.search(r"com\s+imagens", title.lower())): continue
                if handle == "legavolleyfemminile" and not (estrai_match_da_testo(title) or re.search(r"(\bx\b|\bvs\.?\b|\s+[-–—]\s+)", title.lower())): continue
                if handle == "deportes" and "24/7" in title.lower(): continue

                sport_txt = f"{default_sport} {title}".strip()
                sport = classifica_sport(sport_txt, sport_txt, sport_only, paese=paese, canale=ch_name)
                if sport:
                    comp, ev_clean = arricchisci_epg(title, "", "", "", sport, paese, dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": f"https://www.youtube.com/watch?v={vid}" if vid else ch_url, "_live": True, "_raw": title})
        except Exception:
            pass
    print(f"✅ YouTube Streams: {len(risultati)} eventi")
    return risultati


def risolvi_canali_br(testo):
    t = (testo or "").lower()
    t_clean = re.sub(r"[^,/|]*\b(?:metr[óo]poles|fpef)\b[^,/|]*", "", t) if re.search(CANALI_BR_ESCLUSI_REGEX, t) else t
    trovati, visti = [], set()
    for nome, link, pats in CANALI_BR_INFO:
        if any(re.search(p, t_clean) for p in pats) and nome not in visti:
            visti.add(nome); trovati.append((nome, link))
    if not trovati:
        for m in re.finditer(r"youtube\s*\(([^)]+)\)", testo or "", re.I):
            ex = m.group(1).strip()
            if ex and not re.search(CANALI_BR_ESCLUSI_REGEX, ex.lower()) and f"{ex} (YouTube)" not in visti:
                visti.add(f"{ex} (YouTube)"); trovati.append((f"{ex} (YouTube)", f"https://www.youtube.com/results?search_query={quote_plus(ex)}"))
    return trovati


def scarica_futebol_tv_br():
    risultati, base = [], "https://futebol.tv.br"
    print("🇧🇷 Controllo futebol.tv.br/canais...")
    try: resp = http_get(f"{base}/canais", timeout=30)
    except Exception: return risultati
    if resp.status_code != 200: return risultati
    pagine = {}
    for a in BeautifulSoup(resp.text, "html.parser").find_all("a", href=True):
        mc = risolvi_canali_br(re.sub(r"\d+\s*pr[óo]ximos?\s*jogos.*", "", a.get_text(" ", strip=True), flags=re.I).strip())
        if mc:
            u = urljoin(base, a["href"])
            if u not in pagine: pagine[u] = mc[0]
    for url_p, (nc, lyt) in pagine.items():
        try: r = http_get(url_p, timeout=25)
        except Exception: continue
        if r.status_code != 200: continue
        testo = BeautifulSoup(r.text, "html.parser").get_text("\n").split("Próximos jogos", 1)[-1].split("Histórico recente", 1)[0]
        cd = ct = None
        for rl in testo.splitlines():
            line = re.sub(r"\s+", " ", rl).strip()
            if not line: continue
            md = re.search(r"\b(\d{2}/\d{2}/\d{4})\b", line)
            if md: cd = md.group(1); continue
            mt = re.search(r"\b(\d{2}:\d{2})\b", line)
            if mt and len(line) < 25: ct = mt.group(1); continue
            if cd and ct and " x " in line and "Ver jogo" not in line and "Logo " not in line:
                parti = [p.strip() for p in line.split("·") if p.strip()]
                ev, comp = parti[0], re.sub(r"Logo\s+.*", "", parti[1] if len(parti) > 1 else "Calcio").strip() or "Calcio"
                if classifica_sport(f"futebol {comp} {ev}", f"futebol {comp} {ev}", True, paese="Brasile YouTube", canale=nc) == "Calcio":
                    try:
                        dt_it = datetime.strptime(f"{cd} {ct}", "%d/%m/%Y %H:%M").replace(tzinfo=BR_TZ).astimezone(ROME_TZ)
                        if MIN_DT <= dt_it <= MAX_DT:
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": traduci_testo_it(comp), "evento": traduci_evento_it(ev), "paese": "Brasile YouTube", "canale": nc, "link": lyt, "_live": True, "_raw": f"{comp} {ev}"})
                    except Exception: pass
                ct = None
    print(f"✅ futebol.tv.br: {len(risultati)} eventi")
    return risultati


def risolvi_data_post_br(pub_dt, title_text):
    m = re.search(r"\((\d{1,2})(?:/\d{1,2})?\)", title_text or "") or re.search(r"\b(\d{1,2})\s+de\s+[a-zç]+", (title_text or "").lower())
    if m:
        g = int(m.group(1))
        for d in (0, 1, -1):
            c = pub_dt + timedelta(days=d)
            if c.day == g: return c
    return pub_dt


def normalizza_sez_br(sez):
    s = (sez or "").lower()
    if "alem" in s: return "Bundesliga"
    if "espanh" in s or "laliga" in s: return "LaLiga"
    if "italian" in s: return "Serie A"
    if "franc" in s: return "Ligue 1"
    if "ingl" in s: return "Premier League"
    if "portug" in s: return "Liga Portugal"
    if "holand" in s: return "Eredivisie"
    return sez


def estrai_br_html(html_txt, base_dt):
    ris, sez = [], ""
    for rl in BeautifulSoup(html_txt, "html.parser").get_text("\n").splitlines():
        line = re.sub(r"\s+", " ", rl).strip()
        if not line: continue
        if len(line) < 55 and not re.match(r"^\d{1,2}h", line):
            if any(k in line.lower() for k in ["futebol", "campeonato", "eliminat", "copa ", "taça", "liga ", "vôlei", "volei", "basquete", "nba", "nbb", "tênis", "automobilismo", "fórmula 1", "motogp", "nfl", "brasileirão", "laliga", "bundesliga", "premier league", "ligue 1"]):
                sez = normalizza_sez_br(line)
            continue
        m = re.match(r"^(\d{1,2})h(\d{2})?\s*[–—\-]\s*(.+?)\s+[–—\-]\s+(.+)$", line)
        if not m: continue
        cf = risolvi_canali_br(m.group(4))
        if not cf: continue
        corpo = m.group(3).strip()
        comp, ev = ([x.strip() for x in corpo.split(":", 1)] if ":" in corpo else (sez or "Sport Brasile", corpo))
        mp = re.search(r"\(([^)]+)\)\s*$", ev)
        if mp and "youtube" not in mp.group(1).lower():
            if not comp or comp in ("Sport Brasile", "Bundesliga", "LaLiga", "Serie A", "Ligue 1", "Premier League"): comp = mp.group(1).strip()
            ev = re.sub(r"\s*\([^)]+\)\s*$", "", ev).strip()
        sport = classifica_sport(f"{sez} {comp} {ev}", f"{sez} {comp} {ev}", True, paese="Brasile YouTube", canale=cf[0][0])
        if not sport or sport == "Match Sconosciuto": continue
        try: dt_it = datetime(base_dt.year, base_dt.month, base_dt.day, int(m.group(1)), int(m.group(2) or "0"), tzinfo=BR_TZ).astimezone(ROME_TZ)
        except Exception: continue
        if MIN_DT <= dt_it <= MAX_DT:
            nome = " / ".join(c[0].replace(" (YouTube)", "") for c in cf) + " (YouTube)"
            ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": traduci_testo_it(comp), "evento": traduci_evento_it(ev), "paese": "Brasile YouTube", "canale": nome, "link": cf[0][1], "_live": True, "_raw": f"{comp} {ev}"})
    return ris


def scarica_auvaromaia_br():
    ris = []
    try:
        r = http_get("https://auvaromaia.com/wp-json/wp/v2/posts?search=Agenda+esportiva&orderby=date&order=desc&per_page=7", timeout=25)
        if r.status_code == 200:
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text()
                if "agenda esportiva" in tit.lower():
                    ris.extend(estrai_br_html(p.get("content", {}).get("rendered", ""), risolvi_data_post_br(datetime.fromisoformat(p["date"][:19]), tit)))
    except Exception:
        try:
            r = http_get("https://auvaromaia.com/feed/", timeout=25)
            root = ET.fromstring(r.text)
            ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
            for it in root.findall("./channel/item"):
                tit = it.findtext("title") or ""
                if "agenda esportiva" in tit.lower():
                    try: pdt = parsedate_to_datetime(it.findtext("pubDate") or "").replace(tzinfo=None)
                    except Exception: pdt = NOW
                    ris.extend(estrai_br_html(it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or "", risolvi_data_post_br(pdt, tit)))
        except Exception:
            pass
    print(f"✅ AuvaroMaia: {len(ris)} eventi")
    return ris


def scarica_gfesporte_br():
    ris = []
    try:
        r = http_get("https://www.gfesporte.com.br/", timeout=25)
        links, visti = [], set()
        for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
            href, txt = urljoin("https://www.gfesporte.com.br/", a["href"]), a.get_text(" ", strip=True)
            if ("programacao-esportiva" in href.lower() or "agenda esportiva" in txt.lower() or "programação esportiva" in txt.lower()) and href not in visti:
                visti.add(href); links.append((href, txt))
        for u, txt in links[:5]:
            rp = http_get(u, timeout=25)
            h1 = BeautifulSoup(rp.text, "html.parser").find("h1")
            ris.extend(estrai_br_html(rp.text, risolvi_data_post_br(NOW.astimezone(BR_TZ), h1.get_text(" ", strip=True) if h1 else txt)))
    except Exception:
        pass
    print(f"✅ GFEsporte: {len(ris)} eventi")
    return ris


def carica_manuali():
    if not os.path.exists("eventi_manuali.json"):
        return []
    try:
        with open("eventi_manuali.json", "r", encoding="utf-8") as f:
            eventi = [ev for ev in json.load(f) if ev.get("data", "") >= NOW.strftime("%Y-%m-%d") and not (ev.get("sport") == "Programmi & Magazine" and ev.get("paese") != "DAZN Free Italia")]
            print(f"✍️ Eventi manuali caricati: {len(eventi)}")
            return eventi
    except Exception as e:
        print(f"⚠️ Errore lettura eventi_manuali.json: {e}")
        return []


def filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali):
    manual_ids = {id(m) for m in manuali}
    TOP_LEAGUE_COMPS = {"Serie A", "Coppa Italia", "Premier League", "FA Cup", "Coppa di Lega Inglese", "LaLiga", "Coppa del Re", "Bundesliga", "Coppa di Germania", "Ligue 1", "Eredivisie", "Liga Portugal", "Campionato Belga", "Campionato Turco", "Champions League", "Europa League", "Conference League", "NBA", "NFL", "NHL"}
    by_pair, by_comp, top_clubs = {}, {}, set()
    for fx in real_fixtures:
        for pk in fx["keys_list"]:
            by_pair.setdefault(pk, []).append(fx)
        if fx["comp"]:
            by_comp.setdefault((fx["sport"], fx["comp"]), []).append(fx)
        if fx["comp"] in TOP_LEAGUE_COMPS:
            top_clubs.update(k for k in fx.get("team_keys", set()) if len(k) >= 3)

    def ev_dt(ev):
        return datetime.strptime(f"{ev['data']} {ev['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)

    MATCH_SPORTS = {"Calcio", "Basket & NBA", "Football Americano", "College Football", "Pallavolo", "Pallanuoto", "Pallamano", "Rugby", "Hockey su ghiaccio", "Baseball"}
    OUTSIDE_EU_FOOTBALL_RE = r"\b(?:brasileir|libertadores|sudamericana|argentin|boca|river|racing|flamengo|palmeiras|botafogo|corinthians|sao paulo|australia|a-league|asia|giappone|corea|saudi|concacaf)\b"

    fase1 = []
    for ev in tutti:
        if id(ev) in manual_ids:
            fase1.append(ev); continue
        dt = ev_dt(ev)
        sport, comp, titolo = ev.get("sport", ""), ev.get("competizione", ""), ev.get("evento", "")
        raw_txt = (ev.get("_raw") or titolo).lower()
        paese = ev.get("paese", "")

        comp_parts = comp.split(" • ", 1)
        comp_base = comp_parts[0].strip()
        comp_stage = f" • {comp_parts[1].strip()}" if len(comp_parts) > 1 else ""

        if comp_base in ("Europa League", "Conference League") and dt.weekday() not in (2, 3):
            continue

        pair = extract_team_pair_py(titolo)
        if not pair:
            pair, rescued_ev = match_pair_senza_trattino(titolo, by_pair)
            if pair and rescued_ev:
                ev["evento"] = rescued_ev

        # Risolvi "Match Sconosciuto" tramite calendari reali (es. Prima Sport senza "Fotbal" nel titolo)
        if sport == "Match Sconosciuto":
            if pair and pair in by_pair:
                fx0 = by_pair[pair][0]
                if not fx0["sport"]: continue
                sport = ev["sport"] = fx0["sport"]
                if fx0["comp"]:
                    comp_base = fx0["comp"]
                    comp = ev["competizione"] = f"{comp_base}{comp_stage}"
                if sport == "Hockey su ghiaccio" and not re.search(HOCKEY_ALLOWED_REGEX, f"{comp} {raw_txt}".lower()):
                    continue
                if sport == "Calcio" and re.search(ROMANIA_CALCIO_REGEX, raw_txt) and not re.search(EURO_CUPS_REGEX, raw_txt):
                    continue
                if sport == "Pallanuoto" and not re.search(ITALIAN_WATERPOLO_REGEX, raw_txt):
                    continue
                if sport == "Pallamano" and not re.search(HANDBALL_EURO_REGEX, f"{comp} {raw_txt}".lower()):
                    continue
            else:
                continue

        # Se non ci sono ancora due sfidanti, prova a cercarli nel calendario reale della competizione a quell'ora (es. ZDF Coppa di Germania, Golazo, Premier - Man)
        if not pair and (sport, comp_base) in by_comp:
            cand_fx = [fx for fx in by_comp[(sport, comp_base)] if -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45]
            if not cand_fx:
                continue
            matched_cand = []
            words_hint = [w for w in re.findall(r"[a-z]{3,}", raw_txt) if w not in ("premier", "league", "serie", "coppa", "italia", "liga", "bundesliga", "dfb", "pokal", "live", "diretta", "direto", "germania", "champions", "europa", "conference")]
            for fx in cand_fx:
                fx_txt = f"{fx['t1']} {fx['t2']}".lower()
                if any(re.search(rf"\b{re.escape(w)}", fx_txt) for w in words_hint):
                    matched_cand.append(fx)
            if len(matched_cand) == 1:
                ev["evento"] = f"{matched_cand[0]['t1']} - {matched_cand[0]['t2']}"
                pair = matched_cand[0]["keys_list"][0]
            elif len(cand_fx) == 1:
                ev["evento"] = f"{cand_fx[0]['t1']} - {cand_fx[0]['t2']}"
                pair = cand_fx[0]["keys_list"][0]
            elif cand_fx:
                ev["evento"] = " / ".join(f"{x['t1']} - {x['t2']}" for x in cand_fx[:2])

        # Controllo anti-repliche su calendari reali + blocco vecchie repliche tra club top (es. Celta Vigo - Villarreal)
        if pair and pair in by_pair:
            fx_list = [fx for fx in by_pair[pair] if not fx["sport"] or fx["sport"] == sport]
            if fx_list:
                if not any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 35 for fx in fx_list):
                    continue
                if fx_list[0]["comp"]:
                    ev["competizione"] = f"{fx_list[0]['comp']}{comp_stage}"
        elif pair and pair[0] in top_clubs and pair[1] in top_clubs:
            continue
        elif (sport, comp_base) in by_comp and len(by_comp[(sport, comp_base)]) >= 3:
            if not any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45 for fx in by_comp[(sport, comp_base)]):
                continue

        # Regola 23:00 - 11:30 calcio europeo
        if sport == "Calcio" and (dt.hour >= 23 or dt.hour < 11 or (dt.hour == 11 and dt.minute < 30)):
            has_real_now = pair and pair in by_pair and any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 35 for fx in by_pair[pair])
            if not has_real_now and not re.search(OUTSIDE_EU_FOOTBALL_RE, f"{comp} {ev.get('evento', '')} {paese}".lower()):
                continue

        if sport in MATCH_SPORTS and not pair and " / " not in ev.get("evento", ""):
            if not re.search(r"\b(?:redzone|coppa\s+davis|billie\s+jean\s+king|sei\s+nazioni)\b", f"{comp} {ev.get('evento', '')}".lower()):
                continue
        if sport == "Tennis" and not pair and not re.search(r"\b(?:coppa\s+davis|billie\s+jean\s+king)\b", f"{comp} {ev.get('evento', '')}".lower()):
            continue
        if sport in ("Nuoto", "Pattinaggio", "Atletica", "Ciclismo", "Biathlon & Fondo", "Golf", "Snooker & Darts", "Badminton", "Ginnastica", "Scherma", "Triathlon", "Vela", "Canottaggio", "Hyrox"):
            ev_full_low = f"{comp} {ev.get('evento', '')}".lower()
            has_place = bool(re.search(r"(?:\b(?:a|di|in|da)\s+[a-z]{3,}|[•-]|\b(?:marathon|maratona|meeting|grand\s+prix|gran\s+premio|tappa|pechino|beijing|cina|italia|torino|milano|roma|firenze|osaka|tokyo|helsinki|anversa|berlino|parigi|londra|zurigo|ginevra|oberhof|ruhpolding|antholz|anterselva|lenzerheide|holmenkollen|trondheim|planica|innsbruck|bischofshofen|garmisch|oberstdorf|cortina|val\s+di\s+fiemme|dobbiaco|davos|ruka|lillehammer)\b)", ev_full_low))
            if not has_place or re.match(r"^(?:tenis|tennis|atletica(?:\s+leggera)?|nuoto|ciclismo|pattinaggio(?:\s+di\s+figura)?|golf|sport)$", (ev.get("evento") or "").strip(), re.I):
                continue

        ev["competizione"] = traduci_testo_it(ev.get("competizione", ""))
        ev["evento"] = traduci_evento_it(ev.get("evento", ""))
        fase1.append(ev)

    match_times = {}
    for ev in fase1:
        pair = extract_team_pair_py(ev.get("evento", ""))
        if not pair: continue
        k = (ev.get("sport", ""), pair)
        match_times.setdefault(k, []).append((ev_dt(ev), bool(ev.get("_live")) or (id(ev) in manual_ids)))

    anchors = {k: (min([dt for dt, lv in times if lv]) if any(lv for _, lv in times) else min(dt for dt, _ in times)) for k, times in match_times.items()}

    puliti = []
    for ev in fase1:
        if id(ev) not in manual_ids:
            pair = extract_team_pair_py(ev.get("evento", ""))
            if pair and (ev.get("sport", ""), pair) in anchors:
                anc = anchors[(ev.get("sport", ""), pair)]
                if (ev_dt(ev) - anc).total_seconds() / 60 > 60:
                    continue
        ev.pop("_live", None)
        ev.pop("_raw", None)
        puliti.append(ev)

    print(f"🛡️ Anti-repliche: tenuti {len(puliti)} eventi su {len(tutti)}")
    return puliti


def deduplica(eventi, manuali=None):
    manual_slots = {(m.get("data", ""), m.get("sport", ""), m.get("canale", "")) for m in (manuali or [])}
    visti, puliti = set(), []
    for ev in eventi:
        if ev not in (manuali or []) and (ev.get("data", ""), ev.get("sport", ""), ev.get("canale", "")) in manual_slots:
            continue
        tb = re.sub(r"\b(fc|sc|ec|cr|ca|sv|vfb)\b", "", ev.get("evento", "").split(":", 1)[-1].lower())
        k = (ev.get("data", ""), ev.get("ora", ""), ev.get("paese", ""), re.sub(r"[^\w]", "", (ev.get("canale") or "").lower(), flags=re.UNICODE), re.sub(r"[^\w]", "", tb, flags=re.UNICODE)[:28])
        if k not in visti:
            visti.add(k)
            puliti.append(ev)
    puliti.sort(key=lambda x: (x.get("data", ""), x.get("ora", ""), x.get("paese", ""), x.get("canale", "")))
    return puliti


def main():
    manuali = carica_manuali()
    real_fixtures = scarica_calendari_reali()
    it_events, tv8_differite, tv8_dirette, it_dates = scarica_guide_italiane()
    epg_eventi = scarica_epg_paesi(tv8_differite=tv8_differite, tv8_dirette=tv8_dirette, it_events=it_events, it_dates=it_dates)

    it_slots = {(e["data"], e["canale"], int(e["ora"][:2]) * 60 + int(e["ora"][3:])) for e in it_events}
    epg_filtrati = []
    for ev in epg_eventi:
        if ev.get("paese") == "Italia":
            m_ev = int(ev["ora"][:2]) * 60 + int(ev["ora"][3:])
            if any(d == ev["data"] and c == ev["canale"] and abs(m_ev - m_it) <= 30 for d, c, m_it in it_slots):
                continue
        epg_filtrati.append(ev)

    tutti = (
        epg_filtrati + it_events + scarica_raiplay_sport() + scarica_livesportsontv_usa()
        + scarica_digisport_ro_online() + scarica_rsi_play()
        + scarica_khabar_kz() + scarica_azerbaijan_e_armenia() + scarica_tdm_macau()
        + scarica_rtp_play() + scarica_fandango_usa(real_fixtures) + scarica_youtube_streams()
        + scarica_futebol_tv_br() + scarica_auvaromaia_br() + scarica_gfesporte_br() + manuali
    )
    tutti_live = filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali)
    finali = deduplica(tutti_live, manuali)
    if finali:
        with open("eventi.json", "w", encoding="utf-8") as f:
            json.dump(finali, f, ensure_ascii=False, indent=2)
        with open("meta.json", "w", encoding="utf-8") as f:
            json.dump({"ultimo_aggiornamento": NOW.strftime("%d/%m/%Y alle %H:%M"), "totale_eventi": len(finali)}, f, ensure_ascii=False, indent=2)
        print(f"🎉 Salvati {len(finali)} eventi totali in eventi.json!")


if __name__ == "__main__":
    main()
