# === fonti_italia_eu.py — PARTE 1 DI 3 ===
import concurrent.futures
import html as html_lib
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urljoin
from bs4 import BeautifulSoup
from dati_tv import *


def _norm_apos(text):
    return (text or "").replace("’", "'").replace("‘", "'").replace("´", "'").replace("\u0307", "")


WIKI_HEADERS = {
    "User-Agent": "GuidaTVSportivaBot/1.0 (https://github.com/semprejuve/guida-tv)",
    "Accept-Language": "en-US,en;q=0.9",
}

MESI_EN = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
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
            raw_txt = blk.get_text(" | " if blk.name == "tr" else "\n")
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


def _hint_sport_from_title(tit):
    low = (tit or "").lower()
    for keys, sp_name in (
        (("scherma", "fencing", "fioretto", "spada", "sciabola"), "Scherma"),
        (("tiro a segno", "tiro a volo", "carabina", "pistola", "issf"), "Tiro a Segno"),
        (("pallanuoto", "waterpolo", "water polo"), "Pallanuoto"),
        (("volley", "pallavolo", "beach", "superlega", "serie a1"), "Pallavolo"),
        (("basket", "pallacanestro", "nba", "eurocup", "eurolega", "lba"), "Basket & NBA"),
        (("pallamano",), "Pallamano"),
        (("formula e", "formula 1"), "Formula 1"),
        (("motogp",), "MotoGP"),
        (("rugby",), "Rugby"),
        (("tennis", "next gen", "open bls"), "Tennis"),
        (("ciclocross", "cyclo-cross", "ciclismo"), "Ciclismo"),
        (("cross", "atletica"), "Atletica"),
        (("ski cross", "skicross", "freestyle", "moguls", "slopestyle", "halfpipe"), "Sci Freestyle"),
        (("snowboard",), "Snowboard"),
        (("sci alpino",), "Sci Alpino"),
        (("biathlon", "sci di fondo", "combinata nordica", "salto con gli sci"), "Biathlon & Fondo"),
        (("bob", "skeleton", "slittino"), "Bob & Skeleton"),
        (("short track", "speed skating", "pattinaggio"), "Pattinaggio"),
        (("snooker", "freccette", "darts"), "Snooker & Darts"),
        (("cricket",), "Cricket"),
    ):
        if any(k in low for k in keys):
            return sp_name
    if re.search(r"\bf1\b", low):
        return "Formula 1"
    if re.search(r"\b(?:ufc|mma)\b", low):
        return "UFC & MMA"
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
        ("LVF - Serie A (YouTube)", "https://www.youtube.com/@legavolleyfemminile", r"youtube\s+(?:della\s+)?(?:lega\s+volley(?:\s+femminile)?|lvf)|canale\s+youtube\s+(?:della\s+)?lega(?:\s+volley)?|legavolleyfemminile|youtube\s+lvf", "free"),
        ("Skating ISU (YouTube)", "https://www.youtube.com/@SkatingISU", r"(?:youtube|canale\s+youtube)[^.;,]{0,25}(?:skating\s*isu|\bisu\b)|skating\s*isu|\bisu\b[^.;,]{0,20}\byoutube\b", "free"),
        ("ISSF (YouTube)", "https://www.youtube.com/@issfchannel", r"(?:youtube|canale\s+youtube)[^.;,]{0,25}\bissf\b|\bissf\b[^.;,]{0,20}\byoutube\b|\byoutube\s+issf\b", "free"),
        ("FIL Luge (YouTube)", "https://www.youtube.com/@FILuge", r"(?:youtube|canale(?:\s+youtube)?)[^.;,]{0,30}\bfil\s*luge\b|\bfil\s*luge\b[^.;,]{0,20}\byoutube\b|\bcanale\s+(?:youtube\s+)?(?:di\s+)?fil\s*luge\b", "free"),
        ("IBSF (YouTube)", "https://www.youtube.com/@IBSFsliding", r"(?:youtube|canale(?:\s+youtube)?)[^.;,]{0,30}\bibsf\b|\bibsf\b[^.;,]{0,20}\byoutube\b", "free"),
        ("FIS TV (YouTube)", "https://www.youtube.com/@skiandsnowboardworldcup", r"\bfis\s*tv\b|\byoutube\s+(?:della\s+)?fis\b", "free"),
        ("Fencing TV", "https://fencingtv.com/", r"\bfencing\s*\.?\s*tv\b", "free"),
        ("Olympics.com", "https://www.olympics.com/it/", r"\bolympics\.com\b|\bolympic\s*channel\b", "free"),
        ("Destination Calcio TV", "https://tv.destinationcalcio.com/", r"\bdestination\s*calcio\b", "free"),
        ("ICC.tv", "https://www.icc-cricket.com/icc-tv", r"\bicc\s*\.?\s*tv\b", "free"),
        ("Como TV", "https://tv.comofootball.com/", r"\bcomo\s*tv\b", "pay"),
        ("LBA TV", "https://www.lbatv.com/", r"\blba\s*tv\b|\blbatv\b|\blega\s*basket\s*tv\b", "pay"),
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
        ("Rai Sport", "https://www.raiplay.it/dirette/raisport", r"rai\s*sport(?:\s*hd|\s*\+)?", "free"),
        ("Rai 1", "https://www.raiplay.it/dirette/rai1", r"\brai\s*(?:1|uno)(?:\s*hd)?\b", "free"),
        ("Rai 2", "https://www.raiplay.it/dirette/rai2", r"\brai\s*(?:2|due)(?:\s*hd)?\b", "free"),
        ("Rai 3", "https://www.raiplay.it/dirette/rai3", r"\brai\s*(?:3|tre)(?:\s*hd)?\b", "free"),
        ("Cielo", "https://www.cielotv.it/streaming.html", r"\bcielo(?:\s*hd)?\b", "free"),
        ("Nove", "https://www.nove.tv/", r"\bnove(?:\s*hd)?\b", "free"),
        ("DMAX", "https://dmax.it/", r"\bdmax(?:\s*hd)?\b", "free"),
        ("SuperTennis", "https://www.supertennis.tv/", r"\bsupertennis\b", "free"),
        ("Sportitalia", "https://www.sportitalia.it/", r"\bsportitalia\b", "free"),
        ("SoloCalcio", "https://www.sportitalia.it/", r"\bsolocalcio\b", "free"),
        ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", r"\bitalia\s*1(?:\s*hd)?\b", "free"),
        ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", r"\bcanale\s*5(?:\s*hd)?\b", "free"),
        ("20 Mediaset", "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", r"\b20\s*mediaset\b|\bcanale\s*20\b", "free"),
        ("Eurovision Sport", "https://eurovisionsport.com/", r"\beurovision(?:\s*sport)?\b|\bbiathlonworld\b", "free"),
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
            prefix, suffix = low[max(0, m.start() - 55):m.start()], low[m.end():min(len(low), m.end() + 45)]
            ora_ch = default_ora
            m_dalle = (
                re.search(r"(?:dalle|alle)?\s*(\d{1,2})[.:](\d{2})(?:\s*[-–—]\s*\d{1,2}[.:]\d{2})?[^.;,]*$", prefix)
                or re.search(r"^\s*\((\d{1,2})[.:](\d{2})", suffix)
            )
            if m_dalle and 0 <= int(m_dalle.group(1)) <= 23 and 0 <= int(m_dalle.group(2)) <= 59:
                ora_ch = f"{int(m_dalle.group(1)):02d}:{m_dalle.group(2)}"
            tipo_eff = ch_tipo
            if ch_name == "LBA TV" and re.search(r"\b(?:free|gratis|gratuit\w*|in\s+chiaro)\b", f"{prefix} {suffix}"):
                tipo_eff = "free"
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
        if sport == "Snooker & Darts" and "darts" in txt_all.lower() and "londra" not in ev_clean.lower() and "sessione" not in ev_clean.lower():
            ev_clean = f"{ev_clean} (Londra)"
        out.append({
            "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
            "sport": sport, "competizione": comp, "evento": ev_clean,
            "paese": paese_ev, "canale": ch_name, "link": "https://www.dazn.com/it-IT/home",
            "tipo": tipo_ev, "_live": True, "_raw": txt_all,
        })
    return out


def _register_extra_fixture(extra_fx, dt_ev, sport, comp, ev_desc, round_str=""):
    pair = extract_team_pair_py(ev_desc)
    if pair:
        parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(ev_desc) or ev_desc, maxsplit=1)
        if len(parts) == 2:
            t1, t2 = traduci_squadra_it(parts[0]), traduci_squadra_it(parts[1])
            extra_fx.append({"dt": dt_ev, "sport": sport, "comp": comp, "t1": t1, "t2": t2, "keys_list": [pair], "team_keys": set(pair), "nets": set(), "round": round_str})
            return
    if sport in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio", "Ciclismo", "Atletica"):
        extra_fx.append({"dt": dt_ev, "sport": sport, "comp": comp, "t1": "", "t2": "", "keys_list": [], "team_keys": set(), "nets": set(), "round": round_str, "raw": ev_desc})


def _scarica_fisi_calendario():
    """Calendario Sport Invernali: Database onlinepubblico.fisi.org + Sportpress FIS 2026/27 + programma TV FISI."""
    out, extra_fx, seen = [], [], set()
    fisi_sector_map = {
        "sci alpino": "Sci Alpino", "sci di fondo": "Biathlon & Fondo", "biathlon": "Biathlon & Fondo",
        "salto con gli sci": "Biathlon & Fondo", "combinata nordica": "Biathlon & Fondo",
        "snowboard": "Snowboard", "freestyle": "Sci Freestyle",
        "slittino": "Bob & Skeleton", "bob": "Bob & Skeleton", "skeleton": "Bob & Skeleton",
    }

    # 1) Tabella ufficiale FISI 2026/2027 (popola winter_fx_dts con date/discipline internazionali reali)
    try:
        r_db = http_get("https://onlinepubblico.fisi.org/calendario.aspx?vista=tabella", timeout=15, impersonate=True)
        if r_db.status_code == 200:
            for tr in BeautifulSoup(r_db.text, "html.parser").find_all("tr"):
                cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all("td")]
                if len(cols) < 8:
                    continue
                m_d1 = re.search(r"(\d{2}/\d{2}/202\d)", cols[0])
                m_d2 = re.search(r"(\d{2}/\d{2}/202\d)", cols[1])
                if not m_d1:
                    continue
                try:
                    d_ini = datetime.strptime(m_d1.group(1), "%d/%m/%Y").date()
                    d_fin = datetime.strptime(m_d2.group(1), "%d/%m/%Y").date() if m_d2 else d_ini
                except Exception:
                    continue
                if d_fin < MIN_DT.date() or d_ini > MAX_DT.date():
                    continue
                denom, liv, sett, spec, loc = cols[3], cols[4].lower(), cols[5].lower(), cols[6], cols[7]
                if "internazionale" not in liv:
                    continue
                sport_f = fisi_sector_map.get(sett) or fisi_sector_map.get(spec.lower(), "")
                if not sport_f:
                    continue
                cur_d = max(d_ini, MIN_DT.date())
                end_d = min(d_fin, MAX_DT.date())
                while cur_d <= end_d:
                    dt_fx = datetime(cur_d.year, cur_d.month, cur_d.day, 12, 0, tzinfo=ROME_TZ)
                    _register_extra_fixture(extra_fx, dt_fx, sport_f, "Coppa del Mondo", f"{spec} {denom} {loc}".strip())
                    cur_d += timedelta(days=1)
    except Exception:
        pass

    # 2) Calendario FIS 2026/2027 Sportpress (Coppa del Mondo Sci Alpino, Freestyle, Snowboard, Fondo, Salto)
    try:
        r_sp = http_get("https://sportpress.international/fis-winter-sports-calendar-2026-2027/", timeout=14, impersonate=True)
        if r_sp.status_code == 200:
            for tr in BeautifulSoup(r_sp.text, "html.parser").find_all("tr"):
                cols = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all("td")]
                if len(cols) < 4:
                    continue
                d_txt, disc_txt, loc_txt, ev_txt = cols[0], cols[1], cols[2], cols[3]
                m_rng = re.search(r"(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(202\d)", d_txt.lower())
                if not m_rng:
                    continue
                d1_n, d2_n = int(m_rng.group(1)), int(m_rng.group(2) or m_rng.group(1))
                m_n, yr_n = MESI_EN[m_rng.group(3)], int(m_rng.group(4))
                try:
                    d_ini, d_fin = datetime(yr_n, m_n, d1_n).date(), datetime(yr_n, m_n, d2_n).date()
                except Exception:
                    continue
                if d_fin < MIN_DT.date() or d_ini > MAX_DT.date():
                    continue
                sport_sp = classifica_sport(f"{disc_txt} {ev_txt} {loc_txt}", f"{disc_txt} {ev_txt} {loc_txt}", True, paese="Italia")
                if not sport_sp or sport_sp == "Match Sconosciuto":
                    continue
                cur_d = max(d_ini, MIN_DT.date())
                while cur_d <= min(d_fin, MAX_DT.date()):
                    dt_fx = datetime(cur_d.year, cur_d.month, cur_d.day, 12, 0, tzinfo=ROME_TZ)
                    _register_extra_fixture(extra_fx, dt_fx, sport_sp, f"Coppa del Mondo • {loc_txt.split(',')[0].strip()}", f"{disc_txt} {ev_txt} {loc_txt}")
                    cur_d += timedelta(days=1)
    except Exception:
        pass

    # 3) Articoli settimanali FISI con orari TV
    bodies = []
    try:
        rw = http_get("https://www.fisi.org/wp-json/wp/v2/posts?search=programma+delle+gare&per_page=3&orderby=date&order=desc", timeout=14, impersonate=True)
        if rw.status_code == 200 and rw.text.strip().startswith("["):
            for p in rw.json():
                bodies.append((BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True), p.get("content", {}).get("rendered", "")))
    except Exception:
        pass
    if not bodies:
        try:
            rr = http_get("https://www.fisi.org/feed/", timeout=14, impersonate=True)
            if rr.status_code == 200 and "<item>" in rr.text:
                ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
                for it in ET.fromstring(rr.content).findall("./channel/item")[:15]:
                    t_f = html_lib.unescape(it.findtext("title") or "")
                    if "programma" in t_f.lower() and "gare" in t_f.lower():
                        bodies.append((t_f, it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or ""))
        except Exception:
            pass

    for _, html_body in bodies[:2]:
        cur_date, cur_disc = NOW.date(), ""
        for ln in _extract_html_lines(html_body):
            low = ln.lower()
            if len(ln) <= 35 and ln.isupper():
                cur_disc = ln.title()
                continue
            m_dm = re.search(r"\b(?:lun|mar|mer|gio|ven|sab|dom)[a-z.]*\s+(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", low)
            if m_dm:
                d_n, m_n, yr_raw = int(m_dm.group(1)), int(m_dm.group(2)), m_dm.group(3)
                yr = (2000 + int(yr_raw)) if (yr_raw and len(yr_raw) == 2) else (int(yr_raw) if yr_raw else (NOW.year + (1 if NOW.month == 12 and m_n == 1 else 0)))
                try:
                    cur_date = datetime(yr, m_n, d_n).date()
                except Exception:
                    pass
                if len(ln) < 40:
                    continue
            times_found = re.findall(r"\b(\d{1,2})[.:](\d{2})\b", re.sub(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b", "", low))
            if not times_found:
                continue
            full_ln = f"{cur_disc} {ln}".strip() if cur_disc and cur_disc.lower() not in low else ln
            sport = classifica_sport(full_ln, full_ln, True, paese="Italia")
            if not sport or sport == "Match Sconosciuto":
                continue
            dirette, _ = _extract_it_channels_and_delays(ln, f"{int(times_found[0][0]):02d}:{times_found[0][1]}", sport)
            for idx_t, (hh_s, mm_s) in enumerate(times_found[:2]):
                hh, mm = int(hh_s), int(mm_s)
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                dt_ev = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ROME_TZ)
                if not (MIN_DT <= dt_ev <= MAX_DT):
                    continue
                ln_t = full_ln if len(times_found) == 1 else f"{full_ln} ({idx_t + 1}ª Manche)"
                comp, ev_clean = arricchisci_epg(ln_t, "", full_ln, "", sport, "Italia", dt=dt_ev)
                _register_extra_fixture(extra_fx, dt_ev, sport, comp, ln_t)
                for cn, cl, _, ct in dirette:
                    p_ev = _it_paese_for_channel(cn)
                    if is_channel_blocked(cn, p_ev):
                        continue
                    co = f"{hh:02d}:{mm:02d}"
                    k = (dt_ev.strftime("%Y-%m-%d"), co, cn, ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        out.append({
                            "data": dt_ev.strftime("%Y-%m-%d"), "ora": co,
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": p_ev, "canale": cn, "link": cl, "tipo": ct,
                            "_live": True, "_raw": full_ln,
                        })
    print(f"✅ FISI Calendario Settimanale (+FIS/Sportpress): {len(out)} eventi TV, {len(extra_fx)} gare")
    return out, extra_fx


def _scarica_sportitalia_ufficiale():
    out, seen = [], set()
    urls = [
        ("https://www.sportitalia.it/palinsesto/", "Sportitalia", "https://www.sportitalia.it/"),
        ("https://www.staseraintv.com/programmi_stasera_sportitalia.html", "Sportitalia", "https://www.sportitalia.it/"),
        ("https://www.staseraintv.com/programmi_stasera_solocalcio.html", "SoloCalcio", "https://www.sportitalia.it/"),
    ]
    for url, ch_name, ch_link in urls:
        try:
            r = http_get(url, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
            cur_date, prev_hh, rollover = NOW.date(), None, 0
            for ln in _extract_html_lines(r.text):
                mt = re.match(r"^(\d{1,2})[:.](\d{2})\s*[-–—]?\s*(.+)$", ln)
                if not mt:
                    continue
                hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                if not (0 <= hh <= 23 and 0 <= mm <= 59) or len(tit) < 5:
                    continue
                if prev_hh is not None and hh < prev_hh and hh < 6 and prev_hh >= 18:
                    rollover += 1
                prev_hh = hh
                ev_d = cur_date + timedelta(days=rollover)
                if not (MIN_DT.date() <= ev_d <= MAX_DT.date()):
                    continue
                low = tit.lower()
                if re.search(REPLAY_REGEX, low) or re.search(MAGAZINE_ALWAYS_REGEX, low):
                    continue
                if re.search(r"\b(?:aspettando|speciale|cronaca|radiocronaca|mercato|talk|studio|si\s+live|solo\s+calcio)\b", low):
                    continue
                if re.search(r"\b(?:serie\s*a|champions\s+league|europa\s+league|conference\s+league|premier\s+league|la\s*liga|laliga|bundesliga|ligue\s*1)\b", low) and not re.search(r"\b(?:primavera|under\s*(?:19|20)|u-?(?:19|20))\b", low):
                    continue
                has_live = bool(re.search(LIVE_WORDS_REGEX, low)) or bool(re.search(r"\b(?:primavera|argentin|liga\s+profesional|boca|river|racing|independiente|san\s+lorenzo|gimnasia|rosario|coppa\s+argentina|brasileir|copa\s+do\s+brasil)\b", low))
                if not has_live:
                    continue
                sport = classifica_sport(tit, tit, True, paese="Italia", canale=ch_name)
                if not sport or sport == "Match Sconosciuto":
                    continue
                dt_ev = datetime(ev_d.year, ev_d.month, ev_d.day, hh, mm, tzinfo=ROME_TZ)
                comp, ev_clean = arricchisci_epg(tit, "", tit, "", sport, "Italia", dt=dt_ev)
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ch_name, ev_clean.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({
                        "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": "Italia", "canale": ch_name, "link": ch_link,
                        "tipo": "free", "_live": True, "_raw": tit,
                    })
        except Exception:
            pass
    print(f"✅ Sportitalia / SoloCalcio: {len(out)} eventi")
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
    live_trusted = {"Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio", "Pallanuoto", "Atletica", "Nuoto", "Ciclismo", "Calcio", "Tennis", "Basket & NBA", "Pallavolo", "Rugby", "Scherma"}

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
                    tit, desc = (ev.get("name") or ev.get("title") or "").strip(), (ev.get("description") or ev.get("webeditorial") or "").strip()
                    mh = re.match(r"^(\d{1,2})[:.](\d{2})$", (ev.get("hour") or ev.get("time") or "").strip())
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
                    if not has_live and not (ch_name in ("Rai 1", "Rai 2", "Rai Sport", "RaiPlay Sport 1", "RaiPlay Sport 2", "RaiPlay Sport 3") and sport in live_trusted):
                        continue
                    if sport == "Tiro a Segno" and (not has_live or hh >= 20 or hh < 8):
                        continue
                    dt_ev = datetime(d_cur.year, d_cur.month, d_cur.day, hh, mm, tzinfo=ROME_TZ)
                    if MIN_DT <= dt_ev <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Italia", dt=dt_ev)
                        local.append({"data": d_str, "ora": f"{hh:02d}:{mm:02d}", "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "tipo": "free", "_live": has_live or ch_name in ("Rai 1", "Rai 2", "Rai Sport", "RaiPlay Sport 1", "RaiPlay Sport 2", "RaiPlay Sport 3"), "_raw": full_t})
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
                        if not (8 <= hh <= 23) or (re.search(REPLAY_REGEX, tit.lower()) and not re.search(LIVE_WORDS_REGEX, tit.lower())):
                            continue
                        has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower()))
                        sport = classifica_sport(tit, tit, sport_only, paese="Italia", canale=ch_name)
                        if sport and sport != "Match Sconosciuto":
                            dt_ev = datetime(d_cur.year, d_cur.month, d_cur.day, hh, mm, tzinfo=ROME_TZ)
                            if MIN_DT <= dt_ev <= MAX_DT:
                                comp, ev_clean = arricchisci_epg(tit, "", tit, "", sport, "Italia", dt=dt_ev)
                                local.append({"data": d_str, "ora": f"{hh:02d}:{mm:02d}", "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": ch_name, "link": ch_link, "tipo": "free", "_live": has_live or ch_name in ("Rai 2", "Rai Sport"), "_raw": tit})
            except Exception:
                pass
        return local

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    done, _ = concurrent.futures.wait([ex.submit(fetch_rai_slot, off, sl, sla, cn, cl, so) for off in (0, 1, 2) for sl, sla, cn, cl, so in ch_specs], timeout=28)
    for fut in done:
        try:
            for item in fut.result():
                k = (item["data"], item["ora"], item["canale"], item["evento"].lower())
                if k not in seen:
                    seen.add(k)
                    out.append(item)
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)

    if len(out) < 4:
        for sg_url, cn, cl, so in (
            ("https://www.staseraintv.com/programmi_stasera_rai2.html", "Rai 2", "https://www.raiplay.it/dirette/rai2", False),
            ("https://www.staseraintv.com/programmi_stasera_raisport.html", "Rai Sport", "https://www.raiplay.it/dirette/raisport", True),
            ("https://www.staseraintv.com/programmi_stasera_cielo.html", "Cielo", "https://www.cielotv.it/streaming.html", False),
        ):
            try:
                rs = http_get(sg_url, timeout=12, impersonate=True)
                if rs.status_code != 200:
                    continue
                for ln in _extract_html_lines(rs.text):
                    mh = re.match(r"^(\d{1,2})[:.](\d{2})\s+(.+)$", ln)
                    if not mh:
                        continue
                    hh, mm, tit = int(mh.group(1)), int(mh.group(2)), mh.group(3).strip()
                    if not (8 <= hh <= 23) or re.search(REPLAY_REGEX, tit.lower()):
                        continue
                    sport = classifica_sport(tit, tit, so, paese="Italia", canale=cn)
                    if sport and sport != "Match Sconosciuto":
                        dt_ev = NOW.replace(hour=hh, minute=mm, second=0, microsecond=0)
                        comp, ev_clean = arricchisci_epg(tit, "", tit, "", sport, "Italia", dt=dt_ev)
                        k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), cn, ev_clean.lower())
                        if k not in seen:
                            seen.add(k)
                            out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": cn, "link": cl, "tipo": "free", "_live": True, "_raw": tit})
            except Exception:
                pass
    print(f"✅ RaiPlay Palinsesto JSON/HTML: {len(out)} eventi")
    return out


LAST_IT_STATS = {}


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

    def _qstv_get(u):
        try:
            return http_get(u, timeout=14)
        except Exception:
            return http_get(u.replace("://www.", "://"), timeout=12, impersonate=False, verify=False)

    try:
        r_home = _qstv_get("https://www.questaseratv.it/")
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
            u1 = f"https://www.questaseratv.it/programmi-tv/{slugs[0]}"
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
                    rp = _qstv_get(url)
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
                        if ch_name in ("TV8", "SuperTennis") and not has_live:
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
                                "tipo": "free", "_live": has_live or (ch_name in ("Rai 2", "Rai Sport") and sport in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio", "Calcio", "Atletica")), "_raw": body, "_epg": True,
                            })
                except Exception:
                    pass
            return local

        ex = concurrent.futures.ThreadPoolExecutor(max_workers=5)
        done, _ = concurrent.futures.wait([ex.submit(fetch_qstv, k, u) for k, u in ch_urls.items()], timeout=28)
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
    active_keys = {pk for fx in tennis_fx for kl in fx.get("keys_list", []) for pk in kl}
    cand_urls = []
    try:
        r_home = http_get("https://www.supertennis.tv/", timeout=14, impersonate=True)
        if r_home.status_code == 200:
            for a in BeautifulSoup(r_home.text, "html.parser").find_all("a", href=True):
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
                if classifica_sport(body, body, True, paese="Italia", canale="SuperTennis") != "Tennis":
                    continue
                has_live = bool(re.search(LIVE_WORDS_REGEX, low))
                pair = extract_team_pair_py(body)
                is_active_match = bool(pair and (pair[0] in active_keys or pair[1] in active_keys))
                if not has_live and not is_active_match and "open bls" not in low:
                    continue
                dt_ev = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ROME_TZ)
                if not (MIN_DT <= dt_ev <= MAX_DT):
                    continue
                if pair is None and tennis_fx and "open bls" not in low:
                    near = [fx for fx in tennis_fx if -45 <= (fx["dt"] - dt_ev).total_seconds() / 60 <= 180]
                    if "wta" in low and "atp" not in low:
                        near = [fx for fx in near if "wta" in (fx.get("comp") or "").lower()] or near
                    elif "atp" in low and "wta" not in low:
                        near = [fx for fx in near if "atp" in (fx.get("comp") or "").lower()] or near
                    for fx in near:
                        k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), f"{fx['t1']} - {fx['t2']}".lower())
                        if k not in seen:
                            seen.add(k)
                            out.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Tennis", "competizione": fx.get("comp") or "Tennis", "evento": f"{fx['t1']} - {fx['t2']}", "paese": "Italia", "canale": "SuperTennis", "link": "https://www.supertennis.tv/", "tipo": "free", "_live": True, "_raw": f"{body} {fx['t1']} - {fx['t2']}"})
                    continue
                comp, ev_clean = arricchisci_epg(body, "", body, "", "Tennis", "Italia", dt=dt_ev)
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_clean.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Tennis", "competizione": comp, "evento": ev_clean, "paese": "Italia", "canale": "SuperTennis", "link": "https://www.supertennis.tv/", "tipo": "free", "_live": has_live or is_active_match, "_raw": body})
        except Exception:
            pass
    print(f"✅ SuperTennis Palinsesto: {len(out)} eventi")
    return out

Ecco la **Parte 2 di 3** di **`fonti_italia_eu.py`** (da incollare subito sotto `_scarica_supertennis_palinsesto` della Parte 1):

```python
# === fonti_italia_eu.py — PARTE 2 DI 3 ===

def scarica_lba_tv_free(real_fixtures=None):
    out, extra_fx, seen = [], [], set()
    print("🏀 Controllo LBA TV (Free selettivo + Pay) & Cielo (legabasket.it)...")
    try:
        seen_art, texts_to_scan = set(), []
        for hub in ("https://www.legabasket.it/", "https://www.legabasket.it/news", "https://www.legabasket.it/calendario"):
            r = http_get(hub, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            texts_to_scan.extend(_extract_html_lines(r.text))
            for a in sp.find_all("a", href=True):
                h = urljoin("https://www.legabasket.it/", a["href"])
                txt_a = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).lower()
                if h not in seen_art and "legabasket.it/news" in h.lower() and any(k in f"{txt_a} {h.lower()}" for k in ("free", "lbatv", "lba tv", "cielo", "sky sport", "programmazione")):
                    seen_art.add(h)
                    try:
                        ra = http_get(h, timeout=10, impersonate=True)
                        if ra.status_code == 200:
                            texts_to_scan.extend(_extract_html_lines(ra.text))
                    except Exception:
                        pass

        cur_date, cur_round = NOW.date(), ""
        for ln in texts_to_scan:
            low = ln.lower()
            r_lba = estrai_fase_it(ln, "Basket & NBA")
            if r_lba and len(ln) < 60:
                cur_round = r_lba
            d_maybe = _parse_italian_article_date(ln, datetime(cur_date.year, cur_date.month, cur_date.day, tzinfo=ROME_TZ)).date()
            if d_maybe != cur_date and MIN_DT.date() - timedelta(days=1) <= d_maybe <= MAX_DT.date() and len(ln) < 45:
                cur_date = d_maybe
            m_vs = re.search(r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.'\s-]{2,38}?)\s+[-–—]\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.'\s-]{2,38}?)(?:\s*\|\s*|\s+)(?:luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica|\d{1,2}\s+(?:gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)|ore\s+\d|alle\s+\d|\d{1,2}[.:]\d{2})", ln, re.I)
            m_hm = re.search(r"\b(?:ore\s+|alle\s+)?(\d{1,2})[.:](\d{2})\b", low)
            if not m_vs or not m_hm:
                continue
            hh, mm = int(m_hm.group(1)), int(m_hm.group(2))
            if not (11 <= hh <= 23 and 0 <= mm <= 59):
                continue
            dt_base = _parse_italian_article_date(ln, datetime(cur_date.year, cur_date.month, cur_date.day, tzinfo=ROME_TZ))
            try:
                dt_ev = dt_base.replace(hour=hh, minute=mm, second=0, microsecond=0)
            except Exception:
                continue
            if not (MIN_DT <= dt_ev <= MAX_DT):
                continue
            t1, t2 = traduci_squadra_it(m_vs.group(1).strip()), traduci_squadra_it(m_vs.group(2).strip())
            ev_tit = f"{t1} - {t2}"
            k1, k2 = norm_team_py(t1), norm_team_py(t2)
            if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
                extra_fx.append({"dt": dt_ev, "sport": "Basket & NBA", "comp": "Serie A", "t1": t1, "t2": t2, "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set(), "round": cur_round})
            comp_lba = f"Serie A • {cur_round}" if cur_round else "Serie A"
            if re.search(r"\b(?:free|gratis|gratuit\w*|in\s+chiaro)\b", low) and ("lbatv" in low or "lba tv" in low):
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), "LBA TV", ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Basket & NBA", "competizione": comp_lba, "evento": ev_tit, "paese": "Italia", "canale": "LBA TV", "link": "https://www.lbatv.com/", "tipo": "free", "_force_free": True, "_live": True, "_raw": ln})
            elif "lbatv" in low or "lba tv" in low:
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), "LBA TV", ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Basket & NBA", "competizione": comp_lba, "evento": ev_tit, "paese": "Italia", "canale": "LBA TV", "link": "https://www.lbatv.com/", "tipo": "pay", "_live": True, "_raw": ln})
            if "cielo" in low:
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), "Cielo", ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Basket & NBA", "competizione": comp_lba, "evento": ev_tit, "paese": "Italia", "canale": "Cielo", "link": "https://www.cielotv.it/streaming.html", "tipo": "free", "_live": True, "_raw": ln})
            if "sky sport" in low:
                ch_sky = "Sky Sport Basket" if "basket" in low else ("Sky Sport Uno" if "uno" in low else "Sky Sport")
                k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ch_sky, ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Basket & NBA", "competizione": comp_lba, "evento": ev_tit, "paese": "Italia", "canale": ch_sky, "link": "https://sport.sky.it/", "tipo": "pay", "_live": True, "_raw": ln})
    except Exception as e:
        print(f"⚠️ Errore LBA TV: {e}")
    if real_fixtures is not None and extra_fx:
        real_fixtures.extend(extra_fx)
    print(f"✅ LBA TV / Cielo IT: {len(out)} eventi")
    return out


def scarica_pallamanotv(real_fixtures=None):
    out, seen = [], set()
    print("🤾 Controllo PallamanoTV (federhandball.it)...")
    try:
        for hub in ("https://www.federhandball.it/pallamanotv/", "https://www.federhandball.it/category/in-diretta/"):
            r = http_get(hub, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
            art_links = [hub]
            for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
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
                        comp, _ = arricchisci_epg(ev_tit, ln, ln, "Pallamano", "Pallamano", "Italia", dt=dt_ev)
                        k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), ev_tit.lower())
                        if k not in seen:
                            seen.add(k)
                            out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": "Pallamano", "competizione": comp, "evento": ev_tit, "paese": "Italia", "canale": "PallamanoTV", "link": "https://www.federhandball.it/pallamanotv.html", "tipo": "free", "_live": True, "_raw": ln})
    except Exception as e:
        print(f"⚠️ Errore PallamanoTV: {e}")
    print(f"✅ PallamanoTV: {len(out)} eventi")
    return out


def scarica_eurovisionsport():
    out, seen = [], set()
    print("🇪🇺 Controllo Eurovision Sport (dirette gratuite)...")

    def walk_evs(obj):
        if isinstance(obj, dict):
            tit = (obj.get("title") or obj.get("name") or obj.get("eventName") or "").strip()
            dt_s = str(obj.get("startDate") or obj.get("startTime") or obj.get("start") or obj.get("date") or "").strip()
            sp_n = (obj.get("sportName") or obj.get("sport") or obj.get("category") or obj.get("discipline") or "").strip()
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
                                out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Europa", "canale": "Eurovision Sport", "link": "https://eurovisionsport.com/", "tipo": "free", "_live": True, "_raw": f"{sp_n} {tit}"})
                except Exception:
                    pass
            for v in obj.values():
                walk_evs(v)
        elif isinstance(obj, list):
            for v in obj:
                walk_evs(v)

    for url in ("https://eurovisionsport.com/api/v1/events?live=true", "https://eurovisionsport.com/api/v1/events", "https://eurovisionsport.com/schedule", "https://eurovisionsport.com/"):
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept": "application/json,text/html"}, timeout=12, impersonate=True)
            if r.status_code != 200:
                continue
            txt = r.text.strip()
            if txt.startswith(("{", "[")):
                walk_evs(r.json())
            else:
                nd = BeautifulSoup(txt, "html.parser").find("script", id="__NEXT_DATA__")
                if nd and nd.string:
                    walk_evs(json.loads(nd.string))
            if out:
                break
        except Exception:
            pass
    print(f"✅ Eurovision Sport Free: {len(out)} eventi")
    return out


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
            out.append({"data": d_str, "ora": ora_ch, "sport": sport_ev, "competizione": comp_fin, "evento": ev_clean, "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo, "_live": True, "_raw": f"{comp_ev} {ev_desc}"})

    for line in lines:
        low = line.lower()
        clean_hd = low.strip(" .:")
        if clean_hd in KNOWN_DS_SPORTS and len(line) <= 35:
            cur_sport = KNOWN_DS_SPORTS[clean_hd] or line.rstrip(".")
            cur_comp, pending, got_bc_for_group = "", [], False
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
            ev_dt = art_dt + timedelta(days=1) if (hh < 6 and (saw_daytime or re.search(r"\bnella\s+notte\b", low))) else art_dt
            ev_desc = m_ore.group(3).strip().rstrip(".")
            if re.search(r"\bdifferita\s+tv\s*:|\breplica\s*:", ev_desc.lower()):
                continue
            full_ctx = f"{cur_sport} {cur_comp} {ev_desc}".strip()
            sport_ev = classifica_sport(ev_desc, full_ctx, False, paese="Italia") or classifica_sport(full_ctx, full_ctx, False, paese="Italia")
            if sport_ev and sport_ev != "Match Sconosciuto":
                pending.append({"dt": ev_dt, "ora": f"{hh:02d}:{mm:02d}", "desc": ev_desc, "sport": sport_ev, "comp": cur_comp})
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
            for seg in [s.strip() for s in re.split(r"\s*;\s*", m_dir.group(1).strip()) if s.strip()]:
                m_per = re.search(r"\bper\s+(.+)$", seg, re.I)
                if m_per and len(pending) > 1:
                    target_txt, ch_only = m_per.group(1).lower(), seg[:m_per.start()].strip()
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
                cur_comp, pending, got_bc_for_group = line.rstrip("."), [], False
    return out, tv8_delays, tv8_lives


def _scan_dazn_it_free_articles(real_fixtures):
    out, seen = [], set()
    fx_it = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("sport") in ("Calcio", "Basket & NBA", "Pallavolo", "Rugby") and fx.get("t1") and fx.get("t2")]
    if not fx_it:
        return out
    texts = []
    if os.path.exists("diritti_tv.json"):
        try:
            with open("diritti_tv.json", "r", encoding="utf-8") as f:
                dj = json.load(f)
                for n in (dj.get("notizie") or dj.get("items") or [])[:25]:
                    texts.append(f"{n.get('titolo', '')} {n.get('riassunto', '')}")
        except Exception:
            pass
    for rss_u in ("https://www.calcioefinanza.it/feed/", "https://www.digital-news.it/rss/"):
        try:
            r = http_get(rss_u, timeout=12, impersonate=False)
            if r.status_code == 200 and "<item>" in r.text:
                for it in ET.fromstring(r.content).findall("./channel/item")[:15]:
                    texts.append(f"{html_lib.unescape(it.findtext('title') or '')} {html_lib.unescape(it.findtext('description') or '')}")
        except Exception:
            pass
    for txt in texts:
        low = re.sub(r"\s+", " ", BeautifulSoup(txt, "html.parser").get_text(" ")).lower()
        if "dazn" not in low or not re.search(r"\b(?:gratis|gratuit\w*|in\s+chiaro|senza\s+abbonamento|free)\b", low):
            continue
        t_norm, t_words = norm_team_py(low), {norm_team_py(w) for w in re.findall(r"[a-zà-ÿ0-9]{2,}", low)}
        for fx in fx_it:
            k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
            if ((k1 in t_norm) if len(k1) >= 4 else (len(k1) >= 2 and k1 in t_words)) and ((k2 in t_norm) if len(k2) >= 4 else (len(k2) >= 2 and k2 in t_words)):
                ev_tit = f"{fx['t1']} - {fx['t2']}"
                k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_tit.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": fx["sport"], "competizione": fx.get("comp") or fx["sport"], "evento": ev_tit, "paese": "DAZN Free Italia", "canale": "DAZN App Gratis (IT)", "link": "https://www.dazn.com/it-IT/home", "tipo": "free", "_live": True, "_raw": txt[:200]})
    return out


def scarica_federugby_serie_a_elite():
    risultati, rugby_fx, seen = [], [], set()
    print("🏉 Controllo Federugby (Soladria Serie A Élite Maschile)...")
    art_urls = ["https://www.federugby.it/il-palinsesto-tv-del-fine-settimana/"]
    try:
        r = http_get("https://www.federugby.it/feed/", timeout=14, impersonate=True)
        if r.status_code == 200 and "<item>" in r.text:
            for it in ET.fromstring(r.content).findall("./channel/item")[:15]:
                tit, lnk = html_lib.unescape(it.findtext("title") or ""), (it.findtext("link") or "").strip()
                if any(k in tit.lower() for k in ("palinsesto tv", "serie a elite maschile", "serie a élite maschile")) and lnk and lnk not in art_urls:
                    art_urls.insert(0, lnk)
    except Exception:
        pass
    for u in art_urls[:3]:
        try:
            rp = http_get(u, timeout=14, impersonate=True)
            if rp.status_code != 200:
                continue
            cur_dt, active_maschile, active_chans = None, False, []
            for ln in _extract_html_lines(rp.text):
                low = ln.lower()
                m_d = re.search(r"\b(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)(?:\s+(202\d))?\s*(?:ore|alle)\s*(\d{1,2})[.:](\d{2})\b", low)
                if m_d:
                    cur_dt = _parse_italian_article_date(ln, NOW).replace(hour=int(m_d.group(4)), minute=int(m_d.group(5)), second=0, microsecond=0)
                    active_maschile, active_chans = False, []
                    continue
                if "serie a elite" in low or "serie a élite" in low:
                    active_maschile = "femminile" not in low
                    active_chans = [("Rai Sport", "https://www.raiplay.it/dirette/raisport", "free")] if ("rai" in low and "sport" in low) else [("The Rugby Channel", "https://www.therugbychannel.it/", "pay")]
                    continue
                if any(k in low for k in ("urc", "united rugby", "champions cup", "challenge cup", "sei nazioni", "top 14")):
                    active_maschile = False
                    continue
                if active_maschile and cur_dt and (MIN_DT <= cur_dt <= MAX_DT):
                    m_vs = re.match(r"^(.{3,40}?)\s+(?:v|vs\.?|[-–—])\s+(.{3,40}?)\.?$", ln, re.I)
                    if m_vs and len(ln) < 85:
                        t1_it, t2_it = traduci_squadra_it(m_vs.group(1).strip()), traduci_squadra_it(m_vs.group(2).strip())
                        ev_tit = f"{t1_it} - {t2_it}"
                        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
                        rugby_fx.append({"dt": cur_dt, "sport": "Rugby", "comp": "Serie A Élite", "t1": t1_it, "t2": t2_it, "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
                        for cname, clink, ctipo in active_chans:
                            k = (cur_dt.strftime("%Y-%m-%d"), cur_dt.strftime("%H:%M"), cname, ev_tit.lower())
                            if k not in seen:
                                seen.add(k)
                                risultati.append({"data": cur_dt.strftime("%Y-%m-%d"), "ora": cur_dt.strftime("%H:%M"), "sport": "Rugby", "competizione": "Serie A Élite", "evento": ev_tit, "paese": "Italia", "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": f"Serie A Élite {ev_tit}"})
        except Exception:
            pass
    print(f"✅ Federugby Serie A Élite Maschile: {len(risultati)} eventi")
    return risultati, rugby_fx


def scarica_guide_italiane(real_fixtures=None):
    eventi, tv8_differite, tv8_dirette, it_dates = [], [], [], set()
    print("🇮🇹 Scarico guide sportive italiane (OA Sport + FISI/FIS + DataSport + Sportitalia + LBA + Eurovision + RaiPlay + DigitalNews)...")
    CH_HINT_RE = r"(?:diretta|differita|in\s+diretta|in\s+streaming|gratis|youtube|tv8|rai|sky|now|dazn|cielo|nove|dmax|supertennis|sportitalia|eurosport|discovery|prime|disney|hbo|eurovision|fifa|icc|issf|skating|como\s*tv|lba\s*tv|lbatv|pallamanotv|pallamano\s*tv|vivo\s*azzurro|flima|san\s*marino|fencing|destination\s*calcio|olympics\.com|lab\s*channel|fin\s*tv|sportface|fil\s*luge|ibsf|fis\s*tv|the\s+rugby\s+channel)"

    def parse_article_lines(art_dt, lines, is_daily_schedule, sport_hint="", track_date=False):
        added_count, base_date_str, cur_sport, saw_daytime = 0, art_dt.strftime("%Y-%m-%d"), sport_hint, False
        for line in lines:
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
                        parts = re.split(r"\s+[–—]\s+", rest, maxsplit=1) if " – " in rest or " — " in rest else re.split(r"\s+-\s+", rest, maxsplit=1)
                        if len(parts) != 2:
                            continue
                        ev_desc, canali_txt = parts[0].strip(), parts[1].strip()
            else:
                if re.match(r"^[A-ZÀ-ÖØ-Þ\s&]{3,25}\.$", line):
                    cur_sport = line.rstrip(".")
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
                continue
            dirette, delays = _extract_it_channels_and_delays(canali_txt, ora_ev, sport)
            for sp_d, ora_d in delays:
                if "tv8" in canali_txt.lower():
                    tv8_differite.append((date_str, sp_d, ora_d, f"{ev_full} {canali_txt}".lower()))
            comp, ev_clean = arricchisci_epg(ev_full, "", "", "", sport, "Italia", dt=ev_dt_eff)
            for ch_name, ch_link, ora_ch, ch_tipo in dirette:
                if ch_name == "TV8":
                    tv8_dirette.append((date_str, sport, ora_ch))
                paese_ev = _it_paese_for_channel(ch_name)
                if is_channel_blocked(ch_name, paese_ev):
                    continue
                eventi.append({"data": date_str, "ora": ora_ch, "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese_ev, "canale": ch_name, "link": ch_link, "tipo": ch_tipo, "_live": True, "_raw": ev_full})
                added_count += 1
        if track_date and added_count >= 5:
            it_dates.add(base_date_str)
        return added_count

    seen_oa_urls, oa_count = set(), 0
    for rss_url in ("https://www.oasport.it/tag/sport-in-tv-oggi/feed/", "https://www.oasport.it/tag/sport-in-tv/feed/", "https://www.oasport.it/feed/"):
        try:
            r_rss = http_get(rss_url, timeout=16, impersonate=True)
            if r_rss.status_code != 200 or "<item>" not in r_rss.text:
                continue
            ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
            for it in ET.fromstring(r_rss.content).findall("./channel/item")[:22]:
                link_it = (it.findtext("link") or "").strip()
                if link_it in seen_oa_urls:
                    continue
                tit = html_lib.unescape(it.findtext("title") or "")
                low_t = tit.lower()
                if not re.search(r"sport in tv|sport invernali|oggi|domani|dove vedere|in tv|orari|programma|youtube|raiplay|sky sport|disney\+|dazn|prime video|icc|issf|skating|bob|skeleton|biathlon|sci|scherma|ciclocross|under 17", low_t):
                    continue
                art_dt = _parse_italian_article_date(tit, NOW)
                if MIN_DT.date() <= art_dt.date() <= MAX_DT.date():
                    body = it.findtext("c:encoded", namespaces=ns) or ""
                    if not body or len(body) < 350:
                        rp_oa = http_get(link_it, timeout=14, impersonate=True)
                        body = rp_oa.text if rp_oa.status_code == 200 else body
                    if body and len(body) >= 180:
                        cnt_rss = parse_article_lines(art_dt, _extract_html_lines(body), True, sport_hint=_hint_sport_from_title(tit), track_date=("sport in tv" in low_t or "sport invernali" in low_t))
                        if cnt_rss > 0:
                            seen_oa_urls.add(link_it)
                            oa_count += cnt_rss
        except Exception:
            pass
    print(f"✅ OA Sport IT: {oa_count} eventi")

    fisi_evs, fisi_fx = _scarica_fisi_calendario()
    si_evs = _scarica_sportitalia_ufficiale()
    eventi.extend(fisi_evs + si_evs)
    if real_fixtures is not None:
        real_fixtures.extend(fisi_fx)

    ds_count, ds_urls, seen_ds = 0, [], set()
    for ds_hub in ("https://www.datasport.it/sport-in-tv/", "https://www.datasport.it/amp/sport-in-tv/", "https://www.datasport.it/"):
        try:
            r_ds = http_get(ds_hub, timeout=14, impersonate=True)
            if r_ds.status_code != 200:
                continue
            for a in BeautifulSoup(r_ds.text, "html.parser").find_all("a", href=True):
                h = urljoin(ds_hub, a["href"]).split("#")[0]
                if h not in seen_ds and "datasport.it" in h.lower() and any(k in h.lower() for k in ("sport-in-tv", "orari-di-tutti-gli-eventi", "programmi-sportivi")):
                    seen_ds.add(h)
                    ds_urls.append(h)
                    if "/amp/" not in h:
                        ds_urls.append(h.replace("datasport.it/", "datasport.it/amp/"))
        except Exception:
            pass
    for u_ds in ds_urls[:8]:
        try:
            rp = http_get(u_ds, timeout=12, impersonate=True)
            if rp.status_code != 200:
                continue
            sp = BeautifulSoup(rp.text, "html.parser")
            tit_ds = sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else u_ds
            art_dt_ds = _parse_italian_article_date(tit_ds, NOW)
            if not (MIN_DT.date() <= art_dt_ds.date() <= MAX_DT.date()):
                continue
            ds_evs, ds_tv8_d, ds_tv8_l = _parse_datasport_article(art_dt_ds, _extract_html_lines(rp.text))
            if ds_evs:
                eventi.extend(ds_evs)
                tv8_differite.extend(ds_tv8_d)
                tv8_dirette.extend(ds_tv8_l)
                ds_count += len(ds_evs)
        except Exception:
            pass
    print(f"✅ DataSport IT: {ds_count} eventi")

    dn_before = len(eventi)
    try:
        dn_gratis, dn_other, seen_dn = [], [], set()
        r_dn = http_get("https://www.digital-news.it/news/dazn", timeout=14)
        if r_dn.status_code == 200:
            for a in BeautifulSoup(r_dn.text, "html.parser").find_all("a", href=True):
                h, txt_a = urljoin("https://www.digital-news.it/", a["href"]), (a.get_text(" ", strip=True) or "").lower()
                if h in seen_dn or "/news/" not in h.lower():
                    continue
                seen_dn.add(h)
                if re.search(r"gratis|free|senza abbonamento|in chiaro", f"{txt_a} {h.lower()}"):
                    dn_gratis.append(h)
                elif any(k in txt_a or k in h.lower() for k in ("palinsest", "programmazione", "serie a", "serie b", "dazn", "basket", "volley")):
                    dn_other.append(h)
        for u_dn, is_free_dn in [(u, True) for u in dn_gratis[:5]] + [(u, False) for u in dn_other[:5]]:
            rp = http_get(u_dn, timeout=12)
            if rp.status_code == 200:
                eventi.extend(_parse_dazn_digitalnews_table(rp.text, is_free_feed=is_free_dn))
    except Exception:
        pass
    eventi.extend(_scan_dazn_it_free_articles(real_fixtures))
    print(f"✅ Digital-News + DAZN Free News IT: +{len(eventi) - dn_before} eventi")

    lba_evs = scarica_lba_tv_free(real_fixtures)
    pm_evs = scarica_pallamanotv(real_fixtures)
    ev_evs = scarica_eurovisionsport()
    rugby_evs, rugby_fx = scarica_federugby_serie_a_elite()
    if real_fixtures is not None and rugby_fx:
        real_fixtures.extend(rugby_fx)
    rp_json_evs = _scarica_raiplay_palinsesto_json()
    qstv_evs = _scarica_questaseratv_it()
    st_evs = _scarica_supertennis_palinsesto(real_fixtures)
    eventi.extend(lba_evs + pm_evs + ev_evs + rugby_evs + rp_json_evs + qstv_evs + st_evs)

    LAST_IT_STATS.clear()
    LAST_IT_STATS.update({
        "oa_sport": oa_count, "fisi": len(fisi_evs), "sportitalia": len(si_evs),
        "datasport": ds_count, "digital_news_dazn": len(eventi) - dn_before,
        "lba_cielo": len(lba_evs), "eurovision": len(ev_evs),
        "raiplay_html": len(rp_json_evs), "questaseratv": len(qstv_evs),
    })
    print(f"✅ Guide Italiane: {len(eventi)} eventi IT totali, {len(tv8_differite)} differite TV8")
    return eventi, tv8_differite, tv8_dirette, it_dates


def scarica_raiplay_sport():
    risultati = []
    try:
        r_dir = http_get("https://www.raiplay.it/dirette.json", timeout=14, impersonate=True)
        if r_dir.status_code == 200 and r_dir.text.strip().startswith("{"):
            for item in r_dir.json().get("contents", []):
                ch_name = (item.get("channel") or item.get("name") or "").strip()
                if not re.search(r"rai\s*play\s*sport\s*[123]|rai\s*sport|rai\s*2", ch_name, re.I) or is_channel_blocked(ch_name, "Italia"):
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
                    sport = classifica_sport(tit, f"{tit} {desc}", "sport" in ch_name.lower(), paese="Italia", canale=ch_name)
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
    print("🇷🇴 Controllo Digi Sport RO (TV 1-4 + Exclusiv online - FREE)...")
    for url in ("https://www.digisport.ro/program-tv", "https://www.digisport.ro/program-tv/exclusiv-online", "https://www.digisport.ro/live"):
        try:
            r = http_get(url, timeout=18)
            if r.status_code != 200:
                continue
            cur_date = NOW.astimezone(BUCHAREST_TZ).date()
            cur_ch = ("Digi Sport Online", "https://www.digisport.ro/live", "free", False) if "exclusiv-online" in url else None
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                line = re.sub(r"\s+", " ", raw).strip()
                if not line:
                    continue
                low = line.lower()
                if "exclusiv online" in low or "live video" in low:
                    cur_ch = ("Digi Sport Online", "https://www.digisport.ro/live", "free", False)
                    continue
                m_ds = re.match(r"^digi\s*sport\s*([1-4])\b", low)
                if m_ds and len(line) < 35 and "exclusiv-online" not in url:
                    idx = m_ds.group(1)
                    cur_ch = (f"Digi Sport {idx}", f"https://www.digisport.ro/live/digisport-{idx}", "free", True)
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
                has_live = (not is_epg_ch) or bool(re.search(LIVE_WORDS_REGEX, low))
                if is_epg_ch and re.search(REPLAY_REGEX, low):
                    continue
                sport = classifica_sport(titolo, titolo, True, paese="Romania", canale=ch_name)
                if not sport:
                    continue
                dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BUCHAREST_TZ).astimezone(ROME_TZ)
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(titolo, "", "", "", sport, "Romania", dt=dt_it)
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Romania", "canale": ch_name, "link": ch_link, "tipo": ch_tipo, "_live": has_live, "_raw": titolo, "_epg": is_epg_ch})
        except Exception:
            pass
    print(f"✅ Digi Sport RO Ufficiale: {len(risultati)} eventi")
    return risultati


def _emit_ev(risultati, seen, dt_ev, sport, comp, ev_tit, paese, canale, link, tipo="free", raw="", live=True, extra=None):
    if is_channel_blocked(canale, paese) or not (MIN_DT <= dt_ev <= MAX_DT):
        return
    k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), paese, canale, ev_tit.lower())
    if k not in seen:
        seen.add(k)
        item = {"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_tit, "paese": paese, "canale": canale, "link": link, "tipo": tipo, "_live": live, "_raw": raw or f"{comp} {ev_tit}"}
        if extra:
            item.update(extra)
        risultati.append(item)


def scarica_rsi_play():
    risultati, seen = [], set()
    print("🇨🇭 Controllo SRG SSR Play Svizzera (solo RSI La 2 / RSI Play)...")
    items = []
    ch_link = "https://www.rsi.ch/play/tv/sport"
    try:
        r = http_get("https://il.srgssr.ch/integrationlayer/2.0/rsi/mediaList/video/scheduledLivestreams?pageSize=60", headers={"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"}, timeout=16)
        if r.status_code == 200:
            items.extend(r.json().get("mediaList", []))
    except Exception:
        pass
    if not items:
        try:
            r = http_get(ch_link, timeout=16)
            sc = BeautifulSoup(r.text, "html.parser").find("script", id="__NEXT_DATA__") if r.status_code == 200 else None
            if sc and sc.string:
                def walk(o):
                    if isinstance(o, dict):
                        if "title" in o and ("validFrom" in o or "date" in o or "startDate" in o):
                            items.append(o)
                        for v in o.values():
                            walk(v)
                    elif isinstance(o, list):
                        for v in o:
                            walk(v)
                walk(json.loads(sc.string))
        except Exception:
            pass
    for it in items:
        if not isinstance(it, dict):
            continue
        title = re.sub(r"^(?:FOOTBALL|SKI(?:\s+ALPIN)?|TENNIS|BASKET(?:BALL)?|HOCKEY|VOLLEYBALL|HANDBALL)\s+", "", _norm_apos(it.get("title")), flags=re.I).strip()
        lead = _norm_apos(it.get("lead") or it.get("description")).strip()
        cat = _norm_apos((it.get("category") or {}).get("title", "") if isinstance(it.get("category"), dict) else ((it.get("show") or {}).get("title", "") if isinstance(it.get("show"), dict) else "")).strip()
        raw_dt = it.get("validFrom") or it.get("startDate") or it.get("date") or ""
        if not title or not raw_dt:
            continue
        ch_meta = json.dumps(it.get("channel") or "", ensure_ascii=False).lower()
        if re.search(r"\b(?:la\s*1|la1)\b", ch_meta):
            continue
        ch_name = "RSI La 2" if re.search(r"\b(?:la\s*2|la2)\b", ch_meta) else "RSI Play"
        try:
            dt = datetime.fromisoformat(raw_dt.replace("Z", "+00:00")).astimezone(ROME_TZ)
        except Exception:
            continue
        sport = classifica_sport(f"{title} {cat}".strip(), f"{title} {cat} {lead}".strip(), True, paese="Svizzera", cats_text=cat, canale=ch_name)
        if sport:
            comp, ev_clean = arricchisci_epg(title, cat, lead, cat, sport, "Svizzera", dt=dt)
            _emit_ev(risultati, seen, dt, sport, comp, ev_clean, "Svizzera", ch_name, "https://www.rsi.ch/play/tv" if ch_name == "RSI La 2" else ch_link, "free", f"{title} {cat} {lead}")
    print(f"✅ Svizzera RSI (RSI La 2 / RSI Play): {len(risultati)} eventi")
    return risultati


def scarica_rtp_play():
    risultati, seen = [], set()
    mesi_pt = {"jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6, "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12}
    print("🇵🇹 Controllo RTP Play (EPG JSON + Direto + RTP Desporto)...")
    now_pt = NOW.astimezone(LISBON_TZ)
    for ch_id, ch_name, ch_link in ((1, "RTP 1", "https://www.rtp.pt/play/direto/rtp1"), (8, "RTP 2", "https://www.rtp.pt/play/direto/rtp2"), (3, "RTP 3", "https://www.rtp.pt/play/direto/rtp3")):
        for off in (0, 1, 2):
            d_pt = (now_pt + timedelta(days=off)).date()
            try:
                r = http_get(f"https://www.rtp.pt/EPG/json/rtp-channels-page/list-grid/tv/{ch_id}/{d_pt.strftime('%d-%m-%Y')}/lis", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept": "application/json"}, timeout=12, impersonate=True)
                if r.status_code != 200 or not r.text.strip().startswith("{"):
                    continue
                pr = r.json().get("result") or r.json()
                slots = [it for part in (pr.values() if isinstance(pr, dict) else [pr]) if isinstance(part, list) for it in part]
                for item in slots:
                    if not isinstance(item, dict):
                        continue
                    tit, desc, date_s = (item.get("name") or item.get("title") or "").strip(), (item.get("description") or "").strip(), (item.get("date") or "").strip()
                    m_dt = re.search(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})", date_s)
                    if not tit or not m_dt:
                        continue
                    dt_it = datetime(int(m_dt.group(1)), int(m_dt.group(2)), int(m_dt.group(3)), int(m_dt.group(4)), int(m_dt.group(5)), tzinfo=LISBON_TZ).astimezone(ROME_TZ)
                    full_t = f"{tit} {desc}".strip()
                    has_live = bool(re.search(LIVE_WORDS_REGEX, full_t.lower()))
                    if (re.search(REPLAY_REGEX, full_t.lower()) and not has_live) or (not has_live and (dt_it.hour < 9 or dt_it.hour >= 23)):
                        continue
                    sport = classifica_sport(tit, full_t, False, paese="Portogallo", canale=ch_name)
                    if sport and sport != "Match Sconosciuto":
                        comp, ev_clean = arricchisci_epg(tit, "", desc, "", sport, "Portogallo", dt=dt_it)
                        _emit_ev(risultati, seen, dt_it, sport, comp, ev_clean, "Portogallo", ch_name, ch_link, "free", full_t, has_live or extract_team_pair_py(tit) is not None)
            except Exception:
                pass
    try:
        r_dir = http_get("https://www.rtp.pt/play/direto", timeout=16, impersonate=True)
        if r_dir.status_code == 200:
            for a in BeautifulSoup(r_dir.text, "html.parser").find_all("a", href=True):
                href = urljoin("https://www.rtp.pt/", a["href"])
                txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                if "/play/direto/" not in href.lower() or len(txt) < 8 or re.search(r"antena\s*[123]|not[íi]cias|madeira|a[çc]ores|[áa]frica|mem[óo]ria|zig\s*zag|sorteio", txt.lower()):
                    continue
                m_hm = re.search(r"\b(\d{1,2})\s*[hH:]\s*(\d{2})\b", txt)
                if m_hm and 0 <= int(m_hm.group(1)) <= 23:
                    dt_ev = now_pt.replace(hour=int(m_hm.group(1)), minute=int(m_hm.group(2)), second=0, microsecond=0).astimezone(ROME_TZ)
                elif re.search(r"\b(?:em\s+direto|direto|ao\s+vivo|live)\b", txt, re.I):
                    dt_ev = NOW
                else:
                    continue
                tit_clean = re.sub(r"(?:^|\s)(?:\d{0,2}\s*[hH:]\s*\d{2}|[hH]\d{2})\s*[-–—]?\s*", " ", txt).strip(" -–—•")
                sport = classifica_sport(tit_clean, tit_clean, "rtpdesporto" in href.lower(), paese="Portogallo", canale="RTP Play")
                if sport and sport != "Match Sconosciuto":
                    comp, ev_clean = arricchisci_epg(tit_clean, "", "", "", sport, "Portogallo", dt=dt_ev)
                    _emit_ev(risultati, seen, dt_ev, sport, comp, ev_clean, "Portogallo", "RTP Play", href, "free", tit_clean)
    except Exception:
        pass
    for idx in range(1, 6):
        url = f"https://www.rtp.pt/play/direto/rtpdesporto{idx}"
        try:
            r = http_get(url, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
            for ln in _extract_html_lines(r.text):
                md = re.search(r"(\d{1,2})\s+(?:de\s+)?(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\b[^0-9]{0,12}(\d{1,2})\s*[hH:]\s*(\d{2})\s*(.+)$", ln, re.I)
                m_h = re.search(r"(?:hoje|em\s+direto)\s*[-–—:,]?\s*(\d{1,2})\s*[hH:]\s*(\d{2})\s*(.+)$", ln, re.I) if not md else None
                if not md and not m_h:
                    continue
                if md:
                    m_num, d_day, hh, mm, tit = mesi_pt[md.group(2).lower()], int(md.group(1)), int(md.group(3)), int(md.group(4)), md.group(5)
                    yr = now_pt.year + (1 if now_pt.month == 12 and m_num == 1 else 0)
                else:
                    yr, m_num, d_day, hh, mm, tit = now_pt.year, now_pt.month, now_pt.day, int(m_h.group(1)), int(m_h.group(2)), m_h.group(3)
                tit = re.split(r"\s+(?:Ver\s+em\s+direto|Direto|Live)\b", re.sub(r"^(?:\d{0,2}\s*[hH:]\s*\d{2}|[hH]\d{2})\s*[-–—]?\s*", "", tit), maxsplit=1, flags=re.I)[0].strip()
                sport = classifica_sport(tit, ln, True, paese="Portogallo", canale="RTP Play")
                if sport:
                    dt_it = datetime(yr, m_num, d_day, hh, mm, tzinfo=LISBON_TZ).astimezone(ROME_TZ)
                    comp, ev_clean = arricchisci_epg(tit, ln if "europeu" in ln.lower() or "mundial" in ln.lower() else "", "", "", sport, "Portogallo", dt=dt_it)
                    _emit_ev(risultati, seen, dt_it, sport, comp, ev_clean, "Portogallo", "RTP Play", url, "free", ln)
        except Exception:
            pass
    print(f"✅ RTP Play: {len(risultati)} eventi")
    return risultati


def scarica_destination_calcio(real_fixtures=None):
    risultati, seen, by_sb = [], set(), {}
    for fx in (real_fixtures or []):
        if fx.get("sport") == "Calcio" and fx.get("comp") == "Serie BKT":
            for pk in fx.get("keys_list", []):
                by_sb.setdefault(pk, []).append(fx)
    try:
        r_wp = http_get("https://destinationcalcio.com/wp-json/wp/v2/posts?search=Destination+Calcio+TV&orderby=date&order=desc&per_page=5", timeout=14)
        if r_wp.status_code == 200 and r_wp.text.strip().startswith("["):
            for p in r_wp.json():
                txt = BeautifulSoup(p.get("content", {}).get("rendered", ""), "html.parser").get_text("\n")
                for ln in txt.splitlines():
                    pair = extract_team_pair_py(ln)
                    if pair and pair in by_sb:
                        for fx in by_sb[pair]:
                            _emit_ev(risultati, seen, fx["dt"], "Calcio", "Serie BKT", f"{fx['t1']} - {fx['t2']}", "Europa", "Destination Calcio TV", "https://tv.destinationcalcio.com/", "free", f"Serie BKT {fx['t1']} - {fx['t2']}")
    except Exception:
        pass
    print(f"✅ Destination Calcio TV (Serie BKT): {len(risultati)} eventi")
    return risultati
```
