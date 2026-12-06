import concurrent.futures
import html as html_lib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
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
        ("LVF - Serie A (YouTube)", "https://www.youtube.com/@legavolleyfemminile", r"youtube\s+(?:della\s+)?(?:lega\s+volley\s+femminile|lvf)|canale\s+youtube\s+(?:della\s+)?lega|legavolleyfemminile|youtube\s+lvf", "free"),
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
        ("Disney+ IT", "https://www.disneyplus.com/", r"\bdisney\s*\+|\bdisney\s+plus\b", "pay"),
        ("HBO Max IT", "https://www.max.com/", r"\bhbo\s*max\b", "pay"),
        ("DAZN 1 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*1\b|\bcanale\s*214\b|\bzona\s+dazn\b", "pay"),
        ("DAZN 2 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*2\b|\bcanale\s*215\b|\bzona\s+dazn\s*2\b", "pay"),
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
            elif ("DAZN 1 IT" not in seen_names and "DAZN 2 IT" not in seen_names) or not re.match(r"^\s*[123]\b", suff_d):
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


DN_COMP_RE = re.compile(
    r"^(Serie A Enilive|Serie A2 \(M\)|LVF A2|LVF A1|Liga Portugal|LaLiga|"
    r"Serie A Unipol|Lega Basket Serie A|LBA Serie A|NFL|UFC|Campionato Italiano|Serie A|"
    r"Ice Hockey League|Grand Slam of Curling|Gran Turismo World Series|Riyadh Season Horse Racing|"
    r"National Havoc Robot League|Pro Padel League|Segunda Divisi[óo]n|FIFA Intercontinental Cup|"
    r"Freestyle Friday Championship|Frauen Bundesliga|PDC World Darts Championship|Serie A Women|"
    r"Rugby European Challenge Cup|European Rugby Champions Cup|UIM-F1H2O World Championship|"
    r"Coppa Italia Frecciarossa \(Volley F A1\))\s+(.+)$",
    re.I,
)


def _parse_dazn_digitalnews_table(html_text, is_free_feed=True):
    out = []
    sp = BeautifulSoup(html_text or "", "html.parser")
    art = sp.find("article") or sp
    for br in art.find_all("br"):
        br.replace_with("\n")

    raw_rows = []
    for blk in art.find_all(["tr", "p", "li"]):
        if blk.name == "tr":
            cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in blk.find_all(["td", "th"])]
            if len(cols) >= 3:
                raw_rows.append((cols[0], cols[1], cols[2], " ".join(cols[3:])))
                continue
        for sub in blk.get_text(" ", strip=True).splitlines():
            ln = re.sub(r"\s+", " ", sub).strip()
            m_ln = re.match(r"^(\d{2}/\d{2}/\d{4}\s*[-–]\s*\d{2}:\d{2})\s+(.+)$", ln)
            if m_ln:
                rest = m_ln.group(2).strip()
                m_cmp = DN_COMP_RE.match(rest)
                if m_cmp:
                    raw_rows.append((m_ln.group(1), m_cmp.group(1).strip(), m_cmp.group(2).strip(), ""))
                else:
                    raw_rows.append((m_ln.group(1), "", rest, ""))

    for dt_col, comp_raw, ev_raw, extra_col in raw_rows:
        mdt = re.match(r"^(\d{2})/(\d{2})/(\d{4})\s*[-–]\s*(\d{2}):(\d{2})$", dt_col)
        if not mdt:
            continue
        try:
            dt_ev = datetime(int(mdt.group(3)), int(mdt.group(2)), int(mdt.group(1)), int(mdt.group(4)), int(mdt.group(5)), tzinfo=ROME_TZ)
        except Exception:
            continue
        if not (MIN_DT <= dt_ev <= MAX_DT):
            continue
        if " - " not in ev_raw:
            ev_raw = re.sub(r"(?<=[a-zà-öø-ÿ0-9])-(?=[A-ZÀ-ÖØ-Þ])", " - ", ev_raw)
        txt_all = f"{comp_raw} {ev_raw} {extra_col}".strip()
        if is_free_feed and re.search(r"\b(?:tutti\s+convocati|fantacalcio\s+night)\b", txt_all, re.I):
            out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Programmi & Magazine", "competizione": comp_raw or "Serie A Enilive", "evento": ev_raw, "paese": "DAZN Free Italia", "canale": "DAZN App Gratis (IT)", "link": "https://www.dazn.com/it-IT/home", "tipo": "free", "_live": True, "_raw": txt_all})
            continue

        if is_free_feed:
            ch_name, paese_ev, tipo_ev = "DAZN App Gratis (IT)", "DAZN Free Italia", "free"
        else:
            low_ex = txt_all.lower()
            if re.search(r"dazn\s*2|canale\s*215|zona\s+dazn\s*2", low_ex): ch_name = "DAZN 2 IT"
            elif re.search(r"dazn\s*1|canale\s*214|zona\s+dazn", low_ex): ch_name = "DAZN 1 IT"
            else: ch_name = "DAZN IT"
            paese_ev, tipo_ev = "Italia", "pay"

        sport = classifica_sport(txt_all, txt_all, True, paese=paese_ev, canale=ch_name)
        if not sport or sport == "Match Sconosciuto":
            continue
        comp, ev_clean = arricchisci_epg(ev_raw, comp_raw, txt_all, comp_raw, sport, paese_ev, dt=dt_ev)
        if sport == "Snooker & Darts" and "darts" in txt_all.lower() and "londra" not in ev_clean.lower():
            ev_clean = f"{ev_clean} (Londra)"
        out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese_ev, "canale": ch_name, "link": "https://www.dazn.com/it-IT/home", "tipo": tipo_ev, "_live": True, "_raw": txt_all})
    return out


def _scarica_questaseratv_it():
    out = []
    qstv_specs = {
        "rai sport": ("Rai Sport", "https://www.raiplay.it/dirette/raisport", True),
        "raiplay sport 1": ("RaiPlay Sport 1", "https://www.raiplay.it/dirette/raiplaysport1", True),
        "raiplay sport 2": ("RaiPlay Sport 2", "https://www.raiplay.it/dirette/raiplaysport2", True),
        "raiplay sport 3": ("RaiPlay Sport 3", "https://www.raiplay.it/dirette/raiplaysport3", True),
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
            return out
        ch_urls = {}
        for a in BeautifulSoup(r_home.text, "html.parser").find_all("a", href=True):
            txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
            if txt in qstv_specs and txt not in ch_urls:
                ch_urls[txt] = urljoin("https://www.questaseratv.it/", a["href"])

        def fetch_qstv(key, url):
            ch_name, ch_link, sport_only = qstv_specs[key]
            local = []
            try:
                rp = http_get(url, timeout=18)
                if rp.status_code != 200:
                    return local
                lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(rp.text, "html.parser").get_text("\n").splitlines() if x.strip()]
                cur_date, prev_hh, rollover = NOW.date(), None, 0
                for i, ln in enumerate(lines):
                    mt = re.match(r"^(\d{1,2})[:.](\d{2})\.?\s*(.*)$", ln)
                    if not mt:
                        continue
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if not (0 <= hh <= 23 and 0 <= mm <= 59):
                        continue
                    body = mt.group(3).strip()
                    if not body and i + 1 < len(lines):
                        nxt = lines[i + 1].strip()
                        if not re.match(r"^\d{1,2}[:.]\d{2}\b", nxt) and not re.match(r"^(?:st\.?\s*\d+|stasera|in prima serata|oggi)", nxt, re.I):
                            body = nxt
                    if len(body) < 4:
                        continue
                    if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                        rollover += 1
                    prev_hh = hh
                    ev_date = cur_date + timedelta(days=rollover)
                    if not (MIN_DT.date() <= ev_date <= MAX_DT.date()):
                        continue
                    has_live = bool(re.search(LIVE_WORDS_REGEX, body.lower()))
                    if ch_name in ("SuperTennis", "TV8") and not has_live:
                        continue
                    if ch_name == "Rai Sport" and (hh < 9 or hh >= 22) and not has_live:
                        continue
                    if not has_live and re.match(r"^(?:sci\s+di\s+fondo|sci\s+alpino|snowboard|biathlon|nuoto|atletica|ciclismo)$", body.strip(), re.I):
                        continue
                    sport = classifica_sport(body, body, sport_only, paese="Italia", canale=ch_name)
                    if not sport or sport == "Match Sconosciuto":
                        continue
                    dt_ev = datetime(ev_date.year, ev_date.month, ev_date.day, hh, mm, tzinfo=ROME_TZ)
                    comp, ev_clean = arricchisci_epg(body, "", body, "", sport, "Italia", dt=dt_ev)
                    local.append({"data": ev_date.strftime("%Y-%m-%d"), "ora": f"{hh:02d}:{mm:02d}", "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "tipo": "free", "_live": has_live, "_raw": body, "_epg": True})
            except Exception:
                pass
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


def _hint_sport_from_title(tit):
    low = (tit or "").lower()
    if "tiro a segno" in low or "tiro a volo" in low or "carabina" in low or "pistola" in low: return "Tiro a Segno"
    if "volley" in low or "pallavolo" in low: return "Pallavolo"
    if "basket" in low or "pallacanestro" in low: return "Basket & NBA"
    if "formula e" in low: return "Formula 1"
    if "rugby" in low: return "Rugby"
    if "ufc" in low or "mma" in low: return "UFC & MMA"
    if "tennis" in low: return "Tennis"
    if "sci alpino" in low: return "Sci Alpino"
    if "biathlon" in low or "sci di fondo" in low: return "Biathlon & Fondo"
    return ""


def scarica_guide_italiane():
    eventi, tv8_differite, tv8_dirette, it_dates = [], [], [], set()
    print("🇮🇹 Scarico guide sportive italiane (OA Sport + Datasport + DigitalNews + QuestaSeraTV)...")

    def parse_article_lines(art_dt, lines, is_daily_schedule, sport_hint="", is_news_guide=False):
        date_str = art_dt.strftime("%Y-%m-%d")
        if is_daily_schedule and not is_news_guide:
            it_dates.add(date_str)
        cur_sport = sport_hint
        for line in lines:
            if not is_daily_schedule and "tv8" not in line.lower():
                continue
            ora_ev, ev_desc, canali_txt = "", "", ""
            m_time = re.match(r"^(?:non\s+prima\s+delle\s+|ore\s+|dalle\s+)?(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?\s*[,:]?\s+(.+)$", line, re.I)
            if m_time:
                ora_ev = f"{int(m_time.group(1)):02d}:{m_time.group(2)}"
                rest = m_time.group(3).strip()
                m_par = re.search(r"\s*\(([^)]*(?:diretta|streaming|differita|gratis|youtube|lvf|rai\s*play|rai\s*sport|rai\s*[123]|sky\s*sport|now|dazn|tv8|cielo|nove|dmax|supertennis|sportitalia|eurosport|discovery|prime\s+video|disney\s*\+|eurovision|fifa\+)[^)]*)\)\s*\.?$", rest, re.I)
                if m_par:
                    ev_desc, canali_txt = rest[:m_par.start()].strip(), m_par.group(1).strip()
                else:
                    parts = re.split(r"\s+[–—]\s+(?=(?:diretta|differita|in\s+diretta|in\s+streaming|gratis|youtube|tv8|rai|sky|now|dazn|cielo|nove|dmax|supertennis|sportitalia|eurosport|discovery|prime|disney|eurovision))", rest, maxsplit=1, flags=re.I)
                    if len(parts) != 2: parts = re.split(r"\s+[–—]\s+", rest, maxsplit=1)
                    if len(parts) != 2: parts = re.split(r"\s+-\s+(?=(?:diretta|differita|in\s+diretta|in\s+streaming|gratis|youtube|tv8|rai|sky|now|dazn|disney))", rest, maxsplit=1, flags=re.I)
                    if len(parts) != 2: parts = re.split(r"\s+-\s+", rest, maxsplit=1)
                    if len(parts) != 2: continue
                    ev_desc, canali_txt = parts[0].strip(), parts[1].strip()
            elif re.search(r"\bore\s+(\d{1,2})[.:](\d{2})", line.lower()) and re.search(r"diretta|youtube|rai\s*play|sky\s*sport|dazn|disney", line.lower()):
                m_ds = re.search(r"^(.*?)\bore\s+(\d{1,2})[.:](\d{2})\s*[–—:-]?\s*(.+?)[.;]\s*((?:diretta|in\s+diretta|streaming|tv|youtube|rai|sky|dazn|disney).+)$", line, re.I) or re.search(r"^(.*?)\bore\s+(\d{1,2})[.:](\d{2})\s*[–—:-]?\s*(.+?)\.\s*(diretta\s+.+)$", line, re.I)
                if not m_ds:
                    continue
                ora_ev = f"{int(m_ds.group(2)):02d}:{m_ds.group(3)}"
                ev_desc, canali_txt = f"{m_ds.group(1).strip(' .')} {m_ds.group(4).strip()}".strip(), m_ds.group(5).strip()
            else:
                if re.match(r"^[A-ZÀ-ÖØ-Þ\s&]{3,25}\.$", line):
                    cur_sport = line.rstrip(".")
                if "tv8" in line.lower() and re.search(r"\bdifferit", line.lower()):
                    m_tv8 = re.search(r"(\d{1,2})[.:](\d{2})", line)
                    tv8_differite.append((date_str, classifica_sport(line, line, False, paese="Italia") or "", f"{int(m_tv8.group(1)):02d}:{m_tv8.group(2)}" if m_tv8 else "", line.lower()))
                continue

            sport_direct = classifica_sport(ev_desc, ev_desc, False, paese="Italia")
            if sport_direct and sport_direct != "Match Sconosciuto":
                ev_full = ev_desc
                sport = sport_direct
            else:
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
                paese_ev = "DAZN Free Italia" if ch_name == "DAZN App Gratis (IT)" else ("Italia YouTube" if ch_name == "LVF - Serie A (YouTube)" else "Italia")
                eventi.append({"data": date_str, "ora": ora_ch, "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo, "_live": True, "_raw": ev_full})

    seen_oa_urls = set()
    for rss_url in ("https://www.oasport.it/tag/sport-in-tv-oggi/feed/", "https://www.oasport.it/tag/sport-in-tv/feed/"):
        try:
            r_rss = http_get(rss_url, timeout=20)
            if r_rss.status_code != 200 or "<item>" not in r_rss.text: continue
            ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
            for it in ET.fromstring(r_rss.content).findall("./channel/item")[:14]:
                link_it = (it.findtext("link") or "").strip()
                if link_it in seen_oa_urls: continue
                tit = html_lib.unescape(it.findtext("title") or "")
                low_t = tit.lower()
                if re.search(r"\b(?:pagelle|risultati|classifica|cronaca|moviola|highlights|infortunio|calciomercato)\b", low_t): continue
                if not re.search(r"sport in tv|oggi|domani|dove vedere|in tv|orari|programma|youtube|raiplay|sky sport|disney\+|dazn", low_t): continue
                seen_oa_urls.add(link_it)
                art_dt = _parse_italian_article_date(tit, NOW)
                if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                    body = it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or ""
                    is_full_day = "sport in tv" in low_t or "sport-in-tv" in link_it.lower()
                    parse_article_lines(art_dt, _extract_html_lines(body), True, sport_hint=_hint_sport_from_title(tit), is_news_guide=not is_full_day)
        except Exception as e:
            print(f"⚠️ Errore RSS IT {rss_url}: {e}")

    for tag_url in ("https://www.oasport.it/tag/sport-in-tv-oggi/", "https://www.oasport.it/tag/sport-in-tv/", "https://www.datasport.it/sport-in-tv/"):
        try:
            r_t = http_get(tag_url, timeout=20)
            if r_t.status_code != 200: continue
            art_links, seen_l = [], set()
            for a in BeautifulSoup(r_t.text, "html.parser").find_all("a", href=True):
                h = urljoin(tag_url, a["href"])
                low_h, txt_l = h.lower(), (a.get_text(" ", strip=True) or "").lower()
                if h in seen_l or h in seen_oa_urls or "/category/" in low_h or "/tag/" in low_h or "/feed" in low_h or "#" in low_h: continue
                if re.search(r"/202\d/", low_h) and any(k in f"{low_h} {txt_l}" for k in ("sport-in-tv", "dove-vedere", "in-tv", "orari", "tv8", "volley", "basket", "tiro", "disney", "youtube")):
                    seen_l.add(h); art_links.append(h)
            for u in art_links[:5]:
                seen_oa_urls.add(u)
                rp = http_get(u, timeout=18)
                if rp.status_code != 200: continue
                sp = BeautifulSoup(rp.text, "html.parser")
                tit = (sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else "")
                art_dt = _parse_italian_article_date(tit, NOW)
                if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                    is_full_day = "sport in tv" in tit.lower() or "sport-in-tv" in u.lower()
                    parse_article_lines(art_dt, _extract_html_lines(rp.text), True, sport_hint=_hint_sport_from_title(tit), is_news_guide=not is_full_day)
        except Exception as e:
            print(f"⚠️ Errore Tag IT {tag_url}: {e}")

    try:
        r_dn = http_get("https://www.digital-news.it/news/dazn", timeout=18)
        if r_dn.status_code == 200:
            dn_gratis, dn_other, seen_dn = [], [], set()
            for a in BeautifulSoup(r_dn.text, "html.parser").find_all("a", href=True):
                h = urljoin("https://www.digital-news.it/", a["href"])
                txt_a = (a.get_text(" ", strip=True) or "").lower()
                if h in seen_dn or "/news/" not in h.lower(): continue
                if re.search(r"gratis|free|senza abbonamento", f"{txt_a} {h.lower()}"):
                    seen_dn.add(h); dn_gratis.append(h)
                elif any(k in txt_a or k in h.lower() for k in ("palinsest", "programmazione", "serie a", "dazn", "sport in tv", "basket", "volley", "nfl", "ufc")):
                    seen_dn.add(h); dn_other.append(h)
            dn_before = len(eventi)
            for u_dn in dn_gratis[:2]:
                rp = http_get(u_dn, timeout=16)
                if rp.status_code != 200: continue
                tbl_evs = _parse_dazn_digitalnews_table(rp.text, is_free_feed=True)
                if tbl_evs: eventi.extend(tbl_evs)
                else:
                    sp_dn = BeautifulSoup(rp.text, "html.parser")
                    art_dt_dn = _parse_italian_article_date(sp_dn.find("h1").get_text(" ", strip=True) if sp_dn.find("h1") else "", NOW)
                    if MIN_DT.date() - timedelta(days=2) <= art_dt_dn.date() <= MAX_DT.date():
                        parse_article_lines(art_dt_dn, _extract_html_lines(rp.text), True)
            for u_dn in dn_other[:3]:
                rp = http_get(u_dn, timeout=16)
                if rp.status_code != 200: continue
                tbl_evs = _parse_dazn_digitalnews_table(rp.text, is_free_feed=False)
                if tbl_evs: eventi.extend(tbl_evs)
                else:
                    sp_dn = BeautifulSoup(rp.text, "html.parser")
                    art_dt_dn = _parse_italian_article_date(sp_dn.find("h1").get_text(" ", strip=True) if sp_dn.find("h1") else "", NOW)
                    if MIN_DT.date() - timedelta(days=2) <= art_dt_dn.date() <= MAX_DT.date():
                        parse_article_lines(art_dt_dn, _extract_html_lines(rp.text), True, is_news_guide=True)
            print(f"✅ Digital-News (DAZN Free + Multisport IT): +{len(eventi) - dn_before} eventi")
    except Exception as e:
        print(f"⚠️ Errore Digital-News: {e}")

    eventi.extend(_scarica_questaseratv_it())
    print(f"✅ Guide Italiane: {len(eventi)} eventi IT totali, {len(tv8_differite)} differite TV8")
    return eventi, tv8_differite, tv8_dirette, it_dates


def scarica_raiplay_sport():
    risultati = []
    try:
        r_dir = http_get("https://www.raiplay.it/dirette.json", timeout=15)
        if r_dir.status_code == 200 and r_dir.text.strip().startswith("{"):
            for item in r_dir.json().get("contents", []):
                ch_name = (item.get("channel") or item.get("name") or "").strip()
                if not re.search(r"rai\s*play\s*sport\s*[123]|rai\s*sport", ch_name, re.I): continue
                slug_rp = re.sub(r"\s+", "", ch_name.lower())
                for slot_key in ("currentItem", "nextItem"):
                    cur = item.get(slot_key) or {}
                    tit, desc = (cur.get("name") or "").strip(), (cur.get("description") or "").strip()
                    if not tit or re.search(r"palinsesto|nessuna trasmissione", tit, re.I): continue
                    dt_ev = NOW
                    if slot_key == "nextItem":
                        mh = re.match(r"^(\d{1,2}):(\d{2})$", (cur.get("hour") or cur.get("time") or "").strip())
                        if not mh: continue
                        dt_ev = NOW.replace(hour=int(mh.group(1)), minute=int(mh.group(2)), second=0, microsecond=0)
                        if dt_ev < NOW - timedelta(hours=2): dt_ev += timedelta(days=1)
                    sport = classifica_sport(tit, f"{tit} {desc}", True, paese="Italia", canale=ch_name)
                    if sport and sport != "Match Sconosciuto":
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia", dt=dt_ev)
                        risultati.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": f"https://www.raiplay.it/dirette/{slug_rp}", "tipo": "free", "_live": True, "_raw": f"{tit} {desc}"})
    except Exception:
        pass
    print(f"✅ RaiPlay dirette.json: {len(risultati)} eventi")
    return risultati


def scarica_digisport_ro_online():
    risultati = []
    mesi_ro = {"ianuarie": 1, "februarie": 2, "martie": 3, "aprilie": 4, "mai": 5, "iunie": 6, "iulie": 7, "august": 8, "septembrie": 9, "octombrie": 10, "noiembrie": 11, "decembrie": 12, "ian": 1, "feb": 2, "mar": 3, "apr": 4, "iun": 6, "iul": 7, "aug": 8, "sep": 9, "oct": 10, "noi": 11, "dec": 12}
    print("🇷🇴 Controllo Digi Sport RO (Exclusiv online)...")
    for url in ("https://www.digisport.ro/program-tv", "https://www.digisport.ro/program-tv/exclusiv-online", "https://www.digisport.ro/live"):
        try:
            r = http_get(url, timeout=22)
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
    risultati, seen_rtp = [], set()
    mesi_pt = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6, "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}
    print("🇵🇹 Controllo RTP Play / Direto & RTP Desporto...")
    try:
        r_dir = http_get("https://www.rtp.pt/play/direto", timeout=20, impersonate=True)
        if r_dir.status_code == 200:
            sp_d = BeautifulSoup(r_dir.text, "html.parser")
            for a in sp_d.find_all("a", href=True):
                href = urljoin("https://www.rtp.pt/", a["href"])
                if "/play/direto/" not in href.lower():
                    continue
                txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                if len(txt) < 8:
                    continue
                low_t = txt.lower()
                if re.search(r"antena\s*[123]|not[íi]cias|madeira|a[çc]ores|[áa]frica|mem[óo]ria|zig\s*zag|sorteio|desporto\s*-\s*rtp|enter\s*-|pai\s+tirano|desgarrada", low_t):
                    continue
                sport = classifica_sport(txt, txt, False, paese="Portogallo", canale="RTP Play")
                if not sport or sport == "Match Sconosciuto":
                    continue
                now_pt = NOW
                comp, ev_clean = arricchisci_epg(txt, "", "", "", sport, "Portogallo", dt=now_pt)
                k = (now_pt.strftime("%Y-%m-%d"), ev_clean.lower())
                if k not in seen_rtp:
                    seen_rtp.add(k)
                    risultati.append({"data": now_pt.strftime("%Y-%m-%d"), "ora": now_pt.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Portogallo", "canale": "RTP Play", "link": href, "tipo": "free", "_live": True, "_raw": txt})
    except Exception as e:
        print(f"⚠️ Errore RTP Play /direto: {e}")

    for idx in range(1, 6):
        url = f"https://www.rtp.pt/play/direto/rtpdesporto{idx}"
        try:
            r = http_get(url, timeout=18)
            if r.status_code != 200: continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                md = re.search(r"(\d{1,2})\s+(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\b[^0-9]{0,8}(\d{1,2})[h:](\d{2})", ln.lower())
                if not md: continue
                m_num = mesi_pt[md.group(2)]
                yr = NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)
                tit = re.sub(r"^.*?(\d{1,2})[h:](\d{2})\s*", "", ln).strip() or (lines[i + 1] if i + 1 < len(lines) else "")
                if re.search(r"antena\s*1|desporto\s*-\s*rtp|sorteio", tit, re.I):
                    continue
                comp_hint = lines[i + 2] if (i + 2 < len(lines) and len(lines[i + 2]) < 50) else ""
                sport = classifica_sport(f"{tit} {comp_hint}".strip(), f"{tit} {comp_hint}".strip(), True, paese="Portogallo", canale=f"RTP Desporto {idx}")
                if not sport: continue
                try: dt_it = datetime(yr, m_num, int(md.group(1)), int(md.group(3)), int(md.group(4)), tzinfo=LISBON_TZ).astimezone(ROME_TZ)
                except Exception: continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(tit, comp_hint, "", "", sport, "Portogallo", dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Portogallo", "canale": f"RTP Desporto {idx}", "link": url, "tipo": "free", "_live": True, "_raw": f"{tit} {comp_hint}"})
        except Exception:
            pass
    print(f"✅ RTP Play / Desporto: {len(risultati)} eventi")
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
            if r.status_code != 200: continue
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
                    hh, mm, t1, t2, idx_after = int(mt_same.group(1)), int(mt_same.group(2)), mt_same.group(3).strip(), mt_same.group(4).strip(), i + 1
                elif mt_only and i + 1 < len(lines):
                    m_vs = re.match(r"^(.+?)\s+(?:v|vs)\s+(.+)$", lines[i + 1], re.I)
                    if not m_vs: continue
                    hh, mm, t1, t2, idx_after = int(mt_only.group(1)), int(mt_only.group(2)), m_vs.group(1).strip(), m_vs.group(2).strip(), i + 2
                else:
                    continue

                dt_r = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                if not (MIN_DT <= dt_r <= MAX_DT): continue
                k1, k2 = norm_team_py(t1), norm_team_py(t2)
                extra_fx.append({"dt": dt_r, "sport": "Calcio", "comp": "", "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": set()})
                comp_hint = lines[idx_after] if idx_after < len(lines) and not re.match(r"^\d{2}:\d{2}", lines[idx_after]) else ""
                ch_parts = []
                for j in range(idx_after, min(len(lines), idx_after + 6)):
                    if re.match(r"^\d{2}:\d{2}$", lines[j]) or re.search(r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", lines[j].lower()): break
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
            if r.status_code != 200: continue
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


def scarica_albania_sport():
    risultati = []
    mesi_al = {"jan": 1, "janar": 1, "shk": 2, "shkurt": 2, "mar": 3, "mars": 3, "pri": 4, "prill": 4, "maj": 5, "qer": 6, "qershor": 6, "kor": 7, "korrik": 7, "gus": 8, "gusht": 8, "sht": 9, "shtator": 9, "tet": 10, "tetor": 10, "nën": 11, "nen": 11, "nentor": 11, "nëntor": 11, "dhj": 12, "dhjetor": 12, "dec": 12}
    print("🇦🇱 Controllo Tring Sport & Art Sport Albania...")
    try:
        tring_urls = ["https://tring.al/", "https://tring.al/kalendari-sportiv/"]
        r_home = http_get("https://tring.al/", timeout=18)
        if r_home.status_code == 200:
            for a in BeautifulSoup(r_home.text, "html.parser").find_all("a", href=True):
                h = urljoin("https://tring.al/", a["href"])
                if "tring.al" in h.lower() and any(k in h.lower() for k in ("kalendar", "sport", "ngjarj")) and h not in tring_urls:
                    tring_urls.append(h)

        for url in tring_urls[:4]:
            r = r_home if url == "https://tring.al/" and r_home.status_code == 200 else http_get(url, timeout=18)
            if r.status_code != 200: continue
            sp = BeautifulSoup(r.text, "html.parser")
            rows_parsed = []
            for tr in sp.find_all("tr"):
                cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in tr.find_all(["td", "th"])]
                if len(cols) >= 5 and re.search(r"\d{1,2}:\d{2}", cols[1]):
                    rows_parsed.append((cols[0], cols[1], cols[2], cols[3], cols[4]))
            if not rows_parsed:
                lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
                for i, ln in enumerate(lines):
                    md = re.match(r"^(\d{1,2})\s+([a-zë]+)\s+(202\d)$", ln.lower())
                    if md and md.group(2) in mesi_al and i + 4 < len(lines) and re.match(r"^\d{1,2}:\d{2}$", lines[i + 1]):
                        rows_parsed.append((ln, lines[i + 1], lines[i + 2], lines[i + 3], lines[i + 4]))

            for d_col, t_col, ev_col, comp_col, ch_col in rows_parsed:
                md = re.search(r"(\d{1,2})\s+([a-zë]+)\s+(202\d)", d_col.lower())
                mt = re.search(r"(\d{1,2}):(\d{2})", t_col)
                if not md or not mt or md.group(2) not in mesi_al: continue
                try: dt_it = datetime(int(md.group(3)), mesi_al[md.group(2)], int(md.group(1)), int(mt.group(1)), int(mt.group(2)), tzinfo=TIRANE_TZ).astimezone(ROME_TZ)
                except Exception: continue
                if not (MIN_DT <= dt_it <= MAX_DT): continue
                m_tr = re.search(r"tring\s*sport\s*(\d)", ch_col.lower())
                if not m_tr: continue
                ch_name = f"Tring Sport {m_tr.group(1)}"
                full_t = f"{comp_col} {ev_col}".strip()
                sport = classifica_sport(full_t, full_t, True, paese="Albania", canale=ch_name)
                if not sport: continue
                comp, ev_clean = arricchisci_epg(ev_col, comp_col, "", comp_col, sport, "Albania", dt=dt_it)
                risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Albania", "canale": ch_name, "link": "https://tring.al/", "tipo": "pay", "_live": True, "_raw": full_t})
    except Exception as e:
        print(f"⚠️ Errore Tring Sport AL: {e}")

    for i in range(1, 7):
        try:
            r_art = http_get(f"https://tvprofil.com/al/kanalet/art-sport-{i}", timeout=10)
            if r_art.status_code != 200 or "art sport" not in r_art.text.lower(): continue
            cur_date = NOW.astimezone(TIRANE_TZ).date()
            for raw in BeautifulSoup(r_art.text, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", raw).strip()
                mt = re.match(r"^(\d{2}):(\d{2})\s+(.+)$", ln)
                if not mt: continue
                hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower()))
                sport = classifica_sport(tit, tit, True, paese="Albania", canale=f"Art Sport {i}")
                if not sport: continue
                dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=TIRANE_TZ).astimezone(ROME_TZ)
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Albania", dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Albania", "canale": f"Art Sport {i}", "link": "https://artmotion.net/", "tipo": "pay", "_live": has_live, "_raw": tit})
        except Exception:
            pass
    print(f"✅ Albania Live (Tring + Art Sport): {len(risultati)} eventi")
    return risultati


def scarica_arena_sport_ufficiale():
    risultati = []
    sites = [
        ("https://www.tvarenasport.com/tv-sema", "Serbia", "RS", "https://www.tvarenasport.com/"),
        ("https://www.tvarenasport.hr/tv-program", "Croazia", "HR", "https://www.tvarenasport.hr/"),
        ("https://www.tvarenasport.ba/tv-sema", "Bosnia", "BA", "https://www.tvarenasport.ba/"),
    ]
    for url, paese, suffix, link in sites:
        try:
            r = http_get(url, timeout=12, impersonate=True)
            if r.status_code != 200:
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_ch, cur_date = "", NOW.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                m_prem = re.search(r"arena\s*(?:sport\s*)?premium\s*([1-5])\b", low)
                m_ar = re.search(r"arena\s*sport\s*([1-6])\b", low)
                m_fg = re.search(r"arena\s*fight\b", low)
                if m_prem and len(ln) < 35:
                    idx_p = int(m_prem.group(1))
                    if suffix == "RS" or (suffix == "BA" and idx_p <= 3):
                        cur_ch = f"Arena Premium {idx_p} {suffix}"
                    continue
                if m_ar and len(ln) < 35:
                    cur_ch = f"Arena Sport {m_ar.group(1)} {suffix}"
                    continue
                if m_fg and len(ln) < 35 and suffix in ("RS", "HR"):
                    cur_ch = f"Arena Fight {suffix}"
                    continue
                if not cur_ch:
                    continue
                mt = re.match(r"^(\d{2}):(\d{2})\s*(.*)$", ln)
                if not mt:
                    continue
                hh, mm, body = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                if not body and i + 1 < len(lines):
                    body = lines[i + 1].strip()
                if not re.search(LIVE_WORDS_REGEX, body.lower()):
                    continue
                sport = classifica_sport(body, body, True, paese=paese, canale=cur_ch)
                if not sport:
                    continue
                dt_ev = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ROME_TZ)
                if MIN_DT <= dt_ev <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(body, "", "", "", sport, paese, dt=dt_ev)
                    risultati.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": cur_ch, "link": link, "tipo": "pay", "_live": True, "_raw": body})
        except Exception:
            pass
    print(f"✅ Arena Sport Ufficiale (Uživo): {len(risultati)} eventi")
    return risultati


def scarica_forum_sat_e_liveonsat():
    return [], []
