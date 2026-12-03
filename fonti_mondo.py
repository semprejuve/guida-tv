import concurrent.futures
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urljoin
import requests
from bs4 import BeautifulSoup
from dati_tv import *


def scarica_livesportsontv_usa_canada(real_fixtures=None):
    risultati = []
    print("🇺🇸🇨🇦 Controllo LiveSportsOnTV (USA & Canada Free + Pay)...")
    channels = [
        ("https://www.livesportsontv.com/channel/telemundo-deportes-ahora", "Telemundo Deportes Ahora", "USA", "https://www.youtube.com/@deportes", "free"),
        ("https://www.livesportsontv.com/channel/telemundo", "Telemundo", "USA", "https://www.telemundodeportes.com/", "free"),
        ("https://www.livesportsontv.com/channel/cbs-sports-golazo-network", "CBS Sports Golazo", "USA", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free"),
        ("https://www.livesportsontv.com/channel/fandango", "Fandango (USA)", "USA", "https://athome.fandango.com/content/browse/uxpage/Bundesliga/244140", "free"),
        ("https://www.livesportsontv.com/channel/peacock", "Peacock", "USA", "https://www.peacocktv.com/", "pay"),
        ("https://www.livesportsontv.com/channel/paramount-plus", "Paramount+ US", "USA", "https://www.paramountplus.com/", "pay"),
        ("https://www.livesportsontv.com/channel/espn-plus", "ESPN+", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/espn", "ESPN", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/espn2", "ESPN2", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/fs1", "FS1", "USA", "https://www.foxsports.com/", "pay"),
        ("https://www.livesportsontv.com/channel/usa-network", "USA Network", "USA", "https://www.usanetwork.com/", "pay"),
        ("https://www.livesportsontv.com/channel/tnt", "TNT", "USA", "https://www.tntdrama.com/", "pay"),
        ("https://www.livesportsontv.com/channel/nba-tv", "NBA TV", "USA", "https://www.nba.com/watch/nbatv", "pay"),
        ("https://www.livesportsontv.com/channel/dazn-canada", "DAZN Canada", "Canada", "https://www.dazn.com/en-CA/home", "pay"),
        ("https://www.livesportsontv.com/channel/tsn", "TSN", "Canada", "https://www.tsn.ca/", "pay"),
        ("https://www.livesportsontv.com/channel/sportsnet", "Sportsnet", "Canada", "https://www.sportsnet.ca/", "pay"),
    ]
    by_pair_fx = {}
    for fx in (real_fixtures or []):
        for pk in fx["keys_list"]:
            by_pair_fx.setdefault(pk, []).append(fx)

    mesi_en = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
    now_et = NOW.astimezone(ET_TZ)

    def fetch_ch(item):
        url, ch_name, paese, ch_link, tipo = item
        out = []
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=16)
            if r.status_code != 200: return out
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
                sport = classifica_sport(f"{ev_title} {comp_hint}".strip(), f"{ev_title} {comp_hint}".strip(), True, paese=paese, canale=ch_name)
                if not sport: continue
                try: dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                except Exception: continue
                pair = extract_team_pair_py(ev_title)
                if pair and pair in by_pair_fx:
                    cand_real = [fx["dt"] for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_it).total_seconds()) <= 36000]
                    if cand_real: dt_it = min(cand_real, key=lambda d: abs((d - dt_it).total_seconds()))
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(ev_title, comp_hint, "", "", sport, paese, dt=dt_it)
                    out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": ch_link, "tipo": tipo, "_live": True, "_raw": f"{ev_title} {comp_hint}"})
        except Exception:
            pass
        return out

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    futs = [ex.submit(fetch_ch, c) for c in channels]
    done, _ = concurrent.futures.wait(futs, timeout=28)
    for fut in done:
        try: risultati.extend(fut.result())
        except Exception: pass
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ LiveSportsOnTV USA/CA: {len(risultati)} eventi")
    return risultati


def scarica_worldsoccertalk_usa(real_fixtures=None):
    risultati = []
    print("🇺🇸 Controllo WorldSoccerTalk (USA TV)...")
    by_pair_fx = {}
    for fx in (real_fixtures or []):
        if fx["sport"] == "Calcio":
            for pk in fx["keys_list"]:
                by_pair_fx.setdefault(pk, []).append(fx)
    us_specs = [
        ("Peacock", "https://www.peacocktv.com/", "pay", r"\bpeacock\b"),
        ("Paramount+ US", "https://www.paramountplus.com/", "pay", r"\bparamount\s*\+|\bparamount\s+plus\b"),
        ("CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free", r"\bgolazo\b"),
        ("CBS", "https://www.cbssports.com/", "free", r"\bcbs\b(?!\s*sports)"),
        ("NBC", "https://www.nbcsports.com/", "free", r"\bnbc\b(?!\s*universo)"),
        ("USA Network", "https://www.usanetwork.com/", "pay", r"\busa\s*network\b"),
        ("Telemundo", "https://www.telemundodeportes.com/", "free", r"\btelemundo\b"),
        ("ESPN+", "https://www.espn.com/watch/", "pay", r"\bespn\s*\+|\bespn\s+plus\b|\bespn\s+select\b"),
        ("ESPN", "https://www.espn.com/watch/", "pay", r"\bespn\b(?![+\s]*2)"),
        ("ESPN2", "https://www.espn.com/watch/", "pay", r"\bespn\s*2\b"),
        ("FS1", "https://www.foxsports.com/", "pay", r"\bfs1\b|\bfox\s+sports\s+1\b"),
        ("FOX", "https://www.foxsports.com/", "free", r"\bfox\b(?!\s*sports)"),
    ]
    try:
        r = http_get("https://worldsoccertalk.com/wp-json/wp/v2/posts?per_page=10&orderby=date&order=desc", timeout=20)
        if r.status_code == 200 and r.text.strip().startswith("["):
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True)
                content = BeautifulSoup(p.get("content", {}).get("rendered", ""), "html.parser").get_text("\n")
                pair = extract_team_pair_py(tit)
                if not pair or pair not in by_pair_fx: continue
                fx_list = [fx for fx in by_pair_fx[pair] if MIN_DT <= fx["dt"] <= MAX_DT]
                if not fx_list or classifica_sport(tit, f"{tit} {content[:500]}", True, paese="USA") != "Calcio": continue
                fx0, low_c = fx_list[0], content[:1500].lower()
                for cname, clink, ctipo, pat in us_specs:
                    if re.search(pat, low_c):
                        risultati.append({"data": fx0["dt"].strftime("%Y-%m-%d"), "ora": fx0["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": fx0["comp"] or "Calcio", "evento": f"{fx0['t1']} - {fx0['t2']}", "paese": "USA", "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": tit})
    except Exception:
        pass
    print(f"✅ WorldSoccerTalk USA: {len(risultati)} eventi")
    return risultati


def scarica_fandango_usa(real_fixtures):
    risultati = []
    print("🇺🇸 Controllo Fandango USA (Bundesliga)...")
    try:
        r_bl = http_get("https://www.bundesliga.com/en/bundesliga/matchday", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=20)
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
                risultati.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": "Bundesliga", "evento": f"{fx['t1']} - {fx['t2']}", "paese": "USA", "canale": "Fandango (USA)", "link": "https://athome.fandango.com/content/browse/uxpage/Bundesliga/244140", "tipo": "free", "_live": True, "_raw": ""})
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
        ("CazéTV (YouTube)", "Brasile YouTube", "CazeTV", "https://www.youtube.com/@CazeTV", True, ""),
        ("Canal GOAT (YouTube)", "Brasile YouTube", "canalgoatbr", "https://www.youtube.com/@canalgoatbr", True, ""),
        ("TNT Sports (YouTube)", "Brasile YouTube", "TNTSportsBR", "https://www.youtube.com/@TNTSportsBR", True, ""),
    ]
    print("▶️ Controllo dirette/programmate sui canali YouTube...")
    for ch_name, paese, handle, ch_url, sport_only, default_sport in yt_channels:
        try:
            r = requests.get(f"https://www.youtube.com/@{handle}/streams", headers=YT_HEADERS, timeout=18)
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
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": f"https://www.youtube.com/watch?v={vid}" if vid else ch_url, "tipo": "free", "_live": True, "_raw": title})
        except Exception:
            pass
    print(f"✅ YouTube Streams: {len(risultati)} eventi")
    return risultati


BR_TV_SPECS = [
    ("TV Globo", "Brasile", "https://globoplay.globo.com/", "free", r"\b(?:tv\s+)?globo\b(?!\s*play)"),
    ("SBT", "Brasile", "https://www.sbt.com.br/ao-vivo", "free", r"\bsbt\b(?!\s*sports)"),
    ("Record", "Brasile", "https://www.playplus.com/", "free", r"\brecord\b"),
    ("Band", "Brasile", "https://www.band.uol.com.br/ao-vivo", "free", r"\bband\b(?!\s*sports)"),
    ("SporTV", "Brasile", "https://ge.globo.com/sportv/", "pay", r"\bsportv\b(?!\s*[23])"),
    ("SporTV 2", "Brasile", "https://ge.globo.com/sportv/", "pay", r"\bsportv\s*2\b"),
    ("SporTV 3", "Brasile", "https://ge.globo.com/sportv/", "pay", r"\bsportv\s*3\b"),
    ("Premiere", "Brasile", "https://premiere.globo.com/", "pay", r"\bpremiere\b"),
    ("ESPN BR", "Brasile", "https://www.espn.com.br/", "pay", r"\bespn\b(?![234\s]*youtube)"),
    ("ESPN 2 BR", "Brasile", "https://www.espn.com.br/", "pay", r"\bespn\s*2\b"),
    ("BandSports", "Brasile", "https://bandsports.uol.com.br/", "pay", r"\bbandsports\b"),
    ("Prime Video BR", "Brasile", "https://www.primevideo.com/", "pay", r"\bprime\s+video\b|\bamazon\s+prime\b"),
    ("Paramount+ BR", "Brasile", "https://www.paramountplus.com/", "pay", r"\bparamount\s*\+"),
    ("Disney+ BR", "Brasile", "https://www.disneyplus.com/", "pay", r"\bdisney\s*\+"),
]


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
    if "copa da it" in s: return "Coppa Italia"
    if "copa do rei" in s: return "Coppa del Re"
    if "copa da alemanha" in s: return "Coppa di Germania"
    if "copa da fran" in s: return "Coppa di Francia"
    if "copa do brasil" in s: return "Coppa del Brasile"
    if "alem" in s: return "Bundesliga"
    if "espanh" in s or "laliga" in s: return "LaLiga"
    if "italian" in s: return "Serie A"
    if "franc" in s: return "Ligue 1"
    if "ingl" in s: return "Premier League"
    if "portug" in s: return "Liga Portugal"
    if "holand" in s: return "Eredivisie"
    if "euroliga" in s: return "Eurolega"
    return sez


def estrai_br_html(html_txt, base_dt):
    ris, sez = [], ""
    for rl in BeautifulSoup(html_txt, "html.parser").get_text("\n").splitlines():
        line = re.sub(r"\s+", " ", rl).strip()
        if not line: continue
        if len(line) < 60 and not re.search(r"\d{1,2}[h:]\d{2}\s*[–—\-]", line):
            if any(k in line.lower() for k in ["futebol", "campeonato", "eliminat", "copa ", "taça", "liga ", "euroliga", "vôlei", "volei", "basquete", "nba", "nbb", "tênis", "automobilismo", "fórmula 1", "motogp", "nfl", "brasileirão", "laliga", "bundesliga", "premier league", "ligue 1"]):
                sez = normalizza_sez_br(line)
            continue
        m = re.search(r"(\d{1,2})[h:](\d{2})?\s*[–—\-]\s*(.+?)\s+[–—\-]\s+(.+)$", line)
        if not m: continue
        yt_chans = risolvi_canali_br(m.group(4))
        tv_chans = [(cn, cp, cl, ct) for cn, cp, cl, ct, pat in BR_TV_SPECS if re.search(pat, m.group(4).lower())]
        if not yt_chans and not tv_chans: continue
        corpo = m.group(3).strip()
        comp, ev = ([x.strip() for x in corpo.split(":", 1)] if ":" in corpo else (sez or "Sport Brasile", corpo))
        mp = re.search(r"\(([^)]+)\)\s*$", ev)
        if mp and "youtube" not in mp.group(1).lower():
            if not comp or comp in ("Sport Brasile", "Bundesliga", "LaLiga", "Serie A", "Ligue 1", "Premier League"): comp = mp.group(1).strip()
            ev = re.sub(r"\s*\([^)]+\)\s*$", "", ev).strip()
        sport = classifica_sport(f"{sez} {comp} {ev}", f"{sez} {comp} {ev}", True, paese="Brasile YouTube")
        if not sport or sport == "Match Sconosciuto": continue
        try: dt_it = datetime(base_dt.year, base_dt.month, base_dt.day, int(m.group(1)), int(m.group(2) or "0"), tzinfo=BR_TZ).astimezone(ROME_TZ)
        except Exception: continue
        if not (MIN_DT <= dt_it <= MAX_DT): continue
        comp_it, ev_it = traduci_testo_it(comp), traduci_evento_it(ev)
        if yt_chans:
            nome = " / ".join(c[0].replace(" (YouTube)", "") for c in yt_chans) + " (YouTube)"
            ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp_it, "evento": ev_it, "paese": "Brasile YouTube", "canale": nome, "link": yt_chans[0][1], "tipo": "free", "_live": True, "_raw": f"{comp} {ev}"})
        for cn, cp, cl, ct in tv_chans:
            ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp_it, "evento": ev_it, "paese": cp, "canale": cn, "link": cl, "tipo": ct, "_live": True, "_raw": f"{comp} {ev}"})
    return ris


def scarica_portal_midia_esporte_br():
    risultati = []
    print("🇧🇷 Controllo Portal Mídia Esporte...")
    try:
        r = http_get("https://www.portalmidiaesporte.com/feeds/posts/default?alt=json&max-results=15", timeout=22)
        if r.status_code != 200 or not r.text.strip().startswith("{"): return risultati
        for entry in r.json().get("feed", {}).get("entry", []):
            tit = (entry.get("title") or {}).get("$t", "")
            pub_raw = (entry.get("published") or {}).get("$t", "")
            html_body = (entry.get("content") or {}).get("$t", "")
            if not tit or not html_body or not re.search(r"agenda|onde\s+assistir|jogos\s+de\s+hoje|lives\s+esportivas|transmiss", tit.lower()):
                continue
            try: pub_dt = datetime.fromisoformat(pub_raw[:19]).replace(tzinfo=BR_TZ)
            except Exception: pub_dt = NOW.astimezone(BR_TZ)
            base_dt = risolvi_data_post_br(pub_dt, tit)
            for raw in BeautifulSoup(html_body, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", raw).strip()
                m_url = re.search(r"https?://(?:www\.)?(?:youtube\.com/watch\?v=[\w-]+|youtu\.be/[\w-]+)", ln)
                direct_yt = m_url.group(0) if m_url else ""
                ln_clean = re.sub(r"https?://\S+", "", ln).strip()
                m = re.search(r"(\d{1,2})[h:](\d{2})?\s*[–—\-]\s*(.+?)\s+[–—\-]\s+(.+)$", ln_clean)
                if not m: continue
                hh, mm = int(m.group(1)), int(m.group(2) or "0")
                corpo, ch_txt = m.group(3).strip(), m.group(4).strip()
                sport = classifica_sport(corpo, corpo, True, paese="Brasile")
                if not sport or sport == "Match Sconosciuto": continue
                try: dt_it = datetime(base_dt.year, base_dt.month, base_dt.day, hh, mm, tzinfo=BR_TZ).astimezone(ROME_TZ)
                except Exception: continue
                if not (MIN_DT <= dt_it <= MAX_DT): continue
                comp, ev_clean = arricchisci_epg(corpo, "", "", "", sport, "Brasile", dt=dt_it)
                for yname, ylink in risolvi_canali_br(ch_txt):
                    risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Brasile YouTube", "canale": yname, "link": direct_yt or ylink, "tipo": "free", "_live": True, "_raw": corpo})
                for cname, cpaese, clink, ctipo, pat in BR_TV_SPECS:
                    if re.search(pat, ch_txt.lower()):
                        risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": cpaese, "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": corpo})
    except Exception:
        pass
    print(f"✅ Portal Mídia Esporte: {len(risultati)} eventi")
    return risultati


def scarica_futebol_tv_br():
    risultati, base = [], "https://futebol.tv.br"
    print("🇧🇷 Controllo futebol.tv.br...")
    now_br = NOW.astimezone(BR_TZ)
    for slug, base_d in (("jogos-de-hoje", now_br.date()), ("jogos-de-amanha", (now_br + timedelta(days=1)).date())):
        try:
            r = http_get(f"{base}/{slug}", timeout=22)
            if r.status_code != 200: continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_time, cur_ev, cur_comp = None, "", ""
            for ln in lines:
                mt = re.match(r"^(\d{2}):(\d{2})$", ln)
                if mt:
                    cur_time = (int(mt.group(1)), int(mt.group(2)))
                    cur_ev, cur_comp = "", ""
                    continue
                if cur_time and not cur_ev and (" x " in ln or " vs " in ln.lower()) and "Ver " not in ln:
                    cur_ev = re.sub(r"Escudo\s+\S+\s*", "", ln).strip()
                    continue
                if cur_time and cur_ev:
                    yt_chans = risolvi_canali_br(ln)
                    if yt_chans and classifica_sport(f"futebol {cur_comp} {cur_ev}", f"futebol {cur_comp} {cur_ev}", True, paese="Brasile YouTube") == "Calcio":
                        dt_it = datetime(base_d.year, base_d.month, base_d.day, cur_time[0], cur_time[1], tzinfo=BR_TZ).astimezone(ROME_TZ)
                        if MIN_DT <= dt_it <= MAX_DT:
                            for nc, lyt in yt_chans:
                                risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": traduci_testo_it(cur_comp or "Calcio"), "evento": traduci_evento_it(cur_ev), "paese": "Brasile YouTube", "canale": nc, "link": lyt, "tipo": "free", "_live": True, "_raw": f"{cur_comp} {cur_ev}"})
                    elif not cur_comp and len(ln) < 45 and "Escudo" not in ln and "Ver " not in ln:
                        cur_comp = ln
        except Exception:
            pass
    print(f"✅ futebol.tv.br: {len(risultati)} eventi")
    return risultati


def scarica_auvaromaia_br():
    ris = []
    try:
        r = http_get("https://auvaromaia.com/wp-json/wp/v2/posts?search=Agenda+esportiva&orderby=date&order=desc&per_page=7", timeout=22)
        if r.status_code == 200 and r.text.strip().startswith("["):
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text()
                if "agenda esportiva" in tit.lower():
                    ris.extend(estrai_br_html(p.get("content", {}).get("rendered", ""), risolvi_data_post_br(datetime.fromisoformat(p["date"][:19]), tit)))
    except Exception:
        pass
    if not ris:
        try:
            r = http_get("https://auvaromaia.com/feed/", timeout=22)
            if r.status_code == 200:
                root = ET.fromstring(r.content)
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
        r = http_get("https://www.gfesporte.com.br/", timeout=22)
        if r.status_code == 200:
            links, visti = [], set()
            for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
                href, txt = urljoin("https://www.gfesporte.com.br/", a["href"]), a.get_text(" ", strip=True)
                if ("programacao-esportiva" in href.lower() or "programa" in href.lower() or "agenda esportiva" in txt.lower() or "programação esportiva" in txt.lower()) and href not in visti:
                    visti.add(href); links.append((href, txt))
            for u, txt in links[:6]:
                rp = http_get(u, timeout=20)
                if rp.status_code == 200:
                    h1 = BeautifulSoup(rp.text, "html.parser").find("h1")
                    ris.extend(estrai_br_html(rp.text, risolvi_data_post_br(NOW.astimezone(BR_TZ), h1.get_text(" ", strip=True) if h1 else txt)))
    except Exception:
        pass
    if not ris:
        try:
            r = http_get("https://www.gfesporte.com.br/feed/", timeout=22)
            if r.status_code == 200:
                ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
                for it in ET.fromstring(r.content).findall("./channel/item"):
                    tit = it.findtext("title") or ""
                    if "agenda" in tit.lower() or "programação" in tit.lower() or "programacao" in tit.lower():
                        ris.extend(estrai_br_html(it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or "", risolvi_data_post_br(NOW.astimezone(BR_TZ), tit)))
        except Exception:
            pass
    print(f"✅ GFEsporte: {len(ris)} eventi")
    return ris


def scarica_ondeassistir_br():
    ris = []
    try:
        r = http_get("https://ondeassistir.net.br/", timeout=22)
        if r.status_code != 200: return ris
        soup = BeautifulSoup(r.text, "html.parser")
        now_br = NOW.astimezone(BR_TZ)
        cur_date = now_br.date()
        for raw in soup.get_text("\n").splitlines():
            ln = re.sub(r"\s+", " ", raw).strip()
            md = re.search(r"\b(\d{2})/(\d{2})\b", ln)
            if md and len(ln) < 25:
                m_num = int(md.group(2))
                yr = now_br.year + (1 if now_br.month == 12 and m_num == 1 else 0)
                try: cur_date = datetime(yr, m_num, int(md.group(1))).date()
                except Exception: pass
                continue
            if re.search(r"^\d{1,2}h\d{2}\s*[–—\-]", ln):
                ris.extend(estrai_br_html(f"<p>{ln}</p>", datetime(cur_date.year, cur_date.month, cur_date.day)))
    except Exception:
        pass
    print(f"✅ OndeAssistir BR: {len(ris)} eventi")
    return ris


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
                        risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Kazakistan", "canale": "TV Khabar", "link": "https://khabar.kz/ru/online", "tipo": "free", "_live": bool(re.search(LIVE_WORDS_REGEX, f"{tit} {desc}".lower())), "_raw": f"{tit} {desc}"})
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
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Kazakistan", "canale": "TV Khabar", "link": "https://khabar.kz/ru/online", "tipo": "free", "_live": False, "_raw": tit})
        except Exception:
            pass
    print(f"✅ TV Khabar: {len(risultati)} eventi")
    return risultati


def _scarica_epg_pw_channel(channel_id, nome_canale, paese, link, tipo="free", sport_only=False):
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
                ris.append({"data": dt.strftime("%Y-%m-%d"), "ora": dt.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": nome_canale, "link": link, "tipo": tipo, "_live": has_live, "_raw": f"{title} {sub_title} {desc}"})
    except Exception:
        pass
    return ris


def scarica_azerbaijan_e_armenia():
    risultati = []
    print("🇦🇿🇦🇲 Controllo CBC Sport, İctimai TV e Fast Sports Armenia...")
    risultati.extend(_scarica_epg_pw_channel(571303, "İctimai TV", "Azerbaigian", "https://itv.az/live", "free", False) or _scarica_epg_pw_channel(6422, "İctimai TV", "Azerbaigian", "https://itv.az/live", "free", False))
    risultati.extend(_scarica_epg_pw_channel(436515, "Fast Sports", "Armenia", "https://fasttv.am/", "pay", True))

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
                        risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Azerbaigian", "canale": "CBC Sport", "link": "https://cbcsport.az/canli/", "tipo": "free", "_live": has_live, "_raw": tit})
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
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Macao", "canale": cname, "link": link, "tipo": "free", "_live": bool(re.search(LIVE_WORDS_REGEX, tit.lower())), "_raw": tit})
            except Exception:
                pass
    print(f"✅ TDM Macau: {len(risultati)} eventi")
    return risultati
