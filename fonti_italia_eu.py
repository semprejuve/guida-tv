import concurrent.futures
import html as html_lib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urljoin
from bs4 import BeautifulSoup
from dati_tv import *


def _parse_italian_article_date(text, fallback_dt):
    mesi = {
        "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6,
        "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
    }
    m = re.search(
        r"\b(\d{1,2})[°º]?\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(202\d))?\b",
        (text or "").lower(),
    )
    if not m:
        return fallback_dt
    g, mese = int(m.group(1)), mesi[m.group(2)]
    anno = int(m.group(3)) if m.group(3) else fallback_dt.year
    if not m.group(3):
        if fallback_dt.month == 12 and mese == 1:
            anno += 1
        elif fallback_dt.month == 1 and mese == 12:
            anno -= 1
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
            raw_txt = blk.get_text("\n")
            for sub in raw_txt.splitlines():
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

    def _not_delayed(m_obj, w=55, w2=35):
        return not re.search(
            r"\bdifferita\b|\breplica\b",
            f"{low[max(0, m_obj.start() - w):m_obj.start()]} {low[m_obj.end():min(len(low), m_obj.end() + w2)]}",
        )

    if "tv8" in low:
        if re.search(r"\bdifferita\b|\breplica\b", low):
            m_d = (
                re.search(r"(\d{1,2})[.:](\d{2})\s*(?:in\s+)?(?:differita|replica)\s+(?:su\s+)?tv8", low)
                or re.search(r"(?:differita|replica)\s+(?:su\s+)?tv8[^0-9]{0,20}(\d{1,2})[.:](\d{2})", low)
            )
            delays.append((sport_hint, f"{int(m_d.group(1)):02d}:{m_d.group(2)}" if m_d else ""))
            if re.search(r"(?:diretta\s+tv\s+su\s+tv8|tv8[^.;,]{0,25}diretta)", low):
                dirette.append(("TV8", "https://tv8.it/streaming", default_ora, "free"))
                seen_names.add("TV8")
        else:
            dirette.append(("TV8", "https://tv8.it/streaming", default_ora, "free"))
            seen_names.add("TV8")

    channel_specs = [
        ("LVF - Serie A (YouTube)", "https://www.youtube.com/@legavolleyfemminile", r"youtube\s+(?:della\s+)?(?:lega\s+volley\s+femminile|lvf)|canale\s+youtube\s+(?:della\s+)?lega|legavolleyfemminile|youtube\s+lvf", "free"),
        ("Skating ISU (YouTube)", "https://www.youtube.com/@SkatingISU", r"(?:youtube|canale\s+youtube)[^.;,]{0,25}(?:skating\s*isu|\bisu\b)|skating\s*isu|\bisu\b[^.;,]{0,20}\byoutube\b", "free"),
        ("ISSF (YouTube)", "https://www.youtube.com/@issfchannel", r"(?:youtube|canale\s+youtube)[^.;,]{0,25}\bissf\b|\bissf\b[^.;,]{0,20}\byoutube\b|\byoutube\s+issf\b", "free"),
        ("Fencing TV", "https://fencingtv.com/", r"\bfencing\s*\.?\s*tv\b", "free"),
        ("Olympics.com", "https://www.olympics.com/it/", r"\bolympics\.com\b|\bolympic\s*channel\b", "free"),
        ("Destination Calcio TV", "https://tv.destinationcalcio.com/", r"\bdestination\s*calcio\b", "free"),
        ("ICC.tv", "https://www.icc-cricket.com/icc-tv/whats-on", r"\bicc\s*\.?\s*tv\b", "free"),
        ("Como TV", "https://tv.comofootball.com/", r"\bcomo\s*tv\b", "free"),
        ("San Marino RTV", "https://www.sanmarinortv.sm/programmi/web-tv", r"\bsan\s*marino\s*rtv\b|\bsmrtv\b", "free"),
        ("FIN TV", "https://www.federnuoto.it/", r"\bfin\s*tv\b|\bsportface\s*tv\b", "free"),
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
        *[(f"Sky Sport {i}", "https://sport.sky.it/", rf"\bsky\s*sport\s*{i}\b|\bcanale\s*{i}\b", "pay") for i in range(251, 260)],
        ("Eurosport 1 IT", "https://www.discoveryplus.com/it/sport", r"\beurosport\s*1\b", "pay"),
        ("Eurosport 2 IT", "https://www.discoveryplus.com/it/sport", r"\beurosport\s*2\b", "pay"),
        ("Discovery+", "https://www.discoveryplus.com/it/sport", r"\bdiscovery\s*\+|\bdiscovery\s+plus\b", "pay"),
        ("Prime Video IT", "https://www.primevideo.com/", r"\bamazon\s+prime\b|\bprime\s+video\b|\blab\s*channel\b", "pay"),
        ("Disney+ IT", "https://www.disneyplus.com/", r"\bdisney\s*\+|\bdisney\s+plus\b", "pay"),
        ("HBO Max IT", "https://www.max.com/", r"\bhbo\s*max\b", "pay"),
        ("DAZN 1 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*1\b|\bcanale\s*214\b|\bzona\s+dazn\b", "pay"),
        ("DAZN 2 IT", "https://www.dazn.com/it-IT/home", r"\bdazn\s*2\b|\bcanale\s*215\b|\bzona\s+dazn\s*2\b", "pay"),
    ]

    for ch_name, ch_link, ch_pat, ch_tipo in channel_specs:
        for m in re.finditer(ch_pat, low):
            if not _not_delayed(m):
                delays.append((sport_hint, default_ora))
                continue
            prefix, suffix = low[max(0, m.start() - 55):m.start()], low[m.end():min(len(low), m.end() + 35)]
            ora_ch = default_ora
            m_dalle = (
                re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", prefix)
                or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suffix)
            )
            if m_dalle and 0 <= int(m_dalle.group(1)) <= 23 and 0 <= int(m_dalle.group(2)) <= 59:
                ora_ch = f"{int(m_dalle.group(1)):02d}:{m_dalle.group(2)}"
            if ch_name not in seen_names:
                dirette.append((ch_name, ch_link, ora_ch, ch_tipo))
                seen_names.add(ch_name)
            break

    if not any(n.startswith("Sky Sport") for n in seen_names):
        m_sky = re.search(r"\bsky\s*sport\b", low)
        if m_sky and _not_delayed(m_sky):
            dirette.append(("Sky Sport", "https://sport.sky.it/", default_ora, "pay"))
            seen_names.add("Sky Sport")
    if not any(n.startswith("Eurosport") for n in seen_names):
        m_es = re.search(r"\beurosport\b", low)
        if m_es and _not_delayed(m_es):
            dirette.append(("Eurosport IT", "https://www.discoveryplus.com/it/sport", default_ora, "pay"))
            seen_names.add("Eurosport IT")

    m_now = re.search(r"\bNOW(?:\s*TV)?\b", raw_txt) or re.search(r"\bnow\s*tv\b|\bsu\s+now\b", low)
    if m_now and _not_delayed(m_now):
        dirette.append(("NOW", "https://www.nowtv.it/", default_ora, "pay"))
        seen_names.add("NOW")

    m_dazn = re.search(r"\bdazn\b", low)
    if m_dazn and _not_delayed(m_dazn, 55, 55):
        ctx_d = f"{low[max(0, m_dazn.start() - 55):m_dazn.start()]} {low[m_dazn.end():min(len(low), m_dazn.end() + 55)]}"
        if re.search(r"\b(?:gratis|gratuit\w*|in\s+chiaro|free|freemium|senza\s+abbonamento)\b", ctx_d):
            dirette.append(("DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home", default_ora, "free"))
        elif ("DAZN 1 IT" not in seen_names and "DAZN 2 IT" not in seen_names) or not re.match(r"^\s*[123]\b", low[m_dazn.end():min(len(low), m_dazn.end() + 55)]):
            dirette.append(("DAZN IT", "https://www.dazn.com/it-IT/home", default_ora, "pay"))

    m_rp = re.search(r"\brai\s*play\b(?!\s*sport)", low)
    if m_rp and _not_delayed(m_rp):
        pref_rp, suff_rp = low[max(0, m_rp.start() - 55):m_rp.start()], low[m_rp.end():min(len(low), m_rp.end() + 35)]
        ora_rp = default_ora
        m_rp_t = re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", pref_rp) or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suff_rp)
        if m_rp_t and 0 <= int(m_rp_t.group(1)) <= 23 and 0 <= int(m_rp_t.group(2)) <= 59:
            ora_rp = f"{int(m_rp_t.group(1)):02d}:{m_rp_t.group(2)}"
        dirette.append(("RaiPlay", "https://www.raiplay.it/dirette", ora_rp, "free"))

    return dirette, delays


DN_COMP_RE = re.compile(
    r"^(Serie A Enilive|Serie A2 \(M\)|LVF A2|LVF A1|Liga Portugal|LaLiga|Serie A Unipol|Lega Basket Serie A|LBA Serie A|NFL|UFC|Campionato Italiano|Serie A|"
    r"Ice Hockey League|Grand Slam of Curling|Gran Turismo World Series|Riyadh Season Horse Racing|National Havoc Robot League|Pro Padel League|Segunda Divisi[óo]n|FIFA Intercontinental Cup|"
    r"Freestyle Friday Championship|Frauen Bundesliga|PDC World Darts Championship|Serie A Women|Rugby European Challenge Cup|European Rugby Champions Cup|UIM-F1H2O World Championship|"
    r"Coppa Italia Frecciarossa \(Volley F A1\))\s+(.+)$",
    re.I,
)


def _parse_dazn_digitalnews_table(html_text, is_free_feed=True):
    out, sp = [], BeautifulSoup(html_text or "", "html.parser")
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
        for sub in blk.get_text("\n").splitlines():
            ln = re.sub(r"\s+", " ", sub).strip()
            m_ln = re.match(r"^(\d{2}/\d{2}/\d{4}\s*[-–]\s*\d{2}:\d{2})\s+(.+)$", ln)
            if m_ln:
                rest = m_ln.group(2).strip()
                m_cmp = DN_COMP_RE.match(rest)
                raw_rows.append((m_ln.group(1), m_cmp.group(1).strip(), m_cmp.group(2).strip(), "") if m_cmp else (m_ln.group(1), "", rest, ""))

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
            out.append({
                "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                "sport": "Programmi & Magazine", "competizione": comp_raw or "Serie A Enilive", "evento": ev_raw,
                "paese": "DAZN Free Italia", "canale": "DAZN App Gratis (IT)", "link": "https://www.dazn.com/it-IT/home",
                "tipo": "free", "_live": True, "_raw": txt_all,
            })
            continue
        if is_free_feed:
            ch_name, paese_ev, tipo_ev = "DAZN App Gratis (IT)", "DAZN Free Italia", "free"
        else:
            low_ex = txt_all.lower()
            ch_name = "DAZN 2 IT" if re.search(r"dazn\s*2|canale\s*215|zona\s+dazn\s*2", low_ex) else ("DAZN 1 IT" if re.search(r"dazn\s*1|canale\s*214|zona\s+dazn", low_ex) else "DAZN IT")
            paese_ev, tipo_ev = "Italia", "pay"
        if is_channel_blocked(ch_name, paese_ev):
            continue
        sport = classifica_sport(txt_all, txt_all, True, paese=paese_ev, cats_text=comp_raw, canale=ch_name)
        if not sport or sport == "Match Sconosciuto":
            continue
        comp, ev_clean = arricchisci_epg(ev_raw, comp_raw, txt_all, comp_raw, sport, paese_ev, dt=dt_ev)
        if sport == "Snooker & Darts" and "darts" in txt_all.lower() and "londra" not in ev_clean.lower():
            ev_clean = f"{ev_clean} (Londra)"
        out.append({
            "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
            "sport": sport, "competizione": comp, "evento": ev_clean,
            "paese": paese_ev, "canale": ch_name, "link": "https://www.dazn.com/it-IT/home",
            "tipo": tipo_ev, "_live": True, "_raw": txt_all,
        })
    return out


def _scarica_raiplay_palinsesto_json():
    out, seen = [], set()
    ch_specs = [
        ("rai-1", "Rai 1", "https://www.raiplay.it/dirette/rai1", False),
        ("rai-2", "Rai 2", "https://www.raiplay.it/dirette/rai2", False),
        ("rai-3", "Rai 3", "https://www.raiplay.it/dirette/rai3", False),
        ("raisport", "Rai Sport", "https://www.raiplay.it/dirette/raisport", True),
        ("raiplay-sport-1", "RaiPlay Sport 1", "https://www.raiplay.it/dirette/raiplaysport1", True),
        ("raiplay-sport-2", "RaiPlay Sport 2", "https://www.raiplay.it/dirette/raiplaysport2", True),
        ("raiplay-sport-3", "RaiPlay Sport 3", "https://www.raiplay.it/dirette/raiplaysport3", True),
    ]
    winter_or_live_ok = {"Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio", "Pallanuoto", "Atletica", "Nuoto", "Ciclismo", "Calcio", "Tennis", "Basket & NBA", "Pallavolo"}
    for off in (0, 1, 2):
        d_cur = (NOW + timedelta(days=off)).date()
        d_json = d_cur.strftime("%d-%m-%Y")
        d_str = d_cur.strftime("%Y-%m-%d")
        for slug, ch_name, ch_link, sport_only in ch_specs:
            if is_channel_blocked(ch_name, "Italia"):
                continue
            for url_tmpl in (
                f"https://www.raiplay.it/palinsesto/app/old/{slug}/{d_json}.json",
                f"https://www.raiplay.it/palinsesto/{slug}/{d_json}.json",
            ):
                try:
                    r = http_get(url_tmpl, timeout=12, impersonate=False)
                    if r.status_code != 200 or not r.text.strip().startswith("{"):
                        continue
                    data = r.json()
                    events_raw = data.get("events") or (data.get("palinsesto") or [{}])[0].get("events") or []
                    if not events_raw:
                        continue
                    for ev in events_raw:
                        tit = (ev.get("name") or ev.get("title") or "").strip()
                        desc = (ev.get("description") or ev.get("webeditorial") or "").strip()
                        ora_s = (ev.get("hour") or ev.get("time") or "").strip()
                        mh = re.match(r"^(\d{1,2})[:.](\d{2})$", ora_s)
                        if not tit or not mh:
                            continue
                        hh, mm = int(mh.group(1)), int(mh.group(2))
                        if not (8 <= hh <= 23):
                            continue
                        full_t = f"{tit} {desc}".strip()
                        low_t = full_t.lower()
                        if re.search(REPLAY_REGEX, low_t) and not re.search(LIVE_WORDS_REGEX, low_t):
                            continue
                        has_live = bool(re.search(LIVE_WORDS_REGEX, low_t))
                        if not has_live and (hh < 9 or hh >= 23):
                            continue
                        sport = classifica_sport(tit, full_t, sport_only, paese="Italia", canale=ch_name)
                        if not sport or sport == "Match Sconosciuto":
                            continue
                        if not has_live and not (ch_name in ("Rai 1", "Rai 2", "RaiPlay Sport 1", "RaiPlay Sport 2", "RaiPlay Sport 3") and sport in winter_or_live_ok):
                            if ch_name == "Rai Sport" and sport in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio", "Nuoto", "Atletica", "Ciclismo", "Tiro a Segno"):
                                continue
                        if sport == "Tiro a Segno" and (not has_live or hh >= 20 or hh < 8):
                            continue
                        dt_ev = datetime(d_cur.year, d_cur.month, d_cur.day, hh, mm, tzinfo=ROME_TZ)
                        if not (MIN_DT <= dt_ev <= MAX_DT):
                            continue
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia", dt=dt_ev)
                        k = (d_str, f"{hh:02d}:{mm:02d}", ch_name, ev_clean.lower())
                        if k not in seen:
                            seen.add(k)
                            out.append({
                                "data": d_str, "ora": f"{hh:02d}:{mm:02d}",
                                "sport": sport, "competizione": comp, "evento": ev_clean,
                                "paese": "Italia", "canale": ch_name, "link": ch_link,
                                "tipo": "free", "_live": has_live or ch_name in ("Rai 2", "Rai 1"), "_raw": full_t,
                            })
                    break
                except Exception:
                    pass
    if out:
        print(f"✅ RaiPlay Palinsesto JSON: {len(out)} eventi")
    return out


def _scarica_questaseratv_it():
    out = []
    qstv_specs = {
        "rai sport": ("Rai Sport", "https://www.raiplay.it/dirette/raisport", True, ["rai-sport", "raisport"]),
        "raiplay sport 1": ("RaiPlay Sport 1", "https://www.raiplay.it/dirette/raiplaysport1", True, ["raiplay-sport-1"]),
        "raiplay sport 2": ("RaiPlay Sport 2", "https://www.raiplay.it/dirette/raiplaysport2", True, ["raiplay-sport-2"]),
        "raiplay sport 3": ("RaiPlay Sport 3", "https://www.raiplay.it/dirette/raiplaysport3", True, ["raiplay-sport-3"]),
        "sportitalia": ("Sportitalia", "https://www.sportitalia.it/", True, ["sportitalia"]),
        "supertennis": ("SuperTennis", "https://www.supertennis.tv/", True, ["supertennis"]),
        "rai 1": ("Rai 1", "https://www.raiplay.it/dirette/rai1", False, ["rai-1", "rai1"]),
        "rai 2": ("Rai 2", "https://www.raiplay.it/dirette/rai2", False, ["rai-2", "rai2"]),
        "rai 3": ("Rai 3", "https://www.raiplay.it/dirette/rai3", False, ["rai-3", "rai3"]),
        "italia 1": ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", False, ["italia-1", "italia1"]),
        "canale 5": ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", False, ["canale-5", "canale5"]),
        "20": ("20 Mediaset", "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", False, ["20-mediaset", "20"]),
        "tv8": ("TV8", "https://tv8.it/streaming", False, ["tv8"]),
        "cielo": ("Cielo", "https://www.cielotv.it/streaming.html", False, ["cielo"]),
        "nove": ("Nove", "https://www.nove.tv/", False, ["nove"]),
        "dmax": ("DMAX", "https://dmax.it/", False, ["dmax"]),
    }
    try:
        r_home = http_get("https://www.questaseratv.it/", timeout=18)
        ch_urls = {}
        if r_home.status_code == 200:
            for a in BeautifulSoup(r_home.text, "html.parser").find_all("a", href=True):
                href = urljoin("https://www.questaseratv.it/", a["href"])
                txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
                low_h = href.lower()
                for key, (_, _, _, slugs) in qstv_specs.items():
                    if txt == key or any(f"/{sl}" in low_h for sl in slugs):
                        ch_urls.setdefault(key, []).append(href)
        for key, (_, _, _, slugs) in qstv_specs.items():
            for sl in slugs[:1]:
                u1 = f"https://www.questaseratv.it/programmi-tv/{sl}"
                ch_urls.setdefault(key, [])
                if u1 not in ch_urls[key]:
                    ch_urls[key].append(u1)

        def fetch_qstv(key, urls_list):
            ch_name, ch_link, sport_only, _ = qstv_specs[key]
            local, seen_l = [], set()
            if is_channel_blocked(ch_name, "Italia"):
                return local
            for url in urls_list[:2]:
                try:
                    rp = http_get(url, timeout=16)
                    if rp.status_code != 200:
                        continue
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
                        if ch_name == "TV8" and not has_live:
                            continue
                        if ch_name == "SuperTennis" and not has_live and (hh < 9 or (extract_team_pair_py(body) is None and not re.search(r"\b(?:atp|wta|next\s+gen|davis)\b", body, re.I)) or re.search(REPLAY_REGEX, body.lower())):
                            continue
                        if ch_name == "Rai Sport" and not has_live and (hh < 14 or hh >= 22):
                            continue
                        if not has_live and re.match(r"^(?:sci\s+di\s+fondo|sci\s+alpino|sci\s+freestyle|snowboard|biathlon|nuoto|atletica|ciclismo)$", body.strip(), re.I):
                            continue
                        sport = classifica_sport(body, body, sport_only, paese="Italia", canale=ch_name)
                        if not sport or sport == "Match Sconosciuto":
                            continue
                        if sport == "Tiro a Segno" and (not has_live or hh >= 20 or hh < 8):
                            continue
                        dt_ev = datetime(ev_date.year, ev_date.month, ev_date.day, hh, mm, tzinfo=ROME_TZ)
                        comp, ev_clean = arricchisci_epg(body, "", body, "", sport, "Italia", dt=dt_ev)
                        k = (ev_date.strftime("%Y-%m-%d"), f"{hh:02d}:{mm:02d}", ev_clean.lower())
                        if k not in seen_l:
                            seen_l.add(k)
                            local.append({
                                "data": ev_date.strftime("%Y-%m-%d"), "ora": f"{hh:02d}:{mm:02d}",
                                "sport": sport, "competizione": comp, "evento": ev_clean,
                                "paese": "Italia", "canale": ch_name, "link": ch_link,
                                "tipo": "free", "_live": has_live or (ch_name == "Rai 2" and sport in ("Sci Alpino", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio")), "_raw": body, "_epg": True,
                            })
                except Exception:
                    pass
            return local

        ex = concurrent.futures.ThreadPoolExecutor(max_workers=5)
        futs = [ex.submit(fetch_qstv, k, u) for k, u in ch_urls.items()]
        done, _ = concurrent.futures.wait(futs, timeout=28)
        for fut in done:
            try:
                out.extend(fut.result())
            except Exception:
                pass
        ex.shutdown(wait=False, cancel_futures=True)
    except Exception as e:
        print(f"⚠️ Errore QuestaSeraTV: {e}")
    print(f"✅ QuestaSeraTV IT: {len(out)} eventi")
    return out


def _scarica_supertennis_palinsesto(real_fixtures=None):
    out, seen = [], set()
    tennis_fx = [fx for fx in (real_fixtures or []) if fx.get("sport") == "Tennis" and MIN_DT <= fx["dt"] <= MAX_DT]
    try:
        r = http_get("https://www.supertennis.tv/Palinsesto", timeout=15, impersonate=True)
        if r.status_code == 200:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = NOW.date()
            for i, ln in enumerate(lines):
                cur_date = _parse_italian_article_date(ln, datetime(cur_date.year, cur_date.month, cur_date.day, tzinfo=ROME_TZ)).date()
                mt = re.match(r"^(\d{1,2})[:.](\d{2})(?:\s*[-–]\s*\d{1,2}[:.]\d{2})?\s*(.*)$", ln)
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if not (8 <= hh <= 23):
                    continue
                body = mt.group(3).strip() or (lines[i + 1].strip() if i + 1 < len(lines) else "")
                low = body.lower()
                if not body or re.search(REPLAY_REGEX, low) or re.search(MAGAZINE_ALWAYS_REGEX, low):
                    continue
                has_live = bool(re.search(LIVE_WORDS_REGEX, low))
                if not has_live and not re.search(r"\b(?:atp|wta|next\s+gen|davis|united\s+cup|billie\s+jean)\b", low) and extract_team_pair_py(body) is None:
                    continue
                dt_ev = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ROME_TZ)
                if not (MIN_DT <= dt_ev <= MAX_DT):
                    continue
                if extract_team_pair_py(body) is None and tennis_fx:
                    near = [fx for fx in tennis_fx if -45 <= (fx["dt"] - dt_ev).total_seconds() / 60 <= 180]
                    for fx in near:
                        k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), f"{fx['t1']} - {fx['t2']}".lower())
                        if k not in seen:
                            seen.add(k)
                            out.append({
                                "data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"),
                                "sport": "Tennis", "competizione": fx.get("comp") or "Tennis", "evento": f"{fx['t1']} - {fx['t2']}",
                                "paese": "Italia", "canale": "SuperTennis", "link": "https://www.supertennis.tv/",
                                "tipo": "free", "_live": True, "_raw": f"{body} {fx['t1']} - {fx['t2']}",
                            })
                    continue
                comp, ev_clean = arricchisci_epg(body, "", body, "", "Tennis", "Italia", dt=dt_ev)
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_clean.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({
                        "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                        "sport": "Tennis", "competizione": comp, "evento": ev_clean,
                        "paese": "Italia", "canale": "SuperTennis", "link": "https://www.supertennis.tv/",
                        "tipo": "free", "_live": True, "_raw": body,
                    })
    except Exception:
        pass
    if out:
        print(f"✅ SuperTennis Palinsesto: {len(out)} eventi")
    return out


def _hint_sport_from_title(tit):
    low = (tit or "").lower()
    if "scherma" in low or "fencing" in low or "fioretto" in low or "spada" in low or "sciabola" in low:
        return "Scherma"
    if "tiro a segno" in low or "tiro a volo" in low or "carabina" in low or "pistola" in low or "issf" in low:
        return "Tiro a Segno"
    if "pallanuoto" in low or "waterpolo" in low or "water polo" in low:
        return "Pallanuoto"
    if "volley" in low or "pallavolo" in low:
        return "Pallavolo"
    if "basket" in low or "pallacanestro" in low or "nba" in low or "eurocup" in low or "eurolega" in low:
        return "Basket & NBA"
    if "pallamano" in low:
        return "Pallamano"
    if "formula e" in low or "formula 1" in low or re.search(r"\bf1\b", low):
        return "Formula 1"
    if "motogp" in low:
        return "MotoGP"
    if "rugby" in low:
        return "Rugby"
    if re.search(r"\b(?:ufc|mma)\b", low):
        return "UFC & MMA"
    if "tennis" in low or "next gen" in low:
        return "Tennis"
    if "ski cross" in low or "skicross" in low or "freestyle" in low or "moguls" in low or "slopestyle" in low:
        return "Sci Freestyle"
    if "sci alpino" in low:
        return "Sci Alpino"
    if "biathlon" in low or "sci di fondo" in low or "combinata nordica" in low or "salto con gli sci" in low:
        return "Biathlon & Fondo"
    if "bob" in low or "skeleton" in low or "slittino" in low:
        return "Bob & Skeleton"
    if "short track" in low or "speed skating" in low or "pattinaggio" in low:
        return "Pattinaggio"
    if "snooker" in low or "freccette" in low or "darts" in low:
        return "Snooker & Darts"
    if "cricket" in low:
        return "Cricket"
    return ""


def scarica_guide_italiane(real_fixtures=None):
    eventi, tv8_differite, tv8_dirette, it_dates = [], [], [], set()
    print("🇮🇹 Scarico guide sportive italiane (OA Sport + Datasport + SimoneSalvador + DigitalNews + RaiPlay + QuestaSeraTV + SuperTennis)...")

    CH_HINT_RE = r"(?:diretta|differita|in\s+diretta|in\s+streaming|gratis|youtube|tv8|rai|sky|now|dazn|cielo|nove|dmax|supertennis|sportitalia|eurosport|discovery|prime|disney|hbo|eurovision|fifa|icc|issf|skating|como\s*tv|san\s*marino|fencing|destination\s*calcio|olympics\.com|lab\s*channel|fin\s*tv|sportface)"

    def parse_article_lines(art_dt, lines, is_daily_schedule, sport_hint="", is_news_guide=False):
        added_count = 0
        base_date_str = art_dt.strftime("%Y-%m-%d")
        if is_daily_schedule and not is_news_guide:
            it_dates.add(base_date_str)
        cur_sport, saw_daytime = sport_hint, False
        for line in lines:
            if not is_daily_schedule and "tv8" not in line.lower():
                continue
            ora_ev, ev_desc, canali_txt, is_night_next = "", "", "", False
            m_time = re.match(r"^(?:non\s+prima\s+delle\s+|ore\s+|dalle\s+)?(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?\s*(?:\((?:nella\s+)?notte[^)]*\))?\s*[,:]?\s+(.+)$", line, re.I)
            if m_time:
                hh, mm = int(m_time.group(1)), int(m_time.group(2))
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                if hh >= 12:
                    saw_daytime = True
                if hh < 6 and (saw_daytime or re.search(r"\bnella\s+notte\b", line, re.I)):
                    is_night_next = True
                ora_ev, rest = f"{hh:02d}:{mm:02d}", m_time.group(3).strip()
                m_par = re.search(rf"\s*\(([^)]*{CH_HINT_RE}[^)]*)\)\s*\.?$", rest, re.I)
                if m_par:
                    ev_desc, canali_txt = rest[:m_par.start()].strip(), m_par.group(1).strip()
                else:
                    m_last = re.search(rf"\s+[–—-]\s+([^–—]*{CH_HINT_RE}[^–—]*)$", rest, re.I)
                    if m_last:
                        ev_desc, canali_txt = rest[:m_last.start()].strip(), m_last.group(1).strip()
                    else:
                        parts = re.split(r"\s+[–—]\s+", rest, maxsplit=1)
                        if len(parts) != 2:
                            parts = re.split(r"\s+-\s+", rest, maxsplit=1)
                        if len(parts) != 2:
                            continue
                        ev_desc, canali_txt = parts[0].strip(), parts[1].strip()
            elif re.search(r"\bore\s+(\d{1,2})[.:](\d{2})", line.lower()) and re.search(r"diretta|youtube|rai\s*play|sky\s*sport|dazn|disney|prime\s+video|hbo|icc|issf|skating|como\s*tv|fencing|supertennis|lab\s*channel", line.lower()):
                m_ds = (
                    re.search(r"^(.*?)\bore\s+(\d{1,2})[.:](\d{2})\s*(?:\((?:nella\s+)?notte[^)]*\))?\s*[–—:-]?\s*(.+?)[.;]\s*((?:diretta|in\s+diretta|streaming|tv|youtube|rai|sky|dazn|disney|prime|hbo|icc|issf|skating|como|fencing|supertennis|lab).+)$", line, re.I)
                    or re.search(r"^(.*?)\bore\s+(\d{1,2})[.:](\d{2})\s*[–—:-]?\s*(.+?)\.\s*(diretta\s+.+)$", line, re.I)
                )
                if not m_ds:
                    continue
                hh, mm = int(m_ds.group(2)), int(m_ds.group(3))
                if hh >= 12:
                    saw_daytime = True
                if hh < 6 and (saw_daytime or re.search(r"\bnella\s+notte\b", line, re.I)):
                    is_night_next = True
                ora_ev, ev_desc, canali_txt = f"{hh:02d}:{mm:02d}", f"{m_ds.group(1).strip(' .')} {m_ds.group(4).strip()}".strip(), m_ds.group(5).strip()
            else:
                if re.match(r"^[A-ZÀ-ÖØ-Þ\s&]{3,25}\.$", line):
                    cur_sport = line.rstrip(".")
                if "tv8" in line.lower() and re.search(r"\bdifferit", line.lower()):
                    m_tv8 = re.search(r"(\d{1,2})[.:](\d{2})", line)
                    tv8_differite.append((base_date_str, classifica_sport(line, line, False, paese="Italia") or "", f"{int(m_tv8.group(1)):02d}:{m_tv8.group(2)}" if m_tv8 else "", line.lower()))
                continue

            ev_dt_eff = art_dt + timedelta(days=1) if is_night_next else art_dt
            date_str = ev_dt_eff.strftime("%Y-%m-%d")
            sport_direct = classifica_sport(ev_desc, ev_desc, False, paese="Italia")
            if sport_direct and sport_direct != "Match Sconosciuto":
                ev_full, sport = ev_desc, sport_direct
            else:
                ev_full = f"{cur_sport} {ev_desc}".strip() if cur_sport and cur_sport.lower() not in ev_desc.lower() else ev_desc
                sport = classifica_sport(ev_full, ev_full, False, paese="Italia")

            if not sport or sport == "Match Sconosciuto":
                if "tv8" in canali_txt.lower() and re.search(r"\bdifferita\b|\breplica\b", canali_txt.lower()):
                    _, delays = _extract_it_channels_and_delays(canali_txt, ora_ev, "")
                    for sp_d, ora_d in delays:
                        tv8_differite.append((date_str, sp_d, ora_d, f"{ev_full} {canali_txt}".lower()))
                continue

            dirette, delays = _extract_it_channels_and_delays(canali_txt, ora_ev, sport)
            for sp_d, ora_d in delays:
                if "tv8" in canali_txt.lower():
                    tv8_differite.append((date_str, sp_d, ora_d, f"{ev_full} {canali_txt}".lower()))
            if not is_daily_schedule:
                continue
            comp, ev_clean = arricchisci_epg(ev_full, "", "", "", sport, "Italia", dt=ev_dt_eff)
            for ch_name, ch_link, ora_ch, ch_tipo in dirette:
                if ch_name == "TV8":
                    tv8_dirette.append((date_str, sport, ora_ch))
                paese_ev = (
                    "San Marino" if ch_name == "San Marino RTV"
                    else ("DAZN Free Italia" if ch_name == "DAZN App Gratis (IT)"
                    else ("Italia YouTube" if ch_name == "LVF - Serie A (YouTube)"
                    else ("YouTube" if "(YouTube)" in ch_name
                    else ("Europa" if ch_name in ("ICC.tv", "Eurovision Sport", "FIFA+", "Fencing TV", "Destination Calcio TV", "Olympics.com") else "Italia"))))
                )
                if is_channel_blocked(ch_name, paese_ev):
                    continue
                eventi.append({
                    "data": date_str, "ora": ora_ch, "sport": sport, "competizione": comp, "evento": ev_clean,
                    "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo,
                    "_live": True, "_raw": ev_full,
                })
                added_count += 1
        return added_count

    seen_oa_urls = set()
    for rss_url in ("https://www.oasport.it/tag/sport-in-tv-oggi/feed/", "https://www.oasport.it/tag/sport-in-tv/feed/", "https://www.oasport.it/feed/"):
        try:
            r_rss = http_get(rss_url, timeout=20)
            if r_rss.status_code != 200 or "<item>" not in r_rss.text:
                continue
            ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
            for it in ET.fromstring(r_rss.content).findall("./channel/item")[:20]:
                link_it = (it.findtext("link") or "").strip()
                if link_it in seen_oa_urls:
                    continue
                tit = html_lib.unescape(it.findtext("title") or "")
                low_t = tit.lower()
                if re.search(r"\b(?:pagelle|risultati|classifica|cronaca|moviola|highlights|infortunio|calciomercato)\b", low_t):
                    continue
                if not re.search(r"sport in tv|oggi|domani|dove vedere|in tv|orari|programma|youtube|raiplay|sky sport|disney\+|dazn|prime video|icc|issf|skating|snooker|speed skating|short track|bob|skeleton|combinata|sci\s*alpino|sci\s*di\s*fondo|biathlon|salto\s*con\s*gli\s*sci|formula 1|\bf1\b|como tv|fencing|scherma|eurocup|eurolega|supertennis|next gen|serie b|ski\s*cross|freestyle|pallanuoto|diretta gol", low_t):
                    continue
                art_dt = _parse_italian_article_date(tit, NOW)
                if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                    body = it.findtext("c:encoded", namespaces=ns) or ""
                    if not body or len(body) < 250:
                        continue
                    is_full_day = "sport in tv" in low_t or "sport-in-tv" in link_it.lower() or "sport invernali" in low_t
                    cnt_rss = parse_article_lines(art_dt, _extract_html_lines(body), True, sport_hint=_hint_sport_from_title(tit), is_news_guide=not is_full_day)
                    if cnt_rss > 0:
                        seen_oa_urls.add(link_it)
        except Exception as e:
            print(f"⚠️ Errore RSS IT {rss_url}: {e}")

    for tag_url in ("https://www.oasport.it/tag/sport-in-tv-oggi/", "https://www.oasport.it/tag/sport-in-tv/", "https://www.datasport.it/sport-in-tv/"):
        try:
            r_t = http_get(tag_url, timeout=20)
            if r_t.status_code != 200:
                continue
            art_links, seen_l = [], set()
            for a in BeautifulSoup(r_t.text, "html.parser").find_all("a", href=True):
                h = urljoin(tag_url, a["href"])
                low_h, txt_l = h.lower(), (a.get_text(" ", strip=True) or "").lower()
                if h in seen_l or h in seen_oa_urls or any(x in low_h for x in ("/category/", "/tag/", "/feed", "#")):
                    continue
                if re.search(r"/202\d/", low_h) and any(k in f"{low_h} {txt_l}" for k in ("sport-in-tv", "dove-vedere", "in-tv", "orari", "tv8", "volley", "basket", "tiro", "disney", "youtube", "icc", "issf", "skating", "pallamano", "bob", "skeleton", "combinata", "biathlon", "sci-alpino", "sci-di-fondo", "snooker", "speed-skating", "formula-1", "under-17", "fencing", "scherma", "eurocup", "eurolega", "supertennis", "next-gen", "serie-b", "ski-cross", "skicross", "freestyle", "pallanuoto", "diretta-gol", "sport-invernali")):
                    seen_l.add(h)
                    art_links.append(h)
            for u in art_links[:12]:
                seen_oa_urls.add(u)
                rp = http_get(u, timeout=18)
                if rp.status_code != 200:
                    continue
                sp = BeautifulSoup(rp.text, "html.parser")
                tit = sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else ""
                art_dt = _parse_italian_article_date(tit, NOW)
                if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                    is_full_day = "sport in tv" in tit.lower() or "sport-in-tv" in u.lower() or "sport invernali" in tit.lower()
                    parse_article_lines(art_dt, _extract_html_lines(rp.text), True, sport_hint=_hint_sport_from_title(tit), is_news_guide=not is_full_day)
        except Exception as e:
            print(f"⚠️ Errore Tag IT {tag_url}: {e}")

    try:
        r_ss = http_get("https://simonesalvador.it/sport-in-tv-oggi", timeout=18, impersonate=True)
        if r_ss.status_code == 200:
            ss_before = len(eventi)
            sp_ss = BeautifulSoup(r_ss.text, "html.parser")
            tit_ss = sp_ss.find("h1").get_text(" ", strip=True) if sp_ss.find("h1") else ""
            art_dt_ss = _parse_italian_article_date(tit_ss, NOW)
            parse_article_lines(art_dt_ss, _extract_html_lines(r_ss.text), True, is_news_guide=False)
            print(f"✅ SimoneSalvador IT: +{len(eventi) - ss_before} eventi")
    except Exception as e:
        print(f"⚠️ Errore SimoneSalvador: {e}")

    try:
        dn_gratis, dn_other, seen_dn = [], [], set()
        for dn_hub in ("https://www.digital-news.it/news/dazn", "https://www.digital-news.it/tag/dazn/"):
            r_dn = http_get(dn_hub, timeout=18)
            if r_dn.status_code != 200:
                continue
            for a in BeautifulSoup(r_dn.text, "html.parser").find_all("a", href=True):
                h, txt_a = urljoin("https://www.digital-news.it/", a["href"]), (a.get_text(" ", strip=True) or "").lower()
                if h in seen_dn or "/news/" not in h.lower():
                    continue
                if re.search(r"gratis|free|senza abbonamento|in chiaro", f"{txt_a} {h.lower()}"):
                    seen_dn.add(h)
                    dn_gratis.append(h)
                elif any(k in txt_a or k in h.lower() for k in ("palinsest", "programmazione", "serie a", "serie b", "dazn", "sport in tv", "basket", "volley", "nfl", "ufc")):
                    seen_dn.add(h)
                    dn_other.append(h)
        dn_before = len(eventi)
        for u_dn, is_free_dn in [(u, True) for u in dn_gratis[:4]] + [(u, False) for u in dn_other[:5]]:
            rp = http_get(u_dn, timeout=16)
            if rp.status_code != 200:
                continue
            tbl_evs = _parse_dazn_digitalnews_table(rp.text, is_free_feed=is_free_dn)
            if tbl_evs:
                eventi.extend(tbl_evs)
            else:
                sp_dn = BeautifulSoup(rp.text, "html.parser")
                art_dt_dn = _parse_italian_article_date(sp_dn.find("h1").get_text(" ", strip=True) if sp_dn.find("h1") else "", NOW)
                if MIN_DT.date() - timedelta(days=2) <= art_dt_dn.date() <= MAX_DT.date():
                    parse_article_lines(art_dt_dn, _extract_html_lines(rp.text), True, is_news_guide=not is_free_dn)
        print(f"✅ Digital-News (DAZN Free + Multisport IT): +{len(eventi) - dn_before} eventi")
    except Exception as e:
        print(f"⚠️ Errore Digital-News: {e}")

    eventi.extend(_scarica_raiplay_palinsesto_json())
    eventi.extend(_scarica_questaseratv_it())
    eventi.extend(_scarica_supertennis_palinsesto(real_fixtures))
    print(f"✅ Guide Italiane: {len(eventi)} eventi IT totali, {len(tv8_differite)} differite TV8")
    return eventi, tv8_differite, tv8_dirette, it_dates

def scarica_raiplay_sport():
    risultati = []
    try:
        r_dir = http_get("https://www.raiplay.it/dirette.json", timeout=15)
        if r_dir.status_code == 200 and r_dir.text.strip().startswith("{"):
            for item in r_dir.json().get("contents", []):
                ch_name = (item.get("channel") or item.get("name") or "").strip()
                if not re.search(r"rai\s*play\s*sport\s*[123]|rai\s*sport", ch_name, re.I) or is_channel_blocked(ch_name, "Italia"):
                    continue
                slug_rp = re.sub(r"\s+", "", ch_name.lower())
                for slot_key in ("currentItem", "nextItem"):
                    cur = item.get(slot_key) or {}
                    tit, desc = (cur.get("name") or "").strip(), (cur.get("description") or "").strip()
                    if not tit or re.search(r"palinsesto|nessuna trasmissione", tit, re.I):
                        continue
                    dt_ev = NOW
                    if slot_key == "nextItem":
                        mh = re.match(r"^(\d{1,2}):(\d{2})$", (cur.get("hour") or cur.get("time") or "").strip())
                        if not mh:
                            continue
                        dt_ev = NOW.replace(hour=int(mh.group(1)), minute=int(mh.group(2)), second=0, microsecond=0)
                        if dt_ev < NOW - timedelta(hours=2):
                            dt_ev += timedelta(days=1)
                    sport = classifica_sport(tit, f"{tit} {desc}", True, paese="Italia", canale=ch_name)
                    if sport and sport != "Match Sconosciuto":
                        if sport == "Tiro a Segno" and (dt_ev.hour >= 20 or dt_ev.hour < 8 or not re.search(LIVE_WORDS_REGEX, f"{tit} {desc}".lower())):
                            continue
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia", dt=dt_ev)
                        risultati.append({
                            "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Italia", "canale": ch_name, "link": f"https://www.raiplay.it/dirette/{slug_rp}",
                            "tipo": "free", "_live": True, "_raw": f"{tit} {desc}",
                        })
    except Exception:
        pass
    print(f"✅ RaiPlay dirette.json: {len(risultati)} eventi")
    return risultati


def scarica_digisport_ro_online():
    risultati = []
    mesi_ro = {
        "ianuarie": 1, "februarie": 2, "martie": 3, "aprilie": 4, "mai": 5, "iunie": 6,
        "iulie": 7, "august": 8, "septembrie": 9, "octombrie": 10, "noiembrie": 11, "decembrie": 12,
        "ian": 1, "feb": 2, "mar": 3, "apr": 4, "iun": 6, "iul": 7, "aug": 8, "sep": 9, "oct": 10, "noi": 11, "dec": 12,
    }
    print("🇷🇴 Controllo Digi Sport RO (TV 1-4 + Exclusiv online)...")
    for url in ("https://www.digisport.ro/program-tv", "https://www.digisport.ro/program-tv/exclusiv-online", "https://www.digisport.ro/live"):
        try:
            r = http_get(url, timeout=22)
            if r.status_code != 200:
                continue
            cur_date = NOW.astimezone(BUCHAREST_TZ).date()
            cur_ch = ("Digi Sport Online", "https://www.digisport.ro/live", "free", False) if "exclusiv-online" in url else None
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                line = re.sub(r"\s+", " ", raw).strip()
                if not line:
                    continue
                low = line.lower()
                if "exclusiv online" in low or "exclusiv pe digisport.ro" in low or "live video" in low:
                    cur_ch = ("Digi Sport Online", "https://www.digisport.ro/live", "free", False)
                    continue
                m_ds = re.match(r"^digi\s*sport\s*([1-4])\b", low)
                if m_ds and len(line) < 35 and "exclusiv-online" not in url:
                    idx = m_ds.group(1)
                    cur_ch = (f"Digi Sport {idx}", f"https://www.digisport.ro/live/digisport-{idx}", "pay", True)
                    continue
                md = re.search(r"\b(\d{1,2})\s+(ianuarie|februarie|martie|aprilie|mai|iunie|iulie|august|septembrie|octombrie|noiembrie|decembrie|ian|feb|mar|apr|iun|iul|aug|sep|oct|noi|dec)\b", low)
                if md and len(line) < 45:
                    m_num = mesi_ro[md.group(2)]
                    try:
                        cur_date = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date()
                    except Exception:
                        pass
                    continue
                if not cur_ch:
                    continue
                mt = re.search(r"\b(\d{1,2}):(\d{2})\b", line)
                if not mt:
                    continue
                titolo = re.sub(r"\b\d{1,2}:\d{2}\b", "", line).replace("|", " ").strip(" -–—•")
                if len(titolo) < 5:
                    continue
                ch_name, ch_link, ch_tipo, is_epg_ch = cur_ch
                if is_channel_blocked(ch_name, "Romania"):
                    continue
                has_live = (not is_epg_ch) or bool(re.search(LIVE_WORDS_REGEX, low))
                if is_epg_ch and re.search(REPLAY_REGEX, low) and not has_live:
                    continue
                sport = classifica_sport(titolo, titolo, True, paese="Romania", canale=ch_name)
                if not sport:
                    continue
                try:
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BUCHAREST_TZ).astimezone(ROME_TZ)
                except Exception:
                    continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(titolo, "", "", "", sport, "Romania", dt=dt_it)
                    risultati.append({
                        "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": "Romania", "canale": ch_name, "link": ch_link,
                        "tipo": ch_tipo, "_live": has_live, "_raw": titolo, "_epg": is_epg_ch,
                    })
        except Exception as e:
            print(f"⚠️ Errore DigiSport RO {url}: {e}")
    print(f"✅ Digi Sport RO Ufficiale: {len(risultati)} eventi")
    return risultati


def scarica_rsi_play():
    risultati, seen = [], set()
    print("🇨🇭 Controllo SRG SSR Play Svizzera (RSI / SRF / RTS)...")
    bu_specs = (
        ("rsi", "RSI Play", "https://www.rsi.ch/play/tv/sport"),
        ("srf", "SRF Play", "https://www.srf.ch/play/tv/sport"),
        ("rts", "RTS Play", "https://www.rts.ch/play/tv/sport"),
    )
    for bu, ch_name, ch_link in bu_specs:
        items = []
        try:
            r = http_get(
                f"https://il.srgssr.ch/integrationlayer/2.0/{bu}/mediaList/video/scheduledLivestreams?pageSize=60",
                headers={"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"},
                timeout=20,
            )
            if r.status_code == 200:
                items.extend(r.json().get("mediaList", []))
        except Exception as e:
            print(f"⚠️ Errore {ch_name} API: {e}")
        if not items and bu == "rsi":
            try:
                r = http_get(ch_link, timeout=20)
                if r.status_code == 200:
                    sc = BeautifulSoup(r.text, "html.parser").find("script", id="__NEXT_DATA__")
                    if sc and sc.string:
                        def walk(obj):
                            if isinstance(obj, dict):
                                if "title" in obj and ("validFrom" in obj or "date" in obj or "startDate" in obj):
                                    items.append(obj)
                                for v in obj.values():
                                    walk(v)
                            elif isinstance(obj, list):
                                for v in obj:
                                    walk(v)
                        walk(json.loads(sc.string))
            except Exception as e:
                print(f"⚠️ Errore RSI fallback: {e}")

        for it in items:
            if not isinstance(it, dict):
                continue
            norm_s = lambda x: (x or "").replace("’", "'").replace("‘", "'").replace("´", "'").strip()
            title = re.sub(r"^(?:FOOTBALL|SKI(?:\s+ALPIN)?|TENNIS|BASKET(?:BALL)?|HOCKEY|VOLLEYBALL|HANDBALL)\s+", "", norm_s(it.get("title")), flags=re.I).strip()
            lead = norm_s(it.get("lead") or it.get("description"))
            cat = norm_s((it.get("category") or {}).get("title", "") if isinstance(it.get("category"), dict) else ((it.get("show") or {}).get("title", "") if isinstance(it.get("show"), dict) else ""))
            raw_dt = it.get("validFrom") or it.get("startDate") or it.get("date") or ""
            if not title or not raw_dt:
                continue
            try:
                dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).astimezone(ROME_TZ)
            except Exception:
                continue
            if not (MIN_DT <= dt <= MAX_DT):
                continue
            sport = classifica_sport(f"{title} {cat}".strip(), f"{title} {cat} {lead}".strip(), True, paese="Svizzera", cats_text=cat, canale=ch_name)
            if sport:
                comp, ev_clean = arricchisci_epg(title, cat, lead, cat, sport, "Svizzera", dt=dt)
                k = (dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M"), ch_name, ev_clean.lower())
                if k not in seen:
                    seen.add(k)
                    risultati.append({
                        "data": dt.strftime("%Y-%m-%d"), "ora": dt.strftime("%H:%M"),
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": "Svizzera", "canale": ch_name, "link": ch_link,
                        "tipo": "free", "_live": True, "_raw": f"{title} {cat} {lead}",
                    })
    print(f"✅ Svizzera SRG Play (RSI/SRF/RTS): {len(risultati)} eventi")
    return risultati


def scarica_rtp_play():
    risultati, seen_rtp = [], set()
    mesi_pt = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6, "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}
    print("🇵🇹 Controllo RTP Play (Direto & RTP Desporto → RTP Play)...")
    try:
        r_dir = http_get("https://www.rtp.pt/play/direto", timeout=20, impersonate=True)
        if r_dir.status_code == 200:
            for a in BeautifulSoup(r_dir.text, "html.parser").find_all("a", href=True):
                href = urljoin("https://www.rtp.pt/", a["href"])
                if "/play/direto/" not in href.lower():
                    continue
                txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                if len(txt) < 8 or re.search(r"antena\s*[123]|not[íi]cias|madeira|a[çc]ores|[áa]frica|mem[óo]ria|zig\s*zag|sorteio|desporto\s*-\s*rtp|enter\s*-|pai\s+tirano|desgarrada", txt.lower()):
                    continue
                m_hm = re.search(r"\b(\d{1,2})\s*[hH:]\s*(\d{2})\b", txt)
                is_live_tag = bool(re.search(r"\b(?:em\s+direto|direto|ao\s+vivo|live)\b", txt, re.I))
                if m_hm and 0 <= int(m_hm.group(1)) <= 23 and 0 <= int(m_hm.group(2)) <= 59:
                    now_pt = NOW.astimezone(LISBON_TZ)
                    dt_ev = now_pt.replace(hour=int(m_hm.group(1)), minute=int(m_hm.group(2)), second=0, microsecond=0).astimezone(ROME_TZ)
                elif is_live_tag and not re.search(r"(?:^|\s)[hH]\d{2}\b", txt):
                    dt_ev = NOW
                else:
                    continue
                tit_clean = re.sub(r"(?:^|\s)(?:\d{0,2}\s*[hH:]\s*\d{2}|[hH]\d{2})\s*[-–—]?\s*", " ", txt).strip()
                tit_clean = re.sub(r"\s+", " ", tit_clean).strip(" -–—•")
                if len(tit_clean) < 5 or re.search(r"^(?:h\d{2}\b|direto\b)", tit_clean, re.I):
                    continue
                sport = classifica_sport(tit_clean, tit_clean, "rtpdesporto" in href.lower(), paese="Portogallo", canale="RTP Play")
                if not sport or sport == "Match Sconosciuto":
                    continue
                comp, ev_clean = arricchisci_epg(tit_clean, "", "", "", sport, "Portogallo", dt=dt_ev)
                k = (dt_ev.strftime("%Y-%m-%d"), ev_clean.lower())
                if k not in seen_rtp:
                    seen_rtp.add(k)
                    risultati.append({
                        "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": "Portogallo", "canale": "RTP Play", "link": href,
                        "tipo": "free", "_live": True, "_raw": tit_clean,
                    })
    except Exception as e:
        print(f"⚠️ Errore RTP Play /direto: {e}")

    now_pt = NOW.astimezone(LISBON_TZ)
    for idx in range(1, 6):
        url = f"https://www.rtp.pt/play/direto/rtpdesporto{idx}"
        try:
            r = http_get(url, timeout=18, impersonate=True)
            if r.status_code != 200:
                continue
            sp_rtp = BeautifulSoup(r.text, "html.parser")
            cand_blocks = [re.sub(r"\s+", " ", blk.get_text(" ", strip=True)).strip() for blk in sp_rtp.find_all(["li", "article", "tr", "div"]) if 10 <= len(blk.get_text(" ", strip=True)) <= 220]
            lines = [re.sub(r"\s+", " ", x).strip() for x in sp_rtp.get_text("\n").splitlines() if x.strip()]
            for src_lines in (cand_blocks, lines):
                for ln in src_lines:
                    md = re.search(r"(\d{1,2})\s+(?:de\s+)?(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\b[^0-9]{0,12}(\d{1,2})\s*[hH:]\s*(\d{2})\s*(.+)$", ln, re.I)
                    if md:
                        m_num = mesi_pt[md.group(2).lower()]
                        yr = now_pt.year + (1 if now_pt.month == 12 and m_num == 1 else 0)
                        d_day, hh, mm, tit = int(md.group(1)), int(md.group(3)), int(md.group(4)), md.group(5)
                    else:
                        m_hoje = re.search(r"(?:hoje|em\s+direto)\s*[-–—:,]?\s*(\d{1,2})\s*[hH:]\s*(\d{2})\s*(.+)$", ln, re.I)
                        if not m_hoje:
                            continue
                        yr, m_num, d_day, hh, mm, tit = now_pt.year, now_pt.month, now_pt.day, int(m_hoje.group(1)), int(m_hoje.group(2)), m_hoje.group(3)
                    tit = re.sub(r"^(?:\d{0,2}\s*[hH:]\s*\d{2}|[hH]\d{2})\s*[-–—]?\s*", "", tit).strip()
                    tit = re.split(r"\s+(?:Ver\s+em\s+direto|Direto|Live)\b", tit, maxsplit=1, flags=re.I)[0].strip()
                    if len(tit) < 5 or re.search(r"antena\s*1|desporto\s*-\s*rtp|sorteio", tit, re.I):
                        continue
                    comp_hint = ln if re.search(r"\b(?:europeu|euro|mundial|campeonato|champions|liga|ta[çc]a)\b", ln, re.I) else ""
                    sport = classifica_sport(f"{tit} {comp_hint}".strip(), f"{tit} {comp_hint}".strip(), True, paese="Portogallo", canale="RTP Play")
                    if not sport:
                        continue
                    try:
                        dt_it = datetime(yr, m_num, d_day, hh, mm, tzinfo=LISBON_TZ).astimezone(ROME_TZ)
                    except Exception:
                        continue
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(tit, comp_hint, "", "", sport, "Portogallo", dt=dt_it)
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                        if k not in seen_rtp:
                            seen_rtp.add(k)
                            risultati.append({
                                "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                                "sport": sport, "competizione": comp, "evento": ev_clean,
                                "paese": "Portogallo", "canale": "RTP Play", "link": url,
                                "tipo": "free", "_live": True, "_raw": f"{tit} {comp_hint}",
                            })
        except Exception:
            pass
    print(f"✅ RTP Play: {len(risultati)} eventi")
    return risultati


def scarica_rtve_play():
    risultati, seen = [], set()
    print("🇪🇸 Controllo RTVE Play / Teledeporte Directos...")
    weekdays_es = {"lunes": 0, "martes": 1, "miercoles": 2, "miércoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "sábado": 5, "domingo": 6}

    def resolve_es_date(txt_low):
        if "mañana" in txt_low or "manana" in txt_low:
            return (NOW + timedelta(days=1)).date()
        if "hoy" in txt_low:
            return NOW.date()
        mw = re.search(r"\b(lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo)(?:\s+(\d{1,2}))?\b", txt_low)
        if mw:
            if mw.group(2):
                g = int(mw.group(2))
                for off in range(-1, 8):
                    cand = (NOW + timedelta(days=off)).date()
                    if cand.day == g:
                        return cand
            target_wd = weekdays_es[mw.group(1)]
            for off in range(0, 7):
                cand = (NOW + timedelta(days=off)).date()
                if cand.weekday() == target_wd:
                    return cand
        return NOW.date()

    def add_rtve(dt_ev, ch_name, ch_link, raw_tit):
        low_r = raw_tit.lower()
        if re.search(r"\b(?:estudio\s+estadio|tablero\s+deportivo|programa|premios|gala\s+de\s+la|liga\s*f(?:\s*moeve)?|deportivo\s+abanca|f[úu]tbol\s+femenin\w*|liga\s+femenin\w*|narraci[óo]\s+en\s+catal[àa])\b", low_r):
            return
        tit = re.sub(
            r"\b(?:en\s+directo|reproduciendo|rtve\s+en\s+directo|emisi[óo]n\s+en\s+directo\s+de\s+rtve|teledeporte|rtve\s*play|tdp\s*play|tdp\s*[234]?|"
            r"hoy|mañana|manana|lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo|ver\s+ahora)\b",
            " ",
            raw_tit,
            flags=re.I,
        )
        tit = re.sub(r"\bDesde\s+[^.]+(?:\.)?", " ", tit, flags=re.I)
        tit = re.sub(r"\b\d{1,2}:\d{2}\b", " ", tit)
        tit = re.sub(r"\s+", " ", tit).strip(" -–—:|•.,")
        if len(tit) < 5 or re.search(r"^(?:deportes|más\s+directos|programaci[óo]n)$", tit, re.I):
            return
        sport = classifica_sport(tit, raw_tit, ch_name == "Teledeporte", paese="Spagna", canale=ch_name)
        if not sport or sport == "Match Sconosciuto":
            return
        if sport == "Calcio" and re.search(r"\bchampions\s+league\b", raw_tit, re.I):
            return
        if MIN_DT <= dt_ev <= MAX_DT:
            comp, ev_clean = arricchisci_epg(tit, "", raw_tit, "", sport, "Spagna", dt=dt_ev)
            if sport == "Calcio" and comp.startswith("Champions League"):
                return
            k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ch_name, ev_clean.lower())
            if k not in seen:
                seen.add(k)
                risultati.append({
                    "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                    "sport": sport, "competizione": comp, "evento": ev_clean,
                    "paese": "Spagna", "canale": ch_name, "link": ch_link,
                    "tipo": "free", "_live": True, "_raw": raw_tit,
                })

    for url in ("https://www.rtve.es/play/videos/directos/", "https://www.rtve.es/play/teledeporte/"):
        try:
            r = http_get(url, timeout=18, impersonate=True)
            if r.status_code != 200:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            seen_nodes = set()
            for el in sp.find_all(["article", "li", "a"]):
                if el.name == "a" and el.find_parent(["article", "li"]):
                    continue
                if el.find(["article", "li"]):
                    continue
                txt = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
                if not (12 <= len(txt) <= 380):
                    continue
                low = txt.lower()
                if len(re.findall(r"\b(?:hoy|mañana|manana|en\s+directo)\b", low)) > 1:
                    continue
                if txt in seen_nodes:
                    continue
                seen_nodes.add(txt)
                if not re.search(r"\b(?:teledeporte|tdp|rtve|en\s+directo|reproduciendo|baloncesto|f[úu]tbol|futbol|balonmano|tenis|ciclismo|voleibol|atletismo|nataci[óo]n|waterpolo|esgrima|rugby)\b", low):
                    continue
                a_tag = el if el.name == "a" else el.find("a", href=True)
                href = urljoin("https://www.rtve.es/", a_tag["href"]) if a_tag and a_tag.get("href") and "/play/" in a_tag["href"] else ""
                is_extra_tdp = bool(re.search(r"\btdp\s*(?:play|[234])\b|rtve\s*(?:play|en\s+directo)", low))
                ch_name = "RTVE Play" if is_extra_tdp else ("Teledeporte" if (re.search(r"\b(?:teledeporte|tdp)\b", low) or "teledeporte" in href.lower()) else "RTVE Play")
                ch_link = href or ("https://www.rtve.es/play/videos/directo/teledeporte/" if ch_name == "Teledeporte" else "https://www.rtve.es/play/videos/directos/")
                d_ev = resolve_es_date(low)
                times = list(re.finditer(r"\b(\d{1,2}):(\d{2})\b", txt))
                if times:
                    mt = times[0]
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if 0 <= hh <= 23 and 0 <= mm <= 59:
                        try:
                            dt_ev = datetime(d_ev.year, d_ev.month, d_ev.day, hh, mm, tzinfo=ROME_TZ)
                            add_rtve(dt_ev, ch_name, ch_link, txt)
                        except Exception:
                            pass
                elif re.search(r"\b(?:en\s+directo|reproduciendo)\b", low):
                    add_rtve(NOW, ch_name, ch_link, txt)
        except Exception as e:
            print(f"⚠️ Errore RTVE Play {url}: {e}")
    print(f"✅ RTVE Play / Teledeporte: {len(risultati)} eventi")
    return risultati


def scarica_ct_sport_plus():
    risultati, seen = [], set()
    print("🇨🇿 Controllo ČT sport & ČT sport Plus (iVysílání)...")
    now_cz = NOW.astimezone(PRAGUE_TZ)

    def resolve_cz_date(txt_low):
        if "zítra" in txt_low or "zitra" in txt_low:
            return (now_cz + timedelta(days=1)).date()
        if "dnes" in txt_low:
            return now_cz.date()
        md = re.search(r"\b(\d{1,2})\.\s*(\d{1,2})\.", txt_low)
        if md:
            g, m_num = int(md.group(1)), int(md.group(2))
            yr = now_cz.year + (1 if now_cz.month == 12 and m_num == 1 else 0)
            try:
                return datetime(yr, m_num, g).date()
            except Exception:
                pass
        return now_cz.date()

    for url in ("https://sport.ceskatelevize.cz/", "https://www.ceskatelevize.cz/tv-program/ct-sport/"):
        try:
            r = http_get(url, timeout=18, impersonate=True)
            if r.status_code != 200:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
            cur_date = now_cz.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                if len(ln) < 35 and (re.search(r"\b(?:dnes|z[íi]tra)\b", low) or re.search(r"^\d{1,2}\.\s*\d{1,2}\.", low)):
                    cur_date = resolve_cz_date(low)
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})(?:\s*[-–—]\s*\d{1,2}:\d{2})?(?:\s*(.+))?$", ln)
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                ctx_parts = [mt.group(3).strip()] if mt.group(3) else []
                for off in range(1, 5):
                    if i + off >= len(lines):
                        break
                    nxt = lines[i + off]
                    if re.match(r"^\d{1,2}:\d{2}\b", nxt) or len(nxt) > 120:
                        break
                    ctx_parts.append(nxt)
                blk = " ".join(p for p in ctx_parts if p).strip()
                if len(blk) < 6:
                    continue
                blk_low = blk.lower()
                is_plus = bool(re.search(r"čt\s*sport\s*plus|ct\s*sport\s*plus|ivys[íi]l[áa]n[íi]", blk_low))
                ch_name = "ČT sport Plus" if is_plus else "ČT sport"
                blk_clean = re.sub(r"\b(?:čt\s*sport(?:\s*plus)?|ct\s*sport(?:\s*plus)?|ivys[íi]l[áa]n[íi]|živě|přímý\s+přenos)\b", " ", blk, flags=re.I)
                blk_clean = re.sub(r"\s+", " ", blk_clean).strip(" -–—:|•")
                if len(blk_clean) < 5:
                    continue
                sport = classifica_sport(blk_clean, blk_clean, True, paese="Rep. Ceca", canale=ch_name)
                if not sport or sport == "Match Sconosciuto":
                    continue
                try:
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=PRAGUE_TZ).astimezone(ROME_TZ)
                except Exception:
                    continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(blk_clean, "", "", "", sport, "Rep. Ceca", dt=dt_it)
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ch_name, ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Rep. Ceca", "canale": ch_name, "link": "https://sport.ceskatelevize.cz/",
                            "tipo": "free", "_live": True, "_raw": blk_clean,
                        })
        except Exception as e:
            print(f"⚠️ Errore ČT sport Plus {url}: {e}")
    print(f"✅ ČT sport / Plus (iVysílání): {len(risultati)} eventi")
    return risultati


def scarica_destination_calcio(real_fixtures=None):
    risultati, seen = [], set()
    print("🇮🇹🇬🇧 Controllo Destination Calcio TV (Serie BKT gratis)...")
    mesi_en = {
        "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
        "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
        "august": 8, "aug": 8, "september": 9, "sep": 9, "october": 10, "oct": 10,
        "november": 11, "nov": 11, "december": 12, "dec": 12,
    }
    serie_b_fx = [fx for fx in (real_fixtures or []) if fx.get("sport") == "Calcio" and fx.get("comp") == "Serie BKT"]
    by_sb_pair = {}
    for fx in serie_b_fx:
        for pk in fx.get("keys_list", []):
            by_sb_pair.setdefault(pk, []).append(fx)

    def parse_dc_html(html_txt, fallback_dt):
        sp = BeautifulSoup(html_txt or "", "html.parser")
        lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
        cur_date = fallback_dt.astimezone(LONDON_TZ).date()
        for ln in lines:
            md = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)\b", ln.lower()) or re.search(r"\b(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)\s+(\d{1,2})(?:st|nd|rd|th)?\b", ln.lower())
            if md:
                g1, g2 = md.group(1), md.group(2)
                m_num, d_num = (mesi_en[g2], int(g1)) if g1.isdigit() else (mesi_en[g1], int(g2))
                yr = NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)
                try:
                    cur_date = datetime(yr, m_num, d_num).date()
                except Exception:
                    pass
            pair = extract_team_pair_py(ln)
            if not pair:
                continue
            mt = re.search(r"\b(\d{1,2})[.:](\d{2})\s*(am|pm)?\b", ln.lower())
            dt_it = None
            if mt:
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3):
                    if mt.group(3) == "pm" and hh != 12:
                        hh += 12
                    elif mt.group(3) == "am" and hh == 12:
                        hh = 0
                if 0 <= hh <= 23 and 0 <= mm <= 59:
                    try:
                        dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                    except Exception:
                        dt_it = None
            if pair in by_sb_pair:
                fx_cands = [fx for fx in by_sb_pair[pair] if MIN_DT <= fx["dt"] <= MAX_DT]
                if fx_cands:
                    fx0 = min(fx_cands, key=lambda f: abs((f["dt"] - (dt_it or f["dt"])).total_seconds()))
                    dt_it = fx0["dt"]
                    ev_clean = f"{fx0['t1']} - {fx0['t2']}"
                else:
                    continue
            elif dt_it and MIN_DT <= dt_it <= MAX_DT and not serie_b_fx:
                m_str = estrai_match_da_testo(ln)
                if not m_str:
                    continue
                ev_clean = traduci_evento_it(m_str)
            else:
                continue
            if MIN_DT <= dt_it <= MAX_DT:
                k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                if k not in seen:
                    seen.add(k)
                    risultati.append({
                        "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                        "sport": "Calcio", "competizione": "Serie BKT", "evento": ev_clean,
                        "paese": "Europa", "canale": "Destination Calcio TV", "link": "https://tv.destinationcalcio.com/",
                        "tipo": "free", "_live": True, "_raw": f"Serie BKT {ev_clean}",
                    })

    try:
        r_wp = http_get("https://destinationcalcio.com/wp-json/wp/v2/posts?search=Destination+Calcio+TV&orderby=date&order=desc&per_page=6", timeout=18)
        if r_wp.status_code == 200 and r_wp.text.strip().startswith("["):
            for p in r_wp.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True)
                if "serie b" in tit.lower() or "how to watch" in tit.lower() or "destination calcio tv" in tit.lower():
                    try:
                        pdt = datetime.fromisoformat(p["date"][:19]).replace(tzinfo=LONDON_TZ)
                    except Exception:
                        pdt = NOW
                    if pdt.date() >= NOW.date() - timedelta(days=5):
                        parse_dc_html(p.get("content", {}).get("rendered", ""), pdt)
    except Exception:
        pass

    if not risultati:
        try:
            r_rss = http_get("https://destinationcalcio.com/feed/", timeout=18)
            if r_rss.status_code == 200 and "<item>" in r_rss.text:
                ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
                for it in ET.fromstring(r_rss.content).findall("./channel/item")[:10]:
                    tit = it.findtext("title") or ""
                    if "serie b" in tit.lower() or "destination calcio tv" in tit.lower():
                        try:
                            pdt = parsedate_to_datetime(it.findtext("pubDate") or "").astimezone(LONDON_TZ)
                        except Exception:
                            pdt = NOW
                        if pdt.date() >= NOW.date() - timedelta(days=5):
                            parse_dc_html(it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or "", pdt)
        except Exception as e:
            print(f"⚠️ Errore Destination Calcio RSS: {e}")

    print(f"✅ Destination Calcio TV (Serie BKT): {len(risultati)} eventi")
    return risultati


def scarica_sporteurope_free():
    risultati, seen = [], set()
    print("🇪🇺 Controllo Sporteurope.TV (solo eventi gratuiti)...")
    try:
        r = http_get("https://sporteurope.tv/livestreams", timeout=18, impersonate=True)
        if r.status_code == 200:
            sp = BeautifulSoup(r.text, "html.parser")
            for card in sp.find_all(["article", "li", "a"]):
                if card.name == "a" and card.find_parent(["article", "li"]):
                    continue
                if card.find(["article", "li"]):
                    continue
                txt = re.sub(r"\s+", " ", card.get_text(" ", strip=True)).strip()
                if not (12 <= len(txt) <= 280):
                    continue
                low = txt.lower()
                if re.search(r"€|\beur\b|\bab\s+\d|\babo\b|\bpass\b|\bticket\b|\bpremium\b|\bpay\b", low):
                    continue
                if not re.search(r"\b(?:kostenlos|gratis|free|live)\b", low) and not re.search(r"\d{1,2}:\d{2}", low):
                    continue
                mt = re.search(r"\b(\d{1,2}):(\d{2})\b", low)
                dt_ev = NOW
                if mt:
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if not (0 <= hh <= 23 and 0 <= mm <= 59):
                        continue
                    cur_d = NOW.date()
                    md = re.search(r"\b(\d{1,2})\.(\d{1,2})\.", low)
                    if md:
                        try:
                            cur_d = datetime(NOW.year + (1 if NOW.month == 12 and int(md.group(2)) == 1 else 0), int(md.group(2)), int(md.group(1))).date()
                        except Exception:
                            pass
                    dt_ev = datetime(cur_d.year, cur_d.month, cur_d.day, hh, mm, tzinfo=ROME_TZ)
                elif not re.search(r"\blive\b", low):
                    continue
                if not (MIN_DT <= dt_ev <= MAX_DT):
                    continue
                tit_clean = re.sub(r"\b(?:kostenlos|gratis|free|live|\d{1,2}\.\d{1,2}\.(?:202\d)?|\d{1,2}:\d{2}(?:\s*uhr)?)\b", " ", txt, flags=re.I)
                tit_clean = re.sub(r"\s+", " ", tit_clean).strip(" -–—:|•")
                sport = classifica_sport(tit_clean, tit_clean, True, paese="Europa", canale="Sporteurope.TV")
                if not sport or sport == "Match Sconosciuto":
                    continue
                if sport == "Tiro a Segno" and (dt_ev.hour >= 20 or dt_ev.hour < 8):
                    continue
                comp, ev_clean = arricchisci_epg(tit_clean, "", "", "", sport, "Europa", dt=dt_ev)
                href = urljoin("https://sporteurope.tv/", card["href"]) if card.name == "a" and card.get("href") else "https://sporteurope.tv/livestreams"
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_clean.lower())
                if k not in seen:
                    seen.add(k)
                    risultati.append({
                        "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": "Europa", "canale": "Sporteurope.TV", "link": href,
                        "tipo": "free", "_live": True, "_raw": tit_clean,
                    })
    except Exception as e:
        print(f"⚠️ Errore Sporteurope.TV: {e}")
    print(f"✅ Sporteurope.TV Free: {len(risultati)} eventi")
    return risultati


def scarica_ertflix_gr():
    risultati, seen = [], set()
    print("🇬🇷 Controllo ERTFlix / ERT Sport Grecia...")
    for url in ("https://www.ertflix.gr/en/epg/now-on-tv", "https://www.ert.gr/tv/program/"):
        try:
            r = http_get(url, timeout=18, impersonate=True)
            if r.status_code != 200:
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_ch, cur_date, prev_hh, rollover = "", NOW.astimezone(ATHENS_TZ).date(), None, 0
            for ln in lines:
                low = ln.lower()
                if len(ln) < 35:
                    if re.search(r"\b(?:ert\s*1|ερτ\s*1|ert1)\b", low):
                        cur_ch = "ERT 1"; prev_hh, rollover = None, 0; continue
                    if re.search(r"\b(?:ert\s*2|ερτ\s*2|ert2|ερτ\s*2\s*σπορ)\b", low):
                        cur_ch = "ERT 2"; prev_hh, rollover = None, 0; continue
                    if re.search(r"\b(?:ert\s*3|ερτ\s*3|ert3)\b", low):
                        cur_ch = "ERT 3"; prev_hh, rollover = None, 0; continue
                    if re.search(r"\b(?:ert\s*sports?\s*\d?|ερτ\s*σπορ)\b", low):
                        cur_ch = "ERT Sports 1"; prev_hh, rollover = None, 0; continue
                if not cur_ch:
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", ln)
                if not mt:
                    continue
                hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                    rollover += 1
                prev_hh = hh
                has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower()))
                if not has_live and (hh < 9 or hh >= 23):
                    continue
                sport = classifica_sport(tit, tit, cur_ch == "ERT Sports 1", paese="Grecia", canale=cur_ch)
                if not sport or sport == "Match Sconosciuto":
                    continue
                try:
                    d_real = cur_date + timedelta(days=rollover)
                    dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=ATHENS_TZ).astimezone(ROME_TZ)
                except Exception:
                    continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Grecia", dt=dt_it)
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cur_ch, ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Grecia", "canale": cur_ch, "link": "https://www.ertflix.gr/",
                            "tipo": "free", "_live": has_live, "_raw": tit,
                        })
        except Exception as e:
            print(f"⚠️ Errore ERTFlix {url}: {e}")
    print(f"✅ ERTFlix Grecia: {len(risultati)} eventi")
    return risultati


def _parse_uk_channels(txt, comp_hint=""):
    low = (txt or "").lower()
    ctx = f"{comp_hint} {low}".lower()
    specs = [
        ("BBC iPlayer", "https://www.bbc.co.uk/iplayer", "free", r"bbc\s*iplayer"),
        ("BBC One", "https://www.bbc.co.uk/iplayer/live/bbcone", "free", r"bbc\s*(?:one|1)"),
        ("BBC Two", "https://www.bbc.co.uk/iplayer/live/bbctwo", "free", r"bbc\s*(?:two|2)"),
        ("BBC Three", "https://www.bbc.co.uk/iplayer/live/bbcthree", "free", r"bbc\s*(?:three|3)"),
        ("BBC Four", "https://www.bbc.co.uk/iplayer/live/bbcfour", "free", r"bbc\s*(?:four|4)"),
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
        ("Sky Sports Cricket", "https://www.skysports.com/", "pay", r"sky\s*sp\w*\s*cricket"),
        ("TNT Sports 1", "https://www.tntsports.co.uk/", "pay", r"tnt\s*sports\s*1"),
        ("TNT Sports 2", "https://www.tntsports.co.uk/", "pay", r"tnt\s*sports\s*2"),
        ("TNT Sports 3", "https://www.tntsports.co.uk/", "pay", r"tnt\s*sports\s*3"),
        ("TNT Sports 4", "https://www.tntsports.co.uk/", "pay", r"tnt\s*sports\s*4"),
        ("Premier Sports 1", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*1"),
        ("Premier Sports 2", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*2"),
        ("Viaplay Sports 1", "https://www.premiersports.com/", "pay", r"viaplay\s*sports\s*1"),
        ("Viaplay Sports 2", "https://www.premiersports.com/", "pay", r"viaplay\s*sports\s*2"),
        ("Prime Video UK", "https://www.amazon.co.uk/gp/video/storefront", "pay", r"amazon\s*prime|prime\s*video"),
    ]
    found, seen = [], set()
    for name, link, tipo, pat in specs:
        if re.search(pat, low):
            if name == "Prime Video UK" and re.search(r"\b(?:ligue\s*1|bundesliga|ppv|pay[- ]?per[- ]?view)\b", ctx):
                continue
            if name == "Bundesliga (YouTube UK)" and "bundesliga" not in ctx:
                if "YouTube UK" not in seen:
                    seen.add("YouTube UK")
                    found.append(("YouTube UK", "https://www.youtube.com/", "free"))
            elif name not in seen and not is_channel_blocked(name, "Inghilterra"):
                seen.add(name)
                found.append((name, link, tipo))
    return found


def _is_uk_excluded_comp(txt):
    low = (txt or "").lower()
    if re.search(UK_MINOR_CALCIO_REGEX, low) and not re.search(EURO_CUPS_REGEX, low):
        return True
    if re.search(r"\b(?:sky\s*bet\s+)?(?:championship|league\s+one|league\s+two|national\s+league|efl\s+trophy|vertu\s+trophy|scottish\s+championship|women'?s?\s+super\s+league|wsl)\b", low):
        if not re.search(r"\b(?:world|european|united\s+rugby|champions|darts|snooker|one\s+day)\b", low):
            return True
    return False


def scarica_uk_live_sources():
    eventi, extra_fx = [], []
    print("🇬🇧 Controllo fonti UK (Live-FootballOnTV + Where'sTheMatch)...")
    mesi_uk = {
        "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
        "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    }

    for url in ("https://www.live-footballontv.com/freeview-football-on-tv.html", "https://www.live-footballontv.com/"):
        try:
            r = http_get(url, timeout=18)
            if r.status_code != 200:
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = NOW.astimezone(LONDON_TZ).date()
            for i, ln in enumerate(lines):
                md = re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(202\d)\b", ln.lower())
                if md:
                    try:
                        cur_date = datetime(int(md.group(3)), mesi_uk[md.group(2)], int(md.group(1))).date()
                    except Exception:
                        pass
                    continue
                mt_same, mt_only = re.match(r"^(\d{2}):(\d{2})\s+(.+?)\s+(?:v|vs)\s+(.+)$", ln, re.I), re.match(r"^(\d{2}):(\d{2})$", ln)
                if mt_same:
                    hh, mm, t1, t2, idx_after = int(mt_same.group(1)), int(mt_same.group(2)), mt_same.group(3).strip(), mt_same.group(4).strip(), i + 1
                elif mt_only and i + 1 < len(lines):
                    m_vs = re.match(r"^(.+?)\s+(?:v|vs)\s+(.+)$", lines[i + 1], re.I)
                    if not m_vs:
                        continue
                    hh, mm, t1, t2, idx_after = int(mt_only.group(1)), int(mt_only.group(2)), m_vs.group(1).strip(), m_vs.group(2).strip(), i + 2
                else:
                    continue

                dt_r = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                if not (MIN_DT <= dt_r <= MAX_DT):
                    continue
                comp_hint = lines[idx_after] if idx_after < len(lines) and not re.match(r"^\d{2}:\d{2}", lines[idx_after]) else ""
                ch_parts = []
                for j in range(idx_after, min(len(lines), idx_after + 6)):
                    if re.match(r"^\d{2}:\d{2}$", lines[j]) or re.search(r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", lines[j].lower()):
                        break
                    ch_parts.append(lines[j])
                ch_text, full_t = " ".join(ch_parts), f"football {comp_hint} {t1} vs {t2}".strip()
                k1, k2 = norm_team_py(t1), norm_team_py(t2)
                if _is_uk_excluded_comp(f"{comp_hint} {t1} {t2}") or classifica_sport(full_t, full_t, True, paese="Inghilterra") != "Calcio":
                    extra_fx.append({"dt": dt_r, "sport": "Calcio", "comp": "__EXCLUDED__", "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": set()})
                    continue
                extra_fx.append({"dt": dt_r, "sport": "Calcio", "comp": "", "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": set()})
                comp, ev_clean = arricchisci_epg(f"{t1} - {t2}", comp_hint, "", "", "Calcio", "Inghilterra", dt=dt_r)
                for cname, clink, ctipo in _parse_uk_channels(ch_text, f"{comp_hint} {comp}"):
                    eventi.append({
                        "data": dt_r.strftime("%Y-%m-%d"), "ora": dt_r.strftime("%H:%M"),
                        "sport": "Calcio", "competizione": comp, "evento": ev_clean,
                        "paese": "Inghilterra", "canale": cname, "link": clink,
                        "tipo": ctipo, "_live": True, "_raw": f"{comp_hint} {t1} - {t2}",
                    })
        except Exception as e:
            print(f"⚠️ Errore UK {url}: {e}")

    for day_off in (0, 1, 2):
        target_uk = (NOW.astimezone(LONDON_TZ) + timedelta(days=day_off)).date()
        try:
            r = http_get(f"https://www.wheresthematch.com/live-sport-on-tv/?showdatestart={target_uk.strftime('%Y%m%d')}", timeout=18)
            if r.status_code != 200:
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                mt_only = re.match(r"^(\d{2}):(\d{2})$", ln)
                mt_same = re.match(r"^(\d{2}):(\d{2})\s+(.+)$", ln)
                if mt_only and i > 0:
                    hh, mm, cand = int(mt_only.group(1)), int(mt_only.group(2)), lines[i - 1]
                elif mt_same:
                    hh, mm, cand = int(mt_same.group(1)), int(mt_same.group(2)), mt_same.group(3).strip()
                else:
                    continue
                if re.search(r"\b(?:highlights|hlts|higlights|replay|preview|review|goals)\b", cand, re.I):
                    continue
                pair = extract_team_pair_py(cand)
                if not pair:
                    continue
                dt_r = datetime(target_uk.year, target_uk.month, target_uk.day, hh, mm, tzinfo=LONDON_TZ).astimezone(ROME_TZ)
                if not (MIN_DT <= dt_r <= MAX_DT):
                    continue
                block = " ".join(lines[max(0, i - 1):min(len(lines), i + 4)])
                parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(cand) or "", maxsplit=1)
                sport = classifica_sport(cand, block, True, paese="Inghilterra")
                if _is_uk_excluded_comp(f"{cand} {block}") or not sport or sport == "Match Sconosciuto":
                    if len(parts) == 2:
                        extra_fx.append({"dt": dt_r, "sport": sport or "Calcio", "comp": "__EXCLUDED__", "t1": traduci_squadra_it(parts[0]), "t2": traduci_squadra_it(parts[1]), "keys_list": [pair], "team_keys": set()})
                    continue
                if len(parts) == 2:
                    extra_fx.append({"dt": dt_r, "sport": sport, "comp": "", "t1": traduci_squadra_it(parts[0]), "t2": traduci_squadra_it(parts[1]), "keys_list": [pair], "team_keys": set()})
                comp, ev_clean = arricchisci_epg(cand, block, "", "", sport, "Inghilterra", dt=dt_r)
                for cname, clink, ctipo in _parse_uk_channels(block, f"{block} {comp}"):
                    eventi.append({
                        "data": dt_r.strftime("%Y-%m-%d"), "ora": dt_r.strftime("%H:%M"),
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": "Inghilterra", "canale": cname, "link": clink,
                        "tipo": ctipo, "_live": True, "_raw": block,
                    })
        except Exception as e:
            print(f"⚠️ Errore WheresTheMatch {target_uk}: {e}")

    print(f"✅ UK Live Sources: {len(eventi)} eventi")
    return eventi, extra_fx


def scarica_albania_sport():
    risultati, seen_al = [], set()
    mesi_al = {
        "jan": 1, "janar": 1, "shk": 2, "shkurt": 2, "mar": 3, "mars": 3, "pri": 4, "prill": 4,
        "maj": 5, "qer": 6, "qershor": 6, "kor": 7, "korrik": 7, "gus": 8, "gusht": 8,
        "sht": 9, "shtator": 9, "tet": 10, "tetor": 10, "nën": 11, "nen": 11, "nentor": 11, "nëntor": 11, "dhj": 12, "dhjetor": 12, "dec": 12,
    }
    print("🇦🇱 Controllo Tring Sport, Art Sport & RTSH Sport Albania (escluso campionato AL/KS)...")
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
            if r.status_code != 200:
                continue
            sp, rows_parsed = BeautifulSoup(r.text, "html.parser"), []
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
                md, mt = re.search(r"(\d{1,2})\s+([a-zë]+)\s+(202\d)", d_col.lower()), re.search(r"(\d{1,2}):(\d{2})", t_col)
                if not md or not mt or md.group(2) not in mesi_al:
                    continue
                try:
                    dt_it = datetime(int(md.group(3)), mesi_al[md.group(2)], int(md.group(1)), int(mt.group(1)), int(mt.group(2)), tzinfo=TIRANE_TZ).astimezone(ROME_TZ)
                except Exception:
                    continue
                if not (MIN_DT <= dt_it <= MAX_DT):
                    continue
                nums = list(dict.fromkeys(re.findall(r"tring\s*sport\s*(\d)", ch_col.lower())))
                if not nums:
                    continue
                if len(nums) > 1 and "1" in nums:
                    nums = [n for n in nums if n != "1"]
                ch_name, full_t = f"Tring Sport {nums[0]}", f"{comp_col} {ev_col}".strip()
                if is_channel_blocked(ch_name, "Albania") or (re.search(ALBANIA_CALCIO_REGEX, full_t, re.I) and not re.search(EURO_CUPS_REGEX, full_t, re.I)):
                    continue
                sport = classifica_sport(full_t, full_t, True, paese="Albania", cats_text=comp_col, canale=ch_name)
                if not sport:
                    continue
                comp, ev_clean = arricchisci_epg(ev_col, comp_col, "", comp_col, sport, "Albania", dt=dt_it)
                k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ch_name, ev_clean.lower())
                if k not in seen_al:
                    seen_al.add(k)
                    risultati.append({
                        "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": "Albania", "canale": ch_name, "link": "https://tring.al/",
                        "tipo": "pay", "_live": True, "_raw": full_t,
                    })
    except Exception as e:
        print(f"⚠️ Errore Tring Sport AL: {e}")

    al_tvprofil_targets = [
        ("https://tvprofil.com/al/kanalet/rtsh-sport", "RTSH Sport", "https://tvsh.rtsh.al/", "free"),
        *[(f"https://tvprofil.com/al/kanalet/art-sport-{i}", f"Art Sport {i}", "https://artmotion.net/", "pay") for i in range(1, 7)],
    ]
    for tp_url, ch_al, ch_link_al, tipo_al in al_tvprofil_targets:
        if is_channel_blocked(ch_al, "Albania"):
            continue
        try:
            r_al = http_get(tp_url, timeout=10)
            if r_al.status_code == 200 and ch_al.split()[0].lower() in r_al.text.lower():
                cur_date, prev_hh, rollover = NOW.astimezone(TIRANE_TZ).date(), None, 0
                for raw in BeautifulSoup(r_al.text, "html.parser").get_text("\n").splitlines():
                    mt = re.match(r"^(\d{2}):(\d{2})\s+(.+)$", re.sub(r"\s+", " ", raw).strip())
                    if not mt:
                        continue
                    hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                    if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                        rollover += 1
                    prev_hh = hh
                    if re.search(ALBANIA_CALCIO_REGEX, tit, re.I) and not re.search(EURO_CUPS_REGEX, tit, re.I):
                        continue
                    has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower()))
                    sport = classifica_sport(tit, tit, True, paese="Albania", canale=ch_al)
                    if not sport or sport == "Match Sconosciuto":
                        continue
                    d_real = cur_date + timedelta(days=rollover)
                    dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=TIRANE_TZ).astimezone(ROME_TZ)
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Albania", dt=dt_it)
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ch_al, ev_clean.lower())
                        if k not in seen_al:
                            seen_al.add(k)
                            risultati.append({
                                "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                                "sport": sport, "competizione": comp, "evento": ev_clean,
                                "paese": "Albania", "canale": ch_al, "link": ch_link_al,
                                "tipo": tipo_al, "_live": has_live, "_raw": tit,
                            })
        except Exception:
            pass

    try:
        r_rtsh = http_get("https://rtsh.al/guida-tv/", timeout=14, impersonate=True)
        if r_rtsh.status_code == 200:
            lines_r = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r_rtsh.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            in_rtsh_sp, cur_date = False, NOW.astimezone(TIRANE_TZ).date()
            for ln in lines_r:
                low = ln.lower()
                if "rtsh sport" in low and len(ln) < 30:
                    in_rtsh_sp = True
                    continue
                if in_rtsh_sp and re.match(r"^rtsh\s+(?:1|2|3|shqip|muzik|film|f[ëe]mij)", low) and len(ln) < 30:
                    in_rtsh_sp = False
                    continue
                if not in_rtsh_sp:
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", ln)
                if not mt:
                    continue
                hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                if re.search(ALBANIA_CALCIO_REGEX, tit, re.I) and not re.search(EURO_CUPS_REGEX, tit, re.I):
                    continue
                has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower()))
                sport = classifica_sport(tit, tit, True, paese="Albania", canale="RTSH Sport")
                if not sport or sport == "Match Sconosciuto":
                    continue
                dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=TIRANE_TZ).astimezone(ROME_TZ)
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Albania", dt=dt_it)
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), "RTSH Sport", ev_clean.lower())
                    if k not in seen_al:
                        seen_al.add(k)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Albania", "canale": "RTSH Sport", "link": "https://tvsh.rtsh.al/",
                            "tipo": "free", "_live": has_live, "_raw": tit,
                        })
    except Exception:
        pass
    print(f"✅ Albania Live (Tring + Art + RTSH Sport): {len(risultati)} eventi")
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
            cur_ch, cur_date, prev_hh, rollover = "", NOW.date(), None, 0
            for i, ln in enumerate(lines):
                low = ln.lower()
                m_prem, m_ar, m_fg = re.search(r"arena\s*(?:sport\s*)?(?:premium\s*([1-5])|([1-5])\s*premium)\b", low), re.search(r"arena\s*sport\s*([1-6])\b", low), re.search(r"arena\s*fight\b", low)
                if m_prem and len(ln) < 35:
                    idx_p = int(m_prem.group(1) or m_prem.group(2))
                    if suffix == "RS" or (suffix == "BA" and idx_p <= 3):
                        cur_ch = f"Arena Premium {idx_p} {suffix}"
                        prev_hh, rollover = None, 0
                    continue
                if m_ar and len(ln) < 35:
                    cur_ch = f"Arena Sport {m_ar.group(1)} {suffix}"
                    prev_hh, rollover = None, 0
                    continue
                if m_fg and len(ln) < 35 and suffix in ("RS", "HR"):
                    cur_ch = f"Arena Fight {suffix}"
                    prev_hh, rollover = None, 0
                    continue
                if not cur_ch or is_channel_blocked(cur_ch, paese):
                    continue
                mt = re.match(r"^(\d{2}):(\d{2})\s*(.*)$", ln)
                if not mt:
                    continue
                hh, mm, body = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                if not body and i + 1 < len(lines):
                    body = lines[i + 1].strip()
                if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                    rollover += 1
                prev_hh = hh
                body_low = body.lower()
                if re.search(REPLAY_REGEX, body_low) or not re.search(LIVE_WORDS_REGEX, body_low):
                    continue
                sport = classifica_sport(body, body, True, paese=paese, canale=cur_ch)
                if not sport:
                    continue
                d_real = cur_date + timedelta(days=rollover)
                dt_ev = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=ROME_TZ)
                if MIN_DT <= dt_ev <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(body, "", "", "", sport, paese, dt=dt_ev)
                    risultati.append({
                        "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": paese, "canale": cur_ch, "link": link,
                        "tipo": "pay", "_live": True, "_raw": body,
                    })
        except Exception:
            pass
    print(f"✅ Arena Sport Ufficiale (Uživo): {len(risultati)} eventi")
    return risultati


def scarica_ehf_handball_calendar(start_ref):
    out, seen_h = [], set()
    mesi_en = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}

    def add_hb(dt_h, comp_h, t1, t2):
        if not dt_h or not (start_ref <= dt_h <= MAX_DT):
            return
        t1_it, t2_it = traduci_squadra_it(t1), traduci_squadra_it(t2)
        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
        if len(k1) < 2 or len(k2) < 2 or k1 == k2:
            return
        pair = tuple(sorted((k1, k2)))
        uk = (dt_h.strftime("%Y-%m-%d %H:%M"), comp_h, pair)
        if uk in seen_h:
            return
        seen_h.add(uk)
        out.append({"dt": dt_h, "sport": "Pallamano", "comp": comp_h, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set()})

    seas_yr = NOW.year if NOW.month >= 8 else NOW.year - 1
    seas_str = f"{seas_yr}-{(seas_yr + 1) % 100:02d}"
    ehf_pages = [
        (f"https://ehfeuro.eurohandball.com/women/{NOW.year}/matches/", "Europei Femminili"),
        (f"https://ehfeuro.eurohandball.com/men/{NOW.year}/matches/", "Europei Maschili"),
        (f"https://ehfcl.eurohandball.com/men/{seas_str}/matches/", "Champions League Maschile"),
        (f"https://ehfcl.eurohandball.com/women/{seas_str}/matches/", "Champions League Femminile"),
        (f"https://ehfel.eurohandball.com/men/{seas_str}/matches/", "Europa League Maschile"),
        (f"https://ehfel.eurohandball.com/women/{seas_str}/matches/", "Europa League Femminile"),
    ]
    for url, comp_lbl in ehf_pages:
        try:
            r = http_get(url, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            for sc in sp.find_all("script"):
                st = sc.string or ""
                if "matches" in st.lower() or "homeTeam" in st or "throwOff" in st:
                    for m_js in re.finditer(r'\{[^{}]*"(?:throwOff|startDate|dateUtc|matchDate)"\s*:\s*"([^"]+)"[^{}]*\}', st):
                        try:
                            dt_js = datetime.fromisoformat(m_js.group(1).replace("Z", "+00:00")).astimezone(ROME_TZ)
                        except Exception:
                            continue
                        blk = st[max(0, m_js.start() - 500):min(len(st), m_js.end() + 500)]
                        names = re.findall(r'"(?:teamName|name|shortName)"\s*:\s*"([^"]{2,40})"', blk)
                        if len(names) >= 2:
                            add_hb(dt_js, comp_lbl, names[0], names[1])
            lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
            cur_d = NOW.date()
            for i, ln in enumerate(lines):
                md_en = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*(?:\s+(202\d))?\b", ln.lower())
                md_dot = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(202\d)\b", ln)
                if md_dot:
                    try:
                        cur_d = datetime(int(md_dot.group(3)), int(md_dot.group(2)), int(md_dot.group(1))).date()
                    except Exception:
                        pass
                elif md_en and len(ln) < 40:
                    m_num = mesi_en[md_en.group(2)]
                    yr = int(md_en.group(3)) if md_en.group(3) else (NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0))
                    try:
                        cur_d = datetime(yr, m_num, int(md_en.group(1))).date()
                    except Exception:
                        pass
                mt = re.match(r"^(\d{1,2}):(\d{2})(?:\s*(?:CET|CEST|UTC))?$", ln, re.I)
                if mt and i >= 1 and i + 1 < len(lines):
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if not (0 <= hh <= 23 and 0 <= mm <= 59):
                        continue
                    t1, t2 = lines[i - 1], lines[i + 1]
                    if re.match(r"^(?:vs\.?|-)$", t2, re.I) and i + 2 < len(lines):
                        t2 = lines[i + 2]
                    if 2 <= len(t1) <= 40 and 2 <= len(t2) <= 40 and not re.search(r"\d{1,2}:\d{2}|round|group|stage", f"{t1} {t2}".lower()):
                        add_hb(datetime(cur_d.year, cur_d.month, cur_d.day, hh, mm, tzinfo=ROME_TZ), comp_lbl, t1, t2)
        except Exception:
            pass

    wiki_urls = []
    if NOW.month in (11, 12):
        wiki_urls.append((f"https://en.wikipedia.org/wiki/{NOW.year}_European_Women%27s_Handball_Championship", "Europei Femminili"))
    if NOW.month in (1, 12):
        yr_m = NOW.year if NOW.month == 1 else NOW.year + 1
        wiki_urls.append((f"https://en.wikipedia.org/wiki/{yr_m}_European_Men%27s_Handball_Championship", "Europei Maschili"))
    for w_url, w_comp in wiki_urls:
        try:
            rw = http_get(w_url, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=14, impersonate=False)
            if rw.status_code != 200:
                continue
            spw = BeautifulSoup(rw.text, "html.parser")
            for box in spw.find_all(["div", "tr"], class_=re.compile(r"vevent")):
                txt_b = re.sub(r"\s+", " ", box.get_text(" ", strip=True))
                md = re.search(r"\b(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(202\d)\b", txt_b.lower())
                mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt_b)
                if not md or not mt:
                    continue
                try:
                    dt_w = datetime(int(md.group(3)), mesi_en[md.group(2)], int(md.group(1)), int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                except Exception:
                    continue
                if not (start_ref <= dt_w <= MAX_DT):
                    continue
                team_links = []
                for a in box.find_all("a", href=True):
                    href_a = a["href"].lower()
                    t_txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                    if ("national_" in href_a or "handball_team" in href_a) and 2 <= len(t_txt) <= 30 and not re.search(r"men'?s|women'?s|championship|report", t_txt, re.I):
                        if t_txt not in team_links:
                            team_links.append(t_txt)
                if len(team_links) >= 2:
                    add_hb(dt_w, w_comp, team_links[0], team_links[1])
        except Exception:
            pass
    print(f"✅ EHF Handball Calendar: {len(out)} partite")
    return out


def scarica_epcr_rugby_calendar(start_ref):
    out, seen_r = [], set()
    mesi_en = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}

    def add_rg(dt_r, comp_r, t1, t2):
        if not dt_r or not (start_ref <= dt_r <= MAX_DT):
            return
        t1_it, t2_it = traduci_squadra_it(t1), traduci_squadra_it(t2)
        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
        if len(k1) < 2 or len(k2) < 2 or k1 == k2:
            return
        pair = tuple(sorted((k1, k2)))
        uk = (dt_r.strftime("%Y-%m-%d"), comp_r, pair)
        if uk in seen_r:
            return
        seen_r.add(uk)
        out.append({"dt": dt_r, "sport": "Rugby", "comp": comp_r, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set()})

    epcr_pages = [
        ("https://www.epcrugby.com/champions-cup/matches/", "Champions Cup", ROME_TZ),
        ("https://www.epcrugby.com/challenge-cup/matches/", "Challenge Cup", ROME_TZ),
        ("https://www.bbc.com/sport/rugby-union/european-champions-cup/scores-fixtures", "Champions Cup", LONDON_TZ),
        ("https://www.bbc.com/sport/rugby-union/european-challenge-cup/scores-fixtures", "Challenge Cup", LONDON_TZ),
    ]
    for url, comp_lbl, tz_src in epcr_pages:
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-GB,en;q=0.9"}, timeout=15, impersonate=True)
            if r.status_code != 200:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
            cur_d = NOW.astimezone(tz_src).date()
            for i, ln in enumerate(lines):
                md = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)(?:\s+(202\d))?\b", ln.lower())
                if md and len(ln) < 42:
                    m_num = mesi_en[md.group(2)]
                    yr = int(md.group(3)) if md.group(3) else (NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0))
                    try:
                        cur_d = datetime(yr, m_num, int(md.group(1))).date()
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})$", ln)
                if mt and i >= 1 and i + 1 < len(lines):
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if not (10 <= hh <= 23 and 0 <= mm <= 59):
                        continue
                    t1, t2 = lines[i - 1], lines[i + 1]
                    if re.match(r"^(?:vs\.?|-)$", t2, re.I) and i + 2 < len(lines):
                        t2 = lines[i + 2]
                    if 2 <= len(t1) <= 38 and 2 <= len(t2) <= 38 and not re.search(r"\d{1,2}:\d{2}|pool|round|kick|bbc|epcr", f"{t1} {t2}".lower()):
                        dt_it = datetime(cur_d.year, cur_d.month, cur_d.day, hh, mm, tzinfo=tz_src).astimezone(ROME_TZ)
                        add_rg(dt_it, comp_lbl, t1, t2)
        except Exception:
            pass
    if out:
        print(f"✅ EPCR Rugby Calendar: {len(out)} partite")
    return out


def scarica_euroleague_tv_listings(real_fixtures=None):
    risultati, extra_fx, seen = [], [], set()
    print("🏀 Controllo TV Listings ufficiali Eurolega & EuroCup (euroleaguebasketball.net)...")
    by_el_pair = {}
    for fx in (real_fixtures or []):
        if fx.get("sport") == "Basket & NBA" and fx.get("comp") in ("Eurolega", "Eurocup"):
            for pk in fx.get("keys_list", []):
                by_el_pair.setdefault(pk, []).append(fx)

    mesi_en = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}

    def map_el_country_channels(c_name, bc_str):
        c_low = c_name.strip().lower()
        b_low = bc_str.lower()
        out_ch = []
        if "italy" in c_low:
            sky_map = [
                ("Sky Sport Basket", r"basket"),
                ("Sky Sport Max", r"\bmax\b"),
                ("Sky Sport Mix", r"\bmix\b"),
                ("Sky Sport Uno", r"uno|1\b"),
                ("Sky Sport Arena", r"arena"),
            ]
            matched_sky = [nm for nm, pat in sky_map if re.search(pat, b_low)]
            if not matched_sky and "sky" in b_low:
                matched_sky = ["Sky Sport Basket"]
            for nm in matched_sky:
                out_ch.append(("Italia", nm, "https://sport.sky.it/", "pay"))
            if matched_sky or "now" in b_low:
                out_ch.append(("Italia", "NOW", "https://www.nowtv.it/", "pay"))
        elif "france" in c_low:
            for i in range(1, 4):
                if re.search(rf"\bbein(?:\s+sports?)?\s*{i}\b", b_low):
                    out_ch.append(("Francia", f"beIN SPORTS {i} FR", "https://www.beinsports.com/fr-fr", "pay"))
            for i in range(4, 11):
                if re.search(rf"\bbein(?:\s+sports?)?\s*max\s*{i}\b", b_low):
                    out_ch.append(("Francia", f"beIN SPORTS MAX {i}", "https://www.beinsports.com/fr-fr", "pay"))
            if re.search(r"l['’]?[ée]quipe", b_low):
                out_ch.append(("Francia", "L'Équipe", "https://www.lequipe.fr/tv/", "free"))
        elif "albania" in c_low:
            if "rtsh" in b_low:
                out_ch.append(("Albania", "RTSH Sport", "https://tvsh.rtsh.al/", "free"))
        elif "azerbaijan" in c_low:
            if "idman" in b_low:
                out_ch.append(("Azerbaigian", "İdman TV", "https://idmantv.az/", "free"))
        elif "usa" in c_low or "united states" in c_low:
            if "yahoo" in b_low:
                out_ch.append(("USA", "Yahoo Sports Network", "https://www.yahoosports.tv/", "free"))
            if "telemundo" in b_low:
                out_ch.append(("USA", "Telemundo Deportes Ahora", "https://www.youtube.com/@deportes", "free"))
        elif "brazil" in c_low:
            if "xsports" in b_low or "x sports" in b_low:
                out_ch.append(("Brasile", "Xsports", "https://www.xsports.com.br/", "free"))
                out_ch.append(("Brasile YouTube", "Xsports (YouTube)", "https://www.youtube.com/@xsports.brasil", "free"))
        elif "turkey" in c_low or "türkiye" in c_low:
            if re.search(r"s\s*sport\s*2", b_low):
                out_ch.append(("Turchia", "S Sport 2", "https://www.ssportplus.com/", "pay"))
            elif "s sport" in b_low or "saran" in b_low:
                out_ch.append(("Turchia", "S Sport", "https://www.ssportplus.com/", "pay"))
        elif "lithuania" in c_low:
            if re.search(r"\btv\s*3\b", b_low):
                out_ch.append(("Lituania", "TV3 LT", "https://play.tv3.lt/", "free"))
            if re.search(r"\btv\s*6\b", b_low):
                out_ch.append(("Lituania", "TV6 LT", "https://play.tv3.lt/", "free"))
        elif "latvia" in c_low:
            if re.search(r"\btv\s*6\b", b_low):
                out_ch.append(("Lettonia", "TV6 LV", "https://play.tv3.lv/", "free"))
            if re.search(r"\btv\s*3\b", b_low):
                out_ch.append(("Lettonia", "TV3 LV", "https://play.tv3.lv/", "free"))
        elif "spain" in c_low:
            if "vamos" in b_low:
                out_ch.append(("Spagna", "M+ Vamos", "https://www.movistarplus.es/", "pay"))
            for i in range(1, 7):
                if re.search(rf"deportes?\s*{i}\b", b_low):
                    out_ch.append(("Spagna", f"M+ Deportes {i}", "https://www.movistarplus.es/", "pay"))
        elif "hungary" in c_low:
            if "m4" in b_low:
                out_ch.append(("Ungheria", "M4 Sport", "https://mediaklikk.hu/m4-sport/", "free"))
        elif "czech" in c_low:
            if re.search(r"[čc]t\s*sport", b_low):
                out_ch.append(("Rep. Ceca", "ČT sport", "https://sport.ceskatelevize.cz/", "free"))
        return out_ch

    for url, comp_lbl in (
        ("https://www.euroleaguebasketball.net/en/euroleague/tv-listings/", "Eurolega"),
        ("https://www.euroleaguebasketball.net/en/eurocup/tv-listings/", "Eurocup"),
    ):
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=18, impersonate=True)
            if r.status_code != 200:
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date, cur_match = None, None
            for ln in lines:
                md = re.match(r"^(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(202\d)\b", ln.lower())
                if md:
                    try:
                        cur_date = datetime(int(md.group(3)), mesi_en[md.group(2)], int(md.group(1))).date()
                    except Exception:
                        cur_date = None
                    cur_match = None
                    continue
                m_vs = re.match(r"^(.{3,45}?)\s+(?:vs\.?|[-–—])\s+(.{3,45}?)$", ln, re.I)
                if m_vs and ":" not in ln and cur_date:
                    t1_raw, t2_raw = m_vs.group(1).strip(), m_vs.group(2).strip()
                    pair = tuple(sorted((norm_team_py(t1_raw), norm_team_py(t2_raw))))
                    if len(pair[0]) < 2 or len(pair[1]) < 2 or pair[0] == pair[1]:
                        continue
                    cands = [fx for fx in by_el_pair.get(pair, []) if fx["dt"].date() == cur_date]
                    if not cands:
                        cands = [fx for fx in by_el_pair.get(pair, []) if abs((fx["dt"].date() - cur_date).days) <= 1]
                    if cands:
                        fx0 = cands[0]
                        cur_match = (fx0["dt"], fx0["t1"], fx0["t2"], fx0["comp"] or comp_lbl)
                    else:
                        dt_def = datetime(cur_date.year, cur_date.month, cur_date.day, 20, 0, tzinfo=ROME_TZ)
                        t1_it, t2_it = traduci_squadra_it(t1_raw), traduci_squadra_it(t2_raw)
                        cur_match = (dt_def, t1_it, t2_it, comp_lbl)
                        extra_fx.append({"dt": dt_def, "sport": "Basket & NBA", "comp": comp_lbl, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": set(pair), "nets": set()})
                    continue
                if cur_match and ":" in ln:
                    c_part, b_part = [x.strip() for x in ln.split(":", 1)]
                    dt_m, t1_m, t2_m, cmp_m = cur_match
                    if not (MIN_DT <= dt_m <= MAX_DT):
                        continue
                    for paese_m, cname_m, clink_m, tipo_m in map_el_country_channels(c_part, b_part):
                        if is_channel_blocked(cname_m, paese_m):
                            continue
                        ev_tit = f"{t1_m} - {t2_m}"
                        k = (dt_m.strftime("%Y-%m-%d"), dt_m.strftime("%H:%M"), paese_m, cname_m, ev_tit.lower())
                        if k not in seen:
                            seen.add(k)
                            risultati.append({
                                "data": dt_m.strftime("%Y-%m-%d"), "ora": dt_m.strftime("%H:%M"),
                                "sport": "Basket & NBA", "competizione": cmp_m, "evento": ev_tit,
                                "paese": paese_m, "canale": cname_m, "link": clink_m,
                                "tipo": tipo_m, "_live": True, "_raw": f"{cmp_m} {ev_tit}",
                            })
        except Exception as e:
            print(f"⚠️ Errore EuroLeague TV Listings {url}: {e}")

    print(f"✅ EuroLeague/EuroCup TV Listings: {len(risultati)} eventi")
    return risultati, extra_fx


def scarica_dazn_free_multi(real_fixtures=None):
    risultati, seen = [], set()
    print("⚡ Controllo DAZN Free Europa & Canada (FutbolenlaTV ES + News multilingua)...")
    by_pair_fx = {}
    all_fx = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("comp") != "__EXCLUDED__"]
    for fx in all_fx:
        for pk in fx.get("keys_list", []):
            by_pair_fx.setdefault(pk, []).append(fx)

    def add_dazn_free(fx, paese_lbl, ch_lbl, link_u):
        ev_tit = f"{fx['t1']} - {fx['t2']}"
        k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), paese_lbl, ch_lbl, ev_tit.lower())
        if k not in seen:
            seen.add(k)
            risultati.append({
                "data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"),
                "sport": fx["sport"], "competizione": fx.get("comp") or fx["sport"], "evento": ev_tit,
                "paese": paese_lbl, "canale": ch_lbl, "link": link_u,
                "tipo": "free", "_live": True, "_raw": f"{fx.get('comp', '')} {ev_tit}",
            })

    # 1) Spagna diretta: futbolenlatv.es/canal/dazn-app-gratis
    try:
        r_es = http_get("https://www.futbolenlatv.es/canal/dazn-app-gratis", timeout=18, impersonate=True)
        if r_es.status_code == 200:
            lines_es = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r_es.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_d = NOW.date()
            for i, ln in enumerate(lines_es):
                md = re.search(r"\b(\d{2})/(\d{2})/(202\d)\b", ln)
                if md and len(ln) < 40:
                    try:
                        cur_d = datetime(int(md.group(3)), int(md.group(2)), int(md.group(1))).date()
                    except Exception:
                        pass
                    continue
                if "hoy" in ln.lower() and len(ln) < 35:
                    cur_d = NOW.date()
                    continue
                if "mañana" in ln.lower() and len(ln) < 35:
                    cur_d = (NOW + timedelta(days=1)).date()
                    continue
                mt = re.match(r"^(\d{2}):(\d{2})$", ln)
                if not mt:
                    continue
                blk = " ".join(lines_es[i + 1:min(len(lines_es), i + 6)])
                pair = extract_team_pair_py(blk)
                if not pair or pair not in by_pair_fx:
                    continue
                dt_cand = datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                matched = [fx for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_cand).total_seconds()) <= 43200]
                if matched:
                    add_dazn_free(matched[0], "DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.dazn.com/es-ES/home")
    except Exception:
        pass

    # 2) News multilingua (Google News RSS + Bing News RSS) con cross-check sui calendari reali
    free_configs = [
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home", "hl=it&gl=IT&ceid=IT:it", '"DAZN" ("gratis" OR "senza abbonamento" OR "in chiaro")', r"\b(?:gratis|gratuit\w*|in\s+chiaro|senza\s+abbonamento|freemium)\b"),
        ("DAZN Free Germania", "DAZN Free (DE)", "https://www.dazn.com/de-DE/home", "hl=de&gl=DE&ceid=DE:de", '"DAZN" ("kostenlos" OR "ohne Abo" OR "for free")', r"\b(?:kostenlos|gratis|for\s+free|ohne\s+abo|freemium)\b"),
        ("DAZN Free Francia", "DAZN Free (FR)", "https://www.dazn.com/fr-FR/home", "hl=fr&gl=FR&ceid=FR:fr", '"DAZN" ("gratuit" OR "gratuitement" OR "en clair" OR "DAZN Open")', r"\b(?:gratuit\w*|en\s+clair|sans\s+abonnement|dazn\s+open)\b"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.dazn.com/es-ES/home", "hl=es&gl=ES&ceid=ES:es", '"DAZN" ("gratis" OR "gratuito" OR "en abierto")', r"\b(?:gratis|gratuit\w*|en\s+abierto|sin\s+coste)\b"),
        ("DAZN Free Portogallo", "DAZN Free (PT)", "https://www.dazn.com/pt-PT/home", "hl=pt-PT&gl=PT&ceid=PT:pt-150", '"DAZN" ("grátis" OR "gratuito" OR "em aberto")', r"\b(?:gr[áa]tis|gratuit\w*|em\s+aberto)\b"),
        ("DAZN Free Belgio", "DAZN Free (BE)", "https://www.dazn.com/fr-BE/home", "hl=fr&gl=BE&ceid=BE:fr", '"DAZN" ("gratuit" OR "gratis") Belgique', r"\b(?:gratuit\w*|gratis|en\s+clair)\b"),
        ("DAZN Free Canada", "DAZN Free (CA)", "https://www.dazn.com/en-CA/home", "hl=en-CA&gl=CA&ceid=CA:en", '"DAZN" ("free" OR "freemium") Canada', r"\b(?:for\s+free|watch\s+free|freemium|free\s+on\s+dazn)\b"),
    ]

    def scan_text_for_free_fixtures(txt, free_re, paese_lbl, ch_lbl, link_u):
        clean_t = re.sub(r"\s+", " ", BeautifulSoup(txt or "", "html.parser").get_text(" ")).strip()
        if not re.search(free_re, clean_t, re.I) or "dazn" not in clean_t.lower():
            return
        chunks = re.split(r"(?<=[.!?\n])\s+|[\n;•|]+", clean_t)
        doc_has_free = bool(re.search(free_re, clean_t[:260], re.I))
        for ch in chunks:
            if not (doc_has_free or re.search(free_re, ch, re.I)):
                continue
            ch_norm = norm_team_py(ch)
            for fx in all_fx:
                if not fx.get("t1") or not fx.get("t2"):
                    continue
                k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
                if len(k1) >= 4 and len(k2) >= 4 and k1 != k2 and k1 in ch_norm and k2 in ch_norm:
                    add_dazn_free(fx, paese_lbl, ch_lbl, link_u)

    def fetch_free_country(cfg):
        paese_lbl, ch_lbl, link_u, gl_params, query, free_re = cfg
        rss_urls = [
            f"https://news.google.com/rss/search?q={quote_plus(query + ' when:5d')}&{gl_params}",
            f"https://www.bing.com/news/search?q={quote_plus(query)}&format=rss",
        ]
        direct_urls = []
        for ru in rss_urls:
            try:
                r = http_get(ru, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=14, impersonate=False)
                if r.status_code != 200 or "<item>" not in r.text:
                    continue
                for it in ET.fromstring(r.content).findall("./channel/item")[:10]:
                    tit = html_lib.unescape(it.findtext("title") or "")
                    desc = html_lib.unescape(it.findtext("description") or "")
                    lnk = (it.findtext("link") or "").strip()
                    scan_text_for_free_fixtures(f"{tit}. {desc}", free_re, paese_lbl, ch_lbl, link_u)
                    if "bing.com" in ru and lnk.startswith("http") and re.search(free_re, f"{tit} {desc}", re.I):
                        direct_urls.append(lnk)
            except Exception:
                pass
        for du in direct_urls[:3]:
            try:
                ra = http_get(du, timeout=12, impersonate=True)
                if ra.status_code == 200:
                    sp = BeautifulSoup(ra.text, "html.parser")
                    art = sp.find("article") or sp
                    scan_text_for_free_fixtures(art.get_text("\n")[:8000], free_re, paese_lbl, ch_lbl, link_u)
            except Exception:
                pass

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=5)
    futs = [ex.submit(fetch_free_country, cfg) for cfg in free_configs]
    concurrent.futures.wait(futs, timeout=30)
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ DAZN Free Multi-Paese: {len(risultati)} eventi")
    return risultati
