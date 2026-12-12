import concurrent.futures
import gzip
import io
import json
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from urllib.parse import urljoin
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
import requests
from dati_tv import *
from fonti_italia_eu import (
    scarica_albania_sport,
    scarica_arena_sport_ufficiale,
    scarica_ct_sport_plus,
    scarica_dazn_free_multi,
    scarica_destination_calcio,
    scarica_digisport_ro_online,
    scarica_ehf_handball_calendar,
    scarica_epcr_rugby_calendar,
    scarica_ertflix_gr,
    scarica_euroleague_tv_listings,
    scarica_guide_italiane,
    scarica_raiplay_sport,
    scarica_rsi_play,
    scarica_rtp_play,
    scarica_rtve_play,
    scarica_sporteurope_free,
    scarica_uk_live_sources,
)
from fonti_mondo import (
    scarica_abema_e_dazn_jp,
    scarica_auvaromaia_br,
    scarica_azerbaijan,
    scarica_cbc_sports_ca,
    scarica_cricket_fixtures,
    scarica_footyassist_backup,
    scarica_fotmob_multi_e_livesoccertv,
    scarica_futebolnatv_br,
    scarica_futnatv_br,
    scarica_gfesporte_br,
    scarica_icc_tv_cricket,
    scarica_idman_az,
    scarica_livesportsontv_usa_canada,
    scarica_mantosdofutebol_br,
    scarica_olimpiadatododia_br,
    scarica_plus_fifa_free,
    scarica_portal_midia_esporte_br,
    scarica_qazsport_kz,
    scarica_sporekrani_tr,
    scarica_streamlister_fast,
    scarica_sudafrica_free,
    scarica_worldsoccertalk_usa,
    scarica_xsports_br,
    scarica_youtube_streams,
)

STORICO_FILE = "storico_eventi.json"
MANUAL_BOX_FILE = "manual_events.json"
DUBAI_TZ = ZoneInfo("Asia/Dubai")
ALLOWED_PAY_COUNTRIES = {
    "Italia", "Germania", "Francia", "Inghilterra", "Spagna", "USA",
    "Romania", "Portogallo", "Polonia", "Turchia", "Rep. Ceca",
    "Ungheria", "Serbia", "Croazia", "Bosnia", "Albania", "Grecia",
}
STREAMING_MULTI_CHANS = {
    "NOW", "DAZN IT", "Discovery+", "HBO Max IT", "Prime Video IT", "Disney+ IT",
    "Ligue 1+", "Canal+", "RTL", "BBC iPlayer", "Prime Video UK", "CBC Sports (Stream)",
    "RaiPlay", "Tubi MX", "Tubi Centroamérica", "ESPN", "ESPN2",
}
ASIAN_COUNTRIES = {
    "Indonesia", "Corea del Sud", "Malesia", "Singapore", "Filippine",
    "Hong Kong", "Vietnam", "Thailandia", "Giappone", "India", "Kazakistan",
}
AMERICAS_OCEANIA_COUNTRIES = {
    "USA", "Canada", "Brasile", "Messico", "Argentina", "Uruguay", "Cile",
    "Colombia", "Perù", "Ecuador", "Costa Rica", "Rep. Dominicana",
    "El Salvador", "Panama", "Honduras", "Guatemala", "Australia", "Nuova Zelanda",
}
EURO_WINTER_VENUES_RE = re.compile(
    r"\b(?:hochfilzen|annecy|le\s+grand[- ]bornan[dr]|val\s+d['’]?is[èe]re|val\s+gardena|alta\s+badia|madonna\s+di\s+campiglio|"
    r"cortina|kronplatz|bormio|tarvisio|anterselva|antholz|val\s+thorens|arosa|san\s+candido|innichen|reiteralm|titisee(?:-neustadt)?|"
    r"st\.?\s*moritz|adelboden|wengen|crans[- ]montana|davos|scuol|carezza|lenzerheide|engelberg|zermatt|klosters|"
    r"kitzb[üu]hel|schladming|s[öo]lden|gurgl|flachau|lienz|semmering|saalbach|zauchensee|bad\s+gastein|innsbruck|igls|bergisel|"
    r"garmisch|oberhof|ruhpolding|oberstdorf|willingen|klingenthal|winterberg|altenberg|kranjska\s+gora|rogla|planica|"
    r"[öo]stersund|ostersund|[åa]re|idre|lillehammer|oslo|holmenkollen|kvitfjell|trondheim|stavanger|levi|ruka|kuusamo|kontiolahti|"
    r"nov[ée]\s+m[ěe]sto|nove\s+mesto|pokljuka|heerenveen|wis[łl]a|wisla|zakopane|sigulda|vikersund|bansko|sierra\s+nevada|soldeu|la\s+plagne|cervinia|chur|dobbiaco|toblach|val\s+di\s+fiemme)\b",
    re.I,
)
ASIAN_WINTER_VENUES_RE = re.compile(
    r"\b(?:chongqing|pechino|beijing|peking|pekinie|cina|china|snow\s+ruyi|zhangjiakou|chongli|secret\s+garden|mylin|harbin|shanghai|sapporo|giappone|japan|corea|korea|pyeongchang|yanqing)\b",
    re.I,
)

_EPG_LOCAL = threading.local()


def _get_epg_session():
    s = getattr(_EPG_LOCAL, "sess", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0"})
        _EPG_LOCAL.sess = s
    return s


def _clean_ch_name(name):
    s = re.sub(r"^\s*\[[^\]]+\]\s*", "", name or "").strip()
    return re.sub(r"^(?:IT|DE|FR|ES|UK|DK|FI|NL|NO|PL|SE):\s*", "", s, flags=re.I).strip()


def _is_foreign_domestic(ch_name, paese):
    low = (ch_name or "").lower()
    return any(home != paese and re.search(pat, low) for home, pat in CROSS_BORDER_DOMESTIC_RE.items())


def carica_storico_match():
    past_items = []
    if not os.path.exists(STORICO_FILE):
        return past_items
    cutoff = MIN_DT - timedelta(days=14)
    try:
        with open(STORICO_FILE, "r", encoding="utf-8") as f:
            for item in json.load(f):
                try:
                    dt = datetime.strptime(f"{item['data']} {item['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)
                    if cutoff <= dt <= MAX_DT and item.get("pair"):
                        past_items.append({"dt": dt, "sport": item.get("sport", ""), "pair": tuple(item["pair"]), "comp": item.get("comp", "")})
                except Exception:
                    pass
        print(f"🗄️ Caricati {len(past_items)} match dallo storico anti-repliche (14 gg)")
    except Exception as e:
        print(f"⚠️ Errore lettura {STORICO_FILE}: {e}")
    return past_items


def salva_storico_match(real_fixtures, finali, past_history=None):
    cutoff = MIN_DT - timedelta(days=14)
    seen, out = set(), []

    def add_rec(dt_ev, sp, pair_t, comp=""):
        if not dt_ev or not sp or not pair_t or len(pair_t) != 2 or dt_ev < cutoff or dt_ev > MAX_DT:
            return
        k = (dt_ev.strftime("%Y-%m-%d"), sp, tuple(sorted(pair_t)))
        if k in seen:
            return
        seen.add(k)
        out.append({"data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"), "sport": sp, "pair": list(k[2]), "comp": comp})

    for item in (past_history or []):
        add_rec(item["dt"], item["sport"], item["pair"], item.get("comp", ""))
    for fx in real_fixtures:
        if fx.get("sport") and fx.get("keys_list") and fx.get("comp") != "__EXCLUDED__":
            add_rec(fx["dt"], fx["sport"], fx["keys_list"][0], fx.get("comp", ""))
    for ev in finali:
        p = extract_team_pair_py(ev.get("evento", ""))
        if p and ev.get("sport"):
            try:
                dt_ev = datetime.strptime(f"{ev['data']} {ev['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)
            except Exception:
                continue
            add_rec(dt_ev, ev["sport"], p, ev.get("competizione", ""))
    try:
        with open(STORICO_FILE, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"⚠️ Errore salvataggio {STORICO_FILE}: {e}")


def _scarica_calendari_volley(start_ref):
    out, seen_v = [], set()
    mesi_it = {
        "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6,
        "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
    }
    mesi_en = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}

    def add_v(dt_v, comp_v, t1, t2):
        if not dt_v or not (start_ref <= dt_v <= MAX_DT):
            return
        t1_it, t2_it = traduci_squadra_it(t1), traduci_squadra_it(t2)
        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
        if len(k1) < 2 or len(k2) < 2 or k1 == k2:
            return
        pair = tuple(sorted((k1, k2)))
        uk = (dt_v.strftime("%Y-%m-%d %H:%M"), comp_v, pair)
        if uk in seen_v:
            return
        seen_v.add(uk)
        out.append({"dt": dt_v, "sport": "Pallavolo", "comp": comp_v, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set()})

    try:
        r_lv = http_get("https://www.legavolley.it/category/coppe-europee/", timeout=12)
        if r_lv.status_code == 200:
            art_urls = []
            for a in BeautifulSoup(r_lv.text, "html.parser").find_all("a", href=True):
                h = urljoin("https://www.legavolley.it/", a["href"])
                if "champions" in h.lower() and "/202" in h.lower() and h not in art_urls:
                    art_urls.append(h)
            for u in art_urls[:2]:
                rp = http_get(u, timeout=12)
                if rp.status_code != 200:
                    continue
                lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(rp.text, "html.parser").get_text("\n").splitlines() if x.strip()]
                cur_d = None
                for ln in lines:
                    md = re.search(r"(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+(202\d)[^0-9]{0,12}(\d{1,2})[.:](\d{2})", ln.lower())
                    if md:
                        try:
                            cur_d = datetime(int(md.group(3)), mesi_it[md.group(2)], int(md.group(1)), int(md.group(4)), int(md.group(5)), tzinfo=ROME_TZ)
                        except Exception:
                            cur_d = None
                        continue
                    if cur_d and (" - " in ln or " – " in ln):
                        p = re.split(r"\s+[-–—]\s+", re.sub(r"\s*\([A-Z]{3}\)", "", ln), maxsplit=1)
                        if len(p) == 2 and len(p[0]) <= 40 and len(p[1]) <= 40:
                            add_v(cur_d, "Champions League Maschile", p[0], p[1])
                            cur_d = None
    except Exception:
        pass

    for lv_url, lv_comp in (("https://www.legavolley.it/calendario/", "SuperLega"), ("https://www.legavolleyfemminile.it/calendario/", "Serie A1 Femminile")):
        try:
            r = http_get(lv_url, timeout=12)
            if r.status_code != 200:
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = NOW.date()
            for i, ln in enumerate(lines):
                md = re.search(r"(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\s+(202\d)", ln.lower())
                if md:
                    try:
                        cur_date = datetime(int(md.group(3)), mesi_it[md.group(2)], int(md.group(1))).date()
                    except Exception:
                        pass
                mt = re.search(r"\b(?:ore\s+)?(\d{1,2})[.:](\d{2})\b", ln.lower())
                if mt and i >= 2:
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    if not (10 <= hh <= 23 and 0 <= mm <= 59):
                        continue
                    ctx_blk = " ".join(lines[max(0, i - 3):min(len(lines), i + 2)])
                    m_vs = re.search(r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.' -]{3,35})\s+(?:0\s*[-–]\s*0|[-–—]|vs\.?)\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÿ0-9.' -]{3,35})", ctx_blk)
                    if m_vs:
                        add_v(datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ROME_TZ), lv_comp, m_vs.group(1), m_vs.group(2))
        except Exception:
            pass

    try:
        r_cev_idx = http_get("https://www-old.cev.eu/", timeout=12)
        cev_urls = {}
        if r_cev_idx.status_code == 200:
            for a in BeautifulSoup(r_cev_idx.text, "html.parser").find_all("a", href=True):
                txt_a = (a.get_text(" ", strip=True) or "").lower()
                if ("champions league" in txt_a or "cev cup" in txt_a) and ("2027" in txt_a or "2026" in txt_a):
                    cu = urljoin("https://www-old.cev.eu/", a["href"])
                    if "cev cup" in txt_a:
                        comp_cev = "CEV Cup Femminile" if "women" in txt_a else ("CEV Cup Maschile" if "men" in txt_a else "CEV Cup")
                    else:
                        comp_cev = "Champions League Femminile" if ("women" in txt_a or "women" in cu.lower()) else ("Champions League Maschile" if ("men" in txt_a or "men" in cu.lower()) else "Champions League")
                    cev_urls[cu] = comp_cev
        for cu, comp_cev in list(cev_urls.items())[:10]:
            rc = http_get(cu, timeout=12)
            if rc.status_code != 200:
                continue
            sp = BeautifulSoup(rc.text, "html.parser")
            h1_low = (sp.find("h1").get_text(" ", strip=True) if sp.find("h1") else "").lower()
            if "cev cup" in comp_cev.lower() or "cev cup" in h1_low:
                comp_eff = "CEV Cup Femminile" if "women" in h1_low else ("CEV Cup Maschile" if re.search(r"\bmen\b", h1_low) else comp_cev)
            else:
                comp_eff = "Champions League Femminile" if "women" in h1_low else ("Champions League Maschile" if re.search(r"\bmen\b", h1_low) else comp_cev)
            for tr in sp.find_all("tr"):
                cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in tr.find_all(["td", "th"])]
                txt_r = " | ".join(cols)
                mdt = re.search(r"(\d{1,2})[./](\d{1,2})(?:[./](202\d))?[^0-9]{1,8}(\d{1,2}):(\d{2})", txt_r)
                if not mdt or len(cols) < 4:
                    continue
                yr = int(mdt.group(3)) if mdt.group(3) else (NOW.year + (1 if NOW.month == 12 and int(mdt.group(2)) == 1 else 0))
                try:
                    dt_c = datetime(yr, int(mdt.group(2)), int(mdt.group(1)), int(mdt.group(4)), int(mdt.group(5)), tzinfo=ROME_TZ)
                except Exception:
                    continue
                teams = [c for c in cols if 3 <= len(c) <= 45 and not re.search(r"^\d|CLV|/|:", c)]
                if len(teams) >= 2:
                    add_v(dt_c, comp_eff, teams[0], teams[1])
    except Exception:
        pass

    for vw_slug, vw_comp in (("club-world-championship-women", "Mondiale per Club Femminile"), ("club-world-championship-men", "Mondiale per Club Maschile")):
        try:
            rv = http_get(f"https://en.volleyballworld.com/volleyball/competitions/{vw_slug}/schedule/", timeout=14, impersonate=True)
            if rv.status_code != 200:
                continue
            spv = BeautifulSoup(rv.text, "html.parser")
            for sc in spv.find_all("script"):
                st = sc.string or ""
                if "matches" in st.lower() and ("startDate" in st or "matchDateUtc" in st or "utcDate" in st):
                    for m_js in re.finditer(r'\{[^{}]*"(?:matchDateUtc|startDate|utcDate)"\s*:\s*"([^"]+)"[^{}]*\}', st):
                        try:
                            dt_vw = datetime.fromisoformat(m_js.group(1).replace("Z", "+00:00")).astimezone(ROME_TZ)
                        except Exception:
                            continue
                        blk = st[max(0, m_js.start() - 400):min(len(st), m_js.end() + 400)]
                        names = re.findall(r'"(?:teamName|name|shortName)"\s*:\s*"([^"]{2,40})"', blk)
                        if len(names) >= 2:
                            add_v(dt_vw, vw_comp, names[0], names[1])
            lines_vw = [re.sub(r"\s+", " ", x).strip() for x in spv.get_text("\n").splitlines() if x.strip()]
            cur_d = NOW.date()
            for i, ln in enumerate(lines_vw):
                md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", ln.lower())
                if md and len(ln) < 35:
                    m_num = mesi_en[md.group(2)]
                    yr = NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)
                    try:
                        cur_d = datetime(yr, m_num, int(md.group(1))).date()
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})$", ln)
                if mt and i >= 1 and i + 1 < len(lines_vw):
                    t1, t2 = lines_vw[i - 1], lines_vw[i + 1]
                    if 2 <= len(t1) <= 38 and 2 <= len(t2) <= 38 and not re.search(r"\d{1,2}:\d{2}|pool|round|match", f"{t1} {t2}".lower()):
                        add_v(datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ), vw_comp, t1, t2)
        except Exception:
            pass
    return out


def _scarica_bcl_calendar(start_ref):
    out = []
    mesi_en = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
    try:
        r = http_get("https://www.championsleague.basketball/en/games", timeout=14, impersonate=True)
        if r.status_code == 200:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_d = NOW.date()
            for i, ln in enumerate(lines):
                md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", ln.lower())
                if md and len(ln) < 35:
                    m_num = mesi_en[md.group(2)]
                    yr = NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)
                    try:
                        cur_d = datetime(yr, m_num, int(md.group(1))).date()
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})$", ln)
                if mt and i >= 1 and i + 1 < len(lines):
                    t1, t2 = lines[i - 1], lines[i + 1]
                    if 2 <= len(t1) <= 35 and 2 <= len(t2) <= 35 and not re.search(r"\d{1,2}:\d{2}", f"{t1} {t2}"):
                        dt_b = datetime(cur_d.year, cur_d.month, cur_d.day, int(mt.group(1)), int(mt.group(2)), tzinfo=ROME_TZ)
                        if start_ref <= dt_b <= MAX_DT:
                            k1, k2 = norm_team_py(t1), norm_team_py(t2)
                            if len(k1) >= 3 and len(k2) >= 3 and k1 != k2:
                                out.append({"dt": dt_b, "sport": "Basket & NBA", "comp": "Basketball Champions League", "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
    except Exception:
        pass
    return out


def _parse_euroleague_dt(dt_s, home_team=""):
    s = (dt_s or "").strip()
    if not s:
        return None
    if re.search(r"(?:Z|[+-]\d{2}:?\d{2})$", s):
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(ROME_TZ)
        except Exception:
            return None
    try:
        naive = datetime.fromisoformat(s[:19])
    except Exception:
        return None
    hl = (home_team or "").lower()
    if "dubai" in hl:
        tz_src = DUBAI_TZ
    elif any(k in hl for k in ("fenerbah", "efes", "besiktas", "beşiktaş", "turk telekom", "bahcesehir", "bursaspor", "karsiyaka")):
        tz_src = TR_TZ
    elif any(k in hl for k in ("panathinaikos", "olympiacos", "aris", "paok", "aek", "promitheas", "zalgiris", "lietkabelis", "maccabi", "hapoel")):
        tz_src = ATHENS_TZ
    else:
        tz_src = ROME_TZ
    return naive.replace(tzinfo=tz_src).astimezone(ROME_TZ)


def scarica_calendari_reali():
    print("📅 Scarico calendari reali (ESPN + OpenLigaDB + FotMob + EuroLeague/ACB/BCL + Volley + EHF Handball + EPCR Rugby + Cricket)...")
    leagues = [
        ("soccer/ita.1", "Calcio", "Serie A"), ("soccer/ita.coppa_italia", "Calcio", "Coppa Italia"), ("soccer/ita.2", "Calcio", "Serie BKT"),
        ("soccer/eng.1", "Calcio", "Premier League"), ("soccer/eng.fa", "Calcio", "FA Cup"), ("soccer/eng.league_cup", "Calcio", "Coppa di Lega Inglese"),
        ("soccer/esp.1", "Calcio", "LaLiga"), ("soccer/esp.copa_del_rey", "Calcio", "Coppa del Re"),
        ("soccer/ger.1", "Calcio", "Bundesliga"), ("soccer/ger.dfb_pokal", "Calcio", "Coppa di Germania"),
        ("soccer/fra.1", "Calcio", "Ligue 1"), ("soccer/fra.coupe_de_france", "Calcio", "Coppa di Francia"),
        ("soccer/por.1", "Calcio", "Liga Portugal"), ("soccer/por.taca.portugal", "Calcio", "Coppa di Portogallo"),
        ("soccer/ned.1", "Calcio", "Eredivisie"), ("soccer/ned.cup", "Calcio", "Coppa d'Olanda"),
        ("soccer/bel.1", "Calcio", "Campionato Belga"), ("soccer/sco.1", "Calcio", "Scottish Premiership"),
        ("soccer/tur.1", "Calcio", "Campionato Turco"), ("soccer/tur.cup", "Calcio", "Coppa di Turchia"),
        ("soccer/aus.1", "Calcio", "A-League Men"),
        ("soccer/uefa.champions", "Calcio", "Champions League"), ("soccer/uefa.europa", "Calcio", "Europa League"),
        ("soccer/uefa.europa.conf", "Calcio", "Conference League"), ("soccer/uefa.nations", "Calcio", "Nations League"),
        ("soccer/uefa.euro", "Calcio", "Europei"), ("soccer/uefa.euroq", "Calcio", "Qualificazioni Europei"),
        ("soccer/fifa.worldq.uefa", "Calcio", "Qualificazioni Mondiali"), ("soccer/fifa.friendly", "Calcio", "Amichevole"),
        ("soccer/fifa.world", "Calcio", "Mondiali"), ("soccer/fifa.world.u17", "Calcio", "Mondiali Under 17"), ("soccer/fifa.world.u20", "Calcio", "Mondiali Under 20"),
        ("soccer/fifa.intercontinental", "Calcio", "FIFA Intercontinental Cup"), ("soccer/fifa.cwc", "Calcio", "FIFA Intercontinental Cup"),
        ("soccer/bra.1", "Calcio", "Brasileirão"), ("soccer/bra.copa_do_brasil", "Calcio", "Coppa del Brasile"),
        ("soccer/arg.1", "Calcio", "Campionato Argentino"), ("soccer/arg.copa", "Calcio", "Coppa d'Argentina"),
        ("soccer/conmebol.libertadores", "Calcio", "Coppa Libertadores"), ("soccer/conmebol.sudamericana", "Calcio", "Coppa Sudamericana"),
        ("basketball/nba", "Basket & NBA", "NBA"),
        ("football/nfl", "Football Americano", "NFL"), ("football/college-football", "College Football", "NCAA Football"),
        ("hockey/nhl", "Hockey su ghiaccio", "NHL"), ("tennis/atp", "Tennis", "ATP"), ("tennis/wta", "Tennis", "WTA"),
        ("rugby/270557", "Rugby", "United Rugby Championship"), ("rugby/271937", "Rugby", "Champions Cup"), ("rugby/272073", "Rugby", "Challenge Cup"),
        ("rugby/270559", "Rugby", "Top 14"), ("rugby/267979", "Rugby", "Premiership Rugby"), ("rugby/180659", "Rugby", "Sei Nazioni"),
        ("mma/ufc", "UFC & MMA", "UFC"),
        ("racing/f1", "Formula 1", "Formula 1"),
    ]
    start_ref = MIN_DT - timedelta(days=10)
    months = sorted({(start_ref + timedelta(days=d)).strftime("%Y%m") for d in range(18)})
    date_range_str = f"{start_ref.strftime('%Y%m%d')}-{MAX_DT.strftime('%Y%m%d')}"
    fixtures, sess = [], requests.Session()
    sess.headers.update({"User-Agent": HEADERS["User-Agent"]})

    def parse_espn_events(data, sport, comp_lbl):
        out = []
        for ev in data.get("events", []):
            if sport in ("UFC & MMA", "Formula 1"):
                dt_raw, ev_name = ev.get("date") or "", (ev.get("name") or "").strip()
                if not dt_raw or not ev_name:
                    continue
                try:
                    dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                except Exception:
                    continue
                if start_ref <= dt_rome <= MAX_DT:
                    out.append({"dt": dt_rome, "sport": sport, "comp": comp_lbl, "t1": ev_name, "t2": "", "keys_list": [], "team_keys": set(), "nets": set()})
                continue

            if sport == "Tennis" and ev.get("groupings"):
                tourn_name = (ev.get("name") or comp_lbl).strip()
                for grp in ev.get("groupings", []):
                    for comp in grp.get("competitions", []):
                        dt_raw = comp.get("date") or ev.get("date") or ""
                        competitors = comp.get("competitors") or []
                        if not dt_raw or len(competitors) < 2:
                            continue
                        t1 = ((competitors[0].get("athlete") or {}).get("displayName") or "").strip()
                        t2 = ((competitors[1].get("athlete") or {}).get("displayName") or "").strip()
                        if not t1 or not t2:
                            continue
                        try:
                            dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        except Exception:
                            continue
                        if start_ref <= dt_rome <= MAX_DT:
                            k_full = tuple(sorted((norm_team_py(t1), norm_team_py(t2))))
                            ln1, ln2 = norm_team_py(t1.split()[-1]), norm_team_py(t2.split()[-1])
                            keys_t = {k_full}
                            if len(ln1) >= 3 and len(ln2) >= 3 and ln1 != ln2:
                                keys_t.add(tuple(sorted((ln1, ln2))))
                            out.append({"dt": dt_rome, "sport": "Tennis", "comp": tourn_name, "t1": t1, "t2": t2, "keys_list": list(keys_t), "team_keys": {ln1, ln2}, "nets": set()})
                continue

            dt_raw, comps = ev.get("date") or "", ev.get("competitions") or []
            if not dt_raw or not comps or len(comps[0].get("competitors") or []) < 2:
                continue
            c0 = comps[0]
            competitors = c0["competitors"]
            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            ht, at = home.get("team") or {}, away.get("team") or {}
            t1 = (ht.get("displayName") or ht.get("shortDisplayName") or ht.get("name") or "").strip()
            t2 = (at.get("displayName") or at.get("shortDisplayName") or at.get("name") or "").strip()
            if not t1 or not t2 or t1.upper() == "TBD" or t2.upper() == "TBD":
                continue
            nets = set()
            for br in (c0.get("broadcasts") or []):
                for nm in (br.get("names") or []):
                    if nm:
                        nets.add(str(nm).strip().upper())
            for gb in (c0.get("geoBroadcasts") or []):
                nm = ((gb.get("media") or {}).get("shortName") or "").strip()
                if nm:
                    nets.add(nm.upper())
            try:
                dt_rome = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(ROME_TZ)
            except Exception:
                continue
            if start_ref <= dt_rome <= MAX_DT:
                k_full = tuple(sorted((norm_team_py(t1), norm_team_py(t2))))
                s1, s2 = (ht.get("shortDisplayName") or ht.get("name") or t1), (at.get("shortDisplayName") or at.get("name") or t2)
                keys_set = {k_full, tuple(sorted((norm_team_py(s1), norm_team_py(s2))))}
                t_keys = {norm_team_py(t1), norm_team_py(t2), norm_team_py(s1), norm_team_py(s2)}
                if sport in ("Basket & NBA", "Hockey su ghiaccio", "Football Americano"):
                    loc1, loc2 = norm_team_py(ht.get("location") or ""), norm_team_py(at.get("location") or "")
                    if len(loc1) >= 3 and len(loc2) >= 3 and loc1 != loc2:
                        keys_set.add(tuple(sorted((loc1, loc2))))
                        t_keys.update({loc1, loc2})
                if sport == "Rugby":
                    n1 = {norm_team_py(x) for x in (t1, s1, ht.get("name") or "") if len(norm_team_py(x)) >= 4}
                    n2 = {norm_team_py(x) for x in (t2, s2, at.get("name") or "") if len(norm_team_py(x)) >= 4}
                    for a in n1:
                        for b in n2:
                            if a != b:
                                keys_set.add(tuple(sorted((a, b))))
                    t_keys.update(n1 | n2)
                out.append({"dt": dt_rome, "sport": sport, "comp": comp_lbl, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": list(keys_set), "team_keys": t_keys, "nets": nets})
        return out

    def fetch_espn(path, sport, comp_lbl, date_param):
        out = []
        try:
            r = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?dates={date_param}&limit=250", timeout=(6, 12))
            if r.ok:
                out.extend(parse_espn_events(r.json(), sport, comp_lbl))
            if not out and (date_param == NOW.strftime("%Y%m") or path.startswith(("rugby/", "mma/", "racing/"))):
                r2 = sess.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard?limit=200", timeout=(6, 12))
                if r2.ok:
                    out.extend(parse_espn_events(r2.json(), sport, comp_lbl))
        except Exception:
            pass
        return out

    espn_tasks = [(p, s, c, dp) for p, s, c in leagues for dp in ([date_range_str] if p.startswith(("rugby/", "mma/", "racing/")) else months)]
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=14)
    futs = {ex.submit(fetch_espn, p, s, c, dp): f"{p}({dp})" for p, s, c, dp in espn_tasks}
    done, not_done = concurrent.futures.wait(futs, timeout=70)
    for fut in done:
        try:
            fixtures.extend(fut.result())
        except Exception:
            pass
    if not_done:
        print(f"⚠️ Timeout ESPN calendari ({len(not_done)}): {', '.join(futs[f] for f in list(not_done)[:6])}")
    ex.shutdown(wait=False, cancel_futures=True)

    for ol_slug, ol_comp in (("bl1", "Bundesliga"), ("dfb", "Coppa di Germania")):
        try:
            r = sess.get(f"https://api.openligadb.de/getmatchdata/{ol_slug}", timeout=(6, 12))
            if r.ok:
                for mt in r.json():
                    utc_s, t1, t2 = mt.get("matchDateTimeUTC") or "", ((mt.get("team1") or {}).get("teamName") or "").strip(), ((mt.get("team2") or {}).get("teamName") or "").strip()
                    if not utc_s or not t1 or not t2:
                        continue
                    dt_rome = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                    if start_ref <= dt_rome <= MAX_DT:
                        k1, k2 = norm_team_py(t1), norm_team_py(t2)
                        fixtures.append({"dt": dt_rome, "sport": "Calcio", "comp": ol_comp, "t1": traduci_squadra_it(t1), "t2": traduci_squadra_it(t2), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
        except Exception:
            pass

    def fetch_fotmob_day(day_dt):
        out = []
        try:
            r = http_get(f"https://www.fotmob.com/api/data/matches?date={day_dt.strftime('%Y%m%d')}&timezone=UTC", timeout=14, impersonate=True)
            if r.status_code != 200 or not r.text.strip().startswith("{"):
                return out
            for lg in (r.json().get("leagues") or []):
                lg_name, ccode = (lg.get("name") or "").strip(), (lg.get("ccode") or "").upper()
                low_lg = lg_name.lower()
                is_ita_serie_b = (ccode == "ITA" and bool(re.search(r"\bserie\s*b(?:kt)?\b", low_lg)))
                is_excl = (
                    (not is_ita_serie_b and re.search(SECONDA_DIVISIONE_REGEX, low_lg) and not re.search(r"\b(?:u-?17|under\s*17|u-?20|under\s*20)\b", low_lg))
                    or (ccode == "BRA" and bool(re.search(r"\b(?:serie|série)\s*[bc]\b", low_lg)))
                    or (ccode == "ENG" and re.search(r"\b(?:championship|league\s+one|league\s+two|national\s+league|wsl)\b", low_lg))
                    or (ccode == "ESP" and re.search(r"\b(?:primera\s+federaci|segunda\s+federaci|rfef)\b", low_lg))
                    or (ccode == "TUR" and re.search(r"\b(?:1\.\s*lig|2\.\s*lig|3\.\s*lig)\b", low_lg))
                    or (ccode in ("POL", "DEN", "CYP", "SVK", "ROU", "COL", "MNE", "SUI", "BIH", "NIR", "WAL", "ALB", "KOS") and not re.search(EURO_CUPS_REGEX, low_lg) and not re.search(r"\b(?:libertadores|sudamericana|copa\s+am[ée]rica|intercontinental|challenger\s+cup)\b", low_lg))
                    or (ccode == "INT" and re.search(r"\b(?:youth\s+league|u-?19|u-?21|u-?23)\b", low_lg))
                    or bool(re.search(CALCIO_FEMMINILE_REGEX, low_lg))
                )
                if is_excl:
                    comp_it = "__EXCLUDED__"
                elif is_ita_serie_b:
                    comp_it = "Serie BKT"
                elif ccode == "HUN":
                    comp_it = "Campionato Ungherese"
                elif ccode == "AUS" and "a-league" in low_lg:
                    comp_it = "A-League Men"
                elif re.search(r"intercontinental|challenger\s+cup", low_lg):
                    comp_it = "FIFA Intercontinental Cup"
                else:
                    comp_it = next((lbl for pat, lbl in COMP_PATTERNS if re.search(pat, low_lg, re.I)), lg_name)
                for mt in (lg.get("matches") or []):
                    h, a = ((mt.get("home") or {}).get("name") or "").strip(), ((mt.get("away") or {}).get("name") or "").strip()
                    utc_s = ((mt.get("status") or {}).get("utcTime") or mt.get("time") or "").strip()
                    if not h or not a or "T" not in utc_s:
                        continue
                    try:
                        dt_rome = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                    except Exception:
                        continue
                    if start_ref <= dt_rome <= MAX_DT:
                        k1, k2 = norm_team_py(h), norm_team_py(a)
                        if len(k1) >= 2 and len(k2) >= 2:
                            out.append({"dt": dt_rome, "sport": "Calcio", "comp": comp_it, "t1": traduci_squadra_it(h), "t2": traduci_squadra_it(a), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
        except Exception:
            pass
        return out

    ex_fm = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    fm_futs = {ex_fm.submit(fetch_fotmob_day, start_ref + timedelta(days=d)): (start_ref + timedelta(days=d)).strftime("%Y-%m-%d") for d in range(18)}
    done_fm, not_done_fm = concurrent.futures.wait(fm_futs, timeout=45)
    for fut in done_fm:
        try:
            fixtures.extend(fut.result())
        except Exception:
            pass
    if not_done_fm:
        print(f"⚠️ Timeout FotMob calendari ({len(not_done_fm)}): {', '.join(fm_futs[f] for f in not_done_fm)}")
    ex_fm.shutdown(wait=False, cancel_futures=True)

    seas_yr = NOW.year if NOW.month >= 8 else NOW.year - 1
    for code, comp_lbl in (("E", "Eurolega"), ("U", "Eurocup")):
        try:
            r = http_get(f"https://api-live.euroleague.net/v2/competitions/{code}/seasons/{code}{seas_yr}/games?limit=500", timeout=14)
            if r.status_code == 200 and r.text.strip().startswith(("{", "[")):
                data = r.json()
                games = data.get("data", []) if isinstance(data, dict) else data
                for g in games:
                    dt_s = (g.get("utcDate") or g.get("date") or "").strip()
                    h, a = ((g.get("local") or {}).get("club") or {}).get("name") or "", ((g.get("road") or {}).get("club") or {}).get("name") or ""
                    if not dt_s or not h or not a:
                        continue
                    dt_rome = _parse_euroleague_dt(dt_s, h)
                    if dt_rome and start_ref <= dt_rome <= MAX_DT:
                        t1_it, t2_it = traduci_squadra_it(h), traduci_squadra_it(a)
                        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
                        k1_raw, k2_raw = norm_team_py(h), norm_team_py(a)
                        keys_b = {tuple(sorted((k1, k2))), tuple(sorted((k1_raw, k2_raw)))}
                        fixtures.append({"dt": dt_rome, "sport": "Basket & NBA", "comp": comp_lbl, "t1": t1_it, "t2": t2_it, "keys_list": list(keys_b), "team_keys": {k1, k2, k1_raw, k2_raw}, "nets": set()})
        except Exception:
            pass

    mesi_es = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
    try:
        r_acb = http_get("https://www.acb.com/calendario", timeout=15)
        if r_acb.status_code == 200:
            lines_acb = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r_acb.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_d = NOW.date()
            for i, ln in enumerate(lines_acb):
                md_a = re.search(r"\b(\d{1,2})/(\d{1,2})/(202\d)\b", ln)
                md_es = re.search(r"\b(\d{1,2})\s+(?:de\s+)?(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)(?:\s+(?:de\s+)?(202\d))?\b", ln.lower())
                if md_a:
                    try:
                        cur_d = datetime(int(md_a.group(3)), int(md_a.group(2)), int(md_a.group(1))).date()
                    except Exception:
                        pass
                    continue
                if md_es:
                    yr_e = int(md_es.group(3)) if md_es.group(3) else (NOW.year + (1 if NOW.month == 12 and mesi_es[md_es.group(2)] == 1 else 0))
                    try:
                        cur_d = datetime(yr_e, mesi_es[md_es.group(2)], int(md_es.group(1))).date()
                    except Exception:
                        pass
                    continue
                mt_a = re.match(r"^(\d{1,2}):(\d{2})$", ln)
                if mt_a and i >= 1 and i + 1 < len(lines_acb):
                    h_a, a_a = lines_acb[i - 1], lines_acb[i + 1]
                    if 2 <= len(h_a) <= 35 and 2 <= len(a_a) <= 35 and not re.search(r"^\d+$|\d{1,2}:\d{2}|jornada|final|movistar|dazn", f"{h_a} {a_a}".lower()):
                        dt_a = datetime(cur_d.year, cur_d.month, cur_d.day, int(mt_a.group(1)), int(mt_a.group(2)), tzinfo=ROME_TZ)
                        if start_ref <= dt_a <= MAX_DT:
                            k1, k2 = norm_team_py(h_a), norm_team_py(a_a)
                            if len(k1) >= 3 and len(k2) >= 3:
                                fixtures.append({"dt": dt_a, "sport": "Basket & NBA", "comp": "Liga Endesa", "t1": traduci_squadra_it(h_a), "t2": traduci_squadra_it(a_a), "keys_list": [tuple(sorted((k1, k2)))], "team_keys": {k1, k2}, "nets": set()})
    except Exception:
        pass

    fixtures.extend(_scarica_bcl_calendar(start_ref))
    fixtures.extend(_scarica_calendari_volley(start_ref))
    fixtures.extend(scarica_ehf_handball_calendar(start_ref))
    fixtures.extend(scarica_epcr_rugby_calendar(start_ref))
    fixtures.extend(scarica_cricket_fixtures(start_ref))
    print(f"✅ Calendari reali base caricati: {len(fixtures)} partite")
    return fixtures


def _is_tv8_differita(date_str, sport, title_low, has_live, dt, tv8_differite, tv8_dirette):
    if re.search(r"\bdifferit|\breplica\b|\bsintesi\b|\bhighlights\b|\bhiglights\b", title_low):
        return True
    mins = dt.hour * 60 + dt.minute
    for d_str, sp_l, o_l in tv8_dirette:
        if d_str == date_str and (not sp_l or sp_l == sport) and abs(mins - (int(o_l[:2]) * 60 + int(o_l[3:]))) <= 60:
            return False
    for d_str, sp_d, o_d, info_d in tv8_differite:
        if d_str != date_str:
            continue
        if o_d and abs(mins - (int(o_d[:2]) * 60 + int(o_d[3:]))) <= 75:
            return True
        if sport in ("Formula 1", "MotoGP") and (sp_d == sport or sport.lower().replace(" ", "") in info_d.replace(" ", "")):
            return True
        if sport == "Calcio" and ("calcio" in info_d or "europa league" in info_d or "conference" in info_d):
            return True
    if sport in ("Formula 1", "MotoGP") and not has_live:
        return True
    if sport == "Calcio" and not has_live and (dt.hour >= 22 or dt.hour < 18):
        return True
    return False


def scarica_epg_paesi(tv8_differite=None, tv8_dirette=None, it_events=None, it_dates=None):
    risultati = []
    tv8_differite, tv8_dirette = tv8_differite or [], tv8_dirette or []
    it_events, it_dates = it_events or [], it_dates or set()
    NO_ARCHIVE_SPORTS = {"Formula 1", "MotoGP", "Atletica", "Nuoto", "Vela", "Snooker & Darts", "Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio", "Ciclismo", "Golf", "Tennis", "Tiro a Segno"}
    WINTER_SPORTS_SET = {"Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio"}
    STRICT_TITLE_LIVE_CHANS = {
        "Sky Sports F1", "Sky Sport F1", "Sky Sport MotoGP", "Sky Sport Golf", "Sky Sport Tennis", "Sky Sport Tennis DE",
        "DAZN 1 PT", "DAZN 2 PT", "DAZN 3 PT", "DAZN 4 PT", "DAZN 5 PT", "DAZN 6 PT",
        "DAZN 1 ES", "DAZN 2 ES", "DAZN 3 ES", "DAZN 4 ES", "DAZN F1 ES",
        "DAZN 1 DE", "DAZN 2 DE", "DAZN 1 IT", "DAZN 2 IT",
    }

    def parse_single_feed(paese_key, cfg, epg_url):
        paese_base = cfg.get("paese_label", paese_key)
        allow_auto = cfg.get("allow_auto", True)
        is_fast = cfg.get("is_fast", False)
        ids_map, alias_map = {}, {}
        for nome_can, info in cfg["canali"].items():
            paese_eff0 = info.get("paese_override", paese_base)
            if is_channel_blocked(nome_can, paese_eff0):
                continue
            val = (nome_can, info["link"], paese_eff0, info.get("sport_only", False), info.get("tipo", "free"), False)
            for cid_raw in info.get("ids", []):
                ids_map[cid_raw.strip().lower()] = val
            for al in info.get("alias", []):
                alias_map[re.sub(r"\s+", " ", al.strip().lower())] = val

        local_res = []
        try:
            resp = _get_epg_session().get(epg_url, timeout=(6, 14))
            if resp.status_code == 404:
                return local_res, 0
            resp.raise_for_status()
        except Exception:
            return local_res, 0

        matched_ids, count, root, auto_chans = {}, 0, None, set()
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(resp.content)) as gz:
                for event_xml, elem in ET.iterparse(gz, events=("start", "end")):
                    if event_xml == "start":
                        if root is None:
                            root = elem
                        continue
                    if elem.tag == "channel":
                        cid = elem.attrib.get("id", "")
                        cid_low = cid.strip().lower()
                        if cid_low in ids_map:
                            matched_ids[cid] = ids_map[cid_low]
                        else:
                            found_dn, raw_first = "", ""
                            for dn in elem.findall("display-name"):
                                raw_dn_orig = re.sub(r"^\s*\[[^\]]+\]\s*", "", dn.text or "").strip()
                                raw_dn = _clean_ch_name(raw_dn_orig)
                                k = re.sub(r"\s+", " ", raw_dn.lower())
                                if not raw_first and raw_dn_orig:
                                    raw_first = raw_dn_orig
                                if not found_dn and raw_dn:
                                    found_dn = raw_dn
                                if k in alias_map:
                                    if re.match(r"^(?:DE|FR|ES|UK|DK|FI|NL|NO|PL|SE):\s*", raw_dn_orig, re.I) and paese_base == "Europa":
                                        break
                                    matched_ids[cid] = alias_map[k]
                                    break
                            if cid not in matched_ids and allow_auto and found_dn:
                                if re.match(r"^(?:DE|FR|ES|UK|DK|FI|NL|NO|PL|SE):\s*", raw_first, re.I) and paese_base == "Europa":
                                    elem.clear()
                                    continue
                                clean_dn = re.sub(r"\s+(?:hd|fhd|uhd|4k)\s*$", "", found_dn, flags=re.I).strip()
                                low_dn = f"{clean_dn} {found_dn}".lower()
                                if not is_channel_blocked(clean_dn, paese_base) and not re.search(AUTO_EXCLUDE_CHANNEL_RE, low_dn) and not _is_foreign_domestic(clean_dn, paese_base):
                                    is_sp, tipo_a, link_a = infer_auto_channel_meta(clean_dn, paese_base)
                                    if tipo_a == "free" and (is_fast or is_sp):
                                        matched_ids[cid] = (clean_dn, link_a, paese_base, is_sp, "free", True)
                        elem.clear()
                    elif elem.tag == "programme":
                        cid = elem.attrib.get("channel", "")
                        if cid in matched_ids:
                            s = (elem.attrib.get("start") or "").strip()
                            if s and " " not in s:
                                s = s[:14] + " +0000"
                            try:
                                dt = datetime.strptime(s, "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
                            except Exception:
                                dt = None
                            if dt and MIN_DT <= dt <= MAX_DT:
                                title, sub_title, desc = (elem.findtext("title") or "").strip(), (elem.findtext("sub-title") or "").strip(), (elem.findtext("desc") or "").strip()
                                cats = " ".join((c.text or "") for c in elem.findall("category"))
                                if elem.find("previously-shown") is None and not re.search(NON_SPORT_CATS_REGEX, f"{title} {sub_title} {cats} {desc[:200]}".lower()):
                                    nc, lk, paese_eff, sport_only, tipo_ch, is_auto = matched_ids[cid]
                                    if is_channel_blocked(nc, paese_eff):
                                        elem.clear()
                                        continue
                                    if is_auto and is_fast and not sport_only and "sports" not in cats.lower():
                                        elem.clear()
                                        continue
                                    title_sub, full_text = f"{title} {sub_title}".strip(), f"{title} {sub_title} {cats} {desc}".strip()
                                    low_txt = full_text.lower()
                                    desc_live_head = re.sub(r"\b(?:emisi[óo]n\s+en\s+directo\s+de\s+teledeporte|programaci[óo]n\s+en\s+directo)\b", "", desc[:220].lower())
                                    live_src = f"{title} {sub_title}".lower() if nc in STRICT_TITLE_LIVE_CHANS else f"{title} {sub_title} {desc_live_head}".lower()
                                    has_live = bool(re.search(LIVE_WORDS_REGEX, live_src))
                                    has_title_live = bool(re.search(LIVE_WORDS_REGEX, f"{title} {sub_title}".lower()))

                                    skip = False
                                    if is_auto and not is_fast and not has_live:
                                        skip = True
                                    elif paese_eff == "Portogallo" and nc.startswith("DAZN ") and not has_live:
                                        skip = True
                                    elif nc.startswith("Digi Sport ") and re.search(r"patinaj|pattinaggio|figure\s+skating", low_txt) and not has_title_live:
                                        skip = True
                                    elif nc in ("Eurosport 1 DE", "Eurosport 2 DE", "Eurosport 1 IT", "Eurosport 2 IT") and not has_live:
                                        skip = True
                                    elif nc == "TVP Sport" and (re.search(REPLAY_REGEX, low_txt) or not has_live):
                                        skip = True
                                    elif nc in ("Sky Sport F1", "Sky Sports F1", "Sky Sport MotoGP", "Sky Sport Golf", "Sky Sport Tennis", "Sky Sport Tennis DE") and not has_live:
                                        skip = True
                                    elif nc.startswith("Arena Fight") and not has_live:
                                        skip = True
                                    elif nc == "SuperTennis" and dt.hour < 9 and not has_live:
                                        skip = True
                                    elif nc == "SuperTennis" and not has_live and ((extract_team_pair_py(title_sub) is None and not re.search(r"\b(?:atp|wta|next\s+gen|davis|united\s+cup|billie\s+jean)\b", low_txt)) or re.search(REPLAY_REGEX, low_txt)):
                                        skip = True
                                    elif nc == "Rai Sport" and (dt.hour < 8 or dt.hour >= 23) and not has_live:
                                        skip = True
                                    elif nc in ("Sky Sport Mix DE", "Sky Sport Top Event") and not has_live and re.search(r"\b(?:formula\s*1|formel\s*1|\bf1\b|motogp|moto\s*[23]|superbike)\b", low_txt):
                                        skip = True

                                    if not skip:
                                        sport = classifica_sport(title_sub, full_text, sport_only, paese=paese_eff, cats_text=cats, canale=nc)
                                        if sport and title and not (is_auto and sport == "Match Sconosciuto"):
                                            d_str, mins_day, low_all = dt.strftime("%Y-%m-%d"), dt.hour * 60 + dt.minute, low_txt
                                            if mins_day < 510 and not has_live:
                                                is_night_us = bool(re.search(r"\b(?:nfl|nba|nhl|lnh|eishockey|mlb|ufc|usa|giappone|tokyo|japan|china|cina|chongqing|pechino|beijing|copper\s+mountain|killington|beaver\s+creek|aspen|qatar|brasile|argentin|cricket|australia|perth|melbourne|sydney|brisbane|adelaide|pyeongchang|yanqing|secret\s+garden|zhangjiakou)\b", low_all))
                                                is_team_pair = (paese_eff in ASIAN_COUNTRIES or paese_eff in AMERICAS_OCEANIA_COUNTRIES) and extract_team_pair_py(title_sub) is not None and not re.search(REPLAY_REGEX, low_all)
                                                is_asian_day = paese_eff in ASIAN_COUNTRIES and not re.search(REPLAY_REGEX, low_all) and bool(re.search(r"\b(?:motogp|formula\s*1|champions|europa|mondiali|world\s+cup|asian|afc|vnl|isu|cricket|test)\b", low_all))
                                                is_winter_early = sport in WINTER_SPORTS_SET and not re.search(REPLAY_REGEX, low_all) and (ASIAN_WINTER_VENUES_RE.search(low_all) or mins_day >= 480)
                                                if not (is_night_us or is_team_pair or is_asian_day or is_winter_early):
                                                    continue

                                            if sport in WINTER_SPORTS_SET and mins_day < 480 and EURO_WINTER_VENUES_RE.search(low_all) and not ASIAN_WINTER_VENUES_RE.search(low_all):
                                                pass
                                            elif nc == "TV8" and _is_tv8_differita(d_str, sport, f"{title} {sub_title} {desc}".lower(), has_live, dt, tv8_differite, tv8_dirette):
                                                pass
                                            elif sport == "Tiro a Segno" and (not has_live or dt.hour >= 20 or dt.hour < 8):
                                                pass
                                            elif nc in ("Das Erste", "ZDF") and sport in WINTER_SPORTS_SET and not has_live and (dt.hour < 9 or dt.hour > 20 or re.search(REPLAY_REGEX, low_all)):
                                                pass
                                            elif nc == "Das Erste" and "sportschau" in title.lower() and sport not in WINTER_SPORTS_SET and not has_live:
                                                pass
                                            elif paese_eff == "Italia" and tipo_ch == "pay" and not has_live and sport in NO_ARCHIVE_SPORTS:
                                                pass
                                            elif sport == "Pallamano" and (dt.hour < 9 or dt.hour >= 23):
                                                pass
                                            elif sport == "Ciclismo" and (not has_live or dt.hour < 9 or dt.hour >= 20):
                                                pass
                                            elif sport == "Baseball" and NOW.month in (11, 12, 1, 2) and not has_live:
                                                pass
                                            elif sport in ("Formula 1", "MotoGP") and not has_live and nc not in ("Sky Sport F1 DE", "Sky Sports F1") and (dt.hour < 11 or dt.hour >= 22 or dt.weekday() in (0, 1, 2, 3)):
                                                pass
                                            elif sport == "MotoGP" and nc in ("RSI La 1", "RSI La 2", "DF1") and re.search(r"\bmoto\s*3\b", f"{title} {sub_title}".lower()) and dt.hour >= 14:
                                                pass
                                            elif sport == "Calcio" and 0 <= dt.hour < 12 and not has_live and paese_eff not in ASIAN_COUNTRIES and not re.search(r"\b(?:argentin|boca|river|racing|independiente|san lorenzo|brasile|brasil|flamengo|palmeiras|botafogo|corinthians|sao paulo|libertadores|sudamericana|a-?league|auckland|sydney)\b", low_all):
                                                pass
                                            elif nc in ("Sportitalia", "SoloCalcio") and sport == "Calcio" and re.search(r"\b(?:premier\s+league|champions\s+league|europa\s+league|conference\s+league|bundesliga|laliga|la\s+liga|ligue\s*1|eredivisie|serie\s+a|serie\s+b|coppa\s+italia|fa\s+cup|dfb)\b", low_all):
                                                pass
                                            else:
                                                title_eff = title
                                                if (is_fast or sport_only) and not extract_team_pair_py(f"{title} {sub_title}"):
                                                    m_desc_fast = estrai_match_da_testo(desc[:320])
                                                    if m_desc_fast:
                                                        title_eff = m_desc_fast
                                                comp, ev_fin = arricchisci_epg(title_eff, sub_title, desc, cats, sport, paese_eff, dt=dt)
                                                if is_auto:
                                                    auto_chans.add(nc)
                                                local_res.append({
                                                    "data": d_str, "ora": dt.strftime("%H:%M"),
                                                    "sport": sport, "competizione": comp, "evento": ev_fin,
                                                    "paese": paese_eff, "canale": nc, "link": lk,
                                                    "tipo": tipo_ch, "_live": has_live or (nc in ("Das Erste", "ZDF") and sport in WINTER_SPORTS_SET),
                                                    "_raw": full_text, "_epg": True, "_fast": is_fast,
                                                })
                                                count += 1
                        elem.clear()
                        if root is not None:
                            root.clear()
        except Exception:
            pass
        if auto_chans:
            print(f"🆕 Auto-scoperti canali FREE ({paese_key}): {sorted(auto_chans)}")
        return local_res, count

    def process_feed(paese_key, cfg):
        t0 = time.monotonic()
        print(f"📡 Scarico guida TV per {paese_key}...")
        res, cnt = parse_single_feed(paese_key, cfg, cfg["epg_url"])
        if cnt == 0 and cfg.get("epg_fallback_url"):
            res, cnt = parse_single_feed(paese_key, cfg, cfg["epg_fallback_url"])
        elif paese_key == "USA" and cfg.get("epg_fallback_url"):
            res_fb, _ = parse_single_feed(paese_key, cfg, cfg["epg_fallback_url"])
            us_extra = [x for x in res_fb if x["canale"] in ("FOX Deportes", "ESPN Deportes")]
            if us_extra:
                res.extend(us_extra)
                cnt += len(us_extra)
        elif paese_key == "Turchia" and cfg.get("epg_fallback_url") and not any(x["canale"].startswith("S Sport") for x in res):
            res_fb, _ = parse_single_feed(paese_key, cfg, cfg["epg_fallback_url"])
            ss_extra = [x for x in res_fb if x["canale"].startswith("S Sport")]
            if ss_extra:
                res.extend(ss_extra)
                cnt += len(ss_extra)
        elif paese_key == "Romania" and cfg.get("epg_fallback_url") and not any(x["canale"] in ("TVR 1", "TVR 2", "TVR Sport", "Pro TV") for x in res):
            res_fb, _ = parse_single_feed(paese_key, cfg, cfg["epg_fallback_url"])
            ro_extra = [x for x in res_fb if x["canale"] in ("TVR 1", "TVR 2", "TVR Sport", "Pro TV")]
            if ro_extra:
                res.extend(ro_extra)
                cnt += len(ro_extra)
        elif paese_key == "Brasile (Extra)" and cfg.get("epg_fallback_url"):
            res_fb, _ = parse_single_feed(paese_key, cfg, cfg["epg_fallback_url"])
            br_extra = [x for x in res_fb if x["canale"] in ("TV Cultura", "RedeTV!", "TV Brasil", "Xsports")]
            if br_extra:
                res.extend(br_extra)
                cnt += len(br_extra)
        elapsed = time.monotonic() - t0
        if cnt > 0:
            print(f"✅ {paese_key}: trovati {cnt} eventi")
        return paese_key, elapsed, res

    fast_chans_global = {
        "Yahoo Sports Network": {"link": "https://www.yahoosports.tv/", "tipo": "free", "sport_only": True, "alias": ["yahoo! sports network", "yahoo sports network", "yahoo sports"], "ids": ["yahoo!.sports.network.plex", "yahoo.sports.network.plex", "yahoo.sports.network"]},
        "FanDuel TV Extra": {"link": "https://www.fanduel.com/watch", "tipo": "free", "sport_only": True, "alias": ["fanduel tv extra", "fanduel tv", "fanduel extra"], "ids": ["fanduel.tv.extra.plex", "fanduel-tv-extra"]},
        "CBS Sports Golazo": {"link": "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "tipo": "free", "sport_only": True, "alias": ["cbs sports golazo network", "cbs sports golazo"], "ids": ["cbs.sports.golazo.network.plex", "cbs-sports-golazo-network"]},
        "beIN SPORTS XTRA": {"link": "https://www.beinsports.com/en-us/bein-sports-xtra", "tipo": "free", "sport_only": True, "alias": ["bein sports xtra", "bein sports xtra en espanol", "bein sports xtra en español", "bein sports xtra ñ"], "ids": ["bein.sports.xtra.plex", "bein-sports-xtra"]},
        "FIFA+": {"link": "https://www.plus.fifa.com/", "tipo": "free", "sport_only": True, "alias": ["fifa+", "fifa plus", "fifa+ en español"], "ids": ["fifa+.plex", "fifa.plus"]},
        "Telemundo Deportes Ahora": {"link": "https://www.youtube.com/@deportes", "tipo": "free", "sport_only": True, "alias": ["telemundo deportes ahora"], "ids": ["telemundo.deportes.ahora.plex"]},
        "Fubo Sports Network": {"link": "https://www.fubosportsnetwork.com/", "tipo": "free", "sport_only": True, "alias": ["fubo sports network", "fubo sports"], "ids": ["fubo.sports.network.plex", "fubo-sports-network"]},
        "Tennis Channel 2": {"link": "https://www.tennischannel.com/", "tipo": "free", "sport_only": True, "alias": ["tennis channel 2", "the tennis channel 2", "t2"], "ids": ["tennis.channel.2.plex", "t2.plex"]},
        "Roku Sports Channel": {"link": "https://therokuchannel.roku.com/", "tipo": "free", "sport_only": True, "alias": ["roku sports channel", "the roku sports channel"], "ids": ["roku.sports.channel"]},
        "Eurovision Sport": {"link": "https://eurovisionsport.com/", "tipo": "free", "sport_only": True, "alias": ["eurovision sport", "it: eurovision sport"]},
        "Sportface": {"link": "https://www.sportface.it/", "tipo": "free", "sport_only": True, "paese_override": "Italia", "alias": ["sportface", "sportface tv", "it: sportface"]},
        "Sportitalia": {"link": "https://www.sportitalia.it/", "tipo": "free", "sport_only": True, "paese_override": "Italia", "alias": ["sportitalia", "sportitalia hd"]},
        "SoloCalcio": {"link": "https://www.sportitalia.it/", "tipo": "free", "sport_only": True, "paese_override": "Italia", "alias": ["solocalcio", "solo calcio", "sportitalia solocalcio"]},
        "Pluto TV Sports": {"link": "https://pluto.tv/", "tipo": "free", "sport_only": True, "alias": ["pluto tv sports", "pluto sports", "pluto tv deportes", "deportes pluto", "telefe deportes"]},
    }

    feeds = dict(PAESI_TV)
    feeds["USA (Plex Free)"] = {"paese_label": "USA", "is_fast": True, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz", "canali": fast_chans_global}
    feeds["DistroTV Free"] = {"paese_label": "USA", "is_fast": True, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_DISTROTV1.xml.gz", "canali": fast_chans_global}
    feeds["Whale TV+ Free"] = {"paese_label": "USA", "is_fast": True, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_WHALETVPLUS1.xml.gz", "canali": fast_chans_global}
    feeds["Roku USA Free"] = {"paese_label": "USA", "is_fast": True, "epg_url": "https://i.mjh.nz/Roku/all.xml.gz", "canali": fast_chans_global}
    feeds["Plex Global Free"] = {"paese_label": "USA", "is_fast": True, "epg_url": "https://i.mjh.nz/Plex/all.xml.gz", "canali": fast_chans_global}
    feeds["FanDuel Free USA"] = {"paese_label": "USA", "is_fast": True, "allow_auto": False, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_FANDUEL1.xml.gz", "canali": {"FanDuel TV Extra": fast_chans_global["FanDuel TV Extra"]}}
    feeds["Rakuten TV Free"] = {"paese_label": "Europa", "is_fast": True, "epg_url": "https://epgshare01.online/epgshare01/epg_ripper_RAKUTEN1.xml.gz", "canali": fast_chans_global}

    for f_key, f_lbl, slug in (
        ("Pluto TV USA", "USA", "us"), ("Pluto TV Italia", "Italia", "it"), ("Pluto TV UK", "Inghilterra", "gb"),
        ("Pluto TV Canada", "Canada", "ca"), ("Pluto TV Germania", "Germania", "de"), ("Pluto TV Francia", "Francia", "fr"),
        ("Pluto TV Spagna", "Spagna", "es"), ("Pluto TV Messico", "Messico", "mx"),
        ("Pluto TV Brasile", "Brasile", "br"),
    ):
        feeds[f_key] = {"paese_label": f_lbl, "is_fast": True, "epg_url": f"https://i.mjh.nz/PlutoTV/{slug}.xml.gz", "canali": fast_chans_global}

    for f_key, f_lbl, slug in (
        ("Samsung TV+ USA", "USA", "us"), ("Samsung TV+ Canada", "Canada", "ca"), ("Samsung TV+ UK", "Inghilterra", "gb"),
        ("Samsung TV+ Italia", "Italia", "it"), ("Samsung TV+ Germania", "Germania", "de"), ("Samsung TV+ Francia", "Francia", "fr"),
        ("Samsung TV+ Spagna", "Spagna", "es"), ("Samsung TV+ Austria", "Austria", "at"),
    ):
        feeds[f_key] = {"paese_label": f_lbl, "is_fast": True, "epg_url": f"https://i.mjh.nz/SamsungTVPlus/{slug}.xml.gz", "canali": fast_chans_global}

    for f_key, f_lbl, slug in (
        ("Plex UK", "Inghilterra", "gb"), ("Plex Canada", "Canada", "ca"), ("Plex Australia", "Australia", "au"),
        ("Plex Spagna", "Spagna", "es"), ("Plex Francia", "Francia", "fr"), ("Plex Messico", "Messico", "mx"),
    ):
        feeds[f_key] = {"paese_label": f_lbl, "is_fast": True, "epg_url": f"https://i.mjh.nz/Plex/{slug}.xml.gz", "canali": fast_chans_global}

    feed_times = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=18)
    futs = {ex.submit(process_feed, p_key, cfg): p_key for p_key, cfg in feeds.items()}
    done, not_done = concurrent.futures.wait(futs, timeout=120)
    for fut in done:
        try:
            pk, el_s, res = fut.result()
            feed_times.append((el_s, pk, len(res)))
            risultati.extend(res)
        except Exception:
            pass
    if not_done:
        print(f"⚠️ Timeout globale EPG ({len(not_done)}): {', '.join(futs[f] for f in list(not_done)[:8])}")
    ex.shutdown(wait=False, cancel_futures=True)
    slow_epg = [(el_s, pk, cnt) for el_s, pk, cnt in sorted(feed_times, reverse=True)[:5] if el_s >= 6.0]
    if slow_epg:
        print("🐢 Feed EPG più lenti:", ", ".join(f"{pk}({el_s:.1f}s/{cnt}ev)" for el_s, pk, cnt in slow_epg))
    return risultati

def carica_manuali():
    eventi, nascosti = [], []
    today_s = NOW.strftime("%Y-%m-%d")

    def _add_if_valid(ev):
        if ev.get("data", "") < today_s:
            return
        if ev.get("sport") in ("College Basket (NCAA)", "Badminton", "Triathlon") or (ev.get("sport") == "Programmi & Magazine" and ev.get("paese") != "DAZN Free Italia"):
            return
        if BANNED_EVENT_RE.search(f"{ev.get('sport', '')} {ev.get('competizione', '')} {ev.get('evento', '')}"):
            return
        if is_channel_blocked(ev.get("canale", ""), ev.get("paese", "")):
            return
        ev.setdefault("tipo", "free")
        ev["_live"] = True
        eventi.append(ev)

    if os.path.exists("eventi_manuali.json"):
        try:
            with open("eventi_manuali.json", "r", encoding="utf-8") as f:
                for ev in json.load(f):
                    if isinstance(ev, dict):
                        _add_if_valid(ev)
        except Exception as e:
            print(f"⚠️ Errore lettura eventi_manuali.json: {e}")

    if os.path.exists(MANUAL_BOX_FILE):
        try:
            with open(MANUAL_BOX_FILE, "r", encoding="utf-8") as f:
                box = json.load(f)
                if isinstance(box, dict):
                    for ev in (box.get("aggiunti") or []):
                        if isinstance(ev, dict):
                            _add_if_valid(ev)
                    for h in (box.get("nascosti") or []):
                        if isinstance(h, dict):
                            d_h = h.get("data", "")
                            if not d_h or d_h >= today_s:
                                nascosti.append(h)
        except Exception as e:
            print(f"⚠️ Errore lettura {MANUAL_BOX_FILE}: {e}")

    if eventi or nascosti:
        print(f"✍️ Manuali caricati: {len(eventi)} aggiunti, {len(nascosti)} regole nascoste")
    return eventi, nascosti


def _is_hidden_by_box(ev, hidden_rules):
    if not hidden_rules:
        return False
    d_ev = ev.get("data", "")
    sp_ev = (ev.get("sport") or "").lower()
    tit_ev = (ev.get("evento") or "").lower()
    ch_ev = (ev.get("canale") or "").lower()
    for h in hidden_rules:
        hd = h.get("data", "")
        if hd and hd != d_ev:
            continue
        h_sp = (h.get("sport") or "").lower()
        if h_sp and h_sp != sp_ev:
            continue
        h_ch = (h.get("canale") or "").lower()
        if h_ch and h_ch not in ch_ev:
            continue
        h_tit = (h.get("evento") or "").lower().strip()
        if h_tit and (h_tit in tit_ev or tit_ev in h_tit or norm_team_py(h_tit) == norm_team_py(tit_ev)):
            return True
    return False


def _non_team_anchor_key(ev):
    sport, comp, tit = ev.get("sport", ""), ev.get("competizione", ""), ev.get("evento", "")
    low = f"{comp} {tit}".lower()
    if sport in ("Formula 1", "MotoGP"):
        cls = "fe" if "formula e" in low else ("f1" if sport == "Formula 1" else ("moto3" if "moto3" in low else ("moto2" if "moto2" in low else ("sbk" if "superbike" in low else "motogp"))))
        sess = "gara" if re.search(r"\b(?:gara|race|e-?prix)\b", low) and "sprint" not in low else ("quali" if "qualif" in low else ("sprint" if "sprint" in low else ""))
        if sess in ("gara", "quali", "sprint"):
            return ("motor", cls, sess)
    elif sport in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Bob & Skeleton"):
        disc = "race"
        for kw, lbl in (
            ("ski cross", "skicross"), ("skicross", "skicross"), ("dual moguls", "dualmoguls"), ("moguls", "moguls"), ("aerials", "aerials"),
            ("big air", "bigair"), ("slopestyle", "slopestyle"), ("halfpipe", "halfpipe"), ("snowboard cross", "sbx"),
            ("gigante parallelo", "pgs"), ("slalom parallelo", "psl"), ("slalom gigante", "gs"), ("super-g", "sg"),
            ("discesa", "dh"), ("slalom", "sl"), ("combinata", "comb"), ("skeleton", "skeleton"),
            ("slittino • doppio", "lugedouble"), ("slittino • staffetta", "lugerelay"), ("slittino", "luge"),
            ("monobob", "monobob"), ("bob a 4", "bob4"), ("bob a 2", "bob2"),
        ):
            if kw in low:
                disc = lbl
                break
        gen = "MF" if "uomini & donne" in low else ("F" if "donne" in low else ("M" if "uomini" in low else ""))
        manche = "1" if "1ª manche" in low else ("2" if "2ª manche" in low else "")
        if not manche and sport == "Sci Alpino" and disc in ("sl", "gs") and not re.search(r"\b(?:beaver\s+creek|killington|tremblant|aspen|copper|sun\s+valley)\b", low):
            try:
                hh, mm = int(ev["ora"][:2]), int(ev["ora"][3:])
                mins_d = hh * 60 + mm
                if 480 <= mins_d < 705:
                    manche = "1"
                elif 720 <= mins_d <= 930:
                    manche = "2"
            except Exception:
                pass
        if disc != "race":
            return ("winter", sport, disc, gen, manche)
    elif sport == "Biathlon & Fondo":
        disc = "race"
        for kw, lbl in (
            ("staffetta mista", "mixrelay"), ("staffetta", "relay"), ("inseguimento", "pursuit"), ("team sprint", "teamsprint"),
            ("sprint", "sprint"), ("skiathlon", "skiathlon"), ("mass start", "mass"), ("individuale", "ind"),
            ("combinata nordica • salto", "nordic_jump"), ("combinata nordica • fondo", "nordic_xc"), ("combinata nordica", "nordic"),
            ("salto con gli sci", "jump"), ("ski classics", "classics"), ("sci di fondo", "xc"),
        ):
            if kw in low:
                disc = lbl
                break
        gen = "MF" if "mista" in low else ("F" if re.search(r"\b(?:donne|femminile)\b", low) else ("M" if re.search(r"\b(?:uomini|maschile)\b", low) else ""))
        if disc != "race":
            return ("winter", sport, disc, gen, "")
    elif sport == "Pattinaggio":
        tier = "jr" if "junior" in low else "sr"
        if re.search(r"\b(?:short\s+track|shor\s*track)\b", low):
            return ("winter", "Pattinaggio", f"shorttrack_{tier}", "", "")
        if re.search(r"\b(?:speed\s+skating|velocit[àa]|500m|1000m|1500m|3000m|5000m|10000m)\b", low):
            m_dist = re.search(r"\b(500|1000|1500|3000|5000|10000)\s*m\b", low)
            return ("winter", "Pattinaggio", f"speed_{m_dist.group(1) if m_dist else 'd'}", "", "")
        seg = ""
        if re.search(r"\b(?:rhythm\s+dance|danza\s+ritmica|rhythmustanz)\b", low):
            seg = "rhythm"
        elif re.search(r"\b(?:free\s+dance|danza\s+libera|k[üu]rtanz)\b", low):
            seg = "freedance"
        elif re.search(r"\b(?:short|corto|kurzprogramm)\b", low):
            seg = "short"
        elif re.search(r"\b(?:free|libero|k[üu]r)\b", low):
            seg = "free"
        elif re.search(r"\bgala\b", low):
            seg = "gala"
        cat = "pairs" if re.search(r"\b(?:coppie|pairs|paare)\b", low) else ("dance" if "danza" in low or "dance" in low or "eistanz" in low else ("F" if re.search(r"\b(?:donne|femminil|women|ladies|damen|frauen)\b", low) else ("M" if re.search(r"\b(?:uomini|maschil|men|herren|m[äa]nner)\b", low) else "")))
        if seg and (cat or seg in ("rhythm", "freedance", "gala")):
            return ("winter", "Pattinaggio", f"fig_{tier}_{seg}", cat, "")
    elif sport == "Nuoto" and ("mondiali" in low or "vasca corta" in low):
        return ("swim", "mondiali", "matt" if "mattutina" in low else "ser")
    return None


NOISE_TOKENS = {"city", "united", "utd", "real", "club", "sport", "sports", "team", "athletic", "atletico", "dinamo", "dynamo", "st", "new", "york", "los", "san", "las", "de", "la", "el", "fc", "sc", "ac"}


def _side_tokens(side):
    s = norm_team_py(side)
    raw_words = re.findall(r"[a-z]{4,}", translit_greek(translit_cyrillic((side or "").lower())))
    toks = {w for w in raw_words if w not in NOISE_TOKENS}
    if len(s) >= 4:
        toks.add(s)
    return s, toks


def _sides_match_fuzzy(a1, a2, b1, b2):
    sa1, ta1 = _side_tokens(a1)
    sa2, ta2 = _side_tokens(a2)
    sb1, tb1 = _side_tokens(b1)
    sb2, tb2 = _side_tokens(b2)
    if not (sa1 and sa2 and sb1 and sb2):
        return False

    def one_match(s1, t1, s2, t2):
        if s1 == s2:
            return True
        if len(s1) >= 4 and len(s2) >= 4 and (s1 in s2 or s2 in s1 or SequenceMatcher(None, s1, s2).ratio() >= 0.76):
            return True
        return bool(t1 & t2)

    return (one_match(sa1, ta1, sb1, tb1) and one_match(sa2, ta2, sb2, tb2)) or (one_match(sa1, ta1, sb2, tb2) and one_match(sa2, ta2, sb1, tb1))


def _one_side_similar_fuzzy(a1, a2, b1, b2):
    sa1, ta1 = _side_tokens(a1)
    sa2, ta2 = _side_tokens(a2)
    sb1, tb1 = _side_tokens(b1)
    sb2, tb2 = _side_tokens(b2)

    def one_match(s1, t1, s2, t2):
        return bool(s1 and s2 and (s1 == s2 or (len(s1) >= 5 and len(s2) >= 5 and (s1 in s2 or s2 in s1)) or (t1 & t2)))

    def sim(x, y):
        return SequenceMatcher(None, x, y).ratio() if x and y else 0.0

    stage_re = r"\b(?:semifinal|finale|quarti|ottavi)\b"
    if one_match(sa1, ta1, sb1, tb1) and (sim(sa2, sb2) >= 0.78 or re.search(stage_re, a2, re.I)):
        return True
    if one_match(sa2, ta2, sb2, tb2) and (sim(sa1, sb1) >= 0.78 or re.search(stage_re, a1, re.I)):
        return True
    return False


def _fuzzy_find_fixture(titolo, sport, dt, real_fixtures):
    parts = re.split(r"\s+[-–—]\s+", estrai_match_da_testo(titolo) or titolo, maxsplit=1)
    if len(parts) != 2:
        return None
    s1, s2 = parts[0].strip(), parts[1].strip()
    cands = [
        fx for fx in real_fixtures
        if fx.get("comp") != "__EXCLUDED__" and fx.get("t1") and fx.get("t2")
        and (not fx["sport"] or not sport or fx["sport"] == sport)
        and -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45
        and _sides_match_fuzzy(s1, s2, fx["t1"], fx["t2"])
    ]
    uniq = {(fx["t1"], fx["t2"]): fx for fx in cands}
    return list(uniq.values())[0] if len(uniq) == 1 else None


def _resolve_single_team_fixture(titolo, sport, dt, real_fixtures):
    """Se l'EPG mette solo una squadra (es. 'Győri ETO' su M4 Sport), prova a risolvere il match intero dai calendari reali."""
    t_key = norm_team_py(titolo)
    if len(t_key) < 4:
        return None
    cands = []
    for fx in real_fixtures:
        if fx.get("comp") == "__EXCLUDED__" or not fx.get("t1") or not fx.get("t2"):
            continue
        if fx.get("sport") and sport and fx["sport"] != sport:
            continue
        if not (-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45):
            continue
        if any(tk == t_key or (len(tk) >= 5 and (t_key in tk or tk in t_key)) for tk in fx.get("team_keys", set())):
            cands.append(fx)
    uniq = {(fx["t1"], fx["t2"]): fx for fx in cands}
    return list(uniq.values())[0] if len(uniq) == 1 else None


def _title_rank(ev):
    paese, tit = ev.get("paese", ""), ev.get("evento", "")
    r = 0 if ev.get("_epg") else 4
    if paese in ("Italia", "DAZN Free Italia", "Italia YouTube", "San Marino"):
        r += 20
    elif paese in ("Svizzera", "Inghilterra", "Germania", "Francia", "Spagna", "USA"):
        r += 10
    elif paese in ("Azerbaigian",):
        r -= 20
    if re.search(r"\b(?:venetsiya|hlts|higlights|mecz)\b", tit.lower()) or re.match(r"^(?:h\d{2}|live:|diretta:|antevis[aã]o|football\s+)", tit.lower()):
        r -= 25
    return r


def _risolvi_multiplex_e_conflitti(eventi):
    MULTI_OK_SPORTS = {"Calcio", "Basket & NBA", "Football Americano", "College Football", "Pallavolo", "Pallanuoto", "Pallamano", "Rugby", "Hockey su ghiaccio", "Baseball", "Tennis"}
    by_slot_ch = {}
    for ev in eventi:
        sp = ev.get("sport")
        if sp not in MULTI_OK_SPORTS:
            continue
        ch, paese = ev.get("canale", ""), ev.get("paese", "")
        if not ch or ch in STREAMING_MULTI_CHANS or "(YouTube)" in ch or paese.startswith(("DAZN Free", "Giappone ABEMA")):
            continue
        if "Diretta Gol" in ev.get("evento", "") or "RedZone" in ev.get("evento", ""):
            continue
        pair = extract_team_pair_py(ev.get("evento", ""))
        if not pair:
            continue
        hh, mm = int(ev["ora"][:2]), int(ev["ora"][3:])
        bucket = (hh * 60 + mm + 7) // 15
        by_slot_ch.setdefault((ev["data"], bucket, paese, ch, sp), []).append((pair, ev))

    drop_ids, extra_multiplex = set(), []
    pair_channels = {}
    for (d_str, bucket, paese, ch, sp), items in by_slot_ch.items():
        uniq_pairs = {p for p, _ in items}
        if len(uniq_pairs) >= 3:
            for _, ev in items:
                drop_ids.add(id(ev))
            if sp == "Calcio" and (ch in ("M+ Liga de Campeones 4", "Canal+ Extra 4 PL", "Sky Sport 251", "Sky Sport Uno") or ("M+ Liga de Campeones" in ch and items[0][1].get("competizione", "").startswith(("Europa League", "Conference League", "Europa & Conference")))):
                first = items[0][1]
                comp_base = first.get("competizione", "Calcio").split(" • ")[0]
                extra_multiplex.append({"data": d_str, "ora": first["ora"], "sport": "Calcio", "competizione": comp_base, "evento": f"Diretta Gol • {comp_base}", "paese": paese, "canale": ch, "link": first.get("link", "#"), "tipo": first.get("tipo", "pay"), "_live": True})
        else:
            for p, ev in items:
                pair_channels.setdefault((d_str, bucket, paese, sp, p), []).append(ev)

    for (d_str, bucket, paese, ch, sp), items in by_slot_ch.items():
        uniq_pairs = {p for p, _ in items}
        if len(uniq_pairs) == 2:
            for p, ev in items:
                if ev.get("tipo") == "pay" and any(id(alt) not in drop_ids and alt.get("canale") != ch for alt in pair_channels.get((d_str, bucket, paese, sp, p), [])):
                    drop_ids.add(id(ev))

    return [ev for ev in eventi if id(ev) not in drop_ids] + extra_multiplex


def filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali, it_events=None, tv8_differite=None, tv8_dirette=None, past_history=None, hidden_rules=None):
    manual_ids = {id(m) for m in manuali}
    tv8_differite, tv8_dirette = tv8_differite or [], tv8_dirette or []
    hidden_rules = hidden_rules or []
    TOP_LEAGUE_COMPS = {
        "Serie A", "Coppa Italia", "Premier League", "FA Cup", "Coppa di Lega Inglese", "LaLiga", "Coppa del Re",
        "Bundesliga", "Coppa di Germania", "Ligue 1", "Eredivisie", "Liga Portugal", "Campionato Belga", "Campionato Turco",
        "Champions League", "Europa League", "Conference League", "NBA", "NFL", "NCAA Football", "NHL",
        "Eurolega", "Eurocup", "Basketball Champions League", "Liga Endesa", "SuperLega", "Serie A1 Femminile",
    }
    FULL_CALENDAR_COMPS = {
        "Serie A", "Coppa Italia", "Serie BKT", "Premier League", "FA Cup", "Coppa di Lega Inglese",
        "LaLiga", "Coppa del Re", "Bundesliga", "Coppa di Germania", "Ligue 1", "Coppa di Francia",
        "Eredivisie", "Liga Portugal", "Champions League", "Europa League", "Conference League",
        "NBA", "NFL", "NHL", "Eurolega", "Eurocup", "Basketball Champions League",
    }
    NAT_TEAM_KEYS = {norm_team_py(k) for k in ("Italia", "Germania", "Francia", "Spagna", "Inghilterra", "Portogallo", "Olanda", "Belgio", "Svizzera", "Austria", "Polonia", "Svezia", "Norvegia", "Danimarca", "Finlandia", "Scozia", "Irlanda", "Galles", "Croazia", "Serbia", "Ucraina", "Turchia", "Grecia", "Slovenia", "Montenegro", "Islanda", "Ungheria", "Romania", "Rep. Ceca", "Slovacchia", "Stati Uniti", "Brasile", "Argentina", "Giamaica", "Sudafrica", "Bangladesh")}
    STRICT_FREE_WORLD = {
        "Svezia", "Norvegia", "Danimarca", "Finlandia", "Irlanda", "Olanda", "Slovacchia", "Lussemburgo", "Lituania",
        "Lettonia", "Ucraina", "Slovenia", "Estonia", "Islanda", "Georgia", "Macedonia del Nord", "Montenegro",
        "Moldavia", "Israele", "Russia", "Australia", "Nuova Zelanda", "Canada", "Giappone", "Corea del Sud",
        "Indonesia", "Malesia", "Singapore", "Filippine", "Hong Kong", "Vietnam", "Thailandia", "Kazakistan",
        "Messico", "Argentina", "Cile", "Colombia", "Perù", "Uruguay", "Ecuador", "Costa Rica", "Rep. Dominicana",
        "El Salvador", "Panama", "Honduras", "Guatemala", "Sudafrica", "Ghana", "Senegal", "Nigeria", "Kenya",
        "Emirati Arabi", "Egitto", "India", "Bulgaria", "Malta",
    }
    LATAM_COUNTRIES = {"Messico", "Argentina", "Cile", "Colombia", "Perù", "Uruguay", "Ecuador", "Costa Rica", "Rep. Dominicana", "El Salvador", "Panama", "Honduras", "Guatemala"}
    AFRICA_COUNTRIES = {"Sudafrica", "Ghana", "Senegal", "Nigeria", "Kenya"}

    by_pair, by_comp, top_clubs, tennis_fx, past_match_dts, excluded_pairs, euro_cup_night_slots = {}, {}, set(), [], {}, {}, set()
    for fx in real_fixtures:
        if fx.get("comp") == "__EXCLUDED__":
            for pk in fx["keys_list"]:
                excluded_pairs.setdefault((fx["sport"], pk), []).append(fx["dt"])
            continue
        for pk in fx["keys_list"]:
            by_pair.setdefault(pk, []).append(fx)
            if fx.get("sport"):
                past_match_dts.setdefault((fx["sport"], pk), []).append(fx["dt"])
            if fx.get("sport") == "Calcio" and fx.get("comp") in ("Champions League", "Europa League", "Conference League") and fx["dt"].hour >= 18:
                euro_cup_night_slots.add((fx["dt"].strftime("%Y-%m-%d"), pk))
        if fx["comp"]:
            by_comp.setdefault((fx["sport"], fx["comp"]), []).append(fx)
        if fx["comp"] in TOP_LEAGUE_COMPS and fx["sport"]:
            for k in fx.get("team_keys", set()):
                if len(k) >= 3:
                    top_clubs.add((fx["sport"], k))
        if fx["sport"] == "Tennis" and fx.get("t1") and fx.get("t2"):
            tennis_fx.append(fx)

    for h in (past_history or []):
        past_match_dts.setdefault((h["sport"], h["pair"]), []).append(h["dt"])

    def ev_dt(ev):
        return datetime.strptime(f"{ev['data']} {ev['ora']}", "%Y-%m-%d %H:%M").replace(tzinfo=ROME_TZ)

    f1_real_dts = [fx["dt"] for fx in real_fixtures if fx.get("sport") == "Formula 1"]
    it_live_slots = {(e["data"], e["canale"], int(e["ora"][:2]) * 60 + int(e["ora"][3:])) for e in (it_events or []) if not e.get("_epg")}
    it_shooting_dts = [ev_dt(e) for e in tutti if e.get("sport") == "Tiro a Segno" and (e.get("canale") == "ISSF (YouTube)" or (e.get("paese") == "Italia" and not e.get("_epg")))]
    it_f1_dts = [ev_dt(e) for e in tutti if e.get("sport") == "Formula 1" and (e.get("canale") == "Sky Sport F1" or (e.get("paese") == "Italia" and not e.get("_epg")))]
    it_snooker_dts = [ev_dt(e) for e in tutti if e.get("sport") == "Snooker & Darts" and "snooker" in f"{e.get('competizione','')} {e.get('evento','')} {e.get('_raw','')}".lower() and (e.get("canale") in ("Discovery+", "HBO Max IT", "Eurosport 1 IT", "Eurosport 2 IT") or (e.get("paese") == "Italia" and not e.get("_epg")))]

    MATCH_SPORTS = {"Calcio", "Basket & NBA", "Football Americano", "College Football", "Pallavolo", "Pallanuoto", "Pallamano", "Rugby", "Hockey su ghiaccio", "Baseball"}
    OUTSIDE_EU_FOOTBALL_RE = r"\b(?:brasile|brasileir|coppa\s+del\s+brasile|libertadores|sudamericana|argentin|copa\s+argentina|uruguay|uruguaio|boca|river|racing|independiente|san\s+lorenzo|flamengo|palmeiras|botafogo|corinthians|sao paulo|rosario\s+central|platense|asia|giappone|corea|concacaf)\b"
    AU_FOOTBALL_RE = r"\b(?:a-?league|auckland|sydney|melbourne|brisbane|adelaide|perth|wellington|macarthur|central\s+coast)\b"
    WINTER_SPORTS = {"Sci Alpino", "Sci Freestyle", "Snowboard", "Bob & Skeleton", "Biathlon & Fondo", "Pattinaggio"}
    IT_WINTER_CHANS = {
        "Discovery+", "HBO Max IT", "Eurosport 1 IT", "Eurosport 2 IT", "Eurosport 1 DE", "Eurosport 2 DE",
        "Rai Sport", "Rai 2", "RaiPlay", "RaiPlay Sport 1", "RaiPlay Sport 2", "RaiPlay Sport 3", "DAZN IT",
        "Skating ISU (YouTube)", "FIL Luge (YouTube)", "FIS TV (YouTube)", "IBSF (YouTube)", "IBU Biathlon (YouTube)",
        "CBC Sports (Stream)", "Eurovision Sport",
        "RSI La 1", "RSI La 2", "RSI Play", "SRF 1", "SRF zwei", "SRF Play", "RTS 1", "RTS 2", "RTS Play",
        "ORF 1", "ORF SPORT +", "ServusTV", "Das Erste", "ZDF", "SVT 1", "SVT 2", "NRK 1", "NRK 2", "Yle TV2",
    }

    in_by_country = Counter(ev.get("paese", "") for ev in tutti)
    drop_reasons = Counter()
    drop_by_country = {}

    def drop(ev_obj, reason):
        drop_reasons[reason] += 1
        p_k = ev_obj.get("paese", "")
        drop_by_country.setdefault(p_k, Counter())[reason] += 1

    fase1 = []
    for ev in tutti:
        ev.setdefault("tipo", "free")
        paese, canale = ev.get("paese", ""), _clean_ch_name(ev.get("canale", ""))
        ev["canale"] = canale
        if is_channel_blocked(canale, paese) or _is_foreign_domestic(canale, paese):
            drop(ev, "canale_bloccato"); continue
        if _is_hidden_by_box(ev, hidden_rules):
            drop(ev, "nascosto_da_box"); continue
        if id(ev) in manual_ids:
            fase1.append(ev); continue

        ch_low = canale.lower()
        if not paese.startswith(("DAZN Free", "Giappone ABEMA")) and "(youtube)" not in ch_low and re.search(PAY_NETWORK_RE, ch_low):
            ev["tipo"] = "pay"
        if ev.get("tipo") == "pay" and paese not in ALLOWED_PAY_COUNTRIES:
            drop(ev, "pay_paese_non_ammesso"); continue

        dt = ev_dt(ev)
        sport, comp, titolo = ev.get("sport", ""), ev.get("competizione", ""), ev.get("evento", "")
        if sport in ("College Basket (NCAA)", "Badminton", "Triathlon"):
            drop(ev, "sport_escluso"); continue
        raw_txt = (ev.get("_raw") or titolo).lower()

        txt_check = f"{comp} {titolo} {raw_txt}"
        if BANNED_EVENT_RE.search(txt_check) or re.search(BR_VOLLEY_EXCL_REGEX, txt_check, re.I) or re.search(AUSTRIA_BASKET_REGEX, txt_check, re.I) or re.search(r"\b(?:further\s+coverage|coverage\s+from\s+the)\b", txt_check, re.I):
            drop(ev, "evento_bannato"); continue
        if re.search(SECONDA_DIVISIONE_REGEX, txt_check, re.I) and not (sport == "Calcio" and re.search(r"\bserie\s*b(?:kt)?\b", txt_check, re.I) and paese in ("Italia", "DAZN Free Italia", "Europa")):
            drop(ev, "seconda_divisione"); continue
        if sport == "Calcio" and (re.search(ALBANIA_CALCIO_REGEX, txt_check, re.I) or re.search(UK_MINOR_CALCIO_REGEX, txt_check, re.I) or re.search(CYPRUS_CALCIO_REGEX, txt_check, re.I) or re.search(SLOVAKIA_CALCIO_REGEX, txt_check, re.I)) and not re.search(EURO_CUPS_REGEX, txt_check, re.I):
            drop(ev, "calcio_minore"); continue
        if re.match(r"^(?:direct|diretta|live)$", titolo.strip(), re.I):
            drop(ev, "titolo_generico"); continue
        if sport == "Golf" and not re.search(GOLF_MAJORS_REGEX, txt_check, re.I):
            drop(ev, "golf_non_major"); continue
        if canale == "TV8" and ev.get("_epg") and _is_tv8_differita(ev.get("data", ""), sport, raw_txt, bool(ev.get("_live")), dt, tv8_differite, tv8_dirette):
            drop(ev, "tv8_differita"); continue

        # Stop repliche MotoGP/Formula 1 fuori stagione dall'EPG
        if sport == "MotoGP" and ev.get("_epg") and NOW.month in (12, 1):
            drop(ev, "motori_fuori_stagione"); continue
        if sport == "Formula 1" and ev.get("_epg") and "formula e" not in f"{comp} {titolo} {raw_txt}".lower():
            if not any(abs((dt - fdt).total_seconds()) <= 86400 * 3 for fdt in f1_real_dts) and (NOW.month in (12, 1) and NOW.day >= 9):
                drop(ev, "motori_fuori_stagione"); continue

        comp_parts = comp.split(" • ", 1)
        comp_base = comp_parts[0].strip()
        if comp_base == "Match Sconosciuto" or re.match(r"^(?:sport\w*(?:\s+[a-z\s-]+)?|sports\w*(?:\s+[a-z\s-]+)?|esporte\w*(?:\s+[a-z\s-]+)?|:?[šs]port|basquete|basquetebol|basket-?ball|voleibol|v[ôo]lei|voleybol|futebol|fu[ßs]ball|futbolli.*|[ée]l[őo]\s*k[öo]zvet[íi]t[ée]s|entertainment.*|kinderen.*|australiano)$", comp_base, re.I):
            comp_base = sport
            comp = ev["competizione"] = f"{sport}{f' • {comp_parts[1].strip()}' if len(comp_parts) > 1 else ''}"
        comp_stage = f" • {comp_parts[1].strip()}" if len(comp_parts) > 1 else ""

        if comp_base in ("Europa League", "Conference League") and dt.weekday() not in (2, 3):
            drop(ev, "coppa_giorno_errato"); continue
        if canale in ("Teledeporte", "RTVE Play") and sport == "Calcio" and (comp_base == "Champions League" or re.search(r"\bchampions\s+league\b", raw_txt)):
            drop(ev, "rtve_champions"); continue
        if sport in ("Formula 1", "MotoGP") and re.match(r"^(?:formula\s*1|motogp|moto\s*[23]|superbike)$", titolo.strip(), re.I) and not ev.get("_live"):
            drop(ev, "motori_generico_epg"); continue
        if sport == "Pallavolo" and (dt.hour < 13 or dt.hour >= 23) and not re.search(r"\b(?:vnl|mondial|club\s+world|mundial\s+de\s+clubes|d[üu]nya\s+kul[üu]pler|skupina|gruppo|world\s+cup|olimp|beach\s*volley|beach\s+pro\s+tour|itapema|vak[ıi]fbank|eczac|zhetysu|bauru|red\s+rockets|praia|osasco|alianza|ahly|orlando\s+valkyries)\b", f"{comp} {raw_txt}".lower()):
            drop(ev, "volley_orario"); continue
        if sport == "Basket & NBA":
            if comp_base in ("Eurolega", "Eurocup", "Champions League", "Basketball Champions League") and dt.hour < 13 and paese != "USA":
                drop(ev, "basket_orario"); continue
            if comp_base in ("Serie A", "Liga Endesa") and dt.hour < 11:
                drop(ev, "basket_orario"); continue
            if ev.get("_epg") and 0 <= dt.hour < 10 and comp_base != "NBA" and not re.search(r"\bnba\b", raw_txt):
                drop(ev, "basket_notturno_replica"); continue
        if sport == "Pallamano" and ev.get("_epg") and (dt.hour < 9 or dt.hour >= 23):
            drop(ev, "pallamano_orario"); continue
        if sport == "Ciclismo" and ev.get("_epg") and (not ev.get("_live") or dt.hour < 9 or dt.hour >= 20):
            drop(ev, "ciclismo_epg"); continue
        if sport == "Tiro a Segno" and ev.get("_epg"):
            if not ev.get("_live") or dt.hour >= 20 or dt.hour < 8 or (it_shooting_dts and not any(abs((dt - sdt).total_seconds()) <= 5400 for sdt in it_shooting_dts)):
                drop(ev, "tiro_epg"); continue
        if sport == "Formula 1" and ev.get("_epg") and canale != "Sky Sport F1" and not any(abs((dt - fdt).total_seconds()) <= 5400 for fdt in it_f1_dts):
            drop(ev, "f1_non_live_it"); continue
        if sport == "Snooker & Darts" and ev.get("_epg") and paese != "Italia" and re.search(r"\b(?:snooker|shoot\s+out|uk\s+championship|international\s+championship|masters|scottish\s+open)\b", txt_check, re.I):
            if not any(abs((dt - sdt).total_seconds()) <= 5400 for sdt in it_snooker_dts):
                drop(ev, "snooker_non_it"); continue

        pair = None if sport in WINTER_SPORTS or sport in ("Scherma", "Tiro a Segno", "Nuoto", "Atletica", "Ginnastica") else extract_team_pair_py(titolo)
        if not pair and sport not in WINTER_SPORTS and sport not in ("Scherma", "Tiro a Segno", "Nuoto", "Atletica", "Ginnastica"):
            pair, rescued_ev = match_pair_senza_trattino(titolo, by_pair)
            if pair and rescued_ev:
                ev["evento"] = rescued_ev

        if (not pair or pair not in by_pair) and (sport in MATCH_SPORTS or sport in ("Tennis", "Match Sconosciuto")):
            fuzzy_fx = _fuzzy_find_fixture(titolo, "" if sport == "Match Sconosciuto" else sport, dt, real_fixtures)
            if not fuzzy_fx and not pair and sport in ("Calcio", "Basket & NBA", "Pallamano"):
                fuzzy_fx = _resolve_single_team_fixture(titolo, sport, dt, real_fixtures)
            if fuzzy_fx and fuzzy_fx.get("keys_list"):
                if sport == "Match Sconosciuto" and fuzzy_fx["sport"]:
                    sport = ev["sport"] = fuzzy_fx["sport"]
                pair = fuzzy_fx["keys_list"][0]
                ev["evento"] = f"{fuzzy_fx['t1']} - {fuzzy_fx['t2']}"
                if fuzzy_fx["comp"]:
                    comp_base = fuzzy_fx["comp"]
                    comp = ev["competizione"] = f"{comp_base}{comp_stage}"

        if sport == "Tennis" and not pair and tennis_fx:
            cand_t = [fx for fx in tennis_fx if -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45]
            matched_t = [fx for fx in cand_t if all(len(ln) >= 4 and re.search(rf"\b{re.escape(ln)}", norm_team_py(raw_txt)) for ln in (norm_team_py(fx["t1"].split()[-1]), norm_team_py(fx["t2"].split()[-1])))]
            if len(matched_t) == 1:
                ev["evento"] = f"{matched_t[0]['t1']} - {matched_t[0]['t2']}"
                pair = matched_t[0]["keys_list"][0]
            elif len(cand_t) == 1:
                ev["evento"] = f"{cand_t[0]['t1']} - {cand_t[0]['t2']}"
                pair = cand_t[0]["keys_list"][0]

        if sport == "Match Sconosciuto":
            if pair and pair in by_pair:
                fx_cands = [x for x in by_pair[pair] if -45 <= (dt - x["dt"]).total_seconds() / 60 <= 45]
                if not fx_cands:
                    drop(ev, "sconosciuto_fuori_finestra"); continue
                fx0 = next((x for x in fx_cands if x.get("sport") and x.get("comp")), next((x for x in fx_cands if x.get("sport")), fx_cands[0]))
                if not fx0["sport"] or fx0.get("comp") == "__EXCLUDED__":
                    drop(ev, "sconosciuto_escluso"); continue
                sport = ev["sport"] = fx0["sport"]
                comp_base = fx0["comp"] if fx0["comp"] else sport
                comp = ev["competizione"] = f"{comp_base}{comp_stage}"
                if fx0.get("t1") and fx0.get("t2"):
                    ev["evento"] = f"{fx0['t1']} - {fx0['t2']}"
                if sport == "Hockey su ghiaccio" and not re.search(HOCKEY_ALLOWED_REGEX, f"{comp} {raw_txt}".lower()):
                    drop(ev, "hockey_non_ammesso"); continue
                if sport == "Calcio" and re.search(ROMANIA_CALCIO_REGEX, raw_txt) and not re.search(EURO_CUPS_REGEX, raw_txt):
                    drop(ev, "calcio_minore"); continue
                if sport == "Calcio" and (re.search(US_SOCCER_REGEX, raw_txt) or re.search(AFRICA_ARAB_CALCIO_REGEX, raw_txt) or re.search(COLOMBIA_CALCIO_REGEX, raw_txt) or re.search(MONTENEGRO_CALCIO_REGEX, raw_txt) or re.search(UK_MINOR_CALCIO_REGEX, raw_txt) or re.search(SPAIN_MINOR_CALCIO_REGEX, raw_txt) or re.search(BOSNIA_CALCIO_REGEX, raw_txt) or re.search(ALBANIA_CALCIO_REGEX, raw_txt) or re.search(CYPRUS_CALCIO_REGEX, raw_txt) or re.search(SLOVAKIA_CALCIO_REGEX, raw_txt)):
                    drop(ev, "calcio_minore"); continue
                if sport == "Pallanuoto" and not re.search(ITALIAN_WATERPOLO_REGEX, raw_txt):
                    drop(ev, "pallanuoto_non_it"); continue
                if sport == "Pallamano" and not re.search(HANDBALL_EURO_REGEX, f"{comp} {raw_txt}".lower()):
                    drop(ev, "pallamano_non_eu"); continue
            else:
                drop(ev, "match_sconosciuto_non_risolto"); continue

        if not pair and (sport, comp_base) in by_comp:
            cand_raw = [fx for fx in by_comp[(sport, comp_base)] if -45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45]
            seen_cand = {}
            for fx in cand_raw:
                if fx.get("keys_list"):
                    seen_cand.setdefault(tuple(fx["keys_list"][0]), fx)
            cand_fx = list(seen_cand.values())
            if not cand_fx and sport != "UFC & MMA":
                drop(ev, "comp_senza_match_ora"); continue
            words_hint = [w for w in re.findall(r"[a-z]{3,}", raw_txt) if w not in ("premier", "league", "serie", "coppa", "italia", "liga", "bundesliga", "dfb", "pokal", "live", "diretta", "direto", "germania", "champions", "europa", "conference", "euroleague", "basketball")]
            matched_cand = [fx for fx in cand_fx if any(re.search(rf"\b{re.escape(w)}", f"{fx['t1']} {fx['t2']}".lower()) for w in words_hint)]
            if len(matched_cand) == 1:
                ev["evento"] = f"{matched_cand[0]['t1']} - {matched_cand[0]['t2']}"
                pair = matched_cand[0]["keys_list"][0]
            elif len(cand_fx) == 1:
                ev["evento"] = f"{cand_fx[0]['t1']} - {cand_fx[0]['t2']}"
                pair = cand_fx[0]["keys_list"][0]
            elif len(cand_fx) > 1:
                if re.search(r"\b(?:konferenz|multiplex|simulcast|diretta\s+gol|multi|red\s*zone)\b", raw_txt):
                    ev["evento"] = "NFL RedZone" if (sport in ("Football Americano", "College Football") or re.search(r"\bred\s*zone\b", raw_txt)) else f"Diretta Gol • {comp_base}"
                else:
                    drop(ev, "comp_ambigua_no_pair"); continue

        if paese == "Germania" and sport == "Calcio" and (canale.startswith("Sky Sport Bundesliga") or comp_base == "Bundesliga") and (not pair or pair not in by_pair):
            drop(ev, "bundesliga_no_fixture"); continue

        if pair and (sport, pair) in excluded_pairs:
            if any(abs((dt - edt).total_seconds()) <= 86400 * 10 for edt in excluded_pairs[(sport, pair)]) and (pair not in by_pair or not any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45 for fx in by_pair[pair])):
                drop(ev, "fixture_esclusa"); continue

        confirmed_by_espn = False
        if pair and pair in by_pair:
            fx_list = [fx for fx in by_pair[pair] if not fx["sport"] or fx["sport"] == sport]
            best_fx = None
            if fx_list:
                fx_now = [fx for fx in fx_list if -40 <= (dt - fx["dt"]).total_seconds() / 60 <= 35]
                if not fx_now:
                    drop(ev, "replica_fuori_finestra_fixture"); continue
                best_fx = next((fx for fx in fx_now if fx.get("comp")), min(fx_now, key=lambda fx: abs((dt - fx["dt"]).total_seconds())))
            else:
                fx_other = [fx for fx in by_pair[pair] if fx["sport"] and -40 <= (dt - fx["dt"]).total_seconds() / 60 <= 35]
                if len({fx["sport"] for fx in fx_other}) == 1:
                    best_fx = fx_other[0]
                    sport = ev["sport"] = best_fx["sport"]
            if best_fx:
                confirmed_by_espn = True
                if abs((best_fx["dt"] - dt).total_seconds()) <= 2400:
                    dt = best_fx["dt"]
                    ev["data"], ev["ora"] = dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")
                if best_fx["comp"]:
                    comp_base = best_fx["comp"]
                    comp = ev["competizione"] = f"{comp_base}{comp_stage}"
                if best_fx.get("t1") and best_fx.get("t2") and "Diretta Gol" not in ev.get("evento", "") and "RedZone" not in ev.get("evento", ""):
                    ev["evento"] = f"{best_fx['t1']} - {best_fx['t2']}"
                if not fx_list:
                    if sport == "Hockey su ghiaccio" and not re.search(HOCKEY_ALLOWED_REGEX, f"{comp} {raw_txt}".lower()):
                        drop(ev, "hockey_non_ammesso"); continue
                    if sport == "Calcio" and (re.search(US_SOCCER_REGEX, raw_txt) or re.search(AFRICA_ARAB_CALCIO_REGEX, raw_txt) or re.search(COLOMBIA_CALCIO_REGEX, raw_txt) or re.search(MONTENEGRO_CALCIO_REGEX, raw_txt) or re.search(UK_MINOR_CALCIO_REGEX, raw_txt) or re.search(SPAIN_MINOR_CALCIO_REGEX, raw_txt) or re.search(BOSNIA_CALCIO_REGEX, raw_txt) or re.search(ALBANIA_CALCIO_REGEX, raw_txt) or re.search(CYPRUS_CALCIO_REGEX, raw_txt) or re.search(SLOVAKIA_CALCIO_REGEX, raw_txt)):
                        drop(ev, "calcio_minore"); continue
        elif pair and (sport, pair) in past_match_dts and any((dt - pdt).total_seconds() > 14400 for pdt in past_match_dts[(sport, pair)]):
            drop(ev, "replica_storico_14gg"); continue
        elif ev.get("_epg") and not ev.get("_live") and pair and (sport, pair[0]) in top_clubs and (sport, pair[1]) in top_clubs:
            drop(ev, "replica_top_clubs_epg"); continue
        elif (sport, comp_base) in by_comp and len(by_comp[(sport, comp_base)]) >= 3:
            if pair and comp_base in FULL_CALENDAR_COMPS and "Diretta Gol" not in ev.get("evento", "") and "RedZone" not in ev.get("evento", ""):
                drop(ev, "full_calendar_no_match"); continue
            if not any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 45 for fx in by_comp[(sport, comp_base)]):
                drop(ev, "full_calendar_fuori_ora"); continue

        if sport == "Pallamano" and not confirmed_by_espn and not re.search(HANDBALL_NAT_OR_CUP_RE, txt_check, re.I):
            drop(ev, "pallamano_non_eu"); continue
        if canale in ("Tubi MX", "Tubi Centroamérica") and sport == "Calcio" and not confirmed_by_espn:
            drop(ev, "tubi_no_fixture"); continue
        if sport == "Hockey su ghiaccio" and ev.get("_epg") and (comp_base == "NHL" or re.search(r"\b(?:nhl|lnh)\b", raw_txt)) and not confirmed_by_espn:
            drop(ev, "nhl_epg_no_fixture"); continue
        if sport == "Calcio" and pair and not confirmed_by_espn and (ev["data"], pair) in euro_cup_night_slots and 11 <= dt.hour < 18:
            drop(ev, "coppa_eu_diurna_replica"); continue
        if sport == "Calcio" and not confirmed_by_espn and 5 <= dt.hour < 18 and re.search(OUTSIDE_EU_FOOTBALL_RE, f"{comp} {ev.get('evento', '')} {raw_txt}".lower()):
            drop(ev, "extra_eu_diurno"); continue
        if paese == "Romania" and sport == "Calcio" and not confirmed_by_espn:
            drop(ev, "ro_calcio_no_fixture"); continue
        if paese == "Turchia" and sport == "Basket & NBA" and not confirmed_by_espn and not re.search(r"\b(?:mondiali|europei|eurobasket|world\s+cup)\b", raw_txt):
            drop(ev, "tr_basket_no_fixture"); continue
        if ev.get("_fast") and not ev.get("_live") and not confirmed_by_espn and sport not in WINTER_SPORTS:
            drop(ev, "fast_non_live"); continue

        if ev.get("_epg") and not confirmed_by_espn:
            if paese == "Inghilterra" and sport == "Calcio":
                drop(ev, "uk_epg_calcio"); continue
            if paese == "Albania" and sport == "Calcio":
                drop(ev, "al_epg_calcio"); continue
            if canale in ("TRT Spor", "TRT Spor Yıldız") and sport == "Calcio":
                drop(ev, "trt_epg_calcio"); continue
            if paese == "Polonia" and sport in ("Calcio", "Basket & NBA", "Pallavolo", "Pallamano"):
                drop(ev, "pl_epg_no_fixture"); continue
            if paese in STRICT_FREE_WORLD and sport in ("Calcio", "Basket & NBA"):
                if sport == "Basket & NBA":
                    if not re.search(BASKET_INTL_REGEX, raw_txt):
                        drop(ev, "world_basket_no_intl"); continue
                else:
                    is_latam_cup = paese in LATAM_COUNTRIES and bool(re.search(r"\b(?:libertadores|sudamericana|eliminat|qualificazioni|mondiali|world\s+cup|copa\s+am[ée]rica|u-?17|u-?20)\b", raw_txt))
                    is_af_intl = paese in AFRICA_COUNTRIES and bool(re.search(r"\b(?:premier\s+league|serie\s+a|laliga|bundesliga|champions|europa|caf|afcon|mondiali|world\s+cup|u-?17|u-?20)\b", raw_txt))
                    is_top_eu = bool(re.search(r"\b(?:premier\s+league|serie\s+a|laliga|la\s+liga|bundesliga|ligue\s*1|fa\s+cup|coppa\s+italia|copa\s+del\s+rey|dfb|asian\s+cup|afc\s+champions|a-?league|u-?17|u-?20)\b", raw_txt))
                    if not re.search(EURO_CUPS_REGEX, raw_txt) and not is_latam_cup and not is_af_intl and not is_top_eu:
                        drop(ev, "world_calcio_minore"); continue
            if sport == "Calcio" and pair and pair[0] in NAT_TEAM_KEYS and pair[1] in NAT_TEAM_KEYS:
                drop(ev, "nazionali_epg_no_fixture"); continue

        if ev.get("_epg") and not ev.get("_live") and not confirmed_by_espn:
            if paese in ("Serbia", "Croazia", "Bosnia") and canale.startswith("Arena "):
                is_live_aba_seria = (sport == "Basket & NBA" and comp_base in ("ABA Liga", "Serie A") and pair and dt.hour >= 11 and not re.search(REPLAY_REGEX, raw_txt))
                if not is_live_aba_seria:
                    drop(ev, "arena_epg_non_live"); continue
            if canale.startswith("Sportdigital"):
                drop(ev, "sportdigital_non_live"); continue
            if paese == "Inghilterra" and canale.startswith("TNT Sports"):
                drop(ev, "tnt_epg_non_live"); continue
            if sport in ("Rugby", "Tennis"):
                drop(ev, "rugby_tennis_epg_non_live"); continue
            if sport == "UFC & MMA" and not any(-60 <= (dt - fx["dt"]).total_seconds() / 60 <= 360 for fx in by_comp.get(("UFC & MMA", "UFC"), [])):
                drop(ev, "ufc_fuori_finestra"); continue

        is_it_volley = (paese == "Italia" and sport == "Pallavolo" and pair and comp_base in ("Champions League", "Champions League Maschile", "Champions League Femminile", "SuperLega", "Serie A1 Femminile") and 13 <= dt.hour <= 22 and not re.search(REPLAY_REGEX, raw_txt))
        if paese == "Italia" and ev.get("_epg") and ev.get("tipo") == "pay" and not ev.get("_live") and not confirmed_by_espn and not is_it_volley:
            mins_ev = dt.hour * 60 + dt.minute
            if not any(d == ev["data"] and c == canale and abs(mins_ev - m_it) <= 45 for d, c, m_it in it_live_slots):
                drop(ev, "it_pay_epg_non_live"); continue

        if sport == "Calcio" and (dt.hour >= 23 or dt.hour < 11 or (dt.hour == 11 and dt.minute < 30)):
            has_real_now = pair and pair in by_pair and any(-45 <= (dt - fx["dt"]).total_seconds() / 60 <= 35 for fx in by_pair[pair])
            is_au = bool(re.search(AU_FOOTBALL_RE, f"{comp} {ev.get('evento', '')} {raw_txt}".lower()))
            if not has_real_now and not is_au and paese not in ASIAN_COUNTRIES and not re.search(OUTSIDE_EU_FOOTBALL_RE, f"{comp} {ev.get('evento', '')} {paese}".lower()):
                drop(ev, "calcio_notturno_replica"); continue

        if sport in MATCH_SPORTS and not pair and "Diretta Gol" not in ev.get("evento", "") and "RedZone" not in ev.get("evento", "") and " / " not in ev.get("evento", ""):
            if not re.search(r"\b(?:red\s*zone|coppa\s+davis|billie\s+jean\s+king|sei\s+nazioni|beach\s+pro\s+tour|itapema)\b", f"{comp} {ev.get('evento', '')}".lower()):
                drop(ev, "match_sport_no_pair"); continue
        if sport == "Tennis" and not pair and not re.search(r"\b(?:coppa\s+davis|billie\s+jean\s+king|united\s+cup)\b", f"{comp} {ev.get('evento', '')}".lower()):
            drop(ev, "tennis_no_pair"); continue
        if sport in ("Nuoto", "Pattinaggio", "Atletica", "Ciclismo", "Biathlon & Fondo", "Sci Freestyle", "Sci Alpino", "Golf", "Snooker & Darts", "Ginnastica", "Scherma", "Vela", "Canottaggio", "Tiro a Segno", "Bob & Skeleton"):
            ev_full_orig = f"{comp} {ev.get('evento', '')}"
            has_place = bool(re.search(r"(?:\b(?:di|in|da)\s+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}|\ba\s+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}|[•-]|\b(?:meeting|grand\s+prix|gran\s+premio|tappa|pechino|beijing|chongqing|cina|italia|torino|milano|roma|firenze|osaka|tokyo|helsinki|anversa|berlino|parigi|londra|zurigo|ginevra|oberhof|ruhpolding|antholz|anterselva|lenzerheide|holmenkollen|trondheim|planica|innsbruck|bischofshofen|garmisch|oberstdorf|cortina|val\s+di\s+fiemme|dobbiaco|davos|ruka|lillehammer|hochfilzen|östersund|ostersund|annecy|pokljuka|heerenveen|shanghai|wisla|engelberg|willingen|klingenthal|zakopane|vikersund|igls|val\s+thorens|arosa|san\s+candido|innichen|stavanger|titisee|pyeongchang|secret\s+garden|zhangjiakou|chongli|val\s+d['’]?is[èe]re|st\.?\s*moritz|alta\s+badia|val\s+gardena|kitzb[üu]hel|schladming|s[öo]lden|wengen|adelboden|pdc|world\s+darts|ally\s+pally|vasca\s+corta|25m|skating|carabina|pistola|skeet|trap|fossa|bob|skeleton|slittino|fioretto|spada|sciabola|fencing|the\s+masters|pga\s+championship|the\s+open|ryder\s+cup)\b)", ev_full_orig, re.I))
            is_trusted_winter = sport in WINTER_SPORTS and (not ev.get("_epg") or canale in IT_WINTER_CHANS)
            is_trusted_fencing = sport == "Scherma" and (not ev.get("_epg") or canale in ("Fencing TV", "FIE Fencing (YouTube)", "Rai Sport", "Eurovision Sport", "Sky Sport Arena", "Sky Sport Mix", "Sky Sport Uno"))
            if (not has_place and not is_trusted_winter and not is_trusted_fencing) or re.match(r"^(?:tenis|tennis|atletica(?:\s+leggera)?|nuoto|ciclismo|pattinaggio(?:\s+(?:artistico|di\s+figura|di\s+velocit[àa]))?|golf|scherma|sport|sci\s+freestyle|sci\s+alpino|biathlon|snowboard|bob)$", (ev.get("evento") or "").strip(), re.I):
                drop(ev, "individuale_generico"); continue

        ev["competizione"] = traduci_testo_it(ev.get("competizione", ""))
        ev["evento"] = traduci_evento_it(ev.get("evento", ""), is_cricket=(sport == "Cricket"))
        if pair and re.search(r"\b(?:meias|semifinal|finale|quarti|ottavi|skupina)\b", ev.get("evento", ""), re.I):
            drop(ev, "titolo_fase_residuo"); continue
        fase1.append(ev)

    match_times, non_team_times = {}, {}
    nt_winter_it_dts = {}
    for ev in fase1:
        dt = ev_dt(ev)
        is_lv = bool(ev.get("_live")) or (id(ev) in manual_ids)
        sp, pair = ev.get("sport", ""), (None if ev.get("sport") in WINTER_SPORTS or ev.get("sport") == "Scherma" else extract_team_pair_py(ev.get("evento", "")))
        if pair:
            match_times.setdefault((sp, pair), []).append((dt, is_lv))
        else:
            ntk = _non_team_anchor_key(ev)
            if ntk:
                non_team_times.setdefault(ntk, []).append((dt, is_lv))
                if ntk[0] == "winter" and ((not ev.get("_epg")) or (ev.get("canale") in IT_WINTER_CHANS and is_lv)):
                    nt_winter_it_dts.setdefault(ntk, []).append(dt)

    anchors = {k: (min([dt for dt, lv in times if lv]) if any(lv for _, lv in times) else min(dt for dt, _ in times)) for k, times in match_times.items()}
    nt_anchors = {}
    for k, times in non_team_times.items():
        if k in nt_winter_it_dts:
            nt_anchors[k] = nt_winter_it_dts[k]
        else:
            live_list = [dt for dt, lv in times if lv]
            if live_list:
                nt_anchors[k] = live_list
            elif k[0] == "winter":
                day_list = [dt for dt, _ in times if 3 <= dt.hour <= 22]
                if day_list:
                    nt_anchors[k] = [min(day_list)]

    puliti = []
    for ev in fase1:
        if id(ev) not in manual_ids:
            dt, sp = ev_dt(ev), ev.get("sport", "")
            pair = None if sp in WINTER_SPORTS or sp == "Scherma" else extract_team_pair_py(ev.get("evento", ""))
            ev_low = f"{ev.get('competizione', '')} {ev.get('evento', '')} {ev.get('_raw', '')}".lower()
            if pair and (sp, pair) in anchors and (dt - anchors[(sp, pair)]).total_seconds() / 60 > 40:
                drop(ev, "anchor_replica_match"); continue
            elif not pair:
                ntk = _non_team_anchor_key(ev)
                if ntk:
                    if ntk[0] == "motor" and ev.get("_epg") and not ev.get("_live"):
                        if ntk not in nt_anchors or not any(abs((dt - ldt).total_seconds() / 60) <= 75 for ldt in nt_anchors[ntk]):
                            drop(ev, "anchor_motor_epg"); continue
                    elif ntk[0] == "winter" and ev.get("_epg"):
                        if ntk in nt_winter_it_dts and not any(abs((dt - ldt).total_seconds() / 60) <= 90 for ldt in nt_winter_it_dts[ntk]):
                            drop(ev, "anchor_winter_it"); continue
                        elif ntk in nt_anchors and not any(abs((dt - ldt).total_seconds() / 60) <= 90 for ldt in nt_anchors[ntk]):
                            drop(ev, "anchor_winter_alt"); continue
                        elif (dt.hour < 3 or dt.hour >= 22) and not ev.get("_live"):
                            drop(ev, "anchor_winter_notte"); continue
            if sp in WINTER_SPORTS and ev.get("_epg"):
                if dt.hour < 8 and EURO_WINTER_VENUES_RE.search(ev_low) and not ASIAN_WINTER_VENUES_RE.search(ev_low):
                    drop(ev, "winter_eu_mattina"); continue
                if (dt.hour >= 18 or dt.hour < 2) and ASIAN_WINTER_VENUES_RE.search(ev_low) and not ev.get("_live"):
                    drop(ev, "winter_asia_sera"); continue
        puliti.append(ev)

    clusters = []
    for ev in puliti:
        dt, sp, tit = ev_dt(ev), ev.get("sport", ""), ev.get("evento", "")
        parts = [] if (sp in WINTER_SPORTS or sp == "Scherma") else re.split(r"\s+[-–—]\s+", tit, maxsplit=1)
        ntk, placed, trank = _non_team_anchor_key(ev), False, _title_rank(ev)
        is_it_pref = (not ev.get("_epg")) or (ev.get("canale") in IT_WINTER_CHANS and ev.get("paese") == "Italia") or (ev.get("paese") == "Italia")
        if len(parts) == 2 and id(ev) not in manual_ids:
            for cl in clusters:
                if cl["sport"] != sp or not cl["sides"]:
                    continue
                if abs((dt - cl["dt"]).total_seconds()) <= 2700 and (_sides_match_fuzzy(parts[0], parts[1], cl["sides"][0], cl["sides"][1]) or _one_side_similar_fuzzy(parts[0], parts[1], cl["sides"][0], cl["sides"][1])):
                    cl["items"].append(ev)
                    if trank > cl["title_rank"] or (trank == cl["title_rank"] and not ev.get("_epg") and len(tit) > len(cl["best_title"])):
                        cl["best_title"], cl["title_rank"] = tit, trank
                    if "•" in ev.get("competizione", "") and "•" not in cl["best_comp"]:
                        cl["best_comp"] = ev.get("competizione", "")
                    placed = True
                    break
        elif ntk and id(ev) not in manual_ids:
            for cl in clusters:
                if cl["ntk"] == ntk and abs((dt - cl["dt"]).total_seconds()) <= 4500:
                    cl["items"].append(ev)
                    if is_it_pref and not cl["it_pref"]:
                        cl["best_title"], cl["best_comp"], cl["it_pref"], cl["title_rank"], cl["dt"] = tit, ev.get("competizione", ""), True, trank, dt
                    else:
                        if "•" in ev.get("competizione", "") and "•" not in cl["best_comp"]:
                            cl["best_comp"] = ev.get("competizione", "")
                    placed = True
                    break
        if not placed:
            clusters.append({"sport": sp, "dt": dt, "sides": parts if len(parts) == 2 else None, "ntk": ntk, "best_title": tit, "title_rank": trank, "best_comp": ev.get("competizione", ""), "it_pref": is_it_pref, "items": [ev]})

    for cl in clusters:
        if len(cl["items"]) > 1:
            for ev in cl["items"]:
                if id(ev) not in manual_ids:
                    if cl["sides"] or (cl["ntk"] and cl["ntk"][0] == "winter" and cl["it_pref"]):
                        ev["evento"] = cl["best_title"]
                    if cl["best_comp"] and cl["best_comp"] != cl["sport"]:
                        ev["competizione"] = cl["best_comp"]
                    if (cl["sides"] or cl["ntk"]) and abs((ev_dt(ev) - cl["dt"]).total_seconds()) <= 1200:
                        ev["data"], ev["ora"] = cl["dt"].strftime("%Y-%m-%d"), cl["dt"].strftime("%H:%M")

    before_mux = len(puliti)
    puliti = _risolvi_multiplex_e_conflitti(puliti)
    if before_mux > len(puliti):
        drop_reasons["multiplex_conflitti"] += (before_mux - len(puliti))

    sp_counts = Counter(ev.get("sport", "") for ev in puliti)
    out_by_country = Counter(ev.get("paese", "") for ev in puliti)
    print(f"🛡️ Anti-repliche: tenuti {len(puliti)} eventi su {len(tutti)} ({', '.join(f'{k}:{v}' for k, v in sp_counts.most_common(12))})")
    print("📉 Scarti filtri (top):", ", ".join(f"{k}:{v}" for k, v in drop_reasons.most_common(8)))
    for p_diag in ("Svizzera", "Polonia", "Romania", "Grecia", "Serbia"):
        if in_by_country[p_diag] >= 10 and drop_by_country.get(p_diag):
            top_d = ", ".join(f"{k}:{v}" for k, v in drop_by_country[p_diag].most_common(4))
            print(f"📉 Dettaglio {p_diag}: {in_by_country[p_diag]} -> {out_by_country[p_diag]} ({top_d})")
    return puliti


def deduplica(eventi, manuali=None):
    manual_ids = {id(m) for m in (manuali or [])}
    manual_slots = {(m.get("data", ""), m.get("sport", ""), m.get("canale", "")) for m in (manuali or [])}

    def src_rank(ev):
        if id(ev) in manual_ids:
            return 0
        if not ev.get("_epg"):
            return 1 if ev.get("_live") else 2
        return 3 if ev.get("_live") else 4

    ordinati = sorted(eventi, key=lambda x: (src_rank(x), x.get("data", ""), x.get("ora", ""), -len(x.get("evento", ""))))
    visti_exact, visti_canale_match, visti_ch_tokens, puliti = set(), {}, {}, []

    for ev in ordinati:
        is_man = id(ev) in manual_ids
        if not is_man and (ev.get("data", ""), ev.get("sport", ""), ev.get("canale", "")) in manual_slots:
            continue
        tb = re.sub(r"\b(fc|sc|ec|cr|ca|sv|vfb)\b", "", ev.get("evento", "").split(":", 1)[-1].lower())
        ch_norm = re.sub(r"[^\w]", "", (ev.get("canale") or "").lower(), flags=re.UNICODE)
        tb_norm = re.sub(r"[^\w]", "", tb, flags=re.UNICODE)[:64]

        k_exact = (ev.get("data", ""), ev.get("ora", ""), ev.get("paese", ""), ch_norm, tb_norm)
        if k_exact in visti_exact:
            continue

        pair = None if ev.get("sport") in ("Sci Alpino", "Sci Freestyle", "Snowboard", "Biathlon & Fondo", "Bob & Skeleton", "Pattinaggio", "Scherma") else extract_team_pair_py(ev.get("evento", ""))
        ntk = None if pair else _non_team_anchor_key(ev)
        sig_key = pair if pair else (ntk if ntk else tb_norm)
        if sig_key and not is_man:
            mins = int(ev.get("ora", "00:00")[:2]) * 60 + int(ev.get("ora", "00:00")[3:])
            ck = (ev.get("data", ""), ev.get("paese", ""), ch_norm, ev.get("sport", ""), sig_key)
            if any(abs(mins - pm) <= 100 for pm in visti_canale_match.get(ck, [])):
                continue
            if not pair:
                toks = {w for w in re.findall(r"[a-zà-ÿ0-9]{3,}", (ev.get("evento") or "").lower())}
                tk_key = (ev.get("data", ""), ev.get("paese", ""), ch_norm, ev.get("sport", ""), ntk)
                if len(toks) >= 2 and any(abs(mins - pm) <= 45 and toks <= ptoks for pm, ptoks in visti_ch_tokens.get(tk_key, [])):
                    continue
                if len(toks) >= 2:
                    visti_ch_tokens.setdefault(tk_key, []).append((mins, toks))
            visti_canale_match.setdefault(ck, []).append(mins)

        visti_exact.add(k_exact)
        for k_priv in [kp for kp in ev if kp.startswith("_")]:
            ev.pop(k_priv, None)
        puliti.append(ev)

    puliti.sort(key=lambda x: (x.get("data", ""), x.get("ora", ""), x.get("paese", ""), x.get("canale", "")))
    return puliti


def _sanitize_saved_event(ev, hidden_rules=None):
    ch = _clean_ch_name(ev.get("canale", ""))
    paese = ev.get("paese", "")
    if not ch or is_channel_blocked(ch, paese) or _is_foreign_domestic(ch, paese):
        return None
    if _is_hidden_by_box(ev, hidden_rules or []):
        return None
    if ev.get("tipo") == "pay" and paese not in ALLOWED_PAY_COUNTRIES:
        return None
    if ev.get("sport") in ("College Basket (NCAA)", "Badminton", "Triathlon"):
        return None
    if ev.get("sport") == "Programmi & Magazine" and paese != "DAZN Free Italia":
        return None
    full_t = f"{ev.get('sport', '')} {ev.get('competizione', '')} {ev.get('evento', '')}"
    low_t = full_t.lower()
    if BANNED_EVENT_RE.search(full_t) or ha_anno_passato(low_t):
        return None
    if re.search(SECONDA_DIVISIONE_REGEX, low_t) and not (ev.get("sport") == "Calcio" and re.search(r"\bserie\s*b(?:kt)?\b", low_t) and paese in ("Italia", "DAZN Free Italia", "Europa")):
        return None
    if re.search(BR_VOLLEY_EXCL_REGEX, low_t) or re.search(ROMANIA_CALCIO_REGEX, low_t) or re.search(COLOMBIA_CALCIO_REGEX, low_t) or re.search(MONTENEGRO_CALCIO_REGEX, low_t) or re.search(AUSTRIA_BASKET_REGEX, low_t):
        return None
    if not re.search(EURO_CUPS_REGEX, low_t) and (re.search(ALBANIA_CALCIO_REGEX, low_t) or re.search(UK_MINOR_CALCIO_REGEX, low_t) or re.search(SPAIN_MINOR_CALCIO_REGEX, low_t) or re.search(BOSNIA_CALCIO_REGEX, low_t) or re.search(SWISS_CLUBS_REGEX, low_t) or re.search(CYPRUS_CALCIO_REGEX, low_t) or re.search(SLOVAKIA_CALCIO_REGEX, low_t)):
        return None
    if ev.get("sport") == "Golf" and not re.search(GOLF_MAJORS_REGEX, low_t):
        return None
    if ev.get("sport") == "MotoGP" and NOW.month in (12, 1):
        return None
    if ev.get("sport") == "Calcio" and re.search(r"\b(?:verona\s*-\s*tours|eisenach\s*-\s*hannover)\b", low_t):
        return None
    if ev.get("sport") == "Tiro a Segno" and ev.get("ora", "00:00") >= "20:00":
        return None
    if ev.get("sport") == "Basket & NBA" and paese == "Turchia" and not re.search(r"\b(?:nba|eurolega|euroleague|evroliga|avrupa\s+ligi|eurocup)\b", low_t):
        return None
    if any(p in low_t for p in PAROLE_DA_ESCLUDERE):
        return None
    if re.search(r"\baustralian\s+open\b", low_t) and NOW.month not in (1, 2):
        return None
    if re.search(r"\broland\s+garros\b", low_t) and NOW.month not in (5, 6):
        return None
    if re.search(r"\bwimbledon\b", low_t) and NOW.month not in (6, 7):
        return None
    if ev.get("sport") != "Programmi & Magazine" and re.search(MAGAZINE_ALWAYS_REGEX, low_t):
        return None
    if ev.get("evento", "").startswith("UFC & MMA ") and ev.get("sport") == "UFC & MMA":
        return None
    if re.search(r"\b(?:meias|semifinal|finale|quarti|ottavi)\b", (ev.get("evento") or "").split(" - ")[-1], re.I) and " - " in (ev.get("evento") or ""):
        return None
    if "voleibol" in (ev.get("competizione") or "").lower() and ev.get("sport") == "Calcio":
        ev["sport"] = "Pallavolo"
        ev["competizione"] = "Pallavolo"
    ev["canale"] = ch
    ev["competizione"] = traduci_testo_it(ev.get("competizione", ""))
    ev["evento"] = traduci_evento_it(ev.get("evento", ""), is_cricket=(ev.get("sport") == "Cricket"))
    return ev


def carica_oggi_passati(hidden_rules=None):
    oggi_str = NOW.strftime("%Y-%m-%d")
    ora_now = NOW.strftime("%H:%M")
    if not os.path.exists("eventi.json"):
        return []
    out, seen = [], set()
    try:
        with open("eventi.json", "r", encoding="utf-8") as f:
            for raw_ev in json.load(f):
                if raw_ev.get("data") != oggi_str or raw_ev.get("ora", "99:99") >= ora_now:
                    continue
                ev = _sanitize_saved_event(dict(raw_ev), hidden_rules=hidden_rules)
                if not ev:
                    continue
                ev["_live"] = True
                k = (ev.get("data"), ev.get("ora"), ev.get("paese"), ev.get("canale"), ev.get("evento"))
                if k not in seen:
                    seen.add(k)
                    out.append(ev)
        if out:
            print(f"📌 Recuperati {len(out)} eventi di oggi già iniziati da eventi.json")
    except Exception as e:
        print(f"⚠️ Errore lettura eventi passati di oggi: {e}")
    return out


def genera_serie_b_it(real_fixtures):
    out = []
    for fx in real_fixtures:
        if not (MIN_DT <= fx["dt"] <= MAX_DT):
            continue
        if fx.get("sport") == "Calcio" and fx.get("comp") == "Serie BKT":
            out.append({
                "data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"),
                "sport": "Calcio", "competizione": "Serie BKT", "evento": f"{fx['t1']} - {fx['t2']}",
                "paese": "Italia", "canale": "DAZN IT", "link": "https://www.dazn.com/it-IT/home",
                "tipo": "pay", "_live": True, "_raw": f"Serie BKT {fx['t1']} - {fx['t2']}",
            })
    print(f"✨ DAZN IT (Serie BKT): {len(out)} partite")
    return out


def genera_disney_it(real_fixtures):
    out, espn_nets = [], {"ABC", "ESPN", "ESPN2", "ESPNU", "ESPN+", "ACC", "SECN"}
    for fx in real_fixtures:
        if not (MIN_DT <= fx["dt"] <= MAX_DT):
            continue
        sp = fx.get("sport")
        if (sp == "Hockey su ghiaccio" and fx.get("comp") == "NHL") or (sp == "College Football" and (fx.get("nets", set()) & espn_nets)):
            out.append({
                "data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"),
                "sport": sp, "competizione": fx["comp"], "evento": f"{fx['t1']} - {fx['t2']}",
                "paese": "Italia", "canale": "Disney+ IT", "link": "https://www.disneyplus.com/",
                "tipo": "pay", "_live": True, "_raw": f"{fx['comp']} {fx['t1']} - {fx['t2']}",
            })
    print(f"✨ Disney+ IT (NHL + College Football): {len(out)} partite")
    return out


def genera_prime_video_it(real_fixtures):
    out = []
    for fx in real_fixtures:
        if not (MIN_DT <= fx["dt"] <= MAX_DT):
            continue
        if fx.get("sport") == "Basket & NBA" and fx.get("comp") == "NBA" and any("PRIME" in n or "AMAZON" in n for n in fx.get("nets", set())):
            out.append({
                "data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"),
                "sport": "Basket & NBA", "competizione": "NBA", "evento": f"{fx['t1']} - {fx['t2']}",
                "paese": "Italia", "canale": "Prime Video IT", "link": "https://www.primevideo.com/",
                "tipo": "pay", "_live": True, "_raw": f"NBA {fx['t1']} - {fx['t2']}",
            })
    print(f"✨ Prime Video IT (NBA): {len(out)} partite")
    return out


def main():
    t0 = time.monotonic()
    manuali, hidden_rules = carica_manuali()
    oggi_passati = carica_oggi_passati(hidden_rules=hidden_rules)
    past_history = carica_storico_match()

    t_c0 = time.monotonic()
    real_fixtures = scarica_calendari_reali()
    t_cal = time.monotonic() - t_c0

    t_it0 = time.monotonic()
    it_events, tv8_differite, tv8_dirette, it_dates = scarica_guide_italiane(real_fixtures)
    uk_events, uk_fx = scarica_uk_live_sources()
    el_events, el_fx = scarica_euroleague_tv_listings(real_fixtures)
    real_fixtures = real_fixtures + uk_fx + el_fx
    t_it = time.monotonic() - t_it0

    t_epg0 = time.monotonic()
    epg_eventi = scarica_epg_paesi(tv8_differite=tv8_differite, tv8_dirette=tv8_dirette, it_events=it_events, it_dates=it_dates)
    it_slots = {(e["data"], e["canale"], int(e["ora"][:2]) * 60 + int(e["ora"][3:])) for e in it_events if not e.get("_epg")}
    epg_filtrati = [ev for ev in epg_eventi if not (ev.get("paese") == "Italia" and any(d == ev["data"] and c == ev["canale"] and abs((int(ev["ora"][:2]) * 60 + int(ev["ora"][3:])) - m_it) <= 30 for d, c, m_it in it_slots))]
    t_epg = time.monotonic() - t_epg0

    t_m0 = time.monotonic()
    tutti = (
        it_events + scarica_raiplay_sport() + uk_events + el_events
        + scarica_destination_calcio(real_fixtures)
        + scarica_dazn_free_multi(real_fixtures)
        + scarica_abema_e_dazn_jp(real_fixtures)
        + scarica_cbc_sports_ca()
        + genera_serie_b_it(real_fixtures)
        + genera_disney_it(real_fixtures) + genera_prime_video_it(real_fixtures)
        + scarica_plus_fifa_free(real_fixtures)
        + scarica_livesportsontv_usa_canada(real_fixtures) + scarica_streamlister_fast(real_fixtures)
        + scarica_fotmob_multi_e_livesoccertv(real_fixtures)
        + scarica_footyassist_backup(real_fixtures)
        + scarica_worldsoccertalk_usa(real_fixtures)
        + scarica_xsports_br() + scarica_futebolnatv_br() + scarica_olimpiadatododia_br()
        + scarica_portal_midia_esporte_br() + scarica_auvaromaia_br() + scarica_gfesporte_br()
        + scarica_mantosdofutebol_br() + scarica_futnatv_br()
        + epg_filtrati + scarica_digisport_ro_online() + scarica_rsi_play() + scarica_rtp_play()
        + scarica_rtve_play() + scarica_ct_sport_plus() + scarica_sporteurope_free()
        + scarica_ertflix_gr() + scarica_albania_sport() + scarica_arena_sport_ufficiale()
        + scarica_sporekrani_tr() + scarica_azerbaijan() + scarica_idman_az()
        + scarica_qazsport_kz() + scarica_sudafrica_free()
        + scarica_icc_tv_cricket() + scarica_youtube_streams() + manuali
    )
    t_mondo = time.monotonic() - t_m0

    t_f0 = time.monotonic()
    tutti_live = filtra_repliche_e_arricchisci(tutti, real_fixtures, manuali, it_events=it_events, tv8_differite=tv8_differite, tv8_dirette=tv8_dirette, past_history=past_history, hidden_rules=hidden_rules)
    finali = deduplica(tutti_live + oggi_passati, manuali)
    t_filt = time.monotonic() - t_f0

    print(f"🧹 Deduplica: {len(tutti_live)} (+{len(oggi_passati)} già iniziati) -> {len(finali)} eventi")
    print(f"⏱️ Tempi: Calendari {t_cal:.1f}s | IT+UK+EL {t_it:.1f}s | EPG {t_epg:.1f}s | Mondo/YT {t_mondo:.1f}s | Filtri {t_filt:.1f}s | Totale {time.monotonic() - t0:.1f}s")

    salva_storico_match(real_fixtures, finali, past_history=past_history)
    if finali:
        with open("eventi.json", "w", encoding="utf-8") as f:
            json.dump(finali, f, ensure_ascii=False, indent=2)
        with open("meta.json", "w", encoding="utf-8") as f:
            json.dump({"ultimo_aggiornamento": NOW.strftime("%d/%m/%Y alle %H:%M"), "totale_eventi": len(finali)}, f, ensure_ascii=False, indent=2)
        by_country = Counter(ev.get("paese", "") for ev in finali)
        print("📊 Riepilogo da oggi per paese:", ", ".join(f"{k}:{v}" for k, v in by_country.most_common()))
        print(f"🎉 Salvati {len(finali)} eventi da oggi ({NOW.strftime('%Y-%m-%d')}) in eventi.json!")


if __name__ == "__main__":
    main()
