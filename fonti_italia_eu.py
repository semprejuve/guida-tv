import concurrent.futures
import html as html_lib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from dati_tv import *


def _parse_italian_article_date(text, fallback_dt):
    mesi = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12}
    m = re.search(r"\b(\d{1,2})[°º]?\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(202\d))?\b", (text or "").lower())
    if not m:
        return fallback_dt
    g, mese = int(m.group(1)), mesi[m.group(2)]
    anno = int(m.group(3)) if m.group(3) else fallback_dt.year
    if not m.group(3):
        if fallback_dt.month == 12 and mese == 1: anno += 1
        elif fallback_dt.month == 1 and mese == 12: anno -= 1
    try:
        return datetime(anno, mese, g, tzinfo=ROME_TZ)
    except Exception:
        return fallback_dt


def _extract_html_lines(html_content):
    sp = BeautifulSoup(html_content or "", "html.parser")
    root = sp.find("article") or sp
    for br in root.find_all("br"):
        br.replace_with("\n")
    lines = []
    blocks = root.find_all(["p", "li", "h2", "h3", "h4", "tr"])
    if blocks:
        for blk in blocks:
            txt = blk.get_text(" ", strip=True)
            for sub in txt.splitlines():
                ln = re.sub(r"\s+", " ", sub).strip()
                if ln:
                    lines.append(ln)
    else:
        for sub in root.get_text("\n").splitlines():
            ln = re.sub(r"\s+", " ", sub).strip()
            if ln:
                lines.append(ln)
    return lines


def _extract_it_channels_and_delays(canali_txt, default_ora, sport_hint=""):
    raw_txt = canali_txt or ""
    low = raw_txt.lower()
    delays, dirette, seen_names = [], [], set()

    if "tv8" in low:
        if re.search(r"\bdifferita\b|\breplica\b", low):
            m_d = re.search(r"(\d{1,2})[.:](\d{2})\s*(?:in\s+)?(?:differita|replica)\s+(?:su\s+)?tv8", low) or re.search(r"(?:differita|replica)\s+(?:su\s+)?tv8[^0-9]{0,20}(\d{1,2})[.:](\d{2})", low)
            delays.append((sport_hint, f"{int(m_d.group(1)):02d}:{m_d.group(2)}" if m_d else ""))
            if re.search(r"(?:diretta\s+tv\s+su\s+tv8|tv8[^.;,]{0,25}diretta)", low):
                dirette.append(("TV8", "https://tv8.it/streaming", default_ora, "free"))
                seen_names.add("TV8")
        else:
            dirette.append(("TV8", "https://tv8.it/streaming", default_ora, "free"))
            seen_names.add("TV8")

    channel_specs = [
        ("RaiPlay Sport 1", "https://www.raiplay.it/dirette/raiplaysport1", r"rai\s*play\s*sport\s*1", "free"),
        ("RaiPlay Sport 2", "https://www.raiplay.it/dirette/raiplaysport2", r"rai\s*play\s*sport\s*2", "free"),
        ("RaiPlay Sport 3", "https://www.raiplay.it/dirette/raiplaysport3", r"rai\s*play\s*sport\s*3", "free"),
        ("Rai Sport", "https://www.raiplay.it/dirette/raisport", r"rai\s*sport(?:\s*hd)?", "free"),
        ("Rai 1", "https://www.raiplay.it/dirette/rai1", r"\brai\s*1(?:\s*hd)?\b", "free"),
        ("Rai 2", "https://www.raiplay.it/dirette/rai2", r"\brai\s*2(?:\s*hd)?\b", "free"),
        ("Rai 3", "https://www.raiplay.it/dirette/rai3", r"\brai\s*3(?:\s*hd)?\b", "free"),
        ("Cielo", "https://www.cielotv.it/streaming.html", r"\bcielo(?:\s*hd)?\b", "free"),
        ("Nove", "https://www.nove.tv/", r"\bnove(?:\s*hd)?\b", "free"),
        ("DMAX", "https://dmax.it/", r"\bdmax(?:\s*hd)?\b", "free"),
        ("SuperTennis", "https://www.supertennis.tv/", r"\bsupertennis\b", "free"),
        ("Sportitalia", "https://www.sportitalia.it/", r"\bsportitalia\b", "free"),
        ("SoloCalcio", "https://www.sportitalia.it/", r"\bsolocalcio\b", "free"),
        ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", r"\bitalia\s*1(?:\s*hd)?\b", "free"),
        ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", r"\bcanale\s*5(?:\s*hd)?\b", "free"),
        ("20 Mediaset", "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", r"\b20\s*mediaset\b|\bcanale\s*20\b", "free"),
        ("Eurovision Sport", "https://eurovisionsport.com/", r"\beurovision(?:\s*sport)?\b", "free"),
        ("FIFA+", "https://www.plus.fifa.com/", r"\bfifa\s*\+", "free"),
        ("Sky Sport Uno", "https://sport.sky.it/", r"\bsky\s*sport\s*(?:uno|1)\b", "pay"),
        ("Sky Sport Calcio", "https://sport.sky.it/", r"\bsky\s*sport\s*calcio\b", "pay"),
        ("Sky Sport F1", "https://sport.sky.it/", r"\bsky\s*sport\s*f1\b", "pay"),
        ("Sky Sport MotoGP", "https://sport.sky.it/", r"\bsky\s*sport\s*moto\s*gp\b", "pay"),
        ("Sky Sport Tennis", "https://sport.sky.it/", r"\bsky\s*sport\s*tennis\b", "pay"),
        ("Sky Sport Arena", "https://sport.sky.it/", r"\bsky\s*sport\s*arena\b", "pay"),
        ("Sky Sport Basket", "https://sport.sky.it/", r"\bsky\s*sport\s*(?:basket|nba)\b", "pay"),
        ("Sky Sport Max", "https://sport.sky.it/", r"\bsky\s*sport\s*max\b", "pay"),
        ("Sky Sport Mix", "https://sport.sky.it/", r"\bsky\s*sport\s*mix\b", "pay"),
        ("Sky Sport Golf", "https://sport.sky.it/", r"\bsky\s*sport\s*golf\b", "pay"),
        ("Eurosport 1 IT", "https://www.discoveryplus.com/it/sport", r"\beurosport\s*1\b", "pay"),
        ("Eurosport 2 IT", "https://www.discoveryplus.com/it/sport", r"\beurosport\s*2\b", "pay"),
        ("Discovery+", "https://www.discoveryplus.com/it/sport", r"\bdiscovery\s*\+|\bdiscovery\s+plus\b", "pay"),
        ("Prime Video IT", "https://www.primevideo.com/", r"\bamazon\s+prime\b|\bprime\s+video\b", "pay"),
        ("HBO Max IT", "https://www.max.com/", r"\bhbo\s*max\b", "pay"),
    ]

    for ch_name, ch_link, ch_pat, ch_tipo in channel_specs:
        for m in re.finditer(ch_pat, low):
            prefix, suffix = low[max(0, m.start() - 55):m.start()], low[m.end():min(len(low), m.end() + 35)]
            if re.search(r"\bdifferita\b|\breplica\b", prefix) or re.search(r"\bdifferita\b|\breplica\b", suffix):
                delays.append((sport_hint, default_ora))
                continue
            ora_ch = default_ora
            m_dalle = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", prefix) or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suffix)
            if m_dalle and 0 <= int(m_dalle.group(1)) <= 23 and 0 <= int(m_dalle.group(2)) <= 59:
                ora_ch = f"{int(m_dalle.group(1)):02d}:{m_dalle.group(2)}"
            if ch_name not in seen_names:
                dirette.append((ch_name, ch_link, ora_ch, ch_tipo))
                seen_names.add(ch_name)
            break

    if not any(n.startswith("Sky Sport") for n in seen_names):
        m_sky = re.search(r"\bsky\s*sport\b", low)
        if m_sky:
            pref_s, suff_s = low[max(0, m_sky.start() - 55):m_sky.start()], low[m_sky.end():min(len(low), m_sky.end() + 35)]
            if not re.search(r"\bdifferita\b|\breplica\b", pref_s) and not re.search(r"\bdifferita\b|\breplica\b", suff_s):
                dirette.append(("Sky Sport", "https://sport.sky.it/", default_ora, "pay"))
                seen_names.add("Sky Sport")

    if not any(n.startswith("Eurosport") for n in seen_names):
        m_es = re.search(r"\beurosport\b", low)
        if m_es:
            pref_e, suff_e = low[max(0, m_es.start() - 55):m_es.start()], low[m_es.end():min(len(low), m_es.end() + 35)]
            if not re.search(r"\bdifferita\b|\breplica\b", pref_e) and not re.search(r"\bdifferita\b|\breplica\b", suff_e):
                dirette.append(("Eurosport IT", "https://www.discoveryplus.com/it/sport", default_ora, "pay"))
                seen_names.add("Eurosport IT")

    m_now = re.search(r"\bNOW(?:\s*TV)?\b", raw_txt) or re.search(r"\bnow\s*tv\b|\bsu\s+now\b", low)
    if m_now:
        pref_n, suff_n = low[max(0, m_now.start() - 55):m_now.start()], low[m_now.end():min(len(low), m_now.end() + 35)]
        if not re.search(r"\bdifferita\b|\breplica\b", pref_n) and not re.search(r"\bdifferita\b|\breplica\b", suff_n):
            dirette.append(("NOW", "https://www.nowtv.it/", default_ora, "pay"))
            seen_names.add("NOW")

    m_dazn = re.search(r"\bdazn\b", low)
    if m_dazn:
        pref_d, suff_d = low[max(0, m_dazn.start() - 55):m_dazn.start()], low[m_dazn.end():min(len(low), m_dazn.end() + 55)]
        if not re.search(r"\bdifferita\b|\breplica\b", pref_d) and not re.search(r"\bdifferita\b|\breplica\b", suff_d):
            is_dazn_free = bool(re.search(r"\b(?:gratis|gratuit\w*|in\s+chiaro|free|freemium|senza\s+abbonamento)\b", f"{pref_d} {suff_d}"))
            if is_dazn_free:
                dirette.append(("DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home", default_ora, "free"))
            else:
                dirette.append(("DAZN IT", "https://www.dazn.com/it-IT/home", default_ora, "pay"))

    m_rp = re.search(r"\brai\s*play\b(?!\s*sport)", low)
    if m_rp:
        pref_rp, suff_rp = low[max(0, m_rp.start() - 55):m_rp.start()], low[m_rp.end():min(len(low), m_rp.end() + 35)]
        if not re.search(r"\bdifferita\b|\breplica\b", pref_rp) and not re.search(r"\bdifferita\b|\breplica\b", suff_rp):
            ora_rp = default_ora
            m_rp_t = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", pref_rp) or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suff_rp)
            if m_rp_t and 0 <= int(m_rp_t.group(1)) <= 23 and 0 <= int(m_rp_t.group(2)) <= 59:
                ora_rp = f"{int(m_rp_t.group(1)):02d}:{m_rp_t.group(2)}"
            dirette.append(("RaiPlay", "https://www.raiplay.it/dirette", ora_rp, "free"))

    return dirette, delays


def _parse_dazn_free_digitalnews_table(html_text):
    out = []
    sp = BeautifulSoup(html_text or "", "html.parser")
    art = sp.find("article") or sp
    for tr in art.find_all("tr"):
        cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in tr.find_all(["td", "th"])]
        if len(cols) < 3:
            continue
        mdt = re.match(r"^(\d{2})/(\d{2})/(\d{4})\s*[-–]\s*(\d{2}):(\d{2})$", cols[0])
        if not mdt:
            continue
        try:
            dt_ev = datetime(int(mdt.group(3)), int(mdt.group(2)), int(mdt.group(1)), int(mdt.group(4)), int(mdt.group(5)), tzinfo=ROME_TZ)
        except Exception:
            continue
        if not (MIN_DT <= dt_ev <= MAX_DT):
            continue
        comp_raw, ev_raw = cols[1], cols[2]
        if " - " not in ev_raw:
            ev_raw = re.sub(r"(?<=[a-zà-öø-ÿ0-9])-(?=[A-ZÀ-ÖØ-Þ])", " - ", ev_raw)
        txt_all = f"{comp_raw} {ev_raw}".strip()
        if re.search(r"\b(?:tutti\s+convocati|fantacalcio\s+night)\b", txt_all, re.I):
            out.append({
                "data": dt_ev.strftime("%Y-%m-%d"),
                "ora": dt_ev.strftime("%H:%M"),
                "sport": "Programmi & Magazine",
                "competizione": comp_raw,
                "evento": ev_raw,
                "paese": "DAZN Free Italia",
                "canale": "DAZN App Gratis (IT)",
                "link": "https://www.dazn.com/it-IT/home",
                "tipo": "free",
                "_live": True,
                "_raw": txt_all,
            })
            continue
        sport = classifica_sport(txt_all, txt_all, True, paese="DAZN Free Italia", canale="DAZN App Gratis (IT)")
        if not sport or sport == "Match Sconosciuto":
            continue
        comp, ev_clean = arricchisci_epg(ev_raw, comp_raw, txt_all, comp_raw, sport, "DAZN Free Italia", dt=dt_ev)
        if sport == "Snooker & Darts" and "darts" in txt_all.lower() and "londra" not in ev_clean.lower():
            ev_clean = f"{ev_clean} (Londra)"
        out.append({
            "data": dt_ev.strftime("%Y-%m-%d"),
            "ora": dt_ev.strftime("%H:%M"),
            "sport": sport,
            "competizione": comp,
            "evento": ev_clean,
            "paese": "DAZN Free Italia",
            "canale": "DAZN App Gratis (IT)",
            "link": "https://www.dazn.com/it-IT/home",
            "tipo": "free",
            "_live": True,
            "_raw": txt_all,
        })
    return out


def _scarica_questaseratv_it():
    out = []
    qstv_specs = {
        "rai sport": ("Rai Sport", "https://www.raiplay.it/dirette/raisport", True),
        "sportitalia": ("Sportitalia", "https://www.sportitalia.it/", True),
        "supertennis": ("SuperTennis", "https://www.supertennis.tv/", True),
        "rai 1": ("Rai 1", "https://www.raiplay.it/dirette/rai1", False),
        "rai 2": ("Rai 2", "https://www.raiplay.it/dirette/rai2", False),
        "rai 3": ("Rai 3", "https://www.raiplay.it/dirette/rai3", False),
        "italia 1": ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", False),
        "canale 5": ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", False),
        "20": ("20 Mediaset", "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", False),
        "tv8": ("TV8", "https://tv8.it/streaming", False),
        "cielo": ("Cielo", "https://www.cielotv.it/streaming.html", False),
        "nove": ("Nove", "https://www.nove.tv/", False),
        "dmax": ("DMAX", "https://dmax.it/", False),
    }
    try:
        r_home = http_get("https://www.questaseratv.it/", timeout=18)
        if r_home.status_code != 200:
            print(f"ℹ️ QuestaSeraTV home: status={r_home.status_code}")
            return out
        ch_urls = {}
        for a in BeautifulSoup(r_home.text, "html.parser").find_all("a", href=True):
            txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
            if txt in qstv_specs and txt not in ch_urls:
                ch_urls[txt] = urljoin("https://www.questaseratv.it/", a["href"])
        print(f"ℹ️ QuestaSeraTV: trovati {len(ch_urls)} canali")

        def fetch_qstv(key, url):
            ch_name, ch_link, sport_only = qstv_specs[key]
            local = []
            try:
                rp = http_get(url, timeout=18)
                if rp.status_code != 200:
                    return local
                lines = _extract_html_lines(rp.text)
                cur_date = NOW.date()
                prev_hh, rollover = None, 0
                for i, ln in enumerate(lines):
                    mt = re.match(r"^(\d{1,2})[:.](\d{2})\.?\s*(.*)$", ln)
                    if not mt:
                        continue
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if not (0 <= hh <= 23 and 0 <= mm <= 59):
                        continue
                    body = mt.group(3).strip()
                    if not body and i + 1 < len(lines):
                        body = lines[i + 1].strip()
                    if len(body) < 4:
                        continue
                    if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                        rollover += 1
                    prev_hh = hh
                    ev_date = cur_date + timedelta(days=rollover)
                    if not (MIN_DT.date() <= ev_date <= MAX_DT.date()):
                        continue
                    has_live = bool(re.search(LIVE_WORDS_REGEX, body.lower()))
                    if ch_name == "SuperTennis" and not has_live:
                        continue
                    if ch_name == "TV8" and not has_live:
                        continue
                    if ch_name == "Rai Sport" and hh < 9 and not has_live:
                        continue
                    sport = classifica_sport(body, body, sport_only, paese="Italia", canale=ch_name)
                    if not sport or sport == "Match Sconosciuto":
                        continue
                    dt_ev = datetime(ev_date.year, ev_date.month, ev_date.day, hh, mm, tzinfo=ROME_TZ)
                    comp, ev_clean = arricchisci_epg(body, "", body, "", sport, "Italia", dt=dt_ev)
                    local.append({
                        "data": ev_date.strftime("%Y-%m-%d"),
                        "ora": f"{hh:02d}:{mm:02d}",
                        "sport": sport,
                        "competizione": comp,
                        "evento": ev_clean,
                        "paese": "Italia",
                        "canale": ch_name,
                        "link": ch_link,
                        "tipo": "free",
                        "_live": has_live,
                        "_raw": body,
                        "_epg": True,
                    })
            except Exception as e:
                print(f"⚠️ Errore QuestaSeraTV {key}: {e}")
            return local

        ex = concurrent.futures.ThreadPoolExecutor(max_workers=5)
        futs = [ex.submit(fetch_qstv, k, u) for k, u in ch_urls.items()]
        done, _ = concurrent.futures.wait(futs, timeout=28)
        for fut in done:
            try: out.extend(fut.result())
            except Exception: pass
        ex.shutdown(wait=False, cancel_futures=True)
    except Exception as e:
        print(f"⚠️ Errore QuestaSeraTV: {e}")
    print(f"✅ QuestaSeraTV IT: {len(out)} eventi")
    return out


def scarica_guide_italiane():
    eventi, tv8_differite, tv8_dirette, it_dates = [], [], [], set()
    print("🇮🇹 Scarico guide sportive italiane (OA Sport + Datasport + SimoneSalvador + DigitalNews + QuestaSeraTV)...")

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
                m_par = re.search(r"\s*\(([^)]*(?:diretta|streaming|differita|gratis|rai\s*sport|rai\s*play|rai\s*[123]|sky\s*sport|now|dazn|tv8|cielo|nove|dmax|supertennis|sportitalia|eurosport|discovery|prime\s+video|eurovision|fifa\+)[^)]*)\)\s*\.?$", rest, re.I)
                if m_par:
                    ev_desc, canali_txt = rest[:m_par.start()].strip(), m_par.group(1).strip()
                else:
                    parts = re.split(r"\s+[–—]\s+(?=(?:diretta|differita|in\s+diretta|in\s+streaming|gratis|tv8|rai|sky|now|dazn|cielo|nove|dmax|supertennis|sportitalia|eurosport|discovery|prime|eurovision))", rest, maxsplit=1, flags=re.I)
                    if len(parts) != 2: parts = re.split(r"\s+[–—]\s+", rest, maxsplit=1)
                    if len(parts) != 2: parts = re.split(r"\s+-\s+", rest, maxsplit=1)
                    if len(parts) != 2: continue
                    ev_desc, canali_txt = parts[0].strip(), parts[1].strip()
            elif "diretta" in line.lower() and re.search(r"\bore\s+(\d{1,2})[.:](\d{2})", line.lower()):
                m_ds = re.search(r"^(.*?)\bore\s+(\d{1,2})[.:](\d{2})\s*[–—-]?\s*(.+?)\.\s*(diretta\s+.+)$", line, re.I)
                if not m_ds: continue
                ora_ev = f"{int(m_ds.group(2)):02d}:{m_ds.group(3)}"
                ev_desc, canali_txt = f"{m_ds.group(1).strip(' .')} {m_ds.group(4).strip()}".strip(), m_ds.group(5).strip()
            else:
                if re.match(r"^[A-ZÀ-ÖØ-Þ\s&]{3,25}\.$", line): cur_sport = line.rstrip(".")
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
            for ch_name, ch_link, ora_ch, ch_tipo in dirette:
                if ch_name == "TV8": tv8_dirette.append((date_str, sport, ora_ch))
                paese_ev = "DAZN Free Italia" if ch_name == "DAZN App Gratis (IT)" else "Italia"
                eventi.append({"data": date_str, "ora": ora_ch, "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo, "_live": True, "_raw": ev_full})

    for rss_url in (
        "https://www.oasport.it/tag/sport-in-tv-oggi/feed/",
        "https://www.oasport.it/tag/sport-in-tv/feed/",
    ):
        try:
            r_rss = http_get(rss_url, timeout=20)
            has_items = "si" if "<item>" in r_rss.text else "no"
            if r_rss.status_code != 200 or has_items == "no":
                print(f"ℹ️ RSS IT {rss_url}: status={r_rss.status_code}, items={has_items}")
                continue
            ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
            items = ET.fromstring(r_rss.content).findall("./channel/item")[:8]
            print(f"ℹ️ RSS IT {rss_url}: trovati {len(items)} item")
            for it in items:
                tit = html_lib.unescape(it.findtext("title") or "")
                art_dt = _parse_italian_article_date(tit, NOW)
                if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                    body = it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or ""
                    lines = _extract_html_lines(body)
                    parse_article_lines(art_dt, lines, "sport in tv" in tit.lower() or "oggi" in tit.lower() or "domani" in tit.lower())
        except Exception as e:
            print(f"⚠️ Errore RSS IT {rss_url}: {e}")

    for tag_url in ("https://www.oasport.it/tag/sport-in-tv-oggi/", "https://www.datasport.it/sport-in-tv/"):
        try:
            r_t = http_get(tag_url, timeout=20)
            if r_t.status_code != 200:
                print(f"ℹ️ Tag IT {tag_url}: status={r_t.status_code}")
                continue
            art_links, seen_l = [], set()
            for a in BeautifulSoup(r_t.text, "html.parser").find_all("a", href=True):
                h = urljoin(tag_url, a["href"])
                low_h = h.lower()
                if h in seen_l or "/category/" in low_h or "/tag/" in low_h or "/feed" in low_h or "#" in low_h: continue
                if ("sport-in-tv" in low_h or "tv8" in low_h) and (re.search(r"/202\d/", low_h) or len(low_h) > 55):
                    seen_l.add(h); art_links.append(h)
            print(f"ℹ️ Tag IT {tag_url}: {len(art_links)} link articoli")
            for u in art_links[:4]:
                rp = http_get(u, timeout=18)
                if rp.status_code != 200: continue
                sp = BeautifulSoup(rp.text, "html.parser")
                tit = (sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else "")
                art_dt = _parse_italian_article_date(tit, NOW)
                if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                    lines = _extract_html_lines(rp.text)
                    parse_article_lines(art_dt, lines, True)
        except Exception as e:
            print(f"⚠️ Errore Tag IT {tag_url}: {e}")

    try:
        r_ss = http_get("https://simonesalvador.it/sport-in-tv-oggi", timeout=20)
        if r_ss.status_code != 200:
            print(f"ℹ️ SimoneSalvador: status={r_ss.status_code}")
        else:
            sp_ss = BeautifulSoup(r_ss.text, "html.parser")
            tit_ss = (sp_ss.find("h1").get_text(" ", strip=True) if sp_ss.find("h1") else "")
            art_dt_ss = _parse_italian_article_date(tit_ss, NOW)
            ss_before = len(eventi)
            parse_article_lines(art_dt_ss, _extract_html_lines(r_ss.text), True)
            for sc in sp_ss.find_all("script", type="application/ld+json"):
                try:
                    data_ld = json.loads(sc.string or "{}")
                    objs = data_ld if isinstance(data_ld, list) else [data_ld]
                    for obj in objs:
                        if not isinstance(obj, dict): continue
                        if obj.get("@type") in ("SportsEvent", "BroadcastEvent", "Event"):
                            ev_name = (obj.get("name") or "").strip()
                            sd_raw = (obj.get("startDate") or "").strip()
                            loc = (obj.get("location") or {})
                            ch_txt = (loc.get("name") if isinstance(loc, dict) else str(loc)) or ""
                            if not ev_name or not sd_raw or not ch_txt: continue
                            try: dt_ld = datetime.fromisoformat(sd_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                            except Exception: continue
                            if not (MIN_DT <= dt_ld <= MAX_DT): continue
                            sport = classifica_sport(ev_name, ev_name, False, paese="Italia")
                            if not sport or sport == "Match Sconosciuto": continue
                            dirette, _ = _extract_it_channels_and_delays(ch_txt, dt_ld.strftime("%H:%M"), sport)
                            comp, ev_clean = arricchisci_epg(ev_name, "", "", "", sport, "Italia", dt=dt_ld)
                            for ch_name, ch_link, ora_ch, ch_tipo in dirette:
                                paese_ev = "DAZN Free Italia" if ch_name == "DAZN App Gratis (IT)" else "Italia"
                                eventi.append({"data": dt_ld.strftime("%Y-%m-%d"), "ora": ora_ch, "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo, "_live": True, "_raw": ev_name})
                except Exception:
                    pass
            print(f"ℹ️ SimoneSalvador: +{len(eventi) - ss_before} eventi")
    except Exception as e:
        print(f"⚠️ Errore SimoneSalvador: {e}")

    try:
        r_dn = http_get("https://www.digital-news.it/news/dazn", timeout=18)
        if r_dn.status_code != 200:
            print(f"ℹ️ Digital-News: status={r_dn.status_code}")
        else:
            dn_gratis, dn_other, seen_dn = [], [], set()
            for a in BeautifulSoup(r_dn.text, "html.parser").find_all("a", href=True):
                h = urljoin("https://www.digital-news.it/", a["href"])
                txt_a = (a.get_text(" ", strip=True) or "").lower()
                if h in seen_dn or "/news/" not in h.lower(): continue
                if re.search(r"gratis|free|senza abbonamento", f"{txt_a} {h.lower()}"):
                    seen_dn.add(h); dn_gratis.append(h)
                elif any(k in txt_a or k in h.lower() for k in ("palinsest", "programmazione", "serie a", "dazn", "sport in tv")):
                    seen_dn.add(h); dn_other.append(h)
            dn_before = len(eventi)
            for u_dn in (dn_gratis[:2] + dn_other[:2]):
                rp = http_get(u_dn, timeout=16)
                if rp.status_code != 200: continue
                tbl_evs = _parse_dazn_free_digitalnews_table(rp.text)
                if tbl_evs:
                    eventi.extend(tbl_evs)
                else:
                    sp_dn = BeautifulSoup(rp.text, "html.parser")
                    tit_dn = (sp_dn.find("h1").get_text(" ", strip=True) if sp_dn.find("h1") else "")
                    art_dt_dn = _parse_italian_article_date(tit_dn, NOW)
                    if MIN_DT.date() - timedelta(days=2) <= art_dt_dn.date() <= MAX_DT.date():
                        parse_article_lines(art_dt_dn, _extract_html_lines(rp.text), True)
            print(f"ℹ️ Digital-News (incl. DAZN Free IT): +{len(eventi) - dn_before} eventi")
    except Exception as e:
        print(f"⚠️ Errore Digital-News: {e}")

    eventi.extend(_scarica_questaseratv_it())

    print(f"✅ Guide Italiane: {len(eventi)} eventi IT totali, {len(tv8_differite)} differite TV8")
    return eventi, tv8_differite, tv8_dirette, it_dates


def scarica_raiplay_sport():
    risultati = []
    print("🇮🇹 Controllo API ufficiali RaiPlay (dirette.json + RaiSport + RaiPlay Sport 1/2/3)...")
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
                        slug_rp = re.sub(r"\s+", "", ch_name.lower())
                        risultati.append({"data": NOW.strftime("%Y-%m-%d"), "ora": NOW.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": f"https://www.raiplay.it/dirette/{slug_rp}", "tipo": "free", "_live": True, "_raw": f"{tit} {desc}"})
        else:
            print(f"ℹ️ RaiPlay dirette.json: status={r_dir.status_code}")
    except Exception as e:
        print(f"⚠️ Errore RaiPlay dirette.json: {e}")

    channels_cfg = [
        ("Rai Sport", "https://www.raiplay.it/dirette/raisport", ("RaiSport", "raisport", "rai-sport")),
        ("RaiPlay Sport 1", "https://www.raiplay.it/dirette/raiplaysport1", ("RaiPlaySport1", "raiplaysport1", "rai-play-sport-1")),
        ("RaiPlay Sport 2", "https://www.raiplay.it/dirette/raiplaysport2", ("RaiPlaySport2", "raiplaysport2", "rai-play-sport-2")),
        ("RaiPlay Sport 3", "https://www.raiplay.it/dirette/raiplaysport3", ("RaiPlaySport3", "raiplaysport3", "rai-play-sport-3")),
    ]

    def fetch_rai_day(ch_name, ch_link, slugs, d_off):
        dt_d = NOW + timedelta(days=d_off)
        d_api, d_iso = dt_d.strftime("%d-%m-%Y"), dt_d.strftime("%Y-%m-%d")
        out = []
        for slug in slugs:
            try:
                r = http_get(f"https://www.raiplay.it/palinsesto/app/old/{slug}/{d_api}.json", timeout=12)
                if r.status_code == 200 and r.text.strip().startswith("{"):
                    evs = r.json().get("events", [])
                    if not evs:
                        continue
                    for ev in evs:
                        tit = (ev.get("name") or ev.get("title") or "").strip()
                        sub = ((ev.get("program") or {}).get("name") or "").strip() if isinstance(ev.get("program"), dict) else ""
                        desc = (ev.get("description") or "").strip()
                        mt = re.search(r"(\d{2}):(\d{2})", (ev.get("hour") or ev.get("timePublished") or ""))
                        if not tit or not mt: continue
                        sport = classifica_sport(f"{tit} {sub}".strip(), f"{tit} {sub} {desc}".strip(), True, paese="Italia")
                        if sport and sport != "Match Sconosciuto":
                            comp, ev_clean = arricchisci_epg(tit, sub, desc, "", sport, "Italia")
                            out.append({"data": d_iso, "ora": f"{mt.group(1)}:{mt.group(2)}", "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "tipo": "free", "_live": True, "_raw": f"{tit} {sub} {desc}"})
                    break
            except Exception:
                pass
        return out

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = [ex.submit(fetch_rai_day, cn, cl, slugs, d_off) for cn, cl, slugs in channels_cfg for d_off in range(7)]
    done, _ = concurrent.futures.wait(futs, timeout=25)
    for fut in done:
        try: risultati.extend(fut.result())
        except Exception: pass
    ex.shutdown(wait=False, cancel_futures=True)

    print(f"✅ RaiPlay Sport ufficiale: {len(risultati)} eventi")
    return risultati


def scarica_digisport_ro_online():
    risultati = []
    mesi_ro = {"ianuarie": 1, "februarie": 2, "martie": 3, "aprilie": 4, "mai": 5, "iunie": 6, "iulie": 7, "august": 8, "septembrie": 9, "octombrie": 10, "noiembrie": 11, "decembrie": 12, "ian": 1, "feb": 2, "mar": 3, "apr": 4, "iun": 6, "iul": 7, "aug": 8, "sep": 9, "oct": 10, "noi": 11, "dec": 12}
    print("🇷🇴 Controllo Digi Sport RO (Exclusiv online)...")
    for url in ("https://www.digisport.ro/program-tv", "https://www.digisport.ro/program-tv/exclusiv-online", "https://www.digisport.ro/live"):
        try:
            r = http_get(url, timeout=22)
            if r.status_code != 200:
                print(f"ℹ️ DigiSport RO {url}: status={r.status_code}")
                continue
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
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Romania", "canale": "Digi Sport Online", "link": "https://www.digisport.ro/live", "tipo": "free", "_live": True, "_raw": titolo})
        except Exception as e:
            print(f"⚠️ Errore DigiSport RO {url}: {e}")
    print(f"✅ Digi Sport Online: {len(risultati)} eventi")
    return risultati


def scarica_rsi_play():
    risultati, items = [], []
    print("🇨🇭 Controllo RSI Play Svizzera...")
    try:
        r = http_get("https://il.srgssr.ch/integrationlayer/2.0/rsi/mediaList/video/scheduledLivestreams?pageSize=60", headers={"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"}, timeout=22)
        if r.status_code == 200: items.extend(r.json().get("mediaList", []))
    except Exception as e:
        print(f"⚠️ Errore RSI API: {e}")
    if not items:
        try:
            r = http_get("https://www.rsi.ch/play/tv/sport", timeout=22)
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
        except Exception as e:
            print(f"⚠️ Errore RSI fallback: {e}")
    for it in items:
        if not isinstance(it, dict): continue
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
            risultati.append({"data": dt.strftime("%Y-%m-%d"), "ora": dt.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Svizzera", "canale": "RSI Play", "link": "https://www.rsi.ch/play/tv/sport", "tipo": "free", "_live": True, "_raw": f"{title} {cat} {lead}"})
    print(f"✅ RSI Play: {len(risultati)} eventi")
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
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Portogallo", "canale": f"RTP Desporto {idx}", "link": url, "tipo": "free", "_live": True, "_raw": f"{tit} {comp_hint}"})
        except Exception as e:
            print(f"⚠️ Errore RTP {idx}: {e}")
    print(f"✅ RTP Desporto Play: {len(risultati)} eventi")
    return risultati


def _parse_uk_channels(txt, comp_hint=""):
    low = (txt or "").lower()
    specs = [
        ("BBC iPlayer", "https://www.bbc.co.uk/iplayer", "free", r"bbc\s*iplayer"),
        ("BBC One", "https://www.bbc.co.uk/iplayer/live/bbcone", "free", r"bbc\s*(?:one|1)"),
        ("BBC Two", "https://www.bbc.co.uk/iplayer/live/bbctwo", "free", r"bbc\s*(?:two|2)"),
        ("BBC Three", "https://www.bbc.co.uk/iplayer/live/bbcthree", "free", r"bbc\s*(?:three|3)"),
        ("BBC Scotland", "https://www.bbc.co.uk/iplayer/live/bbcscotland", "free", r"bbc\s*scotland"),
        ("BBC Alba", "https://www.bbc.co.uk/iplayer/live/bbcalba", "free", r"bbc\s*alba"),
        ("ITV1", "https://www.itv.com/", "free", r"itv\s*1"),
        ("ITV4", "https://www.itv.com/", "free", r"itv\s*4"),
        ("ITVX", "https://www.itv.com/", "free", r"itvx"),
        ("Channel 4", "https://www.channel4.com/", "free", r"channel\s*4"),
        ("Channel 5", "https://www.channel5.com/", "free", r"channel\s*5"),
        ("S4C", "https://www.s4c.cymru/clic/", "free", r"\bs4c\b"),
        ("STV", "https://player.stv.tv/", "free", r"stv(?:\s*player)?"),
        ("Bundesliga (YouTube UK)", "https://www.youtube.com/@bundesliga", "free", r"bundesliga\s*youtube|youtube"),
        ("Sky Sports Main Event", "https://www.skysports.com/", "pay", r"sky\s*sports\s*main\s*event"),
        ("Sky Sports Premier League", "https://www.skysports.com/", "pay", r"sky\s*sports\s*premier\s*league"),
        ("Sky Sports Football", "https://www.skysports.com/", "pay", r"sky\s*sports\s*football"),
        ("Sky Sports+", "https://www.skysports.com/", "pay", r"sky\s*sports\s*\+|sky\s*sports\s*plus"),
        ("TNT Sports 1", "https://www.tntsports.co.uk/", "pay", r"tnt\s*sports\s*1"),
        ("TNT Sports 2", "https://www.tntsports.co.uk/", "pay", r"tnt\s*sports\s*2"),
        ("TNT Sports 3", "https://www.tntsports.co.uk/", "pay", r"tnt\s*sports\s*3"),
        ("TNT Sports 4", "https://www.tntsports.co.uk/", "pay", r"tnt\s*sports\s*4"),
        ("Premier Sports 1", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*1"),
        ("Premier Sports 2", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*2"),
        ("DAZN UK", "https://www.dazn.com/en-GB/home", "pay", r"\bdazn\b"),
        ("Prime Video UK", "https://www.amazon.co.uk/gp/video/storefront", "pay", r"amazon\s*prime|prime\s*video"),
    ]
    found, seen = [], set()
    for name, link, tipo, pat in specs:
        if re.search(pat, low):
            if name == "Bundesliga (YouTube UK)" and "bundesliga" not in (comp_hint or "").lower() and "bundesliga" not in low:
                name_u = "YouTube UK"
                if name_u not in seen: seen.add(name_u); found.append((name_u, "https://www.youtube.com/", "free"))
            elif name not in seen:
                seen.add(name); found.append((name, link, tipo))
    return found


def scarica_uk_live_sources():
    eventi, extra_fx = [], []
    print("🇬🇧 Controllo fonti UK (Live-FootballOnTV + Where'sTheMatch)...")
    mesi_uk = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12}

    for url in ("https://www.live-footballontv.com/freeview-football-on-tv.html", "https://www.live-footballontv.com/"):
        try:
            r = http_get(url, timeout=18)
            if r.status_code != 200:
                print(f"ℹ️ UK {url}: status={r.status_code}")
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = NOW.astimezone(LONDON_TZ).date()
            for i, ln in enumerate(lines):
                md = re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(202\d)\b", ln.lower())
                if md:
                    try: cur_date = datetime(int(md.group(3)), mesi_uk[md.group(2)], int(md.group(1))).date()
                    except Exception: pass
                    continue

                mt_same = re.match(r"^(\d{2}):(\d{2})\s+(.+?)\s+(?:v|vs)\s+(.+)$", ln, re.I)
                mt_only = re.match(r"^(\d{2}):(\d{2})$", ln)
                if mt_same:
                    hh, mm, t1, t2 = int(mt_same.group(1)), int(mt_same.group(2)), mt_same.group(3).strip(), mt_same.group(4).strip()
                    idx_after = i + 1
                elif mt_only and i + 1 < len(lines):
                    m_vs = re.match(r"^(.+?)\s+(?:v|vs)\s+(.+)$", lines[i + 1], re.I)
                    if not m_vs: continue
                    hh, mm, t1, t2 = int(mt_only.group(1)), int(mt_only.group(2)), m_vs.group(1).strip(), m_vs.group(2).strip()
                    idx_after = i + 2
                else:
                    continue

                dt_r = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                if not (MIN_DT <= dt_r <= MAX_DT): continue
                k1, k2 = norm_team_py(t1), norm_team_py(t2)
                extra_fx.append({"dt": dt_r, "sport": "Calcio", "comp": "", "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": set()})
                comp_hint = lines[idx_after] if idx_after < len(lines) and not re.match(r"^\d{2}:\d{2}", lines[idx_after]) else ""
                ch_parts = []
                for j in range(idx_after, min(len(lines), idx_after + 6)):
                    if re.match(r"^\d{2}:\d{2}$", lines[j]) or re.search(r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", lines[j].lower()):
                        break
                    ch_parts.append(lines[j])
                ch_text = " ".join(ch_parts)
                full_t = f"football {comp_hint} {t1} vs {t2}".strip()
                if classifica_sport(full_t, full_t, True, paese="Inghilterra") != "Calcio": continue
                comp, ev_clean = arricchisci_epg(f"{t1} - {t2}", comp_hint, "", "", "Calcio", "Inghilterra", dt=dt_r)
                for cname, clink, ctipo in _parse_uk_channels(ch_text, comp_hint):
                    eventi.append({"data": dt_r.strftime("%Y-%m-%d"), "ora": dt_r.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": "Inghilterra", "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": f"{comp_hint} {t1} - {t2}"})
        except Exception as e:
            print(f"⚠️ Errore UK {url}: {e}")

    for day_off in (0, 1, 2):
        target_uk = (NOW.astimezone(LONDON_TZ) + timedelta(days=day_off)).date()
        try:
            r = http_get(f"https://www.wheresthematch.com/live-sport-on-tv/?showdatestart={target_uk.strftime('%Y%m%d')}", timeout=18)
            if r.status_code != 200:
                print(f"ℹ️ WheresTheMatch {target_uk}: status={r.status_code}")
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                mt = re.match(r"^(\d{2}):(\d{2})$", ln)
                if not mt or i == 0: continue
                cand = lines[i - 1]
                pair = extract_team_pair_py(cand)
                if not pair: continue
                dt_r = datetime(target_uk.year, target_uk.month, target_uk.day, int(mt.group(1)), int(mt.group(2)), tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                if not (MIN_DT <= dt_r <= MAX_DT): continue
                parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(cand) or "", maxsplit=1)
                if len(parts) == 2:
                    extra_fx.append({"dt": dt_r, "sport": "", "comp": "", "t1": traduci_squadra_it(parts[0]), "t2": traduci_squadra_it(parts[1]), "keys_list": [pair], "team_keys": set()})
                block = " ".join(lines[max(0, i - 1):min(len(lines), i + 4)])
                sport = classifica_sport(cand, block, True, paese="Inghilterra")
                if not sport or sport == "Match Sconosciuto": continue
                comp, ev_clean = arricchisci_epg(cand, block, "", "", sport, "Inghilterra", dt=dt_r)
                for cname, clink, ctipo in _parse_uk_channels(block, block):
                    eventi.append({"data": dt_r.strftime("%Y-%m-%d"), "ora": dt_r.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Inghilterra", "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": block})
        except Exception as e:
            print(f"⚠️ Errore WheresTheMatch {target_uk}: {e}")

    print(f"✅ UK Live Sources: {len(eventi)} eventi")
    return eventi, extra_fx


SAT_CHANNEL_SPECS = [
    ("Persiana Sports 1", "Satellite FTA", "https://www.google.com/search?q=Persiana+Sports+1+live", r"\bpersiana\s*sports?\s*1\b"),
    ("Persiana Sports 2", "Satellite FTA", "https://www.google.com/search?q=Persiana+Sports+2+live", r"\bpersiana\s*sports?\s*2\b"),
    ("Persiana Sports 3", "Satellite FTA", "https://www.google.com/search?q=Persiana+Sports+3+live", r"\bpersiana\s*sports?\s*3\b"),
    ("Persiana Sports", "Satellite FTA", "https://www.google.com/search?q=Persiana+Sports+live", r"\bpersiana\s*sports?\b(?!\s*[123])"),
    ("Solh Sports", "Satellite FTA", "https://www.google.com/search?q=Solh+Sports+live", r"\bsolh\s*sports?\b"),
    ("Meraj TV", "Satellite FTA", "https://www.google.com/search?q=Meraj+TV+live", r"\bmeraj\s*tv\b"),
    ("Idman TV", "Satellite FTA", "https://idmantv.az/", r"\bidman\b"),
    ("CBC Sport", "Azerbaigian", "https://cbcsport.az/canli/", r"\bcbc\s*sport\b"),
    ("İctimai TV", "Azerbaigian", "https://itv.az/live", r"\bictimai\b|\bi̇ctimai\b"),
    ("Varzish Sport", "Satellite FTA", "https://varzishtv.tj/", r"\bvarzish\b"),
    ("Futbol HD (TJK)", "Satellite FTA", "https://www.google.com/search?q=TV+Football+Tajikistan+live", r"\bfutbol\s*hd\b|\bfootball\s*hd\b"),
    ("IRIB Varzesh", "Satellite FTA", "https://telewebion.com/live/varzesh", r"\birib\s*varzesh\b|\bvarzesh\s*tv\b"),
    ("MBC Action", "Satellite FTA", "https://shahid.mbc.net/", r"\bmbc\s*action\b"),
    ("Dubai Sports 1", "Satellite FTA", "https://www.dubaieye1038.com/", r"\bdubai\s*sports?\s*1?\b"),
    ("Abu Dhabi Sports", "Satellite FTA", "https://adsports.ae/", r"\babu\s*dhabi\s*sports?\b|\bad\s*sports\b"),
    ("Alkass", "Satellite FTA", "https://www.alkass.net/live", r"\balkass\b"),
    ("Arryadia", "Satellite FTA", "https://arryadia.snrt.ma/", r"\barryadia\b"),
    ("M4 Sport", "Satellite FTA", "https://mediaklikk.hu/m4-elo", r"\bm4\s*sport\b"),
    ("ERT 2 Sport", "Grecia", "https://www.ertflix.gr/", r"\bert\s*2\b|\bert2\b"),
    ("Megogo Sport", "Satellite FTA", "https://megogo.net/", r"\bmegogo\s*sport\b"),
    ("SportyTV", "Satellite FTA", "https://www.sportytv.com/", r"\bsportytv\b"),
    ("TRT 1", "Turchia", "https://www.trtizle.com/canli/tv/trt-1", r"\btrt\s*1\b"),
    ("TRT Spor", "Turchia", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", r"\btrt\s*spor\b(?!\s*[2y])"),
    ("TVP Sport", "Satellite FTA", "https://sport.tvp.pl/", r"\btvp\s*sport\b"),
    ("Teledeporte", "Satellite FTA", "https://www.rtve.es/play/videos/directo/tdp/", r"\bteledeporte\b"),
    ("L'Équipe", "Francia", "https://www.lequipe.fr/tv/", r"l['’´`]?[ée]quipe"),
    ("Yallo.tv Free", "Svizzera", "https://www.yallo.tv/", r"\byallo\.?tv\b"),
    ("DFB Play", "Germania", "https://www.youtube.com/@DFB", r"\bdfb\s*play\b"),
    ("German Football (YouTube)", "Germania YouTube", "https://www.youtube.com/@GermanFootball", r"\bgerman\s*football\b"),
    ("BBC Alba", "Inghilterra", "https://www.bbc.co.uk/iplayer/live/bbcalba", r"\bbbc\s*alba\b"),
    ("BBC iPlayer", "Inghilterra", "https://www.bbc.co.uk/iplayer", r"\bbbc\s*iplayer\b"),
    ("BBC Two", "Inghilterra", "https://www.bbc.co.uk/iplayer/live/bbctwo", r"\bbbc\s*(?:two|2)\b"),
    ("ITV1", "Inghilterra", "https://www.itv.com/", r"\bitv\s*1\b"),
    ("ITV4", "Inghilterra", "https://www.itv.com/", r"\bitv\s*4\b"),
    ("RTL", "Germania", "https://www.rtl.de/", r"\brtl\b(?!\s*nitro)"),
    ("DF1", "Germania", "https://df1.de/", r"\bdf1\b"),
    ("Das Erste", "Germania", "https://www.ardmediathek.de/live", r"\bdas\s*erste\b|\bard\b"),
    ("ZDF", "Germania", "https://www.zdf.de/live-tv", r"\bzdf\b"),
    ("SRF 2", "Svizzera", "https://www.srf.ch/play/tv", r"\bsrf\s*2\b|\bsrf\s*zwei\b"),
    ("RSI La 2", "Svizzera", "https://www.rsi.ch/play/tv", r"\brsi\s*la\s*2\b"),
    ("ServusTV", "Austria", "https://www.servustv.com/sport/", r"\bservus\s*tv\b"),
]


def _estrai_canali_sat(line):
    low = (line or "").lower()
    return [(name, paese, link) for name, paese, link, pat in SAT_CHANNEL_SPECS if re.search(pat, low)]


def _parse_forum_date(txt, default_dt):
    low = (txt or "").lower()
    mesi_en = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
    m_en = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(202\d)\b", low)
    if m_en:
        try: return datetime(int(m_en.group(3)), mesi_en[m_en.group(2)], int(m_en.group(1)), tzinfo=ROME_TZ).date()
        except Exception: pass
    m_de = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(202\d|\d{2})\b", low)
    if m_de:
        yr = int(m_de.group(3))
        if yr < 100: yr += 2000
        try: return datetime(yr, int(m_de.group(2)), int(m_de.group(1))).date()
        except Exception: pass
    return default_dt.date()


def scarica_forum_sat_e_liveonsat():
    eventi, extra_fx = [], []
    print("🛰️ Controllo forum satellitari (LinuxSat + Sat-Universe + Digitalfernsehen + LiveOnSat)...")

    forum_urls = [
        ("LinuxSat", "https://www.linuxsat-support.com/thread/14658-football-matches-available-with-emu/?action=lastPost"),
        ("SatUniverse", "https://www.sat-universe.com/index.php?threads/sus-todays-football-matches-available-fta-or-with-emu-europe-mena-asia-reception.118833/latest"),
        ("Digitalfernsehen-UEFA", "https://forum.digitalfernsehen.de/threads/uefa-pokal-wettbewerbe-im-free-stream-im-ausland.458743/page-999"),
        ("Digitalfernsehen-BL", "https://forum.digitalfernsehen.de/threads/bundesliga-im-ausland.439745/page-999"),
    ]
    for fname, url in forum_urls:
        try:
            r = http_get(url, timeout=22)
            if r.status_code != 200:
                print(f"ℹ️ Forum {fname}: status={r.status_code}")
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            articles = soup.find_all("article", class_=re.compile(r"message"))[-5:] or [soup]
            print(f"ℹ️ Forum {fname}: letti {len(articles)} post")
            for art in articles:
                tm = art.find("time", attrs={"datetime": True}) or art.find("time", attrs={"data-time": True})
                post_dt = NOW
                if tm and tm.get("datetime"):
                    try: post_dt = datetime.fromisoformat(tm["datetime"].replace("Z", "+00:00")).astimezone(ROME_TZ)
                    except Exception: pass
                elif tm and tm.get("data-time"):
                    try: post_dt = datetime.fromtimestamp(int(tm["data-time"]), tz=timezone.utc).astimezone(ROME_TZ)
                    except Exception: pass
                if (NOW.date() - post_dt.date()).days > 3: continue
                body = art.find(class_=re.compile(r"message-body|bbWrapper|messageText")) or art
                text = body.get_text("\n")
                is_gmt = bool(re.search(r"\b(?:gmt|utc)\b", text[:300].lower())) and "cet" not in text[:300].lower()
                cur_date = _parse_forum_date(text[:400], post_dt)
                cur_match, cur_dt = None, None
                for raw in text.splitlines():
                    ln = re.sub(r"\s+", " ", raw).strip()
                    if not ln or len(ln) < 4: continue
                    if len(ln) < 45 and re.search(r"\b\d{1,2}[./]\d{1,2}[./]\d{2,4}\b|\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|mo|di|mi|do|fr|sa|so)\b", ln.lower()):
                        d_cand = _parse_forum_date(ln, post_dt)
                        if d_cand != post_dt.date(): cur_date = d_cand
                    ln_norm = re.sub(r"(\d{1,2})°°\s*(?:uhr)?", r"\1:00", ln, flags=re.I)
                    mt = re.search(r"\b(\d{1,2})[:.](\d{2})\s*(?:uhr|cet|gmt|utc)?\s*[:|\-–]?\s*(.+)$", ln_norm, re.I)
                    pair = extract_team_pair_py(ln_norm)
                    if mt and pair:
                        hh, mm = int(mt.group(1)), int(mt.group(2))
                        if 0 <= hh <= 23 and 0 <= mm <= 59:
                            cur_dt = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=(timezone.utc if is_gmt else ROME_TZ)).astimezone(ROME_TZ)
                            cur_match = ln_norm
                            parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(ln_norm) or "", maxsplit=1)
                            if len(parts) == 2 and MIN_DT <= cur_dt <= MAX_DT:
                                extra_fx.append({"dt": cur_dt, "sport": "Calcio", "comp": "", "t1": traduci_squadra_it(parts[0]), "t2": traduci_squadra_it(parts[1]), "keys_list": [pair], "team_keys": set()})
                            chans = _estrai_canali_sat(ln_norm)
                            if chans and MIN_DT <= cur_dt <= MAX_DT and classifica_sport(f"calcio {cur_match}", f"calcio {cur_match}", True) == "Calcio":
                                comp, ev_clean = arricchisci_epg(cur_match, "", "", "", "Calcio", "Satellite FTA", dt=cur_dt)
                                for cname, cpaese, clink in chans:
                                    eventi.append({"data": cur_dt.strftime("%Y-%m-%d"), "ora": cur_dt.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": cpaese, "canale": cname, "link": clink, "tipo": "free", "_live": True, "_raw": cur_match})
                            continue
                    if cur_match and cur_dt and MIN_DT <= cur_dt <= MAX_DT:
                        chans = _estrai_canali_sat(ln_norm)
                        if chans and classifica_sport(f"calcio {cur_match}", f"calcio {cur_match}", True) == "Calcio":
                            comp, ev_clean = arricchisci_epg(cur_match, "", "", "", "Calcio", "Satellite FTA", dt=cur_dt)
                            for cname, cpaese, clink in chans:
                                eventi.append({"data": cur_dt.strftime("%Y-%m-%d"), "ora": cur_dt.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": cpaese, "canale": cname, "link": clink, "tipo": "free", "_live": True, "_raw": cur_match})
        except Exception as e:
            print(f"⚠️ Errore Forum {fname}: {e}")

    try:
        r_los = http_get("https://liveonsat.com/2day.php", timeout=18)
        if r_los.status_code == 200 and len(r_los.text) > 1000:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r_los.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date, cur_match, cur_dt = NOW.date(), None, None
            for ln in lines:
                d_cand = _parse_forum_date(ln, NOW)
                if d_cand != NOW.date() and len(ln) < 40: cur_date = d_cand; continue
                mt = re.match(r"^(\d{2}):(\d{2})$", ln)
                if mt and cur_match:
                    cur_dt = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                    continue
                pair = extract_team_pair_py(ln)
                if pair and len(ln) < 80: cur_match = ln; continue
                if cur_match and cur_dt and MIN_DT <= cur_dt <= MAX_DT:
                    chans = _estrai_canali_sat(ln)
                    if chans and classifica_sport(f"calcio {cur_match}", f"calcio {cur_match}", True) == "Calcio":
                        comp, ev_clean = arricchisci_epg(cur_match, "", "", "", "Calcio", "Satellite FTA", dt=cur_dt)
                        for cname, cpaese, clink in chans:
                            eventi.append({"data": cur_dt.strftime("%Y-%m-%d"), "ora": cur_dt.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": cpaese, "canale": cname, "link": clink, "tipo": "free", "_live": True, "_raw": cur_match})
        else:
            print(f"ℹ️ LiveOnSat: status={r_los.status_code}, len={len(r_los.text)}")
    except Exception as e:
        print(f"⚠️ Errore LiveOnSat: {e}")

    print(f"✅ Forum Sat / LiveOnSat: {len(eventi)} eventi FTA, {len(extra_fx)} orari extra")
    return eventi, extra_fx
