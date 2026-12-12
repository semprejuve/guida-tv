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

WIKI_HEADERS = {
    "User-Agent": "GuidaTVSportivaBot/1.0 (https://github.com/semprejuve/guida-tv)",
    "Accept-Language": "en-US,en;q=0.9",
}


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
        ("FIL Luge (YouTube)", "https://www.youtube.com/@FILuge", r"(?:youtube|canale(?:\s+youtube)?)[^.;,]{0,30}\bfil\s*luge\b|\bfil\s*luge\b[^.;,]{0,20}\byoutube\b|\bcanale\s+(?:youtube\s+)?(?:di\s+)?fil\s*luge\b", "free"),
        ("IBSF (YouTube)", "https://www.youtube.com/@IBSFsliding", r"(?:youtube|canale(?:\s+youtube)?)[^.;,]{0,30}\bibsf\b|\bibsf\b[^.;,]{0,20}\byoutube\b", "free"),
        ("FIS TV (YouTube)", "https://www.youtube.com/@skiandsnowboardworldcup", r"\bfis\s*tv\b|\byoutube\s+(?:della\s+)?fis\b", "free"),
        ("Fencing TV", "https://fencingtv.com/", r"\bfencing\s*\.?\s*tv\b", "free"),
        ("Olympics.com", "https://www.olympics.com/it/", r"\bolympics\.com\b|\bolympic\s*channel\b", "free"),
        ("Destination Calcio TV", "https://tv.destinationcalcio.com/", r"\bdestination\s*calcio\b", "free"),
        ("ICC.tv", "https://www.icc-cricket.com/icc-tv/whats-on", r"\bicc\s*\.?\s*tv\b", "free"),
        ("Como TV", "https://tv.comofootball.com/", r"\bcomo\s*tv\b", "free"),
        ("LBA TV", "https://www.lbatv.com/", r"\blba\s*tv\b|\blbatv\b|\blega\s*basket\s*tv\b", "free"),
        ("PallamanoTV", "https://www.federhandball.it/pallamanotv.html", r"\bpallamano\s*tv\b|\bpallamanotv\b", "free"),
        ("Vivo Azzurro TV", "https://www.vivoazzurrotv.it/", r"\bvivo\s+azzurro\s*tv\b", "free"),
        ("Flima TV", "https://flima.tv/", r"\bflima\s*tv\b", "free"),
        ("San Marino RTV", "https://www.sanmarinortv.sm/programmi/web-tv", r"\bsan\s*marino\s*rtv\b|\bsmrtv\b", "free"),
        ("FIN TV", "https://www.federnuoto.it/", r"\bfin\s*tv\b", "free"),
        ("Sportface", "https://www.sportface.it/", r"\bsportface(?:\s*tv)?\b", "free"),
        ("The Rugby Channel", "https://www.therugbychannel.it/", r"\bthe\s+rugby\s+channel\b", "pay"),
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
            tipo_eff = ch_tipo
            if ch_name == "LBA TV":
                ctx_lba = f"{prefix} {suffix}"
                if re.search(r"\b(?:abbonamento|pay)\b", ctx_lba) and not re.search(r"\b(?:free|gratis|gratuit\w*|in\s+chiaro)\b", ctx_lba):
                    tipo_eff = "pay"
            if ch_name not in seen_names:
                dirette.append((ch_name, ch_link, ora_ch, tipo_eff))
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
    r"^(Serie A Enilive|Serie A2 \(M\)|LVF A2|LVF A1|Liga Portugal|LaLiga|Serie A Unipol|Lega Basket Serie A|LBA Serie A|LBA Serie A SisalClub|NFL|UFC|Campionato Italiano|Serie A|"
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
        ("rai-1", "Rai1", "Rai 1", "https://www.raiplay.it/dirette/rai1", False),
        ("rai-2", "Rai2", "Rai 2", "https://www.raiplay.it/dirette/rai2", False),
        ("rai-3", "Rai3", "Rai 3", "https://www.raiplay.it/dirette/rai3", False),
        ("raisport", "RaiSport", "Rai Sport", "https://www.raiplay.it/dirette/raisport", True),
        ("raiplay-sport-1", "RaiPlaySport1", "RaiPlay Sport 1", "https://www.raiplay.it/dirette/raiplaysport1", True),
        ("raiplay-sport-2", "RaiPlaySport2", "RaiPlay Sport 2", "https://www.raiplay.it/dirette/raiplaysport2", True),
        ("raiplay-sport-3", "RaiPlaySport3", "RaiPlay Sport 3", "https://www.raiplay.it/dirette/raiplaysport3", True),
    ]
    live_trusted_sports = {"Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio", "Pallanuoto", "Atletica", "Nuoto", "Ciclismo", "Calcio", "Tennis", "Basket & NBA", "Pallavolo", "Rugby", "Scherma"}

    def fetch_rai_slot(off, slug, slug_alt, ch_name, ch_link, sport_only):
        local = []
        if is_channel_blocked(ch_name, "Italia"):
            return local
        d_cur = (NOW + timedelta(days=off)).date()
        d_json, d_str = d_cur.strftime("%d-%m-%Y"), d_cur.strftime("%Y-%m-%d")
        got_ch = False
        for url_tmpl in (
            f"https://www.raiplay.it/palinsesto/app/{slug}/{d_json}.json",
            f"https://www.raiplay.it/palinsesto/app/old/{slug}/{d_json}.json",
            f"https://www.raiplay.it/palinsesto/app/old/{slug_alt}/{d_json}.json",
        ):
            try:
                r = http_get(url_tmpl, timeout=10, impersonate=True)
                if r.status_code != 200 or not r.text.strip().startswith("{"):
                    continue
                data = r.json()
                events_raw = data.get("events") or (data.get("palinsesto") or [{}])[0].get("events") or []
                if not events_raw:
                    continue
                got_ch = True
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
                    if not has_live and not (ch_name in ("Rai 1", "Rai 2", "Rai Sport", "RaiPlay Sport 1", "RaiPlay Sport 2", "RaiPlay Sport 3") and sport in live_trusted_sports):
                        continue
                    if sport == "Tiro a Segno" and (not has_live or hh >= 20 or hh < 8):
                        continue
                    dt_ev = datetime(d_cur.year, d_cur.month, d_cur.day, hh, mm, tzinfo=ROME_TZ)
                    if not (MIN_DT <= dt_ev <= MAX_DT):
                        continue
                    comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia", dt=dt_ev)
                    local.append({
                        "data": d_str, "ora": f"{hh:02d}:{mm:02d}",
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": "Italia", "canale": ch_name, "link": ch_link,
                        "tipo": "free", "_live": has_live or ch_name in ("Rai 1", "Rai 2", "Rai Sport", "RaiPlay Sport 1", "RaiPlay Sport 2", "RaiPlay Sport 3"), "_raw": full_t,
                    })
                break
            except Exception:
                pass
        if not got_ch:
            try:
                rh = http_get(f"https://www.raiplay.it/palinsesto/guidatv/lista/{slug}/{d_json}.html", timeout=10, impersonate=True)
                if rh.status_code == 200 and "<li" in rh.text:
                    for li in BeautifulSoup(rh.text, "html.parser").find_all("li"):
                        txt_li = re.sub(r"\s+", " ", li.get_text(" ", strip=True)).strip()
                        mh = re.match(r"^(\d{1,2})[:.](\d{2})\s+(.+)$", txt_li)
                        if not mh:
                            continue
                        hh, mm, tit = int(mh.group(1)), int(mh.group(2)), mh.group(3).strip()
                        if not (8 <= hh <= 23):
                            continue
                        low_t = tit.lower()
                        if re.search(REPLAY_REGEX, low_t) and not re.search(LIVE_WORDS_REGEX, low_t):
                            continue
                        has_live = bool(re.search(LIVE_WORDS_REGEX, low_t))
                        sport = classifica_sport(tit, tit, sport_only, paese="Italia", canale=ch_name)
                        if not sport or sport == "Match Sconosciuto":
                            continue
                        if sport == "Tiro a Segno" and (not has_live or hh >= 20 or hh < 8):
                            continue
                        dt_ev = datetime(d_cur.year, d_cur.month, d_cur.day, hh, mm, tzinfo=ROME_TZ)
                        if MIN_DT <= dt_ev <= MAX_DT:
                            comp, ev_clean = arricchisci_epg(tit, "", tit, "", sport, "Italia", dt=dt_ev)
                            local.append({
                                "data": d_str, "ora": f"{hh:02d}:{mm:02d}",
                                "sport": sport, "competizione": comp, "evento": ev_clean,
                                "paese": "Italia", "canale": ch_name, "link": ch_link,
                                "tipo": "free", "_live": has_live or ch_name in ("Rai 2", "Rai Sport"), "_raw": tit,
                            })
            except Exception:
                pass
        return local

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = [ex.submit(fetch_rai_slot, off, sl, sla, cn, cl, so) for off in (0, 1, 2) for sl, sla, cn, cl, so in ch_specs]
    done, not_done = concurrent.futures.wait(futs, timeout=28)
    for fut in done:
        try:
            for item in fut.result():
                k = (item["data"], item["ora"], item["canale"], item["evento"].lower())
                if k not in seen:
                    seen.add(k)
                    out.append(item)
        except Exception:
            pass
    if not_done:
        print(f"⚠️ RaiPlay Palinsesto timeout parziale ({len(not_done)} slot)")
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ RaiPlay Palinsesto JSON/HTML: {len(out)} eventi")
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
                    rp = http_get(url, timeout=14)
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
                        if ch_name == "Rai Sport" and not has_live and (hh < 9 or hh >= 23):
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
                                "tipo": "free", "_live": has_live or (ch_name in ("Rai 2", "Rai Sport") and sport in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio")), "_raw": body, "_epg": True,
                            })
                except Exception:
                    pass
            return local

        ex = concurrent.futures.ThreadPoolExecutor(max_workers=5)
        futs = {ex.submit(fetch_qstv, k, u): k for k, u in ch_urls.items()}
        done, not_done = concurrent.futures.wait(futs, timeout=28)
        for fut in done:
            try:
                out.extend(fut.result())
            except Exception:
                pass
        if not_done:
            print(f"⚠️ QuestaSeraTV timeout su {len(not_done)} canali: {', '.join(futs[f] for f in not_done)}")
        ex.shutdown(wait=False, cancel_futures=True)
    except Exception as e:
        print(f"⚠️ Errore QuestaSeraTV: {e}")
    print(f"✅ QuestaSeraTV IT: {len(out)} eventi")
    return out


def _scarica_supertennis_palinsesto(real_fixtures=None):
    out, seen = [], set()
    tennis_fx = [fx for fx in (real_fixtures or []) if fx.get("sport") == "Tennis" and MIN_DT <= fx["dt"] <= MAX_DT]
    cand_urls = []
    try:
        r_home = http_get("https://www.supertennis.tv/", timeout=14, impersonate=True)
        if r_home.status_code == 200:
            sp_h = BeautifulSoup(r_home.text, "html.parser")
            for a in sp_h.find_all("a", href=True):
                h = urljoin("https://www.supertennis.tv/", a["href"])
                txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
                if any(k in f"{h.lower()} {txt}" for k in ("palinsest", "guida", "programma", "in-tv", "diretta")) and h not in cand_urls:
                    cand_urls.append(h)
    except Exception:
        pass
    for u_def in ("https://www.supertennis.tv/palinsesto", "https://www.staseraintv.com/programmi_stasera_supertennis.html"):
        if u_def not in cand_urls:
            cand_urls.append(u_def)

    for url in cand_urls[:5]:
        try:
            r = http_get(url, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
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
                    if "wta" in low and "atp" not in low:
                        near_f = [fx for fx in near if "wta" in (fx.get("comp") or "").lower()]
                        if near_f:
                            near = near_f
                    elif "atp" in low and "wta" not in low:
                        near_f = [fx for fx in near if "atp" in (fx.get("comp") or "").lower()]
                        if near_f:
                            near = near_f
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
    print(f"✅ SuperTennis Palinsesto: {len(out)} eventi")
    return out


def scarica_lba_tv_free(real_fixtures=None):
    """Legge legabasket.it per partite gratuite in chiaro su LBA TV (+ calendario Serie A LBA)."""
    out, extra_fx, seen = [], [], set()
    print("🏀 Controllo LBA TV Free (legabasket.it)...")
    try:
        urls_to_check = ["https://www.legabasket.it/", "https://www.legabasket.it/news"]
        seen_art = set()
        for hub in urls_to_check:
            r = http_get(hub, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            texts_to_scan = [re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() for el in sp.find_all(["a", "p", "h2", "h3", "li", "div"]) if 12 <= len(el.get_text(" ", strip=True)) <= 220]
            for a in sp.find_all("a", href=True):
                h = urljoin("https://www.legabasket.it/", a["href"])
                txt_a = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
                if h not in seen_art and "legabasket.it/news" in h.lower() and ("free" in txt_a or "lbatv" in txt_a or "lba tv" in txt_a or "sky sport" in txt_a):
                    seen_art.add(h)
                    try:
                        ra = http_get(h, timeout=10, impersonate=True)
                        if ra.status_code == 200:
                            texts_to_scan.extend(_extract_html_lines(ra.text))
                    except Exception:
                        pass
            for ln in texts_to_scan:
                low = ln.lower()
                if "lbatv" not in low and "lba tv" not in low:
                    continue
                is_free_lba = bool(re.search(r"\b(?:free|gratis|gratuit\w*|in\s+chiaro)\b", low))
                if not is_free_lba:
                    continue
                m_vs = re.search(r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.'\s-]{2,38}?)\s+[-–—]\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.'\s-]{2,38}?)(?=\s+(?:luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica|\d{1,2}\s+(?:gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)|alle\s+\d))", ln, re.I)
                if not m_vs:
                    continue
                t1, t2 = traduci_squadra_it(m_vs.group(1).strip()), traduci_squadra_it(m_vs.group(2).strip())
                dt_base = _parse_italian_article_date(ln, NOW)
                m_hm = re.search(r"\balle\s+(?:ore\s+)?(\d{1,2})[.:](\d{2})\b", low)
                if not m_hm:
                    continue
                try:
                    dt_ev = dt_base.replace(hour=int(m_hm.group(1)), minute=int(m_hm.group(2)), second=0, microsecond=0)
                except Exception:
                    continue
                if not (MIN_DT <= dt_ev <= MAX_DT):
                    continue
                ev_tit = f"{t1} - {t2}"
                k1, k2 = norm_team_py(t1), norm_team_py(t2)
                if len(k1) >= 2 and len(k2) >= 2:
                    extra_fx.append({"dt": dt_ev, "sport": "Basket & NBA", "comp": "Serie A", "t1": t1, "t2": t2, "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({
                        "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                        "sport": "Basket & NBA", "competizione": "Serie A", "evento": ev_tit,
                        "paese": "Italia", "canale": "LBA TV", "link": "https://www.lbatv.com/",
                        "tipo": "free", "_live": True, "_raw": ln,
                    })
    except Exception as e:
        print(f"⚠️ Errore LBA TV Free: {e}")
    if real_fixtures is not None and extra_fx:
        real_fixtures.extend(extra_fx)
    print(f"✅ LBA TV Free: {len(out)} eventi")
    return out


def scarica_pallamanotv(real_fixtures=None):
    """Legge federhandball.it per le dirette gratuite di PallamanoTV (EHF EURO 2026 & Coppe Europee)."""
    out, seen = [], set()
    print("🤾 Controllo PallamanoTV (federhandball.it)...")
    try:
        for hub in ("https://www.federhandball.it/pallamanotv/", "https://www.federhandball.it/category/in-diretta/"):
            r = http_get(hub, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            art_links = [hub]
            for a in sp.find_all("a", href=True):
                h = urljoin("https://www.federhandball.it/", a["href"])
                txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
                if "federhandball.it" in h and any(k in f"{h.lower()} {txt}" for k in ("ehf-euro", "pallamanotv", "in diretta", "champions", "main round")) and h not in art_links:
                    art_links.append(h)
            for u in art_links[:4]:
                ru = r if u == hub else http_get(u, timeout=12, impersonate=True)
                if ru.status_code != 200:
                    continue
                for ln in _extract_html_lines(ru.text):
                    low = ln.lower()
                    if "pallamanotv" not in low and "in diretta" not in low:
                        continue
                    for m in re.finditer(r"(?:il\s+)?(\d{1,2}\s+(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre))[^.\n]{0,35}?\b([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,25}?)\s*[-–—]\s*([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,25}?)\s*\(\s*h\.?\s*(\d{1,2})[.:](\d{2})\s*\)", ln, re.I):
                        dt_d = _parse_italian_article_date(m.group(1), NOW)
                        try:
                            dt_ev = dt_d.replace(hour=int(m.group(4)), minute=int(m.group(5)), second=0, microsecond=0)
                        except Exception:
                            continue
                        if not (MIN_DT <= dt_ev <= MAX_DT):
                            continue
                        t1, t2 = traduci_squadra_it(m.group(2).strip()), traduci_squadra_it(m.group(3).strip())
                        ev_tit = f"{t1} - {t2}"
                        comp = "Europei Femminili" if "euro" in low else "Pallamano"
                        k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_tit.lower())
                        if k not in seen:
                            seen.add(k)
                            out.append({
                                "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                                "sport": "Pallamano", "competizione": comp, "evento": ev_tit,
                                "paese": "Italia", "canale": "PallamanoTV", "link": "https://www.federhandball.it/pallamanotv.html",
                                "tipo": "free", "_live": True, "_raw": ln,
                            })
    except Exception as e:
        print(f"⚠️ Errore PallamanoTV: {e}")
    print(f"✅ PallamanoTV: {len(out)} eventi")
    return out


def scarica_eurovisionsport():
    """Controlla eventi gratuiti su Eurovision Sport (biathlon, nuoto, atletica, ginnastica)."""
    out, seen = [], set()
    print("🇪🇺 Controllo Eurovision Sport (dirette gratuite)...")
    try:
        for url in ("https://eurovisionsport.com/schedule", "https://eurovisionsport.com/"):
            r = http_get(url, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            nd = sp.find("script", id="__NEXT_DATA__")
            if nd and nd.string:
                def walk_evs(obj):
                    if isinstance(obj, dict):
                        tit = (obj.get("title") or obj.get("name") or "").strip()
                        dt_s = str(obj.get("startDate") or obj.get("startTime") or obj.get("date") or "").strip()
                        sp_n = (obj.get("sportName") or obj.get("sport") or obj.get("category") or "").strip()
                        if tit and "T" in dt_s and re.search(r"202\d-", dt_s):
                            try:
                                dt_ev = datetime.fromisoformat(dt_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                                if MIN_DT <= dt_ev <= MAX_DT:
                                    sport = classifica_sport(f"{sp_n} {tit}".strip(), f"{sp_n} {tit}".strip(), True, paese="Europa", canale="Eurovision Sport")
                                    if sport and sport != "Match Sconosciuto":
                                        comp, ev_clean = arricchisci_epg(tit, sp_n, "", sp_n, sport, "Europa", dt=dt_ev)
                                        k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_clean.lower())
                                        if k not in seen:
                                            seen.add(k)
                                            out.append({
                                                "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                                                "sport": sport, "competizione": comp, "evento": ev_clean,
                                                "paese": "Europa", "canale": "Eurovision Sport", "link": "https://eurovisionsport.com/",
                                                "tipo": "free", "_live": True, "_raw": f"{sp_n} {tit}",
                                            })
                            except Exception:
                                pass
                        for v in obj.values():
                            walk_evs(v)
                    elif isinstance(obj, list):
                        for v in obj:
                            walk_evs(v)
                walk_evs(json.loads(nd.string))
                if out:
                    break
    except Exception as e:
        print(f"⚠️ Errore Eurovision Sport: {e}")
    print(f"✅ Eurovision Sport Free: {len(out)} eventi")
    return out


def _hint_sport_from_title(tit):
    low = (tit or "").lower()
    if "scherma" in low or "fencing" in low or "fioretto" in low or "spada" in low or "sciabola" in low:
        return "Scherma"
    if "tiro a segno" in low or "tiro a volo" in low or "carabina" in low or "pistola" in low or "issf" in low:
        return "Tiro a Segno"
    if "pallanuoto" in low or "waterpolo" in low or "water polo" in low:
        return "Pallanuoto"
    if "volley" in low or "pallavolo" in low or "beach" in low:
        return "Pallavolo"
    if "basket" in low or "pallacanestro" in low or "nba" in low or "eurocup" in low or "eurolega" in low or "lba" in low:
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
    if "ski cross" in low or "skicross" in low or "freestyle" in low or "moguls" in low or "slopestyle" in low or "halfpipe" in low:
        return "Sci Freestyle"
    if "snowboard" in low:
        return "Snowboard"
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


def _it_paese_for_channel(ch_name):
    if ch_name == "San Marino RTV":
        return "San Marino"
    if ch_name == "DAZN App Gratis (IT)":
        return "DAZN Free Italia"
    if ch_name == "LVF - Serie A (YouTube)":
        return "Italia YouTube"
    if "(YouTube)" in ch_name:
        return "YouTube"
    if ch_name in ("ICC.tv", "Eurovision Sport", "FIFA+", "Fencing TV", "Destination Calcio TV", "Olympics.com"):
        return "Europa"
    return "Italia"


def _parse_datasport_article(art_dt, lines):
    out, tv8_delays, tv8_lives = [], [], []
    cur_sport, cur_comp, saw_daytime = "", "", False
    pending, got_bc_for_group = [], False

    KNOWN_DS_SPORTS = {
        "automobilismo": "Formula 1", "motori": "", "calcio": "Calcio", "basket": "Basket & NBA", "pallacanestro": "Basket & NBA",
        "tennis": "Tennis", "pallavolo": "Pallavolo", "volley": "Pallavolo", "rugby": "Rugby", "pallamano": "Pallamano",
        "pallanuoto": "Pallanuoto", "sci alpino": "Sci Alpino", "sci freestyle": "Sci Freestyle", "snowboard": "Snowboard",
        "biathlon": "Biathlon & Fondo", "sci di fondo": "Sci di Fondo", "combinata nordica": "Combinata Nordica", "salto con gli sci": "Salto con gli Sci",
        "bob": "Bob & Skeleton", "skeleton": "Bob & Skeleton", "slittino": "Bob & Skeleton", "pattinaggio": "Pattinaggio",
        "pattinaggio artistico": "Pattinaggio", "short track": "Pattinaggio", "speed skating": "Pattinaggio",
        "scherma": "Scherma", "ciclismo": "Ciclismo", "nuoto": "Nuoto", "atletica": "Atletica", "golf": "Golf", "snooker": "Snooker & Darts",
        "sport invernali": "", "hockey su ghiaccio": "Hockey su ghiaccio", "football americano": "Football Americano", "ufc": "UFC & MMA",
    }

    def emit_for_event(ev_item, ch_chunk):
        ev_dt, ev_desc, sport_ev, comp_ev, ora_ev = ev_item["dt"], ev_item["desc"], ev_item["sport"], ev_item["comp"], ev_item["ora"]
        d_str = ev_dt.strftime("%Y-%m-%d")
        dirette, delays = _extract_it_channels_and_delays(ch_chunk, ora_ev, sport_ev)
        for sp_d, ora_d in delays:
            if "tv8" in ch_chunk.lower():
                tv8_delays.append((d_str, sp_d, ora_d, f"{ev_desc} {ch_chunk}".lower()))
        comp_fin, ev_clean = arricchisci_epg(ev_desc, comp_ev, f"{comp_ev} {ev_desc}", comp_ev, sport_ev, "Italia", dt=ev_dt)
        for ch_name, ch_link, ora_ch, ch_tipo in dirette:
            if ch_name == "TV8":
                tv8_lives.append((d_str, sport_ev, ora_ch))
            paese_ev = _it_paese_for_channel(ch_name)
            if is_channel_blocked(ch_name, paese_ev):
                continue
            out.append({
                "data": d_str, "ora": ora_ch, "sport": sport_ev, "competizione": comp_fin, "evento": ev_clean,
                "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo,
                "_live": True, "_raw": f"{comp_ev} {ev_desc}",
            })

    for line in lines:
        low = line.lower()
        clean_hd = low.strip(" .:")
        if clean_hd in KNOWN_DS_SPORTS and len(line) <= 35:
            cur_sport = KNOWN_DS_SPORTS[clean_hd] or line.rstrip(".")
            cur_comp = ""
            pending, got_bc_for_group = [], False
            continue

        m_ore = re.match(r"^(?:ore\s+)?(\d{1,2})[.:](\d{2})\s*(?:\((?:nella\s+)?notte[^)]*\))?\s*[–—:-]\s*(.+)$", line, re.I)
        if m_ore:
            hh, mm = int(m_ore.group(1)), int(m_ore.group(2))
            if not (0 <= hh <= 23 and 0 <= mm <= 59):
                continue
            if got_bc_for_group:
                pending, got_bc_for_group = [], False
            if hh >= 12:
                saw_daytime = True
            is_next = hh < 6 and (saw_daytime or re.search(r"\bnella\s+notte\b", low))
            ev_dt = art_dt + timedelta(days=1) if is_next else art_dt
            ev_desc = m_ore.group(3).strip().rstrip(".")
            if re.search(r"\bdifferita\s+tv\s*:|\breplica\s*:", ev_desc.lower()):
                continue
            full_ctx = f"{cur_sport} {cur_comp} {ev_desc}".strip()
            sport_ev = classifica_sport(ev_desc, full_ctx, False, paese="Italia") or classifica_sport(full_ctx, full_ctx, False, paese="Italia")
            if sport_ev and sport_ev != "Match Sconosciuto":
                pending.append({"dt": ev_dt, "ora": f"{hh:02d}:{mm:02d}", "desc": ev_desc, "sport": sport_ev, "comp": cur_comp, "tokens": set(re.findall(r"[a-z]{4,}", norm_team_py(ev_desc))) | {w.lower() for w in re.findall(r"[A-Za-zÀ-ÿ]{4,}", ev_desc)}})
            continue

        m_diff = re.match(r"^(?:differita|replica)(?:\s+tv|\s+streaming)?\s*:\s*(.+)$", line, re.I)
        if m_diff:
            got_bc_for_group = True
            if "tv8" in low and pending:
                m_t = re.search(r"\b(\d{1,2})[.:](\d{2})\b", m_diff.group(1))
                for p in pending:
                    tv8_delays.append((p["dt"].strftime("%Y-%m-%d"), p["sport"], f"{int(m_t.group(1)):02d}:{m_t.group(2)}" if m_t else "", f"{p['desc']} {line}".lower()))
            continue

        m_dir = re.match(r"^(?:diretta(?:\s+tv(?:\s+e\s+streaming)?|\s+streaming)?(?:\s+per\s+tutte\s+le\s+partite)?|in\s+chiaro|canali)\s*:\s*(.+)$", line, re.I)
        if m_dir and pending:
            got_bc_for_group = True
            bc_body = m_dir.group(1).strip()
            if "per tutte" in low:
                for p in pending:
                    emit_for_event(p, bc_body)
            else:
                segs = [s.strip() for s in re.split(r"\s*;\s*", bc_body) if s.strip()]
                for seg in segs:
                    m_per = re.search(r"\bper\s+(.+)$", seg, re.I)
                    if m_per and len(pending) > 1:
                        target_txt = m_per.group(1).lower()
                        ch_only = seg[:m_per.start()].strip()
                        if "altri incontri" in target_txt or "altre partite" in target_txt:
                            continue
                        t_words = {w for w in re.findall(r"[a-zà-ÿ]{4,}", target_txt) if w not in ("tutte", "partite", "gare", "incontri", "match")}
                        matched_p = [p for p in pending if any(w in p["desc"].lower() or norm_team_py(w) in norm_team_py(p["desc"]) for w in t_words)]
                        for p in (matched_p or pending):
                            emit_for_event(p, ch_only)
                    else:
                        for p in pending:
                            emit_for_event(p, seg)
            continue

        if not re.search(r"\d{1,2}[.:]\d{2}", line) and 4 <= len(line) <= 90 and not re.search(r"\b(?:ecco|scopri|guida|sport\s+in\s+tv|tutti\s+gli\s+eventi)\b", low):
            if not pending or got_bc_for_group:
                cur_comp = line.rstrip(".")
                pending, got_bc_for_group = [], False

    return out, tv8_delays, tv8_lives


def scarica_federscherma():
    risultati, seen = [], set()
    print("🤺 Controllo Federscherma & FIE (Fencing TV / Sky Sport / Rai Sport)...")
    cand_urls = []
    try:
        r_rss = http_get("https://federscherma.it/feed/", timeout=14, impersonate=True)
        if r_rss.status_code == 200 and "<item>" in r_rss.text:
            for it in ET.fromstring(r_rss.content).findall("./channel/item")[:15]:
                tit = html_lib.unescape(it.findtext("title") or "")
                lnk = (it.findtext("link") or "").strip()
                if re.search(r"\b(?:live|video|coppa\s+del\s+mondo|grand\s+prix|europei|mondiali|fioretto|spada|sciabola)\b", tit, re.I) and lnk:
                    cand_urls.append((lnk, tit))
        if not cand_urls:
            r_h = http_get("https://federscherma.it/", timeout=14, impersonate=True)
            if r_h.status_code == 200:
                for a in BeautifulSoup(r_h.text, "html.parser").find_all("a", href=True):
                    h = urljoin("https://federscherma.it/", a["href"])
                    txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                    if any(k in f"{h.lower()} {txt.lower()}" for k in ("link-risultati", "risultati-live", "fencing", "coppa-del-mondo", "grand-prix")) and h not in [x[0] for x in cand_urls]:
                        cand_urls.append((h, txt))
    except Exception as e:
        print(f"⚠️ Errore Federscherma index: {e}")

    for u, tit_hint in cand_urls[:6]:
        try:
            rp = http_get(u, timeout=14, impersonate=True)
            if rp.status_code != 200:
                continue
            sp = BeautifulSoup(rp.text, "html.parser")
            h1 = sp.find("h1")
            tit = h1.get_text(" ", strip=True) if h1 else tit_hint
            art = sp.find("article") or sp
            body_txt = re.sub(r"\s+", " ", art.get_text(" ", strip=True)).strip()
            full_s = f"{tit} {body_txt}".lower()
            if "fencing" not in full_s and "diretta" not in full_s and "live" not in full_s:
                continue
            has_fencing_tv = "fencing tv" in full_s or "fencingtv" in full_s or "fencing.tv" in full_s
            weapon = "Fioretto" if "fioretto" in full_s else ("Spada" if "spada" in full_s else ("Sciabola" if "sciabola" in full_s else "Scherma"))
            m_place = re.search(r"\b(?:tappa\s+di\s+coppa\s+del\s+mondo[^.\n]{0,40}\ba|grand\s+prix[^.\n]{0,30}\ba)\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ'-]{2,22})\b", f"{tit} {body_txt[:500]}")
            place = m_place.group(1) if m_place else ""
            comp_f = f"Coppa del Mondo • {place}" if place else ("Grand Prix" if "grand prix" in full_s else "Coppa del Mondo")
            art_dt = _parse_italian_article_date(f"{tit} {body_txt[:600]}", NOW)
            if not (MIN_DT.date() <= art_dt.date() <= MAX_DT.date()):
                continue
            found_any = False
            for ln in _extract_html_lines(str(art)):
                mt = re.search(r"\b(?:ore|dalle|alle)?\s*(\d{1,2})[.:](\d{2})\b", ln.lower())
                if mt and re.search(r"\b(?:fioretto|spada|sciabola|fencing|diretta|finale|tabellone|fasi\s+finali|quarti|semifinali)\b", ln.lower()):
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if not (0 <= hh <= 23 and 0 <= mm <= 59):
                        continue
                    found_any = True
                    ora_f = f"{hh:02d}:{mm:02d}"
                    gen = "Maschile e Femminile" if ("maschil" in ln.lower() and "femminil" in ln.lower()) else ("Femminile" if "femminil" in ln.lower() else ("Maschile" if "maschil" in ln.lower() else ""))
                    ev_tit = " ".join(p for p in (weapon, gen, f"- {place}" if place else "") if p)
                    chans_f, _ = _extract_it_channels_and_delays(ln, ora_f, "Scherma")
                    if has_fencing_tv and not any(c[0] == "Fencing TV" for c in chans_f):
                        chans_f.append(("Fencing TV", "https://fencingtv.com/", ora_f, "free"))
                    for cn, cl, co, ct in chans_f:
                        p_ev = _it_paese_for_channel(cn)
                        k = (art_dt.strftime("%Y-%m-%d"), co, cn, ev_tit.lower())
                        if k not in seen:
                            seen.add(k)
                            risultati.append({
                                "data": art_dt.strftime("%Y-%m-%d"), "ora": co,
                                "sport": "Scherma", "competizione": comp_f, "evento": ev_tit,
                                "paese": p_ev, "canale": cn, "link": cl, "tipo": ct,
                                "_live": True, "_raw": ln,
                            })
            if not found_any and has_fencing_tv:
                ev_tit = f"{weapon}{f' - {place}' if place else ''}"
                k = (art_dt.strftime("%Y-%m-%d"), "03:00", "Fencing TV", ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    risultati.append({
                        "data": art_dt.strftime("%Y-%m-%d"), "ora": "03:00",
                        "sport": "Scherma", "competizione": comp_f, "evento": ev_tit,
                        "paese": "Europa", "canale": "Fencing TV", "link": "https://fencingtv.com/", "tipo": "free",
                        "_live": True, "_raw": tit,
                    })
        except Exception:
            pass

    # Fallback diretto calendario FIE (fencingtv.com / fie.org) per Coppa del Mondo / Grand Prix in corso
    try:
        r_fie = http_get("https://fie.org/competitions", timeout=14, impersonate=True)
        if r_fie.status_code == 200:
            txt_fie = BeautifulSoup(r_fie.text, "html.parser").get_text("\n")
            mesi_en = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
            for ln in [re.sub(r"\s+", " ", x).strip() for x in txt_fie.splitlines() if x.strip()]:
                low = ln.lower()
                if not re.search(r"\b(?:world\s+cup|grand\s+prix|championships)\b", low) or "veteran" in low or "cadet" in low or "junior" in low:
                    continue
                md = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2}),\s+(202\d)\b", low)
                if not md:
                    continue
                try:
                    d_ev = datetime(int(md.group(3)), mesi_en[md.group(1)], int(md.group(2)), tzinfo=ROME_TZ).date()
                except Exception:
                    continue
                if not (MIN_DT.date() <= d_ev <= MAX_DT.date()):
                    continue
                weapon = "Fioretto" if "foil" in low else ("Spada" if "epee" in low or "épée" in low else ("Sciabola" if "sabre" in low else "Scherma"))
                gen = "Donne" if "women" in low else ("Uomini" if "men" in low else "")
                comp_f = "Grand Prix" if "grand prix" in low else "Coppa del Mondo"
                ev_tit = " ".join(p for p in (weapon, gen) if p)
                ora_def = "03:00" if re.search(r"shanghai|tokyo|seoul|busan|wuxi|beijing|hong kong", low) else "10:00"
                k = (d_ev.strftime("%Y-%m-%d"), ora_def, "Fencing TV", ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    risultati.append({
                        "data": d_ev.strftime("%Y-%m-%d"), "ora": ora_def,
                        "sport": "Scherma", "competizione": comp_f, "evento": ev_tit,
                        "paese": "Europa", "canale": "Fencing TV", "link": "https://fencingtv.com/",
                        "tipo": "free", "_live": True, "_raw": ln,
                    })
    except Exception:
        pass
    print(f"✅ Federscherma (Fencing TV): {len(risultati)} eventi")
    return risultati


def scarica_federugby_serie_a_elite():
    risultati, rugby_fx, seen = [], [], set()
    print("🏉 Controllo Federugby (Soladria Serie A Élite Maschile)...")
    art_urls = []
    try:
        for hub in ("https://www.federugby.it/category/serie-a-elite-maschile/", "https://www.federugby.it/feed/"):
            r = http_get(hub, timeout=16, impersonate=True)
            if r.status_code != 200:
                continue
            if "<item>" in r.text:
                for it in ET.fromstring(r.content).findall("./channel/item")[:15]:
                    tit = html_lib.unescape(it.findtext("title") or "")
                    lnk = (it.findtext("link") or "").strip()
                    if any(k in tit.lower() for k in ("palinsesto tv", "serie a elite maschile", "serie a élite maschile")) and lnk and lnk not in art_urls:
                        art_urls.append(lnk)
            else:
                for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
                    h = urljoin("https://www.federugby.it/", a["href"])
                    txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
                    if ("palinsesto-tv" in h.lower() or "palinsesto tv" in txt) and h not in art_urls:
                        art_urls.append(h)
    except Exception as e:
        print(f"⚠️ Errore Federugby index: {e}")

    if "https://www.federugby.it/il-palinsesto-tv-del-fine-settimana/" not in art_urls:
        art_urls.insert(0, "https://www.federugby.it/il-palinsesto-tv-del-fine-settimana/")

    for u in art_urls[:3]:
        try:
            rp = http_get(u, timeout=16, impersonate=True)
            if rp.status_code != 200:
                continue
            lines = _extract_html_lines(rp.text)
            cur_dt, active_maschile, active_chans = None, False, []
            for ln in lines:
                low = ln.lower()
                m_d = re.search(r"\b(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(202\d))?\s*(?:ore|alle)\s*(\d{1,2})[.:](\d{2})\b", low)
                if m_d:
                    dt_d = _parse_italian_article_date(ln, NOW)
                    cur_dt = dt_d.replace(hour=int(m_d.group(4)), minute=int(m_d.group(5)), second=0, microsecond=0)
                    active_maschile, active_chans = False, []
                    continue
                if "serie a elite" in low or "serie a élite" in low:
                    if "femminile" in low:
                        active_maschile = False
                        active_chans = []
                        continue
                    active_maschile = True
                    active_chans = []
                    if "rai" in low and "sport" in low:
                        active_chans.append(("Rai Sport", "https://www.raiplay.it/dirette/raisport", "free"))
                    if "rugby channel" in low:
                        active_chans.append(("The Rugby Channel", "https://www.therugbychannel.it/", "pay"))
                    if not active_chans:
                        active_chans.append(("The Rugby Channel", "https://www.therugbychannel.it/", "pay"))
                    continue
                if any(k in low for k in ("urc", "united rugby", "champions cup", "challenge cup", "sei nazioni", "top 14")):
                    active_maschile, active_chans = False, []
                    continue
                if active_maschile and cur_dt and (MIN_DT <= cur_dt <= MAX_DT):
                    m_vs = re.match(r"^(.{3,40}?)\s+(?:v|vs\.?|[-–—])\s+(.{3,40}?)\.?$", ln, re.I)
                    if m_vs and len(ln) < 85:
                        t1_it = traduci_squadra_it(m_vs.group(1).strip())
                        t2_it = traduci_squadra_it(m_vs.group(2).strip())
                        ev_tit = f"{t1_it} - {t2_it}"
                        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
                        rugby_fx.append({"dt": cur_dt, "sport": "Rugby", "comp": "Serie A Élite", "t1": t1_it, "t2": t2_it, "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
                        for cname, clink, ctipo in active_chans:
                            k = (cur_dt.strftime("%Y-%m-%d"), cur_dt.strftime("%H:%M"), cname, ev_tit.lower())
                            if k not in seen:
                                seen.add(k)
                                risultati.append({
                                    "data": cur_dt.strftime("%Y-%m-%d"), "ora": cur_dt.strftime("%H:%M"),
                                    "sport": "Rugby", "competizione": "Serie A Élite", "evento": ev_tit,
                                    "paese": "Italia", "canale": cname, "link": clink, "tipo": ctipo,
                                    "_live": True, "_raw": f"Serie A Élite {ev_tit}",
                                })
        except Exception:
            pass
    print(f"✅ Federugby Serie A Élite Maschile: {len(risultati)} eventi")
    return risultati, rugby_fx


def scarica_guide_italiane(real_fixtures=None):
    eventi, tv8_differite, tv8_dirette, it_dates = [], [], [], set()
    print("🇮🇹 Scarico guide sportive italiane (OA Sport + DataSport + LBA TV + PallamanoTV + Eurovision + Federscherma + Federugby + DigitalNews + RaiPlay + QuestaSeraTV + SuperTennis)...")

    CH_HINT_RE = r"(?:diretta|differita|in\s+diretta|in\s+streaming|gratis|youtube|tv8|rai|sky|now|dazn|cielo|nove|dmax|supertennis|sportitalia|eurosport|discovery|prime|disney|hbo|eurovision|fifa|icc|issf|skating|como\s*tv|lba\s*tv|lbatv|pallamanotv|pallamano\s*tv|vivo\s*azzurro|flima|san\s*marino|fencing|destination\s*calcio|olympics\.com|lab\s*channel|fin\s*tv|sportface|fil\s*luge|ibsf|fis\s*tv|the\s+rugby\s+channel)"

    def parse_article_lines(art_dt, lines, is_daily_schedule, sport_hint="", is_news_guide=False, track_date=False):
        added_count = 0
        base_date_str = art_dt.strftime("%Y-%m-%d")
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
            elif re.search(r"\bore\s+(\d{1,2})[.:](\d{2})", line.lower()) and re.search(r"diretta|youtube|rai\s*play|sky\s*sport|dazn|disney|prime\s+video|hbo|icc|issf|skating|como\s*tv|lba\s*tv|lbatv|pallamanotv|fencing|supertennis|lab\s*channel|discovery|fil\s*luge|ibsf", line.lower()):
                m_ds = (
                    re.search(r"^(.*?)\bore\s+(\d{1,2})[.:](\d{2})\s*(?:\((?:nella\s+)?notte[^)]*\))?\s*[–—:-]?\s*(.+?)[.;]\s*((?:diretta|in\s+diretta|streaming|tv|youtube|rai|sky|dazn|disney|prime|hbo|discovery|icc|issf|skating|como|lba|pallamano|fencing|supertennis|lab|fil\s*luge|ibsf).+)$", line, re.I)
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
                paese_ev = _it_paese_for_channel(ch_name)
                if is_channel_blocked(ch_name, paese_ev):
                    continue
                eventi.append({
                    "data": date_str, "ora": ora_ch, "sport": sport, "competizione": comp, "evento": ev_clean,
                    "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo,
                    "_live": True, "_raw": ev_full,
                })
                added_count += 1
        if track_date and added_count >= 5:
            it_dates.add(base_date_str)
        return added_count

    seen_oa_urls, oa_count = set(), 0
    for rss_url in (
        "https://www.oasport.it/tag/sport-in-tv-oggi/feed/",
        "https://www.oasport.it/tag/sport-in-tv/feed/",
        "https://www.oasport.it/category/sport-in-tv/feed/",
        "https://www.oasport.it/feed/",
    ):
        try:
            r_rss = http_get(rss_url, timeout=18, impersonate=True)
            if r_rss.status_code != 200 or "<item>" not in r_rss.text:
                continue
            ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
            for it in ET.fromstring(r_rss.content).findall("./channel/item")[:25]:
                link_it = (it.findtext("link") or "").strip()
                if link_it in seen_oa_urls:
                    continue
                tit = html_lib.unescape(it.findtext("title") or "")
                low_t = tit.lower()
                if re.search(r"\b(?:pagelle|risultati|classifica|cronaca|moviola|highlights|infortunio|calciomercato)\b", low_t) and "sport in tv" not in low_t and "sport invernali" not in low_t:
                    continue
                if not re.search(r"sport in tv|sport invernali oggi|oggi|domani|dove vedere|in tv|orari|programma|youtube|raiplay|sky sport|disney\+|dazn|prime video|icc|issf|skating|snooker|speed skating|short track|bob|skeleton|combinata|sci\s*alpino|sci\s*di\s*fondo|biathlon|salto\s*con\s*gli\s*sci|formula 1|\bf1\b|como tv|lba\s*tv|pallamanotv|fencing|scherma|eurocup|eurolega|supertennis|next gen|serie b|ski\s*cross|freestyle|pallanuoto|diretta gol|slittino|snowboard", low_t):
                    continue
                art_dt = _parse_italian_article_date(tit, NOW)
                if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                    body = it.findtext("c:encoded", namespaces=ns) or ""
                    if not body or len(body) < 350:
                        rp_oa = http_get(link_it, timeout=16, impersonate=True)
                        if rp_oa.status_code == 200:
                            body = rp_oa.text
                    if not body or len(body) < 180:
                        continue
                    is_full_day = "sport in tv" in low_t or "sport-in-tv" in link_it.lower() or "sport invernali" in low_t
                    cnt_rss = parse_article_lines(art_dt, _extract_html_lines(body), True, sport_hint=_hint_sport_from_title(tit), is_news_guide=not is_full_day, track_date=is_full_day)
                    if cnt_rss > 0:
                        seen_oa_urls.add(link_it)
                        oa_count += cnt_rss
        except Exception as e:
            print(f"⚠️ Errore RSS IT {rss_url}: {e}")

    for tag_url in ("https://www.oasport.it/tag/sport-in-tv-oggi/", "https://www.oasport.it/tag/sport-in-tv/", "https://www.oasport.it/category/sport-in-tv/", "https://www.oasport.it/"):
        try:
            r_t = http_get(tag_url, timeout=18, impersonate=True)
            if r_t.status_code != 200:
                continue
            art_links, seen_l = [], set()
            for a in BeautifulSoup(r_t.text, "html.parser").find_all("a", href=True):
                h = urljoin(tag_url, a["href"]).split("#")[0]
                low_h, txt_l = h.lower(), (a.get_text(" ", strip=True) or "").lower()
                if h in seen_l or h in seen_oa_urls or "oasport.it" not in low_h or any(x in low_h for x in ("/category/", "/tag/", "/feed")):
                    continue
                if re.search(r"/202\d/", low_h) and any(k in f"{low_h} {txt_l}" for k in ("sport-in-tv", "dove-vedere", "in-tv", "orari", "tv8", "volley", "basket", "tiro", "disney", "youtube", "icc", "issf", "skating", "pallamano", "bob", "skeleton", "combinata", "biathlon", "sci-alpino", "sci-di-fondo", "snooker", "speed-skating", "formula-1", "under-17", "fencing", "scherma", "eurocup", "eurolega", "supertennis", "next-gen", "serie-b", "ski-cross", "skicross", "freestyle", "pallanuoto", "diretta-gol", "sport-invernali", "slittino", "snowboard")):
                    seen_l.add(h)
                    art_links.append(h)
            for u in art_links[:14]:
                seen_oa_urls.add(u)
                rp = http_get(u, timeout=16, impersonate=True)
                if rp.status_code != 200:
                    continue
                sp = BeautifulSoup(rp.text, "html.parser")
                tit = sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else ""
                art_dt = _parse_italian_article_date(tit, NOW)
                if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                    is_full_day = "sport in tv" in tit.lower() or "sport-in-tv" in u.lower() or "sport invernali" in tit.lower()
                    oa_count += parse_article_lines(art_dt, _extract_html_lines(rp.text), True, sport_hint=_hint_sport_from_title(tit), is_news_guide=not is_full_day, track_date=is_full_day)
        except Exception as e:
            print(f"⚠️ Errore Tag OA Sport {tag_url}: {e}")
    print(f"✅ OA Sport IT: {oa_count} eventi")

    ds_count, ds_urls, seen_ds = 0, [], set()
    for ds_hub in ("https://www.datasport.it/sport-in-tv/", "https://www.datasport.it/"):
        try:
            r_ds = http_get(ds_hub, timeout=18, impersonate=True)
            if r_ds.status_code != 200:
                continue
            for a in BeautifulSoup(r_ds.text, "html.parser").find_all("a", href=True):
                h = urljoin(ds_hub, a["href"]).split("#")[0]
                low_h, txt_l = h.lower(), (a.get_text(" ", strip=True) or "").lower()
                if h in seen_ds or "datasport.it" not in low_h or any(x in low_h for x in ("/feed", "/tag/", "/author/")):
                    continue
                if any(k in low_h or k in txt_l for k in ("sport-in-tv", "orari-di-tutti-gli-eventi", "programmi-sportivi", "diretta-tv", "dove-vedere")):
                    if low_h.endswith(".html") or "sport-in-tv" in low_h:
                        seen_ds.add(h)
                        ds_urls.append(h)
        except Exception as e:
            print(f"⚠️ Errore DataSport index: {e}")

    for u_ds in ds_urls[:6]:
        try:
            rp = http_get(u_ds, timeout=16, impersonate=True)
            if rp.status_code != 200:
                continue
            sp = BeautifulSoup(rp.text, "html.parser")
            h1 = sp.find("h1")
            tit_ds = h1.get_text(" ", strip=True) if h1 else u_ds
            art_dt_ds = _parse_italian_article_date(tit_ds, NOW)
            if not (MIN_DT.date() <= art_dt_ds.date() <= MAX_DT.date()):
                continue
            ds_lines = _extract_html_lines(rp.text)
            ds_evs, ds_tv8_d, ds_tv8_l = _parse_datasport_article(art_dt_ds, ds_lines)
            if ds_evs:
                eventi.extend(ds_evs)
                tv8_differite.extend(ds_tv8_d)
                tv8_dirette.extend(ds_tv8_l)
                ds_count += len(ds_evs)
                it_dates.add(art_dt_ds.strftime("%Y-%m-%d"))
            else:
                ds_count += parse_article_lines(art_dt_ds, ds_lines, True, track_date=True)
        except Exception:
            pass
    print(f"✅ DataSport IT: {ds_count} eventi")

    try:
        r_ss = http_get("https://simonesalvador.it/sport-in-tv-oggi", timeout=14, impersonate=True)
        if r_ss.status_code == 200:
            ss_before = len(eventi)
            sp_ss = BeautifulSoup(r_ss.text, "html.parser")
            tit_ss = sp_ss.find("h1").get_text(" ", strip=True) if sp_ss.find("h1") else ""
            art_dt_ss = _parse_italian_article_date(tit_ss, NOW)
            parse_article_lines(art_dt_ss, _extract_html_lines(r_ss.text), True, is_news_guide=False, track_date=True)
            print(f"✅ SimoneSalvador IT: +{len(eventi) - ss_before} eventi")
    except Exception:
        pass

    try:
        dn_gratis, dn_other, seen_dn = [], [], set()
        for dn_hub in ("https://www.digital-news.it/news/dazn", "https://www.digital-news.it/tag/dazn/"):
            r_dn = http_get(dn_hub, timeout=16)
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
        for u_dn, is_free_dn in [(u, True) for u in dn_gratis[:5]] + [(u, False) for u in dn_other[:6]]:
            rp = http_get(u_dn, timeout=15)
            if rp.status_code != 200:
                continue
            tbl_evs = _parse_dazn_digitalnews_table(rp.text, is_free_feed=is_free_dn)
            if tbl_evs:
                eventi.extend(tbl_evs)
            else:
                sp_dn = BeautifulSoup(rp.text, "html.parser")
                art_dt_dn = _parse_italian_article_date(sp_dn.find("h1").get_text(" ", strip=True) if sp_dn.find("h1") else "", NOW)
                if MIN_DT.date() - timedelta(days=2) <= art_dt_dn.date() <= MAX_DT.date():
                    parse_article_lines(art_dt_dn, _extract_html_lines(rp.text), True, is_news_guide=not is_free_dn, track_date=False)
        print(f"✅ Digital-News (DAZN Free + Multisport IT): +{len(eventi) - dn_before} eventi")
    except Exception as e:
        print(f"⚠️ Errore Digital-News: {e}")

    eventi.extend(scarica_federscherma())
    eventi.extend(scarica_lba_tv_free(real_fixtures))
    eventi.extend(scarica_pallamanotv(real_fixtures))
    eventi.extend(scarica_eurovisionsport())
    rugby_evs, rugby_fx = scarica_federugby_serie_a_elite()
    eventi.extend(rugby_evs)
    if real_fixtures is not None and rugby_fx:
        real_fixtures.extend(rugby_fx)
    eventi.extend(_scarica_raiplay_palinsesto_json())
    eventi.extend(_scarica_questaseratv_it())
    eventi.extend(_scarica_supertennis_palinsesto(real_fixtures))
    print(f"✅ Guide Italiane: {len(eventi)} eventi IT totali, {len(tv8_differite)} differite TV8")
    return eventi, tv8_differite, tv8_dirette, it_dates


def scarica_raiplay_sport():
    risultati = []
    try:
        r_dir = http_get("https://www.raiplay.it/dirette.json", timeout=15, impersonate=True)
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
        elif r_dir.status_code != 200:
            print(f"⚠️ RaiPlay dirette.json HTTP {r_dir.status_code}")
    except Exception as e:
        print(f"⚠️ Errore RaiPlay dirette.json: {e}")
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
                print(f"⚠️ DigiSport RO {url} HTTP {r.status_code}")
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
                if is_epg_ch and re.search(REPLAY_REGEX, low):
                    continue
                sport = classifica_sport(titolo, titolo, True, paese="Romania", canale=ch_name)
                if not sport:
                    continue
                if is_epg_ch and sport == "Pattinaggio" and not has_live:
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
            else:
                print(f"⚠️ {ch_name} API HTTP {r.status_code}")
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
    print("🇵🇹 Controllo RTP Play (EPG JSON ufficiale + Direto + RTP Desporto)...")
    now_pt = NOW.astimezone(LISBON_TZ)

    for ch_id, ch_name, ch_link in (
        (1, "RTP 1", "https://www.rtp.pt/play/direto/rtp1"),
        (8, "RTP 2", "https://www.rtp.pt/play/direto/rtp2"),
        (3, "RTP 3", "https://www.rtp.pt/play/direto/rtp3"),
    ):
        for off in (0, 1, 2):
            d_pt = (now_pt + timedelta(days=off)).date()
            epg_api = f"https://www.rtp.pt/EPG/json/rtp-channels-page/list-grid/tv/{ch_id}/{d_pt.strftime('%d-%m-%Y')}/lis"
            try:
                r = http_get(epg_api, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept": "application/json"}, timeout=12, impersonate=True)
                if r.status_code != 200 or not r.text.strip().startswith("{"):
                    continue
                data = r.json()
                prog_root = data.get("result") or data
                slots = []
                if isinstance(prog_root, dict):
                    for part in prog_root.values():
                        if isinstance(part, list):
                            slots.extend(part)
                elif isinstance(prog_root, list):
                    slots = prog_root
                for item in slots:
                    if not isinstance(item, dict):
                        continue
                    tit = (item.get("name") or item.get("title") or "").strip()
                    desc = (item.get("description") or "").strip()
                    date_s = (item.get("date") or "").strip()
                    if not tit or not date_s:
                        continue
                    m_dt = re.search(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})", date_s)
                    if not m_dt:
                        continue
                    dt_it = datetime(int(m_dt.group(1)), int(m_dt.group(2)), int(m_dt.group(3)), int(m_dt.group(4)), int(m_dt.group(5)), tzinfo=LISBON_TZ).astimezone(ROME_TZ)
                    if not (MIN_DT <= dt_it <= MAX_DT):
                        continue
                    full_t = f"{tit} {desc}".strip()
                    low_t = full_t.lower()
                    if re.search(REPLAY_REGEX, low_t) and not re.search(LIVE_WORDS_REGEX, low_t):
                        continue
                    has_live = bool(re.search(LIVE_WORDS_REGEX, low_t))
                    if not has_live and (dt_it.hour < 9 or dt_it.hour >= 23):
                        continue
                    sport = classifica_sport(tit, full_t, False, paese="Portogallo", canale=ch_name)
                    if not sport or sport == "Match Sconosciuto":
                        continue
                    comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Portogallo", dt=dt_it)
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ch_name, ev_clean.lower())
                    if k not in seen_rtp:
                        seen_rtp.add(k)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Portogallo", "canale": ch_name, "link": ch_link,
                            "tipo": "free", "_live": has_live or extract_team_pair_py(tit) is not None, "_raw": full_t,
                        })
            except Exception:
                pass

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
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), "RTP Play", ev_clean.lower())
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

    for idx in range(1, 6):
        url = f"https://www.rtp.pt/play/direto/rtpdesporto{idx}"
        try:
            r = http_get(url, timeout=16, impersonate=True)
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
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), "RTP Play", ev_clean.lower())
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
    print("🇪🇸 Controllo RTVE Play / Teledeporte (API JSON ufficiale + HTML fallback)...")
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
        sport = classifica_sport(tit, raw_tit, ch_name in ("Teledeporte", "RTVE Play"), paese="Spagna", canale=ch_name)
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

    for api_u in (
        "https://api.rtve.es/api/medios/10/directos/todos/ahora.json",
        "https://api.rtve.es/api/medios/10/directos/todos/proximos.json",
        "https://www.rtve.es/api/medios/10/directos/todos/ahora.json",
        "https://www.rtve.es/api/medios/10/directos/todos/proximos.json",
    ):
        try:
            r_api = http_get(api_u, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept": "application/json"}, timeout=14, impersonate=True)
            if r_api.status_code != 200 or not r_api.text.strip().startswith("{"):
                continue
            items_js = (r_api.json().get("page") or {}).get("items") or r_api.json().get("items") or []
            for it in items_js:
                if not isinstance(it, dict):
                    continue
                tit = (it.get("title") or it.get("longTitle") or it.get("shortTitle") or "").strip()
                desc = (it.get("description") or "").strip()
                url_it = (it.get("htmlUrl") or "").strip() or "https://www.rtve.es/play/teledeporte/"
                ch_raw = json.dumps(it.get("channel") or it.get("medio") or "", ensure_ascii=False).lower()
                if not tit:
                    continue
                if "la-1" in url_it or '"la 1"' in ch_raw:
                    ch_n = "La 1"
                elif "la-2" in url_it or '"la 2"' in ch_raw:
                    ch_n = "La 2"
                elif "teledeporte" in f"{ch_raw} {url_it} {tit.lower()}" and not re.search(r"\btdp\s*[234]|rtve\s*play\b", f"{ch_raw} {tit.lower()}"):
                    ch_n = "Teledeporte"
                else:
                    ch_n = "RTVE Play"
                dt_raw = it.get("dateOfEmission") or it.get("startDate") or it.get("publicationDate") or ""
                dt_ev = NOW
                if dt_raw:
                    m_iso = re.search(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})", str(dt_raw))
                    m_esd = re.search(r"(\d{2})-(\d{2})-(\d{4})\s+(\d{2}):(\d{2})", str(dt_raw))
                    try:
                        if m_iso:
                            if "Z" in str(dt_raw) or "+00" in str(dt_raw):
                                dt_ev = datetime.fromisoformat(str(dt_raw).replace("Z", "+00:00")).astimezone(ROME_TZ)
                            else:
                                dt_ev = datetime(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)), int(m_iso.group(4)), int(m_iso.group(5)), tzinfo=ROME_TZ)
                        elif m_esd:
                            dt_ev = datetime(int(m_esd.group(3)), int(m_esd.group(2)), int(m_esd.group(1)), int(m_esd.group(4)), int(m_esd.group(5)), tzinfo=ROME_TZ)
                    except Exception:
                        pass
                add_rtve(dt_ev, ch_n, url_it, f"{tit} {desc}".strip())
        except Exception:
            pass

    if not risultati:
        for url in ("https://www.rtve.es/play/teledeporte/", "https://www.rtve.es/play/videos/directo/teledeporte/"):
            try:
                r = http_get(url, timeout=16, impersonate=True)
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
                    if len(re.findall(r"\b(?:hoy|mañana|manana|en\s+directo)\b", low)) > 1 or txt in seen_nodes:
                        continue
                    seen_nodes.add(txt)
                    if not re.search(r"\b(?:teledeporte|tdp|rtve|en\s+directo|reproduciendo|baloncesto|f[úu]tbol|futbol|balonmano|tenis|ciclismo|voleibol|atletismo|nataci[óo]n|waterpolo|esgrima|rugby|esqu[íi]|biatl[óo]n|snowboard|patinaje)\b", low):
                        continue
                    a_tag = el if el.name == "a" else el.find("a", href=True)
                    href = urljoin("https://www.rtve.es/", a_tag["href"]) if a_tag and a_tag.get("href") and "/play/" in a_tag["href"] else ""
                    is_extra_tdp = bool(re.search(r"\btdp\s*(?:play|[234])\b|rtve\s*(?:play|en\s+directo)", low))
                    ch_name = "RTVE Play" if is_extra_tdp else ("Teledeporte" if (re.search(r"\b(?:teledeporte|tdp)\b", low) or "teledeporte" in href.lower()) else "RTVE Play")
                    ch_link = href or "https://www.rtve.es/play/videos/directo/teledeporte/"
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

    for url in ("https://sport.ceskatelevize.cz/", "https://www.ceskatelevize.cz/ivysilani/zive/"):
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
        r = http_get("https://sporteurope.tv/livestreams", timeout=16, impersonate=True)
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
    print("🇬🇷 Controllo ERT / ERTFlix Grecia (ert.gr/tv/program + ertflix)...")
    cur_date_gr = NOW.astimezone(ATHENS_TZ).date()

    def parse_gr_schedule_lines(lines, fixed_ch=""):
        cur_ch = fixed_ch
        prev_hh, rollover = None, 0
        for i, ln in enumerate(lines):
            low = ln.lower()
            if not fixed_ch and len(ln) < 35:
                if re.search(r"\b(?:ert\s*1|ερτ\s*1|ert1)\b", low):
                    cur_ch = "ERT 1"; prev_hh, rollover = None, 0; continue
                if re.search(r"\b(?:ert\s*2|ερτ\s*2|ert2|ερτ\s*2\s*σπορ)\b", low):
                    cur_ch = "ERT 2"; prev_hh, rollover = None, 0; continue
                if re.search(r"\b(?:ert\s*3|ερτ\s*3|ert3)\b", low):
                    cur_ch = "ERT 3"; prev_hh, rollover = None, 0; continue
                if re.search(r"\b(?:ert\s*sports?\s*2|ερτ\s*σπορ\s*2)\b", low):
                    cur_ch = "ERT Sports 2"; prev_hh, rollover = None, 0; continue
                if re.search(r"\b(?:ert\s*sports?\s*3|ερτ\s*σπορ\s*3)\b", low):
                    cur_ch = "ERT Sports 3"; prev_hh, rollover = None, 0; continue
                if re.search(r"\b(?:ert\s*sports?(?:\s*1)?|ερτ\s*σπορ)\b", low):
                    cur_ch = "ERT Sports 1"; prev_hh, rollover = None, 0; continue
            if not cur_ch:
                continue
            mt = re.match(r"^(\d{1,2}):(\d{2})(?:\s*[-–]\s*\d{1,2}:\d{2})?\s*(.*)$", ln)
            if not mt:
                continue
            hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
            if not tit and i + 1 < len(lines):
                tit = lines[i + 1].strip()
            if len(tit) < 4:
                continue
            if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                rollover += 1
            prev_hh = hh
            has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower()))
            if re.search(REPLAY_REGEX, tit.lower()) and not has_live:
                continue
            if not has_live and (hh < 9 or hh >= 23):
                continue
            sport = classifica_sport(tit, tit, cur_ch.startswith("ERT Sports"), paese="Grecia", canale=cur_ch)
            if not sport or sport == "Match Sconosciuto":
                continue
            try:
                d_real = cur_date_gr + timedelta(days=rollover)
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
                        "tipo": "free", "_live": has_live or cur_ch.startswith("ERT Sports") or cur_ch == "ERT 2", "_raw": tit,
                    })

    ch_pages = []
    try:
        r_idx = http_get("https://www.ert.gr/tv/program/", timeout=18, impersonate=True)
        if r_idx.status_code == 200:
            sp_idx = BeautifulSoup(r_idx.text, "html.parser")
            parse_gr_schedule_lines([re.sub(r"\s+", " ", x).strip() for x in sp_idx.get_text("\n").splitlines() if x.strip()])
            for a in sp_idx.find_all("a", href=True):
                h = urljoin("https://www.ert.gr/", a["href"])
                lh = h.lower()
                if "/tv/program/" in lh and lh.rstrip("/") != "https://www.ert.gr/tv/program":
                    ch_f = "ERT 2" if "ert2" in lh else ("ERT 3" if "ert3" in lh else ("ERT 1" if "ert1" in lh else ("ERT Sports 1" if "sport" in lh else "")))
                    if ch_f and (h, ch_f) not in ch_pages:
                        ch_pages.append((h, ch_f))
    except Exception as e:
        print(f"⚠️ Errore ert.gr/tv/program: {e}")

    for fallback_u, fallback_ch in (
        ("https://www.ert.gr/tv/program/ert2/", "ERT 2"),
        ("https://www.ert.gr/tv/program/ert1/", "ERT 1"),
        ("https://www.ert.gr/tv/program/ert3/", "ERT 3"),
        ("https://www.ert.gr/tv/program/ert-sports/", "ERT Sports 1"),
        ("https://www.ertflix.gr/en/epg/now-on-tv", ""),
    ):
        if (fallback_u, fallback_ch) not in ch_pages:
            ch_pages.append((fallback_u, fallback_ch))

    for u, ch_f in ch_pages[:8]:
        try:
            r = http_get(u, timeout=15, impersonate=True)
            if r.status_code == 200:
                lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
                parse_gr_schedule_lines(lines, fixed_ch=ch_f)
        except Exception:
            pass
    print(f"✅ ERTFlix / ERT Grecia: {len(risultati)} eventi")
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

    wtm_headers = {**HEADERS, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-GB,en;q=0.9", "Referer": "https://www.wheresthematch.com/"}
    for day_off in (0, 1, 2):
        target_uk = (NOW.astimezone(LONDON_TZ) + timedelta(days=day_off)).date()
        try:
            r = http_get(f"https://www.wheresthematch.com/live-sport-on-tv/?showdatestart={target_uk.strftime('%Y%m%d')}", headers=wtm_headers, timeout=12)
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
            if "reset" in str(e).lower() or "aborted" in str(e).lower() or "403" in str(e):
                break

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
        except Exception as e:
            print(f"⚠️ Errore Arena Sport {paese}: {e}")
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
    wiki_urls.extend([
        (f"https://en.wikipedia.org/wiki/{seas_str}_EHF_Champions_League", "Champions League Maschile"),
        (f"https://en.wikipedia.org/wiki/{seas_str}_Women%27s_EHF_Champions_League", "Champions League Femminile"),
    ])
    for w_url, w_comp in wiki_urls:
        try:
            rw = http_get(w_url, headers=WIKI_HEADERS, timeout=14, impersonate=False)
            if rw.status_code != 200:
                continue
            spw = BeautifulSoup(rw.text, "html.parser")
            for box in spw.find_all(["div", "tr", "table"], class_=re.compile(r"vevent|footballbox")):
                txt_b = re.sub(r"\s+", " ", box.get_text(" ", strip=True))
                md = re.search(r"\b(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december)(?:\s+(202\d))?\b", txt_b.lower())
                mt = re.search(r"\b(\d{1,2}):(\d{2})\b", txt_b)
                if not md or not mt:
                    continue
                m_num = mesi_en[md.group(2)]
                yr = int(md.group(3)) if md.group(3) else (NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0))
                try:
                    dt_w = datetime(yr, m_num, int(md.group(1)), int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                except Exception:
                    continue
                if not (start_ref <= dt_w <= MAX_DT):
                    continue
                team_links = []
                for a in box.find_all("a", href=True):
                    href_a = a["href"].lower()
                    t_txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                    if any(k in href_a for k in ("national_", "handball_team", "_hc", "handball", "sportverein", "balonmano", "h%c3%a5ndbold")) and 2 <= len(t_txt) <= 35 and not re.search(r"men'?s|women'?s|championship|report|european|ehf", t_txt, re.I):
                        if t_txt not in team_links:
                            team_links.append(t_txt)
                if len(team_links) >= 2:
                    add_hb(dt_w, w_comp, team_links[0], team_links[1])
            # Parser testuale fallback per righe tipo "12 December 2026" -> "15:00 Montenegro v Spain" / "Montenegro 28–24 Spain"
            w_lines = [re.sub(r"\s+", " ", x).strip() for x in spw.get_text("\n").splitlines() if x.strip()]
            cur_wd = NOW.date()
            for i, ln in enumerate(w_lines):
                md_l = re.search(r"\b(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december)(?:\s+(202\d))?\b", ln.lower())
                if md_l and len(ln) < 35:
                    m_num = mesi_en[md_l.group(2)]
                    yr = int(md_l.group(3)) if md_l.group(3) else (NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0))
                    try:
                        cur_wd = datetime(yr, m_num, int(md_l.group(1))).date()
                    except Exception:
                        pass
                mt_l = re.match(r"^(\d{1,2}):(\d{2})(?:\s*(?:CET|CEST|EET))?$", ln, re.I)
                if mt_l and i + 2 < len(w_lines):
                    hh, mm = int(mt_l.group(1)), int(mt_l.group(2))
                    blk = " ".join(w_lines[i + 1:min(len(w_lines), i + 5)])
                    m_pair = re.search(r"^([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,30}?)\s+(?:v\.?|vs\.?|\d{1,2}\s*[–-]\s*\d{1,2})\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ\s'-]{2,30}?)(?:\s+[A-Z]|$)", blk)
                    if m_pair:
                        try:
                            dt_l = datetime(cur_wd.year, cur_wd.month, cur_wd.day, hh, mm, tzinfo=ROME_TZ)
                            add_hb(dt_l, w_comp, m_pair.group(1), m_pair.group(2))
                        except Exception:
                            pass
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
        c_low, b_low, out_ch = c_name.strip().lower(), bc_str.lower(), []
        if "italy" in c_low:
            sky_map = [("Sky Sport Basket", r"basket"), ("Sky Sport Max", r"\bmax\b"), ("Sky Sport Mix", r"\bmix\b"), ("Sky Sport Uno", r"uno|1\b"), ("Sky Sport Arena", r"arena")]
            matched_sky = [nm for nm, pat in sky_map if re.search(pat, b_low)] or (["Sky Sport Basket"] if "sky" in b_low else [])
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
        elif "greece" in c_low:
            for i in range(1, 10):
                if re.search(rf"(?:magenta|cosmote)\s*sports?\s*{i}\b", b_low):
                    out_ch.append(("Grecia", f"Magenta Sport {i}", "https://www.magentatv.gr/", "pay"))
        elif "albania" in c_low and "rtsh" in b_low:
            out_ch.append(("Albania", "RTSH Sport", "https://tvsh.rtsh.al/", "free"))
        elif "azerbaijan" in c_low and "idman" in b_low:
            out_ch.append(("Azerbaigian", "İdman TV", "https://idmantv.az/", "free"))
        elif ("usa" in c_low or "united states" in c_low):
            if "yahoo" in b_low:
                out_ch.append(("USA", "Yahoo Sports Network", "https://www.yahoosports.tv/", "free"))
            if "telemundo" in b_low:
                out_ch.append(("USA", "Telemundo Deportes Ahora", "https://www.youtube.com/@deportes", "free"))
        elif "brazil" in c_low and ("xsports" in b_low or "x sports" in b_low):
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
        elif "hungary" in c_low and "m4" in b_low:
            out_ch.append(("Ungheria", "M4 Sport", "https://mediaklikk.hu/m4-sport/", "free"))
        elif "czech" in c_low and re.search(r"[čc]t\s*sport", b_low):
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
                    cands = [fx for fx in by_el_pair.get(pair, []) if fx["dt"].date() == cur_date] or [fx for fx in by_el_pair.get(pair, []) if abs((fx["dt"].date() - cur_date).days) <= 1]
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


def _is_dazn_tile_free(it):
    if not isinstance(it, dict):
        return False
    for k in ("IsFree", "isFree", "FreeToWatch", "freeToWatch", "IsFreemium", "isFreemium", "Free", "free"):
        if it.get(k) is True:
            return True
    for k in ("AccessLevel", "accessLevel", "Entitlement", "entitlement", "AccessType", "accessType", "OfferType", "offerType", "Tier", "tier"):
        val = str(it.get(k) or "").upper()
        if any(tok in val for tok in ("FREE", "FREEMIUM", "OPEN", "AVOD")):
            return True
    for list_k in ("EntitlementIds", "entitlementIds", "Entitlements", "entitlements", "Packages", "packages", "Offers", "offers", "Labels", "labels", "Badges", "badges", "Tags", "tags"):
        v = it.get(list_k)
        if v is not None:
            s_v = json.dumps(v, ensure_ascii=False).lower()
            if re.search(r'"(?:free|freemium|open|avod|gratis|gratuit|kostenlos|en\s+abierto)"', s_v) or "freemium" in s_v:
                return True
    return False


def scarica_dazn_free_multi(real_fixtures=None):
    risultati, seen = [], set()
    print("⚡ Controllo DAZN Free Multisport (API discovery.indazn.com + FIFA+ + Liga Endesa PT + News)...")
    by_pair_fx = {}
    all_fx = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("comp") != "__EXCLUDED__"]
    for fx in all_fx:
        for pk in fx.get("keys_list", []):
            by_pair_fx.setdefault(pk, []).append(fx)

    def add_dazn_free_raw(dt_ev, sport, comp, ev_tit, paese_lbl, ch_lbl, link_u, raw_t=""):
        if is_channel_blocked(ch_lbl, paese_lbl):
            return
        k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), paese_lbl, ch_lbl, ev_tit.lower())
        if k not in seen:
            seen.add(k)
            risultati.append({
                "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                "sport": sport, "competizione": comp or sport, "evento": ev_tit,
                "paese": paese_lbl, "canale": ch_lbl, "link": link_u,
                "tipo": "free", "_live": True, "_raw": raw_t or f"{comp} {ev_tit}",
            })

    def add_dazn_free(fx, paese_lbl, ch_lbl, link_u):
        add_dazn_free_raw(fx["dt"], fx["sport"], fx.get("comp") or fx["sport"], f"{fx['t1']} - {fx['t2']}", paese_lbl, ch_lbl, link_u)

    # 0) Diritti free permanenti noti:
    #    - Liga Endesa (ACB) è sempre gratis su DAZN Portogallo Free!
    #    - FIFA Intercontinental Cup è gratis su DAZN App Gratis (IT) e DAZN Free (PT) via FIFA+!
    for fx in all_fx:
        if fx.get("sport") == "Basket & NBA" and fx.get("comp") == "Liga Endesa":
            add_dazn_free(fx, "DAZN Free Portogallo", "DAZN Free (PT)", "https://www.dazn.com/pt-PT/home")
        if fx.get("sport") == "Calcio" and fx.get("comp") == "FIFA Intercontinental Cup":
            add_dazn_free(fx, "DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/fifaplus")
            add_dazn_free(fx, "DAZN Free Portogallo", "DAZN Free (PT)", "https://www.dazn.com/pt-PT/home")

    # 1) Test diretto API ufficiale DAZN EPG (discovery.indazn.com) per IT, DE, FR, ES, PT, BE, CA
    d0 = MIN_DT.strftime("%Y-%m-%d")
    d1 = (MIN_DT + timedelta(days=2)).strftime("%Y-%m-%d")
    dazn_api_specs = [
        ("it", "it", "DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home"),
        ("de", "de", "DAZN Free Germania", "DAZN Free (DE)", "https://www.dazn.com/de-DE/home"),
        ("fr", "fr", "DAZN Free Francia", "DAZN Free (FR)", "https://www.dazn.com/fr-FR/home"),
        ("es", "es", "DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.dazn.com/es-ES/home"),
        ("pt", "pt", "DAZN Free Portogallo", "DAZN Free (PT)", "https://www.dazn.com/pt-PT/home"),
        ("be", "fr", "DAZN Free Belgio", "DAZN Free (BE)", "https://www.dazn.com/fr-BE/home"),
        ("ca", "en", "DAZN Free Canada", "DAZN Free (CA)", "https://www.dazn.com/en-CA/home"),
    ]

    def probe_indazn(cc, lang, paese_lbl, ch_lbl, link_u):
        epg_u = f"https://epg.discovery.indazn.com/{cc}/v3/epgWithDatesRange?country={cc}&languageCode={lang}&openBrowse=true&timeZoneOffset=0&startDate={d0}&endDate={d1}"
        hdrs = {**HEADERS, "Accept": "application/json", "Origin": "https://www.dazn.com", "Referer": "https://www.dazn.com/"}
        total_slots, free_cnt = 0, 0
        try:
            r = http_get(epg_u, headers=hdrs, timeout=12, impersonate=True)
            if r.status_code != 200 or not r.text.strip().startswith(("{", "[")):
                return f"{cc.upper()}:HTTP {r.status_code}"
            tiles = []
            def walk(obj):
                if isinstance(obj, dict):
                    if ("Title" in obj or "title" in obj) and ("Start" in obj or "startDate" in obj or "StartDate" in obj or "startTime" in obj):
                        tiles.append(obj)
                    for v in obj.values():
                        walk(v)
                elif isinstance(obj, list):
                    for v in obj:
                        walk(v)
            walk(r.json())
            total_slots = len(tiles)
            for it in tiles:
                if not _is_dazn_tile_free(it):
                    continue
                tit = (it.get("Title") or it.get("title") or "").strip()
                desc = (it.get("Description") or it.get("description") or "").strip()
                dt_s = str(it.get("Start") or it.get("StartDate") or it.get("startDate") or it.get("startTime") or "").strip()
                if not tit or not dt_s:
                    continue
                try:
                    dt_ev = datetime.fromisoformat(dt_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                except Exception:
                    continue
                if not (MIN_DT <= dt_ev <= MAX_DT):
                    continue
                pair = extract_team_pair_py(tit)
                if pair and pair in by_pair_fx:
                    matched = [fx for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_ev).total_seconds()) <= 7200]
                    if matched:
                        add_dazn_free(matched[0], paese_lbl, ch_lbl, link_u)
                        free_cnt += 1
                        continue
                sport = classifica_sport(tit, f"{tit} {desc}", True, paese=paese_lbl, canale=ch_lbl)
                if sport and sport != "Match Sconosciuto":
                    comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, paese_lbl, dt=dt_ev)
                    add_dazn_free_raw(dt_ev, sport, comp, ev_clean, paese_lbl, ch_lbl, link_u, f"{tit} {desc}")
                    free_cnt += 1
            return f"{cc.upper()}:200({total_slots}/{free_cnt}free)"
        except Exception as e:
            return f"{cc.upper()}:ERR({type(e).__name__})"

    ex_api = concurrent.futures.ThreadPoolExecutor(max_workers=5)
    api_futs = [ex_api.submit(probe_indazn, *sp) for sp in dazn_api_specs]
    done_api, _ = concurrent.futures.wait(api_futs, timeout=22)
    api_diag = [f.result() for f in done_api if not f.exception()]
    ex_api.shutdown(wait=False, cancel_futures=True)
    if api_diag:
        print(f"ℹ️ DAZN API check: {', '.join(sorted(api_diag))}")

    # 1b) Controllo diretto pagina gratuita FIFA+ su DAZN (dazn.com/it-IT/fifaplus e explore PT/IT)
    for exp_u, p_lbl, c_lbl, lk_u in (
        ("https://www.dazn.com/it-IT/fifaplus", "DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/fifaplus"),
        ("https://www.dazn.com/pt-PT/welcome", "DAZN Free Portogallo", "DAZN Free (PT)", "https://www.dazn.com/pt-PT/home"),
        ("https://www.dazn.com/it-IT/welcome", "DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home"),
    ):
        try:
            r_w = http_get(exp_u, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=12, impersonate=True)
            if r_w.status_code == 200:
                txt_w = BeautifulSoup(r_w.text, "html.parser").get_text(" ")
                txt_w_norm = norm_team_py(txt_w)
                txt_w_words = {norm_team_py(w) for w in re.findall(r"[A-Za-zÀ-ÿ0-9]{2,}", txt_w)}
                for fx in all_fx:
                    if not fx.get("t1") or not fx.get("t2"):
                        continue
                    k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
                    m1 = (k1 in txt_w_norm) if len(k1) >= 4 else (len(k1) >= 2 and k1 in txt_w_words)
                    m2 = (k2 in txt_w_norm) if len(k2) >= 4 else (len(k2) >= 2 and k2 in txt_w_words)
                    if m1 and m2:
                        add_dazn_free(fx, p_lbl, c_lbl, lk_u)
        except Exception:
            pass

    # 2) Spagna diretta: futbolenlatv + altre discipline free su DAZN ES
    for es_u in ("https://www.futbolenlatv.es/canal/dazn-app-gratis", "https://www.futbolenlatv.es/deporte/baloncesto/canal/dazn"):
        is_explicit_free_page = "app-gratis" in es_u
        try:
            r_es = http_get(es_u, timeout=16, impersonate=True)
            if r_es.status_code != 200:
                continue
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
                    cur_d = NOW.date(); continue
                if "mañana" in ln.lower() and len(ln) < 35:
                    cur_d = (NOW + timedelta(days=1)).date(); continue
                mt = re.match(r"^(\d{2}):(\d{2})$", ln)
                if not mt:
                    continue
                blk = " ".join(lines_es[i + 1:min(len(lines_es), i + 7)])
                if not is_explicit_free_page and not re.search(r"\b(?:gratis|gratuit\w*|en\s+abierto|app\s+gratis)\b", blk, re.I):
                    continue
                pair = extract_team_pair_py(blk)
                if not pair or pair not in by_pair_fx:
                    continue
                dt_cand = datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                matched = [fx for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_cand).total_seconds()) <= 43200]
                if matched:
                    add_dazn_free(matched[0], "DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.dazn.com/es-ES/home")
        except Exception:
            pass

    # 3) News ufficiali DAZN + Google/Bing News multilingua & multisport
    free_configs = [
        ("DAZN Free Italia", "DAZN App Gratis (IT)", "https://www.dazn.com/it-IT/home", "https://www.dazn.com/it-IT/news", "hl=it&gl=IT&ceid=IT:it", '"DAZN" ("gratis" OR "senza abbonamento" OR "in chiaro")', r"\b(?:gratis|gratuit\w*|in\s+chiaro|senza\s+abbonamento|freemium|free)\b"),
        ("DAZN Free Germania", "DAZN Free (DE)", "https://www.dazn.com/de-DE/home", "https://www.dazn.com/de-DE/news", "hl=de&gl=DE&ceid=DE:de", '"DAZN" ("kostenlos" OR "ohne Abo" OR "for free")', r"\b(?:kostenlos|gratis|for\s+free|ohne\s+abo|freemium|free\s+to\s+watch)\b"),
        ("DAZN Free Francia", "DAZN Free (FR)", "https://www.dazn.com/fr-FR/home", "https://www.dazn.com/fr-FR/news", "hl=fr&gl=FR&ceid=FR:fr", '"DAZN" ("gratuit" OR "gratuitement" OR "en clair" OR "DAZN Open")', r"\b(?:gratuit\w*|en\s+clair|sans\s+abonnement|dazn\s+open)\b"),
        ("DAZN Free Spagna", "DAZN App Gratis (ES)", "https://www.dazn.com/es-ES/home", "https://www.dazn.com/es-ES/news", "hl=es&gl=ES&ceid=ES:es", '"DAZN" ("gratis" OR "gratuito" OR "en abierto") (fútbol OR baloncesto OR MotoGP OR NFL OR boxeo)', r"\b(?:gratis|gratuit\w*|en\s+abierto|sin\s+coste|sin\s+suscripci[óo]n|freemium)\b"),
        ("DAZN Free Portogallo", "DAZN Free (PT)", "https://www.dazn.com/pt-PT/home", "https://www.dazn.com/pt-PT/news", "hl=pt-PT&gl=PT&ceid=PT:pt-150", '"DAZN" ("grátis" OR "gratuito" OR "em aberto")', r"\b(?:gr[áa]tis|gratuit\w*|em\s+aberto|sem\s+assinatura|freemium)\b"),
        ("DAZN Free Belgio", "DAZN Free (BE)", "https://www.dazn.com/fr-BE/home", "https://www.dazn.com/fr-BE/news", "hl=fr&gl=BE&ceid=BE:fr", '"DAZN" ("gratuit" OR "gratis") Belgique', r"\b(?:gratuit\w*|gratis|en\s+clair)\b"),
        ("DAZN Free Canada", "DAZN Free (CA)", "https://www.dazn.com/en-CA/home", "https://www.dazn.com/en-CA/news", "hl=en-CA&gl=CA&ceid=CA:en", '"DAZN" ("for free" OR "watch free" OR "freemium") Canada', r"\b(?:for\s+free|watch\s+free|freemium|free\s+on\s+dazn|no\s+subscription)\b"),
    ]

    def _team_in_chunk(k, ch_norm, ch_words):
        if len(k) >= 4:
            return k in ch_norm
        return len(k) >= 2 and k in ch_words

    def scan_text_for_free_fixtures(txt, free_re, paese_lbl, ch_lbl, link_u, require_ca=False):
        clean_t = re.sub(r"\s+", " ", BeautifulSoup(txt or "", "html.parser").get_text(" ")).strip()
        low_full = clean_t.lower()
        if not re.search(free_re, low_full, re.I) or "dazn" not in low_full:
            return
        if require_ca and not any(k in low_full for k in ("canada", "en-ca", "for free", "freemium", "watch free")):
            return
        chunks = re.split(r"(?<=[.!?\n])\s+|[\n;•|]+", clean_t)
        doc_has_free = bool(re.search(free_re, clean_t[:300], re.I))
        for ch in chunks:
            if not (doc_has_free or re.search(free_re, ch, re.I)):
                continue
            ch_norm = norm_team_py(ch)
            ch_words = {norm_team_py(w) for w in re.findall(r"[A-Za-zÀ-ÿ0-9]{2,}", ch)}
            for fx in all_fx:
                if not fx.get("t1") or not fx.get("t2"):
                    continue
                k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
                if k1 and k2 and k1 != k2 and _team_in_chunk(k1, ch_norm, ch_words) and _team_in_chunk(k2, ch_norm, ch_words):
                    add_dazn_free(fx, paese_lbl, ch_lbl, link_u)

    def fetch_free_country(cfg):
        paese_lbl, ch_lbl, link_u, dazn_news_url, gl_params, query, free_re = cfg
        is_ca = paese_lbl == "DAZN Free Canada"
        direct_urls = []
        if dazn_news_url:
            try:
                rn = http_get(dazn_news_url, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=14, impersonate=True)
                if rn.status_code == 200:
                    for a in BeautifulSoup(rn.text, "html.parser").find_all("a", href=True):
                        h = urljoin("https://www.dazn.com/", a["href"])
                        txt_a = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                        if "/news/" in h and re.search(free_re, f"{txt_a} {h}", re.I):
                            scan_text_for_free_fixtures(f"DAZN {txt_a}", free_re, paese_lbl, ch_lbl, link_u, require_ca=False)
                            if h not in direct_urls:
                                direct_urls.append(h)
            except Exception:
                pass

        for ru in (
            f"https://news.google.com/rss/search?q={quote_plus(query + ' when:5d')}&{gl_params}",
            f"https://www.bing.com/news/search?q={quote_plus(query)}&format=rss",
        ):
            try:
                r = http_get(ru, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=14, impersonate=False)
                if r.status_code != 200 or "<item>" not in r.text:
                    continue
                for it in ET.fromstring(r.content).findall("./channel/item")[:12]:
                    tit = html_lib.unescape(it.findtext("title") or "")
                    desc = html_lib.unescape(it.findtext("description") or "")
                    lnk = (it.findtext("link") or "").strip()
                    scan_text_for_free_fixtures(f"{tit}. {desc}", free_re, paese_lbl, ch_lbl, link_u, require_ca=is_ca)
                    if "bing.com" in ru and lnk.startswith("http") and re.search(free_re, f"{tit} {desc}", re.I) and lnk not in direct_urls:
                        direct_urls.append(lnk)
            except Exception:
                pass
        for du in direct_urls[:4]:
            try:
                ra = http_get(du, timeout=12, impersonate=True)
                if ra.status_code == 200:
                    sp = BeautifulSoup(ra.text, "html.parser")
                    art = sp.find("article") or sp
                    scan_text_for_free_fixtures(art.get_text("\n")[:9000], free_re, paese_lbl, ch_lbl, link_u, require_ca=False)
            except Exception:
                pass

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=5)
    futs = {ex.submit(fetch_free_country, cfg): cfg[0] for cfg in free_configs}
    _, not_done = concurrent.futures.wait(futs, timeout=35)
    if not_done:
        print(f"⚠️ Timeout DAZN Free RSS ({len(not_done)}): {', '.join(futs[f] for f in not_done)}")
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ DAZN Free Multi-Paese: {len(risultati)} eventi")
    return risultati
