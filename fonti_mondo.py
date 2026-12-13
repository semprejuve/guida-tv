import concurrent.futures 
import html as html_lib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urljoin
import requests
from bs4 import BeautifulSoup
from dati_tv import *

def _norm_apos(text):
    return (text or "").replace("’", "'").replace("‘", "'").replace("´", "'").replace("\u0307", "")

MESI_MONDO = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def scarica_livesportsontv_usa_canada(real_fixtures=None):
    risultati = []
    print("🇺🇸 Controllo LiveSportsOnTV (USA)...")
    channels = [
        ("https://www.livesportsontv.com/channel/telemundo-deportes-ahora", "Telemundo Deportes Ahora", "USA", "https://www.telemundo.com/deportes", "free"),
        ("https://www.livesportsontv.com/channel/cbs-sports-golazo-network", "CBS Sports Golazo", "USA", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free"),
        ("https://www.livesportsontv.com/channel/bein-sports-xtra", "beIN SPORTS XTRA", "USA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free"),
        ("https://www.livesportsontv.com/channel/fubo-sports-network", "Fubo Sports Network", "USA", "https://www.fubosportsnetwork.com/", "free"),
        ("https://www.livesportsontv.com/channel/t2", "Tennis Channel 2", "USA", "https://www.tennischannel.com/", "free"),
        ("https://www.livesportsontv.com/channel/fandango", "Fandango (USA)", "USA", "https://athome.fandango.com/content/browse/uxpage/Bundesliga/244140", "free"),
        ("https://www.livesportsontv.com/channel/espn", "ESPN", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/espn2", "ESPN2", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/espn-deportes", "ESPN Deportes", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/fox-deportes", "FOX Deportes", "USA", "https://www.foxdeportes.com/", "pay"),
        ("https://www.livesportsontv.com/channel/nba-tv", "NBA TV", "USA", "https://www.nba.com/watch/nbatv", "pay"),
        ("https://www.livesportsontv.com/channel/nfl-network", "NFL Network", "USA", "https://www.nfl.com/network/", "pay"),
        ("https://www.livesportsontv.com/channel/nhl-network", "NHL Network", "USA", "https://www.nhl.com/info/nhl-network", "pay"),
        ("https://www.livesportsontv.com/channel/mlb-network", "MLB Network", "USA", "https://www.mlb.com/network", "pay"),
    ]
    by_pair_fx = {}
    for fx in (real_fixtures or []):
        for pk in fx.get("keys_list", []):
            by_pair_fx.setdefault(pk, []).append(fx)
    now_et = NOW.astimezone(ET_TZ)

    def fetch_ch(item):
        url, ch_name, paese, ch_link, tipo = item
        out = []
        if is_channel_blocked(ch_name, paese):
            return out
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=10)
            if r.status_code != 200:
                return out
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_et.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                if low == "today":
                    cur_date = now_et.date(); continue
                if low == "tomorrow":
                    cur_date = (now_et + timedelta(days=1)).date(); continue
                md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", low) or re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b", low)
                if md and len(ln) < 30:
                    g1, g2 = md.group(1), md.group(2)
                    m_num, d_num = (MESI_MONDO[g2], int(g1)) if g1.isdigit() else (MESI_MONDO[g1], int(g2))
                    try:
                        cur_date = datetime(now_et.year + (1 if now_et.month == 12 and m_num == 1 else 0), m_num, d_num).date()
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s*(am|pm)?$", low)
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3):
                    if mt.group(3) == "pm" and hh != 12:
                        hh += 12
                    elif mt.group(3) == "am" and hh == 12:
                        hh = 0
                chunk = []
                for off in range(1, 6):
                    if i + off >= len(lines):
                        break
                    cand = lines[i + off]
                    if re.match(r"^\d{1,2}:\d{2}\s*(?:am|pm)?$", cand, re.I) or cand.lower() in ("today", "tomorrow", "live"):
                        break
                    chunk.append(cand)
                if not chunk:
                    continue
                if len(chunk) >= 3 and re.match(r"^(?:vs\.?|v|@|x|×|-|–)$", chunk[1].strip(), re.I):
                    ev_title, comp_hint = f"{chunk[0]} - {chunk[2]}", (chunk[3] if len(chunk) >= 4 and len(chunk[3]) < 55 and ch_name.split()[0].lower() not in chunk[3].lower() else "")
                else:
                    ev_title = next((c for c in chunk if re.search(r"(\bvs\.?\b|\s-\s|\bx\b|\s@\s)", c.lower()) or len(c) >= 5), "")
                    comp_hint = next((c for c in chunk if c != ev_title and len(c) < 45 and ch_name.split()[0].lower() not in c.lower()), "")
                if not ev_title or re.search(r"\b(?:center|arena|stadium|pavilion|fieldhouse|coliseum|pre-?game|post-?game|halftime)\b|\bin\s*$", ev_title, re.I):
                    continue
                sport = classifica_sport(f"{ev_title} {comp_hint}".strip(), f"{ev_title} {comp_hint}".strip(), True, paese=paese, canale=ch_name)
                if not sport:
                    continue
                dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                pair = extract_team_pair_py(ev_title)
                if pair and pair in by_pair_fx:
                    cand_real = [fx["dt"] for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_it).total_seconds()) <= 36000]
                    if cand_real:
                        dt_it = min(cand_real, key=lambda d: abs((d - dt_it).total_seconds()))
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(ev_title, comp_hint, "", "", sport, paese, dt=dt_it)
                    out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": ch_link, "tipo": tipo, "_live": True, "_raw": f"{ev_title} {comp_hint}"})
        except Exception:
            pass
        return out

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    futs = {ex.submit(fetch_ch, c): c[1] for c in channels}
    done, not_done = concurrent.futures.wait(futs, timeout=28)
    for fut in done:
        try:
            risultati.extend(fut.result())
        except Exception:
            pass
    if not_done:
        print(f"⚠️ Timeout LiveSportsOnTV ({len(not_done)}): {', '.join(futs[f] for f in not_done)}")
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ LiveSportsOnTV USA: {len(risultati)} eventi")
    return risultati


FOTMOB_COUNTRY_SPECS = {
    "us": ("USA", [
        ("Yahoo Sports Network", "https://www.yahoosports.tv/", "free", r"yahoo\s*sports"),
        ("FanDuel TV Extra", "https://www.fanduel.com/watch", "free", r"fanduel\s*tv\s*extra|fanduel\s*extra"),
        ("CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free", r"golazo"),
        ("Telemundo Deportes Ahora", "https://www.telemundo.com/deportes", "free", r"telemundo\s+deportes\s+ahora"),
        ("beIN SPORTS XTRA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free", r"bein\s+sports?\s+xtra"),
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+|fifa\s+plus"),
        ("Fubo Sports Network", "https://www.fubosportsnetwork.com/", "free", r"fubo\s*sports?\s*network"),
        ("Roku Sports Channel", "https://therokuchannel.roku.com/", "free", r"roku\s*sports"),
        ("Tubi USA", "https://tubitv.com/live", "free", r"\btubi\b"),
        ("FOX Deportes", "https://www.foxdeportes.com/", "pay", r"fox\s+deportes"),
        ("FS1", "https://www.foxsports.com/", "pay", r"\bfs1\b|fox\s+sports\s+1"),
        ("FS2", "https://www.foxsports.com/", "pay", r"\bfs2\b|fox\s+sports\s+2"),
        ("ESPN Deportes", "https://www.espn.com/watch/", "pay", r"espn\s+deportes"),
        ("ESPN2", "https://www.espn.com/watch/", "pay", r"\bespn\s*2\b"),
        ("ESPN", "https://www.espn.com/watch/", "pay", r"^espn$"),
    ]),
    "fr": ("Francia", [
        ("Ligue 1+", "https://www.ligue1plus.fr/", "pay", r"ligue\s*1\s*\+|ligue\s*1\s+plus"),
        *[(f"Canal+ Live {i}", "https://www.canalplus.com/sport/", "pay", rf"canal\+\s*live\s*{i}\b") for i in range(1, 11)],
        ("Canal+ Foot", "https://www.canalplus.com/sport/", "pay", r"canal\+\s*foot"),
        ("Canal+ Sport 360", "https://www.canalplus.com/sport/", "pay", r"canal\+\s*sport\s*360"),
        ("Canal+ Sport", "https://www.canalplus.com/sport/", "pay", r"canal\+\s*sport(?!\s*360)"),
        ("Canal+", "https://www.canalplus.com/", "pay", r"^canal\+$|canal\+\s*$"),
        *[(f"beIN SPORTS MAX {i}", "https://www.beinsports.com/fr-fr", "pay", rf"bein\s*sports?\s*max\s*{i}\b") for i in range(4, 11)],
        ("beIN SPORTS 1 FR", "https://www.beinsports.com/fr-fr", "pay", r"bein\s*sports?\s*1\b"),
        ("beIN SPORTS 2 FR", "https://www.beinsports.com/fr-fr", "pay", r"bein\s*sports?\s*2\b"),
        ("beIN SPORTS 3 FR", "https://www.beinsports.com/fr-fr", "pay", r"bein\s*sports?\s*3\b"),
        ("DAZN 1 FR", "https://www.dazn.com/fr-FR/home", "pay", r"dazn\s*1(?:\s*\(fr\)|\s*fr)?\b"),
        ("TF1", "https://www.tf1.fr/tf1/direct", "free", r"^tf1\b"),
        ("France 2", "https://www.france.tv/france-2/direct.html", "free", r"france\s*2\b"),
        ("France 3", "https://www.france.tv/france-3/direct.html", "free", r"france\s*3\b"),
        ("France 4", "https://www.france.tv/france-4/direct.html", "free", r"france\s*4\b"),
        ("M6", "https://www.m6.fr/", "free", r"^m6\b"),
        ("W9", "https://www.m6.fr/w9", "free", r"^w9\b"),
        ("L'Équipe Live", "https://www.lequipe.fr/tv/", "free", r"l['’]?[ée]quipe\s*live"),
        ("L'Équipe", "https://www.lequipe.fr/tv/", "free", r"l['’]?[ée]quipe"),
        ("RMC Sport 1", "https://rmcsport.bfmtv.com/", "pay", r"rmc\s*sport\s*1"),
        ("RMC Sport 2", "https://rmcsport.bfmtv.com/", "pay", r"rmc\s*sport\s*2"),
    ]),
    "it": ("Italia", [
        ("Como TV", "https://tv.comofootball.com/", "pay", r"como\s*tv"),
        ("Vivo Azzurro TV", "https://www.vivoazzurrotv.it/", "free", r"vivo\s*azzurro"),
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+|fifa\s+plus"),
        ("DAZN 1 IT", "https://www.dazn.com/it-IT/home", "pay", r"dazn\s*1(?:\s*\(it\)|\s*it)?\b|zona\s+dazn\b"),
        ("DAZN 2 IT", "https://www.dazn.com/it-IT/home", "pay", r"dazn\s*2(?:\s*\(it\)|\s*it)?\b|zona\s+dazn\s*2"),
        ("DAZN IT", "https://www.dazn.com/it-IT/home", "pay", r"^dazn(?:\.com)?(?:\s*\(it\)|\s*it)?$"),
        ("Sky Sport Uno", "https://sport.sky.it/", "pay", r"sky\s*sport\s*(?:uno|1)\b"),
        ("Sky Sport Calcio", "https://sport.sky.it/", "pay", r"sky\s*sport\s*calcio"),
        ("Sky Sport Arena", "https://sport.sky.it/", "pay", r"sky\s*sport\s*arena"),
        ("Sky Sport Max", "https://sport.sky.it/", "pay", r"sky\s*sport\s*max"),
        ("Sky Sport Mix", "https://sport.sky.it/", "pay", r"sky\s*sport\s*mix"),
        ("NOW", "https://www.nowtv.it/", "pay", r"^now\b"),
        ("Prime Video IT", "https://www.primevideo.com/", "pay", r"amazon\s*prime|prime\s*video"),
        ("Rai 1", "https://www.raiplay.it/dirette/rai1", "free", r"^rai\s*1\b"),
        ("Rai 2", "https://www.raiplay.it/dirette/rai2", "free", r"^rai\s*2\b"),
        ("Rai Sport", "https://www.raiplay.it/dirette/raisport", "free", r"rai\s*sport"),
        ("Canale 5", "https://mediasetinfinity.mediaset.it/diretta/canale5_cC5", "free", r"canale\s*5"),
        ("Italia 1", "https://mediasetinfinity.mediaset.it/diretta/italia1_cI1", "free", r"italia\s*1"),
        ("20 Mediaset", "https://mediasetinfinity.mediaset.it/diretta/20mediaset_cLB", "free", r"20\s*mediaset|canale\s*20"),
        ("TV8", "https://tv8.it/streaming", "free", r"^tv8\b"),
        ("Cielo", "https://www.cielotv.it/streaming.html", "free", r"^cielo\b"),
        ("Sportitalia", "https://www.sportitalia.it/", "free", r"sportitalia"),
        ("SoloCalcio", "https://www.sportitalia.it/", "free", r"solocalcio"),
    ]),
    "de": ("Germania", [
        ("DFB Play", "https://www.dfbplay.tv/", "free", r"dfb\s*(?:play|tv)"),
        ("DAZN 1 DE", "https://www.dazn.com/de-DE/home", "pay", r"dazn\s*1(?:\s*\(de\)|\s*de|\s*bar)?\b"),
        ("DAZN 2 DE", "https://www.dazn.com/de-DE/home", "pay", r"dazn\s*2(?:\s*\(de\)|\s*de|\s*bar)?\b"),
        ("Sky Sport Premier League", "https://www.skysport.de/", "pay", r"sky\s*sport\s*premier\s*league"),
        ("Sky Sport Top Event", "https://www.skysport.de/", "pay", r"sky\s*sport\s*top\s*event"),
        ("Sky Sport Mix DE", "https://www.skysport.de/", "pay", r"sky\s*sport\s*mix"),
        *[(f"Sky Sport Bundesliga {i}", "https://www.skysport.de/", "pay", rf"sky\s*sport\s*bundesliga\s*{i}\b") for i in range(2, 6)],
        ("Sky Sport Bundesliga", "https://www.skysport.de/", "pay", r"sky\s*sport\s*bundesliga\b"),
        ("RTL", "https://www.rtl.de/", "free", r"^rtl\b(?!\s*\+)"),
        ("Nitro", "https://www.rtl.de/", "free", r"nitro"),
        ("Das Erste", "https://www.ardmediathek.de/live", "free", r"das\s*erste|\bard\b"),
        ("ZDF", "https://www.zdf.de/live-tv", "free", r"^zdf\b"),
        ("Sat.1", "https://www.ran.de/", "free", r"sat\.?1"),
        ("ProSieben MAXX", "https://www.ran.de/", "free", r"prosieben\s*maxx"),
        ("ProSieben", "https://www.prosieben.de/", "free", r"prosieben"),
        ("Sportdigital1+", "https://www.sportdigital.de/", "pay", r"sportdigital\s*1\+|sportdigital\s*fussball\s*2"),
        ("Sportdigital", "https://www.sportdigital.de/", "pay", r"sportdigital"),
    ]),
    "pt": ("Portogallo", [
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+|fifa\s+plus"),
        ("RTP 1", "https://www.rtp.pt/play/direto/rtp1", "free", r"^rtp\s*1\b"),
        ("RTP 2", "https://www.rtp.pt/play/direto/rtp2", "free", r"^rtp\s*2\b"),
        ("SIC", "https://sic.pt/", "free", r"^sic\b(?!\s*not)"),
        ("TVI", "https://tviplayer.iol.pt/direto/TVI", "free", r"^tvi\b"),
        *[(f"Sport TV {i}", "https://www.sporttv.pt/", "pay", rf"sport\s*tv\s*{i}\b") for i in range(1, 8)],
        *[(f"DAZN {i} PT", "https://www.dazn.com/pt-PT/home", "pay", rf"(?:dazn|eleven\s*sports?)\s*{i}(?:\s*\(pt\)|\s*pt)?\b") for i in range(1, 7)],
    ]),
    "es": ("Spagna", [
        ("La 1", "https://www.rtve.es/play/videos/directo/la-1/", "free", r"^la\s*1\b|tve\s*1"),
        ("La 2", "https://www.rtve.es/play/videos/directo/la-2/", "free", r"^la\s*2\b"),
        ("Teledeporte", "https://www.rtve.es/play/videos/directo/teledeporte/", "free", r"teledeporte|\btdp\b"),
        ("RTVE Play", "https://www.rtve.es/play/videos/directos/", "free", r"rtve\s*play"),
        ("GOL PLAY", "https://www.golplay.com/", "free", r"gol\s*play"),
        ("Esport3", "https://www.ccma.cat/3cat/directes/esport3/", "free", r"esport\s*3"),
        ("ETB 1", "https://www.eitb.eus/es/television/etb1/", "free", r"etb\s*1"),
        ("M+ Vamos", "https://www.movistarplus.es/", "pay", r"vamos"),
        *[(f"M+ LaLiga {i}", "https://www.movistarplus.es/", "pay", rf"(?:m\+|movistar)\s*laliga(?:\s*tv)?\s*{i}\b") for i in range(2, 6)],
        ("M+ LaLiga", "https://www.movistarplus.es/", "pay", r"(?:m\+|movistar)\s*laliga"),
        *[(f"M+ Liga de Campeones {i}", "https://www.movistarplus.es/", "pay", rf"(?:m\+|movistar)\s*liga\s*de\s*campeones\s*{i}\b") for i in range(2, 9)],
        ("M+ Liga de Campeones", "https://www.movistarplus.es/", "pay", r"(?:m\+|movistar)\s*liga\s*de\s*campeones"),
        ("M+ Copa del Rey", "https://www.movistarplus.es/", "pay", r"(?:m\+|movistar)\s*copa\s*del\s*rey"),
        ("Movistar Plus+", "https://www.movistarplus.es/", "pay", r"movistar\s*plus\+"),
        *[(f"DAZN {i} ES", "https://www.dazn.com/es-ES/home", "pay", rf"dazn\s*{i}(?:\s*\(es\)|\s*es)?\b") for i in range(1, 5)],
        ("DAZN LaLiga 2", "https://www.dazn.com/es-ES/home", "pay", r"dazn\s*laliga\s*2"),
        ("DAZN LaLiga", "https://www.dazn.com/es-ES/home", "pay", r"dazn\s*laliga(?!\s*2)"),
    ]),
    "pl": ("Polonia", [
        ("TVP 1", "https://sport.tvp.pl/", "free", r"^tvp\s*1\b"), ("TVP 2", "https://sport.tvp.pl/", "free", r"^tvp\s*2\b"),
        ("TVP Sport", "https://sport.tvp.pl/", "free", r"tvp\s*sport"), ("Polsat", "https://www.polsatsport.pl/", "free", r"^polsat$"),
        ("Super Polsat", "https://www.polsatsport.pl/", "free", r"super\s*polsat"),
        *[(f"Canal+ Sport {i} PL", "https://www.canalplus.com/pl/", "pay", rf"canal\+\s*sport\s*{i}\b") for i in range(2, 6)],
        ("Canal+ Sport PL", "https://www.canalplus.com/pl/", "pay", r"canal\+\s*sport\b"),
        *[(f"Canal+ Extra {i} PL", "https://www.canalplus.com/pl/", "pay", rf"canal\+\s*extra\s*{i}\b") for i in range(1, 19)],
        *[(f"Eleven Sports {i} PL", "https://www.elevensports.pl/", "pay", rf"eleven\s*sports\s*{i}\b") for i in range(1, 5)],
        ("Polsat Sport 1", "https://www.polsatsport.pl/", "pay", r"polsat\s*sport(?:\s*1)?$"),
        ("Polsat Sport 2", "https://www.polsatsport.pl/", "pay", r"polsat\s*sport\s*(?:2|extra)"),
        ("Polsat Sport 3", "https://www.polsatsport.pl/", "pay", r"polsat\s*sport\s*(?:3|news)"),
        *[(f"Polsat Sport Premium {i}", "https://www.polsatsport.pl/", "pay", rf"polsat\s*sport\s*premium\s*{i}\b") for i in range(1, 7)],
    ]),
    "tr": ("Turchia", [
        ("TRT 1", "https://www.trtizle.com/canli/tv/trt-1", "free", r"\btrt\s*1\b|trt1"),
        ("TRT Spor", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", "free", r"trt\s*spor(?!\s*y)"),
        ("TRT Spor Yıldız", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", "free", r"trt\s*spor\s*y"),
        ("HT Spor", "https://www.htspor.com/", "free", r"ht\s*spor"), ("A Spor", "https://www.aspor.com.tr/webtv/canli-yayin", "free", r"\ba\s*spor\b"),
        ("TV8,5", "https://www.tv8bucuk.com/", "free", r"tv8[,.]5"),
        ("S Sport 2", "https://www.ssportplus.com/", "pay", r"s\s*sport\s*2"), ("S Sport", "https://www.ssportplus.com/", "pay", r"s\s*sport(?!\s*2)"),
    ]),
    "gb": ("Inghilterra", [
        ("BBC One", "https://www.bbc.co.uk/iplayer/live/bbcone", "free", r"bbc\s*one"), ("BBC Two", "https://www.bbc.co.uk/iplayer/live/bbctwo", "free", r"bbc\s*two"),
        ("ITV1", "https://www.itv.com/", "free", r"itv\s*1"), ("ITV4", "https://www.itv.com/", "free", r"itv\s*4"), ("Channel 4", "https://www.channel4.com/", "free", r"channel\s*4"),
        ("Sky Sports Main Event", "https://www.skysports.com/", "pay", r"sky\s*sports\s*main\s*event"),
        ("Sky Sports Premier League", "https://www.skysports.com/", "pay", r"sky\s*sports\s*premier\s*league"),
        ("Sky Sports Football", "https://www.skysports.com/", "pay", r"sky\s*sports\s*football"),
        ("Sky Sports Cricket", "https://www.skysports.com/", "pay", r"sky\s*sp\w*\s*cricket"),
        *[(f"TNT Sports {i}", "https://www.tntsports.co.uk/", "pay", rf"tnt\s*sports\s*{i}\b") for i in range(1, 5)],
        ("Premier Sports 1", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*1"), ("Premier Sports 2", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*2"),
        ("Viaplay Sports 1", "https://www.premiersports.com/", "pay", r"viaplay\s*sports\s*1"), ("Viaplay Sports 2", "https://www.premiersports.com/", "pay", r"viaplay\s*sports\s*2"),
        ("Prime Video UK", "https://www.amazon.co.uk/gp/video/storefront", "pay", r"prime\s*video|amazon\s*prime"),
    ]),
    "cz": ("Rep. Ceca", [("ČT sport", "https://sport.ceskatelevize.cz/", "free", r"[čc]t\s*sport"), ("Sport 1 CZ", "https://www.sport1tv.cz/", "pay", r"^sport\s*1\b"), ("Sport 2 CZ", "https://www.sport1tv.cz/", "pay", r"^sport\s*2\b")]),
    "sk": ("Slovacchia", [("Jednotka", "https://www.stvr.sk/televizia/live-1", "free", r"jednotka"), ("Dvojka", "https://www.stvr.sk/televizia/live-2", "free", r"dvojka"), ("Dajto", "https://voyo.markiza.sk/", "free", r"dajto"), ("TV JOJ", "https://videoportal.joj.sk/", "free", r"^(?:tv\s*)?joj\b(?!\s*[sš]port)")]),
    "lt": ("Lituania", [("LRT Televizija", "https://www.lrt.lt/mediateka/tiesiogiai/lrt-televizija", "free", r"lrt\s*televizija|^lrt$"), ("LRT Plius", "https://www.lrt.lt/mediateka/tiesiogiai/lrt-plius", "free", r"lrt\s*plius"), ("LNK", "https://lnk.lt/", "free", r"^lnk\b"), ("TV3 LT", "https://play.tv3.lt/", "free", r"tv\s*3"), ("TV6 LT", "https://play.tv3.lt/", "free", r"tv\s*6"), ("BTV LT", "https://lnk.lt/", "free", r"^btv\b")]),
    "lv": ("Lettonia", [("LTV1", "https://ltv.lsm.lv/lv/tiesraide/ltv1", "free", r"ltv\s*1"), ("LTV7", "https://ltv.lsm.lv/lv/tiesraide/ltv7", "free", r"ltv\s*7"), ("TV3 LV", "https://play.tv3.lv/", "free", r"tv\s*3"), ("TV6 LV", "https://play.tv3.lv/", "free", r"tv\s*6")]),
    "ru": ("Russia", [("Match TV", "https://matchtv.ru/on-air", "free", r"^match\s*tv$|^match!$|^матч!\s*(?:тв)?$")]),
    "hu": ("Ungheria", [("M4 Sport", "https://mediaklikk.hu/m4-sport/", "free", r"m4\s*sport"), ("Sport 1 HU", "https://www.sport1tv.hu/", "pay", r"^sport\s*1\b"), ("Sport 2 HU", "https://www.sport1tv.hu/", "pay", r"^sport\s*2\b")]),
    "gr": ("Grecia", [*[(f"Magenta Sport {i}", "https://www.magentatv.gr/", "pay", rf"(?:magenta|cosmote)\s*sports?\s*{i}\b") for i in range(1, 10)], ("ERT 1", "https://www.ertflix.gr/", "free", r"ert\s*1|ερτ\s*1"), ("ERT 2", "https://www.ertflix.gr/", "free", r"ert\s*2|ερτ\s*2"), ("ERT 3", "https://www.ertflix.gr/", "free", r"ert\s*3|ερτ\s*3"), ("ERT Sports 1", "https://www.ertflix.gr/", "free", r"ert\s*sports|ερτ\s*σπορ"), ("ANT1", "https://www.antenna.gr/live", "free", r"ant1|αντ1"), ("OPEN", "https://www.tvopen.gr/live", "free", r"\bopen\b"), ("MEGA", "https://www.megatv.com/live/", "free", r"\bmega\b")]),
    "ro": ("Romania", [("TVR 1", "https://www.tvrplus.ro/", "free", r"tvr\s*1"), ("TVR 2", "https://www.tvrplus.ro/", "free", r"tvr\s*2"), ("TVR Sport", "https://www.tvrplus.ro/", "free", r"tvr\s*sport"), ("Pro TV", "https://voyo.ro/", "free", r"pro\s*tv|protv"), *[(f"Digi Sport {i}", f"https://www.digisport.ro/live/digisport-{i}", "free", rf"digi\s*sport\s*{i}\b") for i in range(1, 5)], *[(f"Prima Sport {i}", "https://www.primaplay.ro/", "free", rf"prima\s*sport\s*{i}\b") for i in range(1, 6)]]),
    "md": ("Moldavia", [("Moldova 1", "https://moldova1.md/", "free", r"moldova\s*1"), ("Moldova 2", "https://trm.md/", "free", r"moldova\s*2"), ("We Sport", "https://wesport.md/", "free", r"we\s*sport")]),
    "bg": ("Bulgaria", [("BNT 1", "https://tv.bnt.bg/bnt1", "free", r"bnt\s*1|бнт\s*1"), ("BNT 3", "https://tv.bnt.bg/bnt3", "free", r"bnt\s*3|бнт\s*3")]),
    "il": ("Israele", [("Kan 11", "https://www.kan.org.il/live/", "free", r"kan\s*11|\u05db\u05d0\u05df\s*11")]),
    "lu": ("Lussemburgo", [("RTL Télé Lëtzebuerg", "https://www.rtl.lu/tele", "free", r"rtl\s*t[ée]l[ée]|rtl\s*l[ëe]tzebuerg"), ("RTL Zwee", "https://www.rtl.lu/tele", "free", r"rtl\s*zwee")]),
    "al": ("Albania", [*[(f"SuperSport {i}", "https://www.digitalb.al/", "pay", rf"super\s*sport\s*{i}\b") for i in range(1, 8)], *[(f"Tring Sport {i}", "https://tring.al/", "pay", rf"tring\s*sport\s*{i}\b") for i in range(1, 8)], *[(f"Art Sport {i}", "https://artmotion.net/", "pay", rf"art\s*sport\s*{i}\b") for i in range(1, 7)], ("RTSH Sport", "https://tvsh.rtsh.al/", "free", r"rtsh\s*sport")]),
    "hr": ("Croazia", [("HRT 1", "https://hrti.hrt.hr/", "free", r"hrt\s*1|htv\s*1|hrt1|htv1"), ("HRT 2", "https://hrti.hrt.hr/", "free", r"hrt\s*2|htv\s*2|hrt2|htv2"), ("SPTV", "https://www.sptv.hr/", "free", r"sptv|sportska"), *[(f"Arena Sport {i} HR", "https://www.tvarenasport.hr/", "pay", rf"arena\s*sport\s*{i}\b") for i in range(1, 7)]]),
    "rs": ("Serbia", [("RTS 1", "https://rtsplaneta.rs/", "free", r"rts\s*1"), ("RTS 2", "https://rtsplaneta.rs/", "free", r"rts\s*2"), ("RTS 3", "https://rtsplaneta.rs/", "free", r"rts\s*3"), *[(f"Arena Premium {i} RS", "https://www.tvarenasport.com/", "pay", rf"arena\s*(?:sport\s*)?(?:premium\s*{i}|{i}\s*premium)\b") for i in range(1, 6)], *[(f"Arena Sport {i} RS", "https://www.tvarenasport.com/", "pay", rf"arena\s*sport\s*{i}\b") for i in range(1, 7)]]),
    "ba": ("Bosnia", [("BHT 1", "https://www.bhrt.ba/", "free", r"bht\s*1"), *[(f"Arena Premium {i} BA", "https://www.tvarenasport.ba/", "pay", rf"arena\s*(?:sport\s*)?(?:premium\s*{i}|{i}\s*premium)\b") for i in range(1, 4)], *[(f"Arena Sport {i} BA", "https://www.tvarenasport.ba/", "pay", rf"arena\s*sport\s*{i}\b") for i in range(1, 7)]]),
    "si": ("Slovenia", [("TV Slovenija 1", "https://www.rtvslo.si/tv/vzivo/tvs1", "free", r"slovenija\s*1|slo\s*1"), ("TV Slovenija 2", "https://www.rtvslo.si/tv/vzivo/tvs2", "free", r"slovenija\s*2|slo\s*2"), ("Kanal A", "https://www.24ur.com/", "free", r"kanal\s*a")]),
    "ch": ("Svizzera", [("RSI La 2", "https://www.rsi.ch/play/tv", "free", r"rsi\s*la\s*2"), ("RSI La 1", "https://www.rsi.ch/play/tv", "free", r"rsi\s*la\s*1"), ("SRF zwei", "https://www.srf.ch/play/tv", "free", r"srf\s*(?:zwei|2)"), ("SRF 1", "https://www.srf.ch/play/tv", "free", r"srf\s*1"), ("RTS 2", "https://www.rts.ch/play/tv", "free", r"rts\s*(?:deux|2)"), ("RTS 1", "https://www.rts.ch/play/tv", "free", r"rts\s*(?:un|1)")]),
    "at": ("Austria", [("ORF 1", "https://on.orf.at/live", "free", r"orf\s*(?:1|eins)"), ("ORF SPORT +", "https://on.orf.at/live", "free", r"orf\s*sport"), ("ServusTV", "https://www.servustv.com/sport/", "free", r"servus\s*tv")]),
    "nl": ("Olanda", [("NPO 1", "https://npo.nl/start/live/npo-1", "free", r"npo\s*1"), ("NPO 2", "https://npo.nl/start/live/npo-2", "free", r"npo\s*2"), ("NPO 3", "https://npo.nl/start/live/npo-3", "free", r"npo\s*3")]),
    "be": ("Belgio", [("VRT 1", "https://www.vrt.be/vrtmax/kanalen/vrt-1/", "free", r"vrt\s*1|[ée]+n"), ("VRT Canvas", "https://www.vrt.be/vrtmax/kanalen/vrt-canvas/", "free", r"canvas|vrt\s*2"), ("VTM 2", "https://vtm.be/vtmgo/live-kijken/vtm2", "free", r"vtm\s*2|vtm2"), ("VTM", "https://vtm.be/vtmgo/live-kijken", "free", r"^vtm\b"), ("La Une", "https://auvio.rtbf.be/", "free", r"la\s*une"), ("Tipik", "https://auvio.rtbf.be/", "free", r"tipik"), ("Club RTL", "https://www.rtlplay.be/", "free", r"club\s*rtl|rtl\s*club"), ("RTL TVI", "https://www.rtlplay.be/", "free", r"rtl\s*tvi|rtl-tvi")]),
    "se": ("Svezia", [("SVT 1", "https://www.svtplay.se/kanaler/svt1", "free", r"svt\s*1"), ("SVT 2", "https://www.svtplay.se/kanaler/svt2", "free", r"svt\s*2"), ("TV6 SE", "https://www.tv6.se/", "free", r"^tv\s*6\b")]),
    "no": ("Norvegia", [("NRK 1", "https://tv.nrk.no/direkte/nrk1", "free", r"nrk\s*1"), ("NRK 2", "https://tv.nrk.no/direkte/nrk2", "free", r"nrk\s*2"), ("TV 2 Direkte", "https://play.tv2.no/", "free", r"tv\s*2\s*direkte|^tv\s*2$")]),
    "dk": ("Danimarca", [("DR 1", "https://www.dr.dk/drtv/kanal/dr1", "free", r"dr\s*1"), ("DR 2", "https://www.dr.dk/drtv/kanal/dr2", "free", r"dr\s*2")]),
    "fi": ("Finlandia", [("Yle TV1", "https://areena.yle.fi/tv/ohjelmat/yle-tv1", "free", r"yle\s*(?:tv\s*)?1"), ("Yle TV2", "https://areena.yle.fi/tv/ohjelmat/yle-tv2", "free", r"yle\s*(?:tv\s*)?2"), ("TV5 FI", "https://www.discoveryplus.fi/", "free", r"^tv\s*5\b")]),
    "ie": ("Irlanda", [("RTÉ One", "https://www.rte.ie/player/", "free", r"rt[ée]\s*(?:one|1)"), ("RTÉ2", "https://www.rte.ie/player/", "free", r"rt[ée]\s*2"), ("TG4", "https://www.tg4.ie/en/player/watch-live/", "free", r"tg4")]),
    "au": ("Australia", [("SBS", "https://www.sbs.com.au/ondemand/live", "free", r"^sbs\b(?!\s*vice)"), ("SBS Viceland", "https://www.sbs.com.au/ondemand/live", "free", r"sbs\s*viceland"), ("NITV", "https://www.sbs.com.au/ondemand/live", "free", r"\bnitv\b"), ("ABC TV", "https://iview.abc.net.au/", "free", r"\babc\s*tv\b"), ("Channel 7", "https://7plus.com.au/live-tv", "free", r"channel\s*7|7plus"), ("Channel 9", "https://www.9now.com.au/live-tv", "free", r"channel\s*9|9now"), ("Network 10", "https://10play.com.au/live", "free", r"network\s*10|10\s*play"), ("10 Drama", "https://10play.com.au/live", "free", r"10\s*drama|10\s*bold")]),
    "nz": ("Nuova Zelanda", [("TVNZ 1", "https://www.tvnz.co.nz/livetv", "free", r"tvnz\s*1|^tv\s*1$"), ("TVNZ 2", "https://www.tvnz.co.nz/livetv", "free", r"tvnz\s*2|^tv\s*2$"), ("TVNZ Duke", "https://www.tvnz.co.nz/livetv", "free", r"duke"), ("Three", "https://www.threenow.co.nz/live-tv-guide", "free", r"^three$|threenow"), ("ThreeNow Sport 1", "https://www.threenow.co.nz/live-tv-guide", "free", r"threenow\s*sport\s*1"), ("Sky Open", "https://www.skyopen.co.nz/", "free", r"sky\s*open")]),
    "ca": ("Canada", [("CBC", "https://gem.cbc.ca/live", "free", r"^cbc\b"), ("ICI Télé", "https://ici.tou.tv/", "free", r"ici\s*t[ée]l[ée]|radio-canada"), ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+")]),
    "br": ("Brasile", [("TV Globo", "https://globoplay.globo.com/", "free", r"globo(?!play)"), ("SBT", "https://www.sbt.com.br/ao-vivo", "free", r"\bsbt\b"), ("Record", "https://www.playplus.com/", "free", r"\brecord\b"), ("Xsports", "https://www.xsports.com.br/", "free", r"\bxsports\b")]),
    "mx": ("Messico", [("Tubi MX", "https://tubitv.com/live", "free", r"\btubi\b|fox\s+(?:deportes\s+)?on\s+tubi"), ("Azteca 7", "https://www.tvazteca.com/azteca7/envivo", "free", r"azteca\s*7|azteca\s*deportes"), ("Las Estrellas", "https://www.lasestrellas.tv/", "free", r"las\s*estrellas"), ("Imagen TV", "https://www.imagentv.com/en-vivo", "free", r"imagen")]),
    "cr": ("Costa Rica", [("Tubi Centroamérica", "https://tubitv.com/live", "free", r"\btubi\b|fox\s+on\s+tubi"), ("Teletica 7", "https://www.teletica.com/en-vivo", "free", r"teletica|canal\s*7"), ("Repretel 6", "https://www.repretel.com/en-vivo/", "free", r"repretel|canal\s*6")]),
    "pa": ("Panama", [("Tubi Centroamérica", "https://tubitv.com/live", "free", r"\btubi\b|fox\s+on\s+tubi"), ("RPC TV", "https://www.rpctv.com/", "free", r"rpc"), ("TVMax", "https://www.tvmax-9.com/", "free", r"tvmax")]),
    "gt": ("Guatemala", [("Tubi Centroamérica", "https://tubitv.com/live", "free", r"\btubi\b|fox\s+on\s+tubi"), ("Canal 3 GT", "https://www.chapintv.com/", "free", r"canal\s*3"), ("Canal 7 GT", "https://www.chapintv.com/", "free", r"canal\s*7")]),
    "hn": ("Honduras", [("Tubi Centroamérica", "https://tubitv.com/live", "free", r"\btubi\b|fox\s+on\s+tubi"), ("Canal 5 HN", "https://www.televicentro.hn/", "free", r"canal\s*5")]),
    "do": ("Rep. Dominicana", [("Tubi Centroamérica", "https://tubitv.com/live", "free", r"\btubi\b|fox\s+on\s+tubi"), ("Color Visión", "https://colorvision.com.do/en-vivo/", "free", r"color\s*visi[óo]n")]),
    "ar": ("Argentina", [("Telefe", "https://mitelefe.com/vivo/", "free", r"telefe"), ("TV Pública AR", "https://www.tvpublica.com.ar/vivo/", "free", r"tv\s*p[úu]blica"), ("El Nueve AR", "https://www.elnueve.com.ar/en-vivo", "free", r"el\s*nueve|canal\s*9")]),
    "uy": ("Uruguay", [("Canal 4 UY", "https://www.canal4.com.uy/en-vivo", "free", r"canal\s*4|montecarlo"), ("Canal 10 UY", "https://www.canal10.com.uy/", "free", r"canal\s*10"), ("Teledoce", "https://www.teledoce.com/en-vivo/", "free", r"teledoce")]),
    "cl": ("Cile", [("Chilevisión", "https://www.chilevision.cl/senal-online", "free", r"chilevisi[óo]n|chv"), ("TVN Chile", "https://www.tvn.cl/en-vivo", "free", r"^tvn\b")]),
    "co": ("Colombia", [("Caracol TV", "https://www.caracoltv.com/senal-vivo", "free", r"caracol"), ("Canal RCN", "https://www.canalrcn.com/senal-en-vivo", "free", r"\brcn\b")]),
    "pe": ("Perù", [("América TV PE", "https://tvgo.americatv.com.pe/", "free", r"am[ée]rica"), ("Latina PE", "https://www.latina.pe/tvenvivo", "free", r"latina")]),
    "sv": ("El Salvador", [("Tubi Centroamérica", "https://tubitv.com/live", "free", r"\btubi\b|fox\s+on\s+tubi"), ("Canal 4 SV", "https://www.tcsgo.com/", "free", r"canal\s*4")]),
    "za": ("Sudafrica", [("SportyTV", "https://www.openview.co.za/", "free", r"sporty\s*tv"), ("SABC Sport", "https://www.sabcplus.com/", "free", r"sabc\s*sport"), ("SABC 1", "https://www.sabcplus.com/", "free", r"sabc\s*1"), ("SABC 2", "https://www.sabcplus.com/", "free", r"sabc\s*2"), ("SABC 3", "https://www.sabcplus.com/", "free", r"sabc\s*3"), ("e.tv", "https://www.etv.co.za/", "free", r"e\.tv")]),
    "gh": ("Ghana", [("GTV Sports+", "https://www.gbcghanaonline.com/", "free", r"gtv\s*sports"), ("GTV GH", "https://www.gbcghanaonline.com/", "free", r"^gtv\b"), ("TV3 Ghana", "https://3news.com/", "free", r"tv\s*3")]),
    "sn": ("Senegal", [("RTS 1 SN", "https://www.rts.sn/", "free", r"rts\s*1"), ("RTS 2 SN", "https://www.rts.sn/", "free", r"rts\s*2")]),
    "ng": ("Nigeria", [("AfroSport TV", "https://afrosport.tv/", "free", r"afrosport"), ("SportyTV", "https://www.sportytv.com/", "free", r"sporty\s*tv")]),
    "ke": ("Kenya", [("KBC Channel 1", "https://www.kbc.co.ke/", "free", r"\bkbc\b")]),
    "id": ("Indonesia", [("TVRI Sport", "https://klik.tvri.go.id/", "free", r"tvri\s*sport"), ("TVRI", "https://klik.tvri.go.id/", "free", r"^tvri\b"), ("RCTI", "https://www.rctiplus.com/", "free", r"\brcti\b"), ("MNCTV", "https://www.rctiplus.com/", "free", r"mnctv"), ("Indosiar", "https://www.vidio.com/", "free", r"indosiar"), ("SCTV", "https://www.vidio.com/", "free", r"\bsctv\b")]),
    "kr": ("Corea del Sud", [("KBS1", "https://onair.kbs.co.kr/", "free", r"kbs\s*1"), ("KBS2", "https://onair.kbs.co.kr/", "free", r"kbs\s*2"), ("MBC KR", "https://onair.imbc.com/", "free", r"\bmbc\b"), ("SBS KR", "https://play.sbs.co.kr/", "free", r"\bsbs\b")]),
    "my": ("Malesia", [("Sukan RTM", "https://rtmklik.rtm.gov.my/", "free", r"sukan\s*rtm|tv\s*sukan"), ("TV1 MY", "https://rtmklik.rtm.gov.my/", "free", r"tv\s*1"), ("TV2 MY", "https://rtmklik.rtm.gov.my/", "free", r"tv\s*2"), ("TV3 MY", "https://www.tonton.com.my/", "free", r"tv\s*3")]),
    "sg": ("Singapore", [("Channel 5 SG", "https://www.mewatch.sg/channels/channel-5/97098", "free", r"channel\s*5"), ("Suria", "https://www.mewatch.sg/channels/suria/97084", "free", r"suria")]),
    "th": ("Thailandia", [("PPTV HD 36", "https://www.pptvhd36.com/live", "free", r"pptv"), ("Thairath TV", "https://www.thairath.co.th/tv/live", "free", r"thairath"), ("True4U", "https://true4u.com/live/", "free", r"true4u")]),
    "kz": ("Kazakistan", [("Qazsport", "https://qazsporttv.kz/ru/live", "free", r"qazsport|kazsport"), ("Qazaqstan", "https://qazaqstan.tv/live", "free", r"qazaqstan")]),
    "ir": ("Iran", [("Persiana Sports 1", "https://www.google.com/search?q=Persiana+Sports+1+live", "free", r"persiana\s*sports?\s*(?:1|$)"), ("Persiana Sports 2", "https://www.google.com/search?q=Persiana+Sports+2+live", "free", r"persiana\s*sports?\s*2"), ("Persiana Sports 3", "https://www.google.com/search?q=Persiana+Sports+3+live", "free", r"persiana\s*sports?\s*3")]),
    "ae": ("Emirati Arabi", [("AD Sports 1", "https://adsports.ae/", "free", r"(?:ad|abu\s*dhabi)\s*sports\s*1"), ("AD Sports 2", "https://adsports.ae/", "free", r"(?:ad|abu\s*dhabi)\s*sports\s*2"), ("Dubai Sports 1", "https://www.awaan.ae/", "free", r"dubai\s*sports(?:\s*1)?\b"), ("Dubai Sports 2", "https://www.awaan.ae/", "free", r"dubai\s*sports\s*2")]),
}


def _scrape_livesoccertv_channel(url, ch_name, paese, ch_link, by_pair_fx, tipo="free"):
    out = []
    if is_channel_blocked(ch_name, paese):
        return out
    try:
        r_ls = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}, timeout=12, impersonate=True)
        if r_ls.status_code != 200 or "attention required" in r_ls.text.lower() or "just a moment" in r_ls.text.lower():
            return out
        mesi_it_en = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12, **MESI_MONDO}
        cur_date = NOW.astimezone(ET_TZ).date()
        for tr in BeautifulSoup(r_ls.text, "html.parser").find_all("tr"):
            row_txt = re.sub(r"\s+", " ", tr.get_text(" ", strip=True)).strip()
            md = re.search(r"\b(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre|january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2})\b", row_txt.lower()) or re.search(r"\b(\d{1,2})\s+(gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|settembre|ottobre|novembre|dicembre)\b", row_txt.lower())
            if md and len(row_txt) < 50:
                g1, g2 = md.group(1), md.group(2)
                m_num, d_num = (mesi_it_en[g1], int(g2)) if g1 in mesi_it_en else (mesi_it_en[g2], int(g1))
                try:
                    cur_date = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, d_num).date()
                except Exception:
                    pass
                continue
            mt = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", row_txt.lower())
            if not mt:
                continue
            hh, mm = int(mt.group(1)), int(mt.group(2))
            if mt.group(3):
                if mt.group(3) == "pm" and hh != 12:
                    hh += 12
                elif mt.group(3) == "am" and hh == 12:
                    hh = 0
            ev_cand = next((re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip() for a in tr.find_all("a") if re.search(r"\s+(?:vs\.?|[-–—])\s+", re.sub(r"\s+", " ", a.get_text(" ", strip=True)), re.I)), row_txt)
            pair = extract_team_pair_py(ev_cand)
            if not pair or classifica_sport(f"calcio {ev_cand}", f"calcio {ev_cand}", True, paese=paese) != "Calcio":
                continue
            dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
            if pair in by_pair_fx:
                cand_real = [fx["dt"] for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_it).total_seconds()) <= 36000]
                if cand_real:
                    dt_it = min(cand_real, key=lambda d: abs((d - dt_it).total_seconds()))
            if MIN_DT <= dt_it <= MAX_DT:
                comp, ev_clean = arricchisci_epg(ev_cand, "", "", "", "Calcio", paese, dt=dt_it)
                out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": ch_link, "tipo": tipo, "_live": True, "_raw": ev_cand})
    except Exception:
        pass
    return out


def scarica_fotmob_multi_e_livesoccertv(real_fixtures=None):
    risultati = []
    print("🌍 Controllo FotMob Multi-Paese & LiveSoccerTV...")

    def fetch_fotmob_url(cc, url):
        paese, tv_specs = FOTMOB_COUNTRY_SPECS[cc]
        local, is_vix = [], url.endswith("/vix-gratis")
        specs_eff = [("ViX Gratis", "https://vix.com/", "free", r"vix")] if is_vix else tv_specs
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}, timeout=10)
            nd = BeautifulSoup(r.text, "html.parser").find("script", id="__NEXT_DATA__") if r.status_code == 200 else None
            if not nd or not nd.string:
                return local
            fallback = (json.loads(nd.string).get("props", {}).get("pageProps", {}) or {}).get("fallback", {})
            tv_groups = fallback.get(f"tvguide-groups:{cc}") or next((fv for fk, fv in fallback.items() if fk.startswith("tvguide-groups:") and isinstance(fv, dict)), None)
            if not isinstance(tv_groups, dict):
                return local
            for leagues_list in tv_groups.values():
                if not isinstance(leagues_list, list):
                    continue
                for lg in leagues_list:
                    comp_name = (lg.get("leagueName") or "Calcio").strip()
                    if re.search(CALCIO_FEMMINILE_REGEX, comp_name, re.I):
                        continue
                    for mt in (lg.get("matches") or []):
                        h_name, a_name, utc_s = ((mt.get("home") or {}).get("name") or "").strip(), ((mt.get("away") or {}).get("name") or "").strip(), (mt.get("utcTime") or "").strip()
                        if not h_name or not a_name or not utc_s:
                            continue
                        try:
                            dt_it = datetime.fromisoformat(utc_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        except Exception:
                            continue
                        if not (MIN_DT <= dt_it <= MAX_DT):
                            continue
                        ev_title = f"{h_name} - {a_name}"
                        if classifica_sport(f"calcio {comp_name} {ev_title}", f"calcio {comp_name} {ev_title}", True, paese=paese) != "Calcio":
                            continue
                        raw_chans = [it if isinstance(it, str) else (it.get("name") or it.get("channelName") or it.get("title") or "") for ck in ("channels", "tv", "tvs", "tvChannels", "tvListings", "broadcasters") if isinstance(mt.get(ck), list) for it in mt.get(ck)]
                        if is_vix and not raw_chans:
                            raw_chans = ["ViX Gratis"]
                        comp, ev_clean = arricchisci_epg(ev_title, comp_name, "", "", "Calcio", paese, dt=dt_it)
                        seen_ch, pay_added = set(), 0
                        for ch_raw in raw_chans:
                            ch_low = ch_raw.strip().lower()
                            for cname, clink, ctipo, pat in specs_eff:
                                if cname not in seen_ch and re.search(pat, ch_low) and not is_channel_blocked(cname, paese):
                                    if cname == "Prime Video UK" and re.search(r"\b(?:ligue\s*1|bundesliga|ppv)\b", f"{comp_name} {ev_title}".lower()):
                                        break
                                    if cc in ("hr", "rs", "ba", "gr") and ctipo == "pay" and pay_added >= 4:
                                        break
                                    seen_ch.add(cname)
                                    if ctipo == "pay":
                                        pay_added += 1
                                    local.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp, "evento": ev_clean, "paese": paese, "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": f"{comp_name} {ev_title}"})
                                    break
        except Exception:
            pass
        return local

    tasks = [(cc, f"https://www.fotmob.com/it/tv-guide/{cc}") for cc in FOTMOB_COUNTRY_SPECS] + [("us", "https://www.fotmob.com/it/tv-guide/us/cbs-sports-golazo"), ("us", "https://www.fotmob.com/it/tv-guide/us/vix-gratis")]
    fm_stats = {}
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=18)
    futs = {ex.submit(fetch_fotmob_url, cc, u): cc for cc, u in tasks}
    done, not_done = concurrent.futures.wait(futs, timeout=75)
    for fut in done:
        try:
            cc, loc = futs[fut], fut.result()
            if loc:
                fm_stats[cc] = fm_stats.get(cc, 0) + len(loc); risultati.extend(loc)
        except Exception:
            pass
    if not_done:
        print(f"⚠️ Timeout FotMob Multi ({len(not_done)}): {', '.join(sorted({futs[f] for f in not_done}))}")
    ex.shutdown(wait=False, cancel_futures=True)

    by_pair_fx = {}
    for fx in (real_fixtures or []):
        if fx["sport"] == "Calcio":
            for pk in fx["keys_list"]:
                by_pair_fx.setdefault(pk, []).append(fx)
    ls_targets = [
        ("https://www.livesoccertv.com/it/channels/telemundo-deportes-ahora/", "Telemundo Deportes Ahora", "USA", "https://www.telemundo.com/deportes", "free"),
        ("https://www.livesoccertv.com/it/channels/tubi-mexico/", "Tubi MX", "Messico", "https://tubitv.com/live", "free"),
        ("https://www.livesoccertv.com/it/channels/como-tv/", "Como TV", "Italia", "https://tv.comofootball.com/", "pay"),
        ("https://www.livesoccertv.com/it/channels/persiana-sports/", "Persiana Sports 1", "Iran", "https://www.google.com/search?q=Persiana+Sports+1+live", "free"),
        ("https://www.livesoccertv.com/it/channels/persiana-sports-2/", "Persiana Sports 2", "Iran", "https://www.google.com/search?q=Persiana+Sports+2+live", "free"),
        ("https://www.livesoccertv.com/it/channels/persiana-sports-3/", "Persiana Sports 3", "Iran", "https://www.google.com/search?q=Persiana+Sports+3+live", "free"),
        ("https://www.livesoccertv.com/it/channels/sportytv/", "SportyTV", "Sudafrica", "https://www.sportytv.com/", "free"),
        ("https://www.livesoccertv.com/it/channels/gtv-sports-plus/", "GTV Sports+", "Ghana", "https://www.gbcghanaonline.com/", "free"),
        ("https://www.livesoccertv.com/it/channels/rts-1-senegal/", "RTS 1 SN", "Senegal", "https://www.rts.sn/", "free"),
        ("https://www.livesoccertv.com/it/channels/qazsporttv-kz/", "Qazsport", "Kazakistan", "https://qazsporttv.kz/ru/live", "free"),
        ("https://www.livesoccertv.com/it/channels/idman-tv/", "İdman TV", "Azerbaigian", "https://idmantv.az/", "free"),
        ("https://www.livesoccertv.com/it/channels/tvri-sport/", "TVRI Sport", "Indonesia", "https://klik.tvri.go.id/", "free"),
        ("https://www.livesoccertv.com/it/channels/alkass-one/", "Alkass One", "Qatar", "https://shoof.alkass.net/", "free"),
        ("https://www.livesoccertv.com/it/channels/alkass-two/", "Alkass Two", "Qatar", "https://shoof.alkass.net/", "free"),
        ("https://www.livesoccertv.com/it/channels/match-tv/", "Match TV", "Russia", "https://matchtv.ru/on-air", "free"),
        *[(f"https://www.livesoccertv.com/it/channels/cosmote-sport-{i}/", f"Magenta Sport {i}", "Grecia", "https://www.magentatv.gr/", "pay") for i in range(1, 10)],
        *[(f"https://www.livesoccertv.com/it/channels/artsport{i}/", f"Art Sport {i}", "Albania", "https://artmotion.net/", "pay") for i in range(1, 7)],
    ]
    ls_count = 0
    ex_ls = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    ls_futs = {ex_ls.submit(_scrape_livesoccertv_channel, u, cn, cp, cl, by_pair_fx, ct): cn for u, cn, cp, cl, ct in ls_targets}
    done_ls, _ = concurrent.futures.wait(ls_futs, timeout=25)
    for fut in done_ls:
        try:
            res_ls = fut.result(); ls_count += len(res_ls); risultati.extend(res_ls)
        except Exception:
            pass
    ex_ls.shutdown(wait=False, cancel_futures=True)
    print(f"✅ FotMob Multi {fm_stats} + LiveSoccerTV (+{ls_count}): {len(risultati)} eventi")
    return risultati


def scarica_footyassist_backup(real_fixtures=None):
    risultati, seen, by_pair_fx = [], set(), {}
    for fx in (real_fixtures or []):
        if fx.get("sport") == "Calcio" and fx.get("comp") != "__EXCLUDED__":
            for pk in fx.get("keys_list", []):
                by_pair_fx.setdefault(pk, []).append(fx)
    for url, paese_def, cc_key in (("https://www.footyassist.com/pt-pt/futebol-na-tv/", "Portogallo", "pt"), ("https://www.footyassist.com/es/futbol-en-tv/", "Spagna", "es"), ("https://www.footyassist.com/de/fussball-im-tv/", "Germania", "de"), ("https://www.footyassist.com/en/football-on-tv/", "Inghilterra", "gb")):
        try:
            r = http_get(url, timeout=10, impersonate=True)
            if r.status_code != 200 or "just a moment" in r.text.lower() or "attention required" in r.text.lower():
                continue
            specs = FOTMOB_COUNTRY_SPECS.get(cc_key, (paese_def, []))[1]
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                if not re.match(r"^(\d{1,2}):(\d{2})$", ln) or i + 2 >= len(lines):
                    continue
                blk = " ".join(lines[i + 1:min(len(lines), i + 6)])
                pair = extract_team_pair_py(blk)
                cands = [fx for fx in by_pair_fx.get(pair, []) if MIN_DT <= fx["dt"] <= MAX_DT] if pair else []
                if not cands:
                    continue
                fx0 = cands[0]
                if classifica_sport(f"calcio {fx0['comp']} {fx0['t1']} - {fx0['t2']}", f"calcio {fx0['comp']} {blk}", True, paese=paese_def) != "Calcio":
                    continue
                for cname, clink, ctipo, pat in specs:
                    if re.search(pat, blk.lower()) and not is_channel_blocked(cname, paese_def):
                        ev_tit = f"{fx0['t1']} - {fx0['t2']}"
                        k = (fx0["dt"].strftime("%Y-%m-%d"), fx0["dt"].strftime("%H:%M"), cname, ev_tit.lower())
                        if k not in seen:
                            seen.add(k)
                            risultati.append({"data": fx0["dt"].strftime("%Y-%m-%d"), "ora": fx0["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": fx0["comp"] or "Calcio", "evento": ev_tit, "paese": paese_def, "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": blk})
        except Exception:
            pass
    return risultati


def _scarica_telemundo_deportes_direct(real_fixtures=None):
    """Fonti dirette Telemundo Deportes Ahora: telemundo.com/deportes + NBCUniversal News Group + Google News."""
    out, seen = [], set()
    all_fx = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("sport") == "Calcio" and fx.get("t1") and fx.get("t2")]
    texts = []
    for u in ("https://www.telemundo.com/deportes", "https://nbcuniversalnewsgroup.com/telemundo/", "https://nbcuniversalnewsgroup.com/telemundo/feed/"):
        try:
            r = http_get(u, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "es-US,es;q=0.9,en;q=0.8"}, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
            if "<item>" in r.text:
                for it in ET.fromstring(r.content).findall("./channel/item")[:10]:
                    texts.append(f"{html_lib.unescape(it.findtext('title') or '')} {html_lib.unescape(it.findtext('description') or '')}")
            else:
                texts.append(BeautifulSoup(r.text, "html.parser").get_text("\n")[:15000])
        except Exception:
            pass
    try:
        q_tm = quote_plus('"Telemundo Deportes Ahora" when:5d')
        rg = http_get(f"https://news.google.com/rss/search?q={q_tm}&hl=en-US&gl=US&ceid=US:en", headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=12, impersonate=False)
        if rg.status_code == 200 and "<item>" in rg.text:
            for it in ET.fromstring(rg.content).findall("./channel/item")[:10]:
                texts.append(f"{html_lib.unescape(it.findtext('title') or '')} {html_lib.unescape(it.findtext('description') or '')}")
    except Exception:
        pass

    for txt in texts:
        for chunk in re.split(r"[\n.!]+", txt):
            low = chunk.lower()
            if "telemundo deportes ahora" not in low:
                continue
            c_norm, c_words = norm_team_py(chunk), {norm_team_py(w) for w in re.findall(r"[A-Za-zÀ-ÿ0-9]{2,}", chunk)}
            for fx in all_fx:
                k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
                if k1 and k2 and k1 != k2 and (k1 in c_norm if len(k1) >= 4 else k1 in c_words) and (k2 in c_norm if len(k2) >= 4 else k2 in c_words):
                    ev_tit = f"{fx['t1']} - {fx['t2']}"
                    k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_tit.lower())
                    if k not in seen:
                        seen.add(k)
                        out.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": fx.get("comp") or "Calcio", "evento": ev_tit, "paese": "USA", "canale": "Telemundo Deportes Ahora", "link": "https://www.telemundo.com/deportes", "tipo": "free", "_live": True, "_raw": chunk[:200]})
    return out


def scarica_worldsoccertalk_usa(real_fixtures=None):
    risultati, seen = [], set()
    print("🇺🇸 Controllo WorldSoccerTalk & Telemundo Deportes Ahora (USA TV)...")
    by_pair_fx = {}
    for fx in (real_fixtures or []):
        if fx["sport"] == "Calcio":
            for pk in fx["keys_list"]:
                by_pair_fx.setdefault(pk, []).append(fx)
    us_specs = [
        ("Yahoo Sports Network", "https://www.yahoosports.tv/", "free", r"\byahoo\s*sports\b"),
        ("FanDuel TV Extra", "https://www.fanduel.com/watch", "free", r"\bfanduel\s*tv\s*extra\b"),
        ("CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free", r"\bgolazo\b"),
        ("beIN SPORTS XTRA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free", r"\bbein\s+sports\s+xtra\b"),
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"\bfifa\s*\+"),
        ("Telemundo Deportes Ahora", "https://www.telemundo.com/deportes", "free", r"\btelemundo\s+deportes\s+ahora\b"),
        ("Fubo Sports Network", "https://www.fubosportsnetwork.com/", "free", r"\bfubo\s*sports\s*network\b"),
        ("ESPN Deportes", "https://www.espn.com/watch/", "pay", r"\bespn\s+deportes\b"),
        ("ESPN", "https://www.espn.com/watch/", "pay", r"\bespn\b(?![+\s]*(?:2|deportes))"),
        ("ESPN2", "https://www.espn.com/watch/", "pay", r"\bespn\s*2\b"),
        ("FOX Deportes", "https://www.foxdeportes.com/", "pay", r"\bfox\s+deportes\b"),
        ("FS1", "https://www.foxsports.com/", "pay", r"\bfs1\b|\bfox\s+sports\s+1\b"),
        ("FS2", "https://www.foxsports.com/", "pay", r"\bfs2\b|\bfox\s+sports\s+2\b"),
    ]
    try:
        r = http_get("https://worldsoccertalk.com/wp-json/wp/v2/posts?per_page=10&orderby=date&order=desc", timeout=16)
        if r.status_code == 200 and r.text.strip().startswith("["):
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True)
                content = BeautifulSoup(p.get("content", {}).get("rendered", ""), "html.parser").get_text("\n")
                pair = extract_team_pair_py(tit)
                fx_list = [fx for fx in by_pair_fx.get(pair, []) if MIN_DT <= fx["dt"] <= MAX_DT] if pair else []
                if not fx_list or classifica_sport(tit, f"{tit} {content[:500]}", True, paese="USA") != "Calcio":
                    continue
                fx0, low_c = fx_list[0], content[:1500].lower()
                for cname, clink, ctipo, pat in us_specs:
                    if re.search(pat, low_c) and not is_channel_blocked(cname, "USA"):
                        k = (fx0["dt"].strftime("%Y-%m-%d"), fx0["dt"].strftime("%H:%M"), cname, f"{fx0['t1']} - {fx0['t2']}".lower())
                        if k not in seen:
                            seen.add(k)
                            risultati.append({"data": fx0["dt"].strftime("%Y-%m-%d"), "ora": fx0["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": fx0["comp"] or "Calcio", "evento": f"{fx0['t1']} - {fx0['t2']}", "paese": "USA", "canale": cname, "link": clink, "tipo": ctipo, "_live": True, "_raw": tit})
    except Exception:
        pass
    for t_ev in _scarica_telemundo_deportes_direct(real_fixtures):
        k = (t_ev["data"], t_ev["ora"], t_ev["canale"], t_ev["evento"].lower())
        if k not in seen:
            seen.add(k); risultati.append(t_ev)
    print(f"✅ WorldSoccerTalk + Telemundo Deportes Ahora USA: {len(risultati)} eventi")
    return risultati


def scarica_streamlister_fast(real_fixtures=None):
    risultati, seen = [], set()
    print("🇺🇸 Controllo StreamLister (FAST USA)...")
    valid_fast_specs = [
        ("Yahoo Sports Network", "https://www.yahoosports.tv/", "free", r"yahoo!?\s*sports\s*network"),
        ("CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free", r"cbs\s*sports\s*golazo"),
        ("beIN SPORTS XTRA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free", r"bein\s*sports?\s*xtra"),
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+|fifa\s*plus"),
        ("Telemundo Deportes Ahora", "https://www.telemundo.com/deportes", "free", r"telemundo\s+deportes\s+ahora"),
        ("Fubo Sports Network", "https://www.fubosportsnetwork.com/", "free", r"fubo\s*sports?\s*network"),
        ("Tennis Channel 2", "https://www.tennischannel.com/", "free", r"tennis\s*channel\s*2|\bt2\b"),
        ("Roku Sports Channel", "https://therokuchannel.roku.com/", "free", r"roku\s*sports\s*channel"),
    ]
    for url in ("https://streamlister.com/basketball", "https://streamlister.com/soccer", "https://streamlister.com/tennis", "https://streamlister.com/channel/yahoo-sports-network"):
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=12, impersonate=True)
            if r.status_code != 200:
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                mdt = re.match(r"^([A-Za-z]{3,9}\s+\d{1,2}(?:,\s+202\d)?)\s*[•·|]\s*(\d{1,2}:\d{2}\s*[AP]M)\s*ET$", ln, re.I)
                if not mdt or i < 2:
                    continue
                date_part = mdt.group(1).strip()
                if str(NOW.year) not in date_part and str(NOW.year + 1) not in date_part:
                    date_part = f"{date_part}, {NOW.year}"
                dt_it = None
                for fmt in ("%b %d, %Y %I:%M %p", "%B %d, %Y %I:%M %p"):
                    try:
                        dt_it = datetime.strptime(f"{date_part} {mdt.group(2).upper()}", fmt).replace(tzinfo=ET_TZ).astimezone(ROME_TZ); break
                    except Exception:
                        pass
                if not dt_it or not (MIN_DT <= dt_it <= MAX_DT):
                    continue
                split_parts = re.split(r"\s+(?:—|-|\||•)\s+", lines[i - 1], maxsplit=1)
                if len(split_parts) != 2:
                    continue
                ch_str, league_str = split_parts[0].strip(), split_parts[1].strip()
                matched_fast = [(cn, cl, ct) for cn, cl, ct, pat in valid_fast_specs if re.search(pat, ch_str, re.I) and not is_channel_blocked(cn, "USA")]
                if not matched_fast:
                    continue
                ev_raw = re.sub(r"\s+(?:at|vs\.?)\s+", " - ", lines[i - 2], flags=re.I)
                sport_txt = f"{league_str} {ev_raw}".strip()
                sport = classifica_sport(sport_txt, sport_txt, True, paese="USA")
                if sport and sport != "Match Sconosciuto":
                    comp, ev_clean = arricchisci_epg(ev_raw, league_str, "", league_str, sport, "USA", dt=dt_it)
                    for cn, cl, ct in matched_fast:
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_clean.lower())
                        if k not in seen:
                            seen.add(k)
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "USA", "canale": cn, "link": cl, "tipo": ct, "_live": True, "_raw": sport_txt})
        except Exception:
            pass
    print(f"✅ StreamLister FAST USA: {len(risultati)} eventi")
    return risultati

def _parse_yt_start_time(txt):
    low = (txt or "").lower()
    m_full = re.search(r"([a-z]{3,9}\s+\d{1,2},\s+202\d,?\s+\d{1,2}:\d{2}(?:\s*(?:am|pm))?)", low)
    if m_full:
        s_f = m_full.group(1).replace(",", "")
        for fmt in ("%b %d %Y %I:%M %p", "%B %d %Y %I:%M %p", "%b %d %Y %H:%M", "%B %d %Y %H:%M"):
            try:
                return datetime.strptime(s_f, fmt).replace(tzinfo=timezone.utc).astimezone(ROME_TZ)
            except Exception:
                pass
    m_num = re.search(r"(\d{1,2}/\d{1,2}/\d{2,4}),?\s+(\d{1,2}:\d{2}(?:\s*(?:am|pm))?)", low)
    if m_num:
        s_n = f"{m_num.group(1)} {m_num.group(2)}"
        for fmt in ("%m/%d/%y %I:%M %p", "%m/%d/%Y %I:%M %p", "%m/%d/%y %H:%M", "%m/%d/%Y %H:%M", "%d/%m/%y %H:%M", "%d/%m/%Y %H:%M"):
            try:
                return datetime.strptime(s_n, fmt).replace(tzinfo=timezone.utc).astimezone(ROME_TZ)
            except Exception:
                pass
    m_rel = re.search(r"in\s+(\d+)\s+(minute|minutes|hour|hours|day|days)", low)
    if m_rel:
        val, unit = int(m_rel.group(1)), m_rel.group(2)
        return (datetime.now(timezone.utc) + (timedelta(minutes=val) if "min" in unit else (timedelta(hours=val) if "hour" in unit else timedelta(days=val)))).astimezone(ROME_TZ)
    return None


def scarica_youtube_streams():
    risultati = []
    yt_channels = [
        ("LVF - Serie A (YouTube)", "Italia YouTube", "legavolleyfemminile", "https://www.youtube.com/@legavolleyfemminile", True, "Pallavolo"),
        ("FIS TV (YouTube)", "YouTube", "skiandsnowboardworldcup", "https://www.youtube.com/@skiandsnowboardworldcup", True, ""),
        ("IBSF (YouTube)", "YouTube", "IBSFsliding", "https://www.youtube.com/@IBSFsliding", True, "Bob & Skeleton"),
        ("IBU Biathlon (YouTube)", "YouTube", "biathlonworld", "https://www.youtube.com/@biathlonworld", True, "Biathlon & Fondo"),
        ("Skating ISU (YouTube)", "YouTube", "SkatingISU", "https://www.youtube.com/@SkatingISU", True, "Pattinaggio"),
        ("ISSF (YouTube)", "YouTube", "issfchannel", "https://www.youtube.com/@issfchannel", True, "Tiro a Segno"),
        ("FIL Luge (YouTube)", "YouTube", "FILuge", "https://www.youtube.com/@FILuge", True, "Bob & Skeleton"),
        ("FIE Fencing (YouTube)", "YouTube", "FIEvideo", "https://www.youtube.com/@FIEvideo", True, "Scherma"),
        ("Power Volleyball (YouTube)", "YouTube", "PowerVolleyball", "https://www.youtube.com/@PowerVolleyball", True, "Pallavolo"),
        ("FIBA (YouTube)", "YouTube", "FIBA", "https://www.youtube.com/@FIBA", True, "Basket & NBA"),
        ("Basketball Champions League (YouTube)", "YouTube", "BasketballCL", "https://www.youtube.com/@BasketballCL", True, "Basket & NBA"),
        ("RCTI Sports (YouTube)", "Indonesia YouTube", "RCTISports", "https://www.youtube.com/@RCTISports", True, "Calcio"),
        ("LiveModeTV (YouTube)", "Portogallo YouTube", "LiveModeTV_PT", "https://www.youtube.com/@LiveModeTV_PT", True, ""),
        ("RTP Desporto (YouTube)", "Portogallo YouTube", "RTPDesporto", "https://www.youtube.com/@RTPDesporto", True, ""),
        ("CayoTV (YouTube)", "Spagna YouTube", "CayoTV", "https://www.youtube.com/@CayoTV", True, ""),
        ("Bundesliga (YouTube)", "Germania YouTube", "bundesliga", "https://www.youtube.com/@bundesliga", True, "Calcio"),
        ("Telemundo Deportes Ahora", "USA", "deportes", "https://www.telemundo.com/deportes", True, ""),
        ("ON Time Sports (YouTube)", "Egitto", "OnTimeSports", "https://www.youtube.com/@OnTimeSports", True, ""),
        ("SportyTV Africa (YouTube)", "Sudafrica YouTube", "sportytvafrica", "https://www.youtube.com/@sportytvafrica", True, "Calcio"),
        ("CAF TV (YouTube)", "Africa YouTube", "CAFTV", "https://www.youtube.com/@CAFTV", True, "Calcio"),
        ("OFC Football (YouTube)", "Oceania YouTube", "OFCfootball", "https://www.youtube.com/@OFCfootball", True, "Calcio"),
        ("Telefe (YouTube)", "Argentina YouTube", "telefe", "https://www.youtube.com/@telefe", False, ""),
        ("TV Pública (YouTube)", "Argentina YouTube", "TVPublicaArgentina", "https://www.youtube.com/@TVPublicaArgentina", False, ""),
        ("Gol Caracol (YouTube)", "Colombia YouTube", "golcaracol", "https://www.youtube.com/@golcaracol", True, "Calcio"),
        ("Deportes RCN (YouTube)", "Colombia YouTube", "DeportesRCN", "https://www.youtube.com/@DeportesRCN", True, "Calcio"),
        ("Azteca Deportes (YouTube)", "Messico YouTube", "aztecadeportes", "https://www.youtube.com/@aztecadeportes", True, ""),
        ("Itatiaia Esporte (YouTube)", "Brasile YouTube", "itatiaiaesporte", "https://www.youtube.com/@itatiaiaesporte", True, ""),
        ("CazéTV (YouTube)", "Brasile YouTube", "CazeTV", "https://www.youtube.com/@CazeTV", True, ""),
        ("GE TV (YouTube)", "Brasile YouTube", "getv", "https://www.youtube.com/@getv", True, ""),
        ("SportyNet (YouTube)", "Brasile YouTube", "SportyNetBrasil", "https://www.youtube.com/@SportyNetBrasil", True, ""),
        ("Xsports (YouTube)", "Brasile YouTube", "xsports.brasil", "https://www.youtube.com/@xsports.brasil", True, ""),
        ("Canal GOAT (YouTube)", "Brasile YouTube", "canalgoatbr", "https://www.youtube.com/@canalgoatbr", True, ""),
        ("TNT Sports (YouTube)", "Brasile YouTube", "TNTSportsBR", "https://www.youtube.com/@TNTSportsBR", True, ""),
        ("ESPN Brasil (YouTube)", "Brasile YouTube", "espnbrasil", "https://www.youtube.com/@espnbrasil", True, ""),
        ("CNN Esportes (YouTube)", "Brasile YouTube", "cnnesportes", "https://www.youtube.com/@cnnesportes", True, ""),
        ("SBT Sports (YouTube)", "Brasile YouTube", "SBTSports", "https://www.youtube.com/@SBTSports", True, ""),
        ("Romário TV (YouTube)", "Brasile YouTube", "RomarioTVoficial", "https://www.youtube.com/@RomarioTVoficial", True, ""),
        ("Canal GOL Brasil (YouTube)", "Brasile YouTube", "canalgolbrasil", "https://www.youtube.com/@canalgolbrasil", True, ""),
        ("NBA Brasil (YouTube)", "Brasile YouTube", "nbabrasil", "https://www.youtube.com/@nbabrasil", True, "Basket & NBA"),
        ("Time Brasil (YouTube)", "Brasile YouTube", "TimeBrasil", "https://www.youtube.com/@TimeBrasil", True, ""),
    ]
    print("▶️ Controllo dirette/programmate sui canali YouTube...")

    def fetch_yt(item):
        ch_name, paese, handle, ch_url, sport_only, default_sport = item
        out = []
        if is_channel_blocked(ch_name, paese):
            return out
        try:
            r = http_get(f"https://www.youtube.com/@{handle}/streams?hl=en&ucbcb=1", headers=YT_HEADERS, timeout=14, impersonate=True)
            if r.status_code != 200:
                return out
            yt_data = None
            for sc in BeautifulSoup(r.text, "html.parser").find_all("script"):
                st = sc.string or sc.get_text() or ""
                idx = st.find("var ytInitialData =")
                if idx != -1 and st.find("{", idx) != -1:
                    yt_data, _ = json.JSONDecoder().raw_decode(st, st.find("{", idx)); break
            if not yt_data:
                return out
            items_yt = []

            def find_videos(obj):
                if isinstance(obj, dict):
                    if "videoRenderer" in obj:
                        items_yt.append(("vr", obj["videoRenderer"]))
                    elif "gridVideoRenderer" in obj:
                        items_yt.append(("vr", obj["gridVideoRenderer"]))
                    elif "lockupViewModel" in obj:
                        items_yt.append(("lvm", obj["lockupViewModel"]))
                    else:
                        for v in obj.values():
                            find_videos(v)
                elif isinstance(obj, list):
                    for v in obj:
                        find_videos(v)
            find_videos(yt_data)

            for kind, node in items_yt[:60]:
                vid, title, acc_lbl, is_live, is_up, start_ts, is_members = "", "", "", False, False, None, False
                if kind == "vr":
                    vid = node.get("videoId") or ""
                    title = "".join(x.get("text", "") for x in ((node.get("title") or {}).get("runs") or [])).strip() or ((node.get("title") or {}).get("simpleText") or "").strip()
                    acc_lbl = (((node.get("title") or {}).get("accessibility") or {}).get("accessibilityData") or {}).get("label", "")
                    badges_txt = " ".join((((b.get("metadataBadgeRenderer") or {}).get("label") or "").lower()) for b in node.get("badges", []))
                    is_live = "live" in badges_txt
                    is_members = bool(re.search(r"members[\s-]*only|sponsors|abbonati|solo\s+miembros|apenas\s+membros", f"{badges_txt} {acc_lbl.lower()}"))
                    is_up = bool(node.get("upcomingEventData"))
                    start_ts = (node.get("upcomingEventData") or {}).get("startTime")
                    for ov in node.get("thumbnailOverlays", []):
                        st_s = ((ov.get("thumbnailOverlayTimeStatusRenderer") or {}).get("style") or "").upper()
                        if st_s == "LIVE":
                            is_live = True
                        elif st_s == "UPCOMING":
                            is_up = True
                else:
                    vid = node.get("contentId") or ""
                    meta = (node.get("metadata") or {}).get("lockupMetadataViewModel") or {}
                    title = ((meta.get("title") or {}).get("content") or "").strip()
                    dump_s = json.dumps(node, ensure_ascii=False)
                    dump_low = dump_s.lower()
                    acc_lbl = dump_s
                    is_live = '"LIVE"' in dump_s or '"live"' in dump_low
                    is_members = bool(re.search(r"members[\s-]*only|members_only|sponsors[\s_]*only|abbonati", dump_low))
                    m_ts = re.search(r'"startTime"\s*:\s*"(\d{10})"', dump_s)
                    if m_ts:
                        start_ts, is_up = m_ts.group(1), True
                    elif "upcoming" in dump_low or "scheduled for" in dump_low or "premiere" in dump_low:
                        is_up = True

                if not title or not (is_live or is_up) or is_members:
                    continue
                low_t = title.lower()
                if re.search(r"\b(?:24/7|en\s+vivo\s+todo|ao\s+vivo\s+24|r[áa]dio|podcast|cortes|react|coletiva|highlights|melhores\s+momentos|telefe\s+noticias|gran\s+hermano|masterchef|telediario|noticiero)\b", low_t):
                    continue
                dt_it = datetime.fromtimestamp(int(start_ts), tz=timezone.utc).astimezone(ROME_TZ) if start_ts else (_parse_yt_start_time(acc_lbl) or (NOW if is_live else None))
                if not dt_it or not (MIN_DT <= dt_it <= MAX_DT):
                    continue
                if handle == "FIBA":
                    if not (re.search(r"\b(?:italy|italia|ita)\b", low_t) and re.search(r"\b(?:u-?1[4-9]|u-?2[0-3]|under\s*(?:1[4-9]|2[0-3])|youth)\b", low_t) and estrai_match_da_testo(title)):
                        continue
                    ev_clean = traduci_evento_it(estrai_match_da_testo(title) or title)
                    out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Basket & NBA", "competizione": "Europei Giovanili" if "euro" in low_t else "Mondiali Giovanili", "evento": ev_clean, "paese": paese, "canale": ch_name, "link": f"https://www.youtube.com/watch?v={vid}" if vid else ch_url, "tipo": "free", "_live": True, "_raw": title})
                    continue
                if handle == "itatiaiaesporte" and (not re.search(r"(\bx\b|vs\.?|\s-\s)", low_t) or "com imagens" not in low_t):
                    continue
                if handle == "OnTimeSports" and not re.search(r"(\bx\b|vs\.?|\s[-–—]\s)", low_t):
                    continue
                if handle in ("telefe", "TVPublicaArgentina", "golcaracol", "DeportesRCN", "sportytvafrica", "CAFTV", "OFCfootball", "RCTISports") and not estrai_match_da_testo(title):
                    continue
                if handle in ("legavolleyfemminile", "BasketballCL", "nbabrasil", "PowerVolleyball") and not (estrai_match_da_testo(title) or re.search(r"(\bx\b|\bvs\.?\b|\s+[-–—]\s+)", low_t)):
                    continue

                clean_yt = re.sub(r"\|\s*(?:cnn\s*esportes|caz[ée]\s*tv|ge\s*tv|canal\s*goat|tnt\s*sports.*|xsports.*|sportynet.*)\s*$", "", title, flags=re.I).strip()
                clean_yt = re.sub(r"\b(?:com\s+imagens.*|e\s+narra[çc][ãa]o\s+em\s+portugu[êe]s)\b.*$", "", clean_yt, flags=re.I).strip()
                clean_yt = re.sub(r"\s+[-–—]\s*\d{1,2}/\d{1,2}(?:/202\d)?\s*$", "", clean_yt).strip()
                sport = classifica_sport(clean_yt, clean_yt, sport_only, paese=paese, canale=ch_name)
                if (not sport or sport == "Match Sconosciuto") and default_sport:
                    sport = classifica_sport(f"{default_sport} {clean_yt}".strip(), f"{default_sport} {clean_yt}".strip(), sport_only, paese=paese, canale=ch_name)
                elif handle == "skiandsnowboardworldcup" and (not sport or sport == "Match Sconosciuto"):
                    sport = classifica_sport(f"Sci Alpino {clean_yt}", clean_yt, sport_only, paese=paese, canale=ch_name)
                if handle == "CayoTV" and "nfl" in low_t:
                    sport = "Football Americano"
                if not sport or (sport == "Match Sconosciuto" and not extract_team_pair_py(clean_yt)):
                    continue
                comp, ev_clean = arricchisci_epg(clean_yt, "", "", "", sport, paese, dt=dt_it)
                out.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": paese, "canale": ch_name, "link": f"https://www.youtube.com/watch?v={vid}" if vid else ch_url, "tipo": "free", "_live": True, "_raw": title})
        except Exception:
            pass
        return out

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(fetch_yt, item): item[2] for item in yt_channels}
    done, _ = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        try:
            risultati.extend(fut.result())
        except Exception:
            pass
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ YouTube Streams: {len(risultati)} eventi")
    return risultati


BR_TV_SPECS = [
    ("TV Globo", "Brasile", "https://globoplay.globo.com/", "free", r"\b(?:tv\s+)?globo\b(?!\s*play)"),
    ("SBT", "Brasile", "https://www.sbt.com.br/ao-vivo", "free", r"\bsbt\b(?!\s*sports)"),
    ("Record", "Brasile", "https://www.playplus.com/", "free", r"\brecord\b"),
    ("Xsports", "Brasile", "https://www.xsports.com.br/", "free", r"\b(?:x\s*sports|xsports)\b"),
    ("TV Brasil", "Brasile", "https://play.ebc.com.br/", "free", r"\btv\s*brasil\b"),
]

BR_INLINE_CH_SPLIT_RE = re.compile(r"\s+(?=(?:onde\s+assistir\b|transmiss[ãa]o\b|youtube\b|caz[ée]\s*tv\b|ge\s*tv\b|canal\s*goat\b|xsports\b|x\s*sports\b|sportynet\b|tnt\s*sports\b|espn\b|tv\s*globo\b|globo\b|sbt\b|record\b|tv\s*brasil\b|disney\+|sportv\b|premiere\b|onefootball\b|paramount\+|hbo\s*max\b))", re.I)


def risolvi_canali_br(testo, comp_hint="", sport_hint=""):
    t = (testo or "").lower()
    t_clean = re.sub(r"[^,/|]*\b(?:metr[óo]poles|fpef|bandsports|band\s+sports|esporte\s+na\s+band|band(?:\s*tv)?|n\s*sports|premiere|onefootball|ppv|claro\s*sports)\b[^,/|]*", "", t) if re.search(CANALI_BR_ESCLUSI_REGEX, t) else t
    trovati, visti = [], set()
    for nome, link, pats in CANALI_BR_INFO:
        if any(re.search(p, t_clean) for p in pats) and nome not in visti and not is_channel_blocked(nome, "Brasile YouTube"):
            visti.add(nome); trovati.append((nome, link))
    if not trovati and sport_hint == "Calcio" and re.search(r"\byoutube\b", t_clean) and re.search(r"\bchampions\s+league\b", (comp_hint or "").lower()):
        trovati.append(("TNT Sports (YouTube)", "https://www.youtube.com/@TNTSportsBR"))
    return trovati


def risolvi_data_post_br(pub_dt, title_text, url=""):
    mesi_pt = {"janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
    low = (title_text or "").lower()
    m_dm = re.search(r"\b(\d{1,2})\s+de\s+(janeiro|fevereiro|mar[çc]o|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)\b", low)
    if m_dm:
        g, m_num = int(m_dm.group(1)), mesi_pt[m_dm.group(2)]
        try:
            return datetime(pub_dt.year + (1 if pub_dt.month == 12 and m_num == 1 else 0), m_num, g, tzinfo=BR_TZ)
        except Exception:
            pass
    m_sl = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(202\d))?\b", title_text or "")
    if m_sl:
        try:
            return datetime(int(m_sl.group(3)) if m_sl.group(3) else pub_dt.year, int(m_sl.group(2)), int(m_sl.group(1)), tzinfo=BR_TZ)
        except Exception:
            pass
    return pub_dt


def normalizza_sez_br(sez):
    s = (sez or "").lower()
    for pat, lbl in (("copa da it", "Coppa Italia"), ("copa do rei", "Coppa del Re"), ("copa da alemanha", "Coppa di Germania"), ("copa da fran", "Coppa di Francia"), ("copa do brasil", "Coppa del Brasile"), ("alem", "Bundesliga"), ("espanh", "LaLiga"), ("laliga", "LaLiga"), ("italian", "Serie A"), ("franc", "Ligue 1"), ("ingl", "Premier League"), ("portug", "Liga Portugal"), ("holand", "Eredivisie"), ("euroliga", "Eurolega"), ("champions", "Champions League")):
        if pat in s:
            return lbl
    return "Pallavolo" if ("vôlei" in s or "volei" in s) else ("Basket" if "basquete" in s else ("NHL" if ("nhl" in s or "hóquei" in s or "hoquei" in s) else sez))


def estrai_br_html(html_txt, base_dt):
    ris, sez, seen_br = [], "", set()
    sez_keywords = ("futebol", "campeonato", "copa ", "taça", "liga ", "euroliga", "champions", "vôlei", "volei", "basquete", "nba", "tênis", "fórmula 1", "motogp", "nfl", "nhl", "handebol", "rugby", "brasileirão", "laliga", "bundesliga", "premier league", "ligue 1", "mundial")
    sp = BeautifulSoup(html_txt or "", "html.parser")
    raw_lines = [" – ".join(c for c in [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all(["td", "th"])] if c) for tr in sp.find_all("tr")] + sp.get_text("\n").splitlines()
    for rl in raw_lines:
        line = re.sub(r"\s+", " ", rl).strip()
        if not line:
            continue
        if len(line) < 65 and not re.search(r"\d{1,2}[h:]\d{2}\s*[–—\-|.]", line):
            if any(k in line.lower() for k in sez_keywords):
                sez = normalizza_sez_br(line)
            continue
        m_url = re.search(r"https?://(?:www\.)?(?:youtube\.com/watch\?v=[\w-]+|youtu\.be/[\w-]+)", line)
        direct_yt, clean_ln = (m_url.group(0) if m_url else ""), re.sub(r"https?://\S+", "", line).strip()
        m = re.search(r"(\d{1,2})[h:](\d{2})?\s*[–—\-|.]\s*(.+?)\s+[–—\-|]\s+(.+)$", clean_ln)
        if m:
            hh_s, mm_s, corpo, ch_part = m.group(1), m.group(2), m.group(3).strip(), m.group(4).strip()
        else:
            m2 = re.search(r"(\d{1,2})[h:](\d{2})?\s*[–—\-|.]\s*(.+)$", clean_ln)
            parts_inline = BR_INLINE_CH_SPLIT_RE.split(m2.group(3).strip(), maxsplit=1) if m2 else []
            if len(parts_inline) != 2:
                continue
            hh_s, mm_s, corpo, ch_part = m2.group(1), m2.group(2), parts_inline[0].strip(" .,-–—"), parts_inline[1].strip()
        comp, ev = ([x.strip() for x in corpo.split(":", 1)] if ":" in corpo else (sez or "Sport Brasile", corpo))
        sport_src = f"{sez} {comp} {ev}".strip()
        sport = classifica_sport(sport_src, sport_src, True, paese="Brasile YouTube")
        if not sport or sport == "Match Sconosciuto":
            continue
        yt_chans = risolvi_canali_br(ch_part, comp_hint=f"{sez} {corpo}", sport_hint=sport)
        tv_chans = [(cn, cp, cl, ct) for cn, cp, cl, ct, pat in BR_TV_SPECS if re.search(pat, ch_part.lower()) and not is_channel_blocked(cn, cp)]
        if not yt_chans and not tv_chans:
            continue
        dt_it = datetime(base_dt.year, base_dt.month, base_dt.day, int(hh_s), int(mm_s or "0"), tzinfo=BR_TZ).astimezone(ROME_TZ)
        if not (MIN_DT <= dt_it <= MAX_DT):
            continue
        comp_it, ev_it = arricchisci_epg(traduci_evento_it(ev), traduci_testo_it(comp), sport_src, comp, sport, "Brasile YouTube", dt=dt_it)
        for nc, lyt in yt_chans:
            k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), nc, ev_it.lower())
            if k not in seen_br:
                seen_br.add(k); ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp_it, "evento": ev_it, "paese": "Brasile YouTube", "canale": nc, "link": direct_yt or lyt, "tipo": "free", "_live": True, "_raw": sport_src})
        for cn, cp, cl, ct in tv_chans:
            k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_it.lower())
            if k not in seen_br:
                seen_br.add(k); ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp_it, "evento": ev_it, "paese": cp, "canale": cn, "link": cl, "tipo": ct, "_live": True, "_raw": sport_src})
    return ris


def scarica_xsports_br():
    risultati, seen, now_br = [], set(), NOW.astimezone(BR_TZ)
    try:
        r = http_get("https://www.xsports.com.br/", timeout=16, impersonate=True)
        if r.status_code == 200:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_br.date()
            for i, ln in enumerate(lines):
                md = re.search(r"\b(\d{2})/(\d{2})\b", ln)
                if md and len(ln) < 35:
                    m_num = int(md.group(2))
                    cur_date = datetime(now_br.year + (1 if now_br.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date(); continue
                mt = re.match(r"^(\d{1,2})[h:](\d{2})(?:\s*[-–—]\s*\d{1,2}[h:]\d{2})?$", ln.lower())
                if not mt or i + 1 >= len(lines):
                    continue
                blk = " ".join(lines[i + 1:min(len(lines), i + 4)]).strip()
                if ("ao vivo" not in blk.lower() and "live" not in blk.lower()) or re.search(REPLAY_REGEX, blk.lower()):
                    continue
                blk_clean = re.sub(r"\b(?:ao\s+vivo|live|youtube)\b", " ", blk, flags=re.I).strip(" -–—:|•")
                sport = classifica_sport(blk_clean, blk_clean, True, paese="Brasile YouTube", canale="Xsports")
                if sport and not (sport == "Match Sconosciuto" and not extract_team_pair_py(blk_clean)):
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BR_TZ).astimezone(ROME_TZ)
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(blk_clean, "", "", "", sport, "Brasile", dt=dt_it)
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                        if k not in seen:
                            seen.add(k)
                            risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Brasile", "canale": "Xsports", "link": "https://www.xsports.com.br/", "tipo": "free", "_live": True, "_raw": blk_clean})
    except Exception:
        pass
    print(f"✅ Xsports Brasil: {len(risultati)} eventi")
    return risultati


def scarica_auvaromaia_br():
    ris, now_br = [], NOW.astimezone(BR_TZ)
    try:
        r = http_get("https://auvaromaia.com/wp-json/wp/v2/posts?search=Agenda+esportiva&orderby=date&order=desc&per_page=7", timeout=18)
        if r.status_code == 200 and r.text.strip().startswith("["):
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text()
                if "agenda esportiva" in tit.lower():
                    target_dt = risolvi_data_post_br(datetime.fromisoformat(p["date"][:19]).replace(tzinfo=BR_TZ), tit)
                    if target_dt.date() >= now_br.date() - timedelta(days=1):
                        ris.extend(estrai_br_html(p.get("content", {}).get("rendered", ""), target_dt))
    except Exception:
        pass
    print(f"✅ AuvaroMaia: {len(ris)} eventi")
    return ris


def scarica_futebolnatv_br():
    ris, seen, now_br = [], set(), NOW.astimezone(BR_TZ)
    for url, d_br in (("https://www.futebolnatv.com.br/jogos-hoje/", now_br.date()), ("https://www.futebolnatv.com.br/jogos-amanha/", (now_br + timedelta(days=1)).date())):
        try:
            r = http_get(url, timeout=16, impersonate=True)
            if r.status_code != 200:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            for img in sp.find_all("img"):
                img.decompose()
            lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
            cur_comp = "Calcio"
            for i, ln in enumerate(lines):
                if re.search(r"^(?:campeonato|champions|europa|conference|liga|copa|brasileir|premier|laliga|bundesliga|ligue|eredivisie|serie\s*a|supercopa|ta[çc]a)", ln.lower()) and len(ln) < 70:
                    cur_comp = normalizza_sez_br(re.split(r"\s+[-–]\s+Rodada", ln, maxsplit=1, flags=re.I)[0].strip()); continue
                mt = re.match(r"^(\d{2}):(\d{2})$", ln)
                if not mt or i + 3 >= len(lines):
                    continue
                t1 = re.sub(r"^(.+?)\s+\1$", r"\1", lines[i + 1]).strip()
                t2, ch_line = (lines[i + 3], lines[i + 4]) if (i + 4 < len(lines) and lines[i + 2].lower() in ("x", "vs", "vs.", "-")) else (lines[i + 2], lines[i + 3])
                t2 = re.sub(r"^(.+?)\s+\1$", r"\1", t2).strip()
                ev_raw = f"{t1} - {t2}"
                if classifica_sport(f"futebol {cur_comp} {ev_raw}", f"futebol {cur_comp} {ev_raw}", True, paese="Brasile YouTube") != "Calcio":
                    continue
                yt_chans = risolvi_canali_br(ch_line, comp_hint=cur_comp, sport_hint="Calcio")
                tv_chans = [(cn, cp, cl, ct) for cn, cp, cl, ct, pat in BR_TV_SPECS if re.search(pat, ch_line.lower()) and not is_channel_blocked(cn, cp)]
                if not yt_chans and not tv_chans:
                    continue
                dt_it = datetime(d_br.year, d_br.month, d_br.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BR_TZ).astimezone(ROME_TZ)
                if not (MIN_DT <= dt_it <= MAX_DT):
                    continue
                comp_it, ev_it = arricchisci_epg(ev_raw, cur_comp, f"{cur_comp} {ev_raw}", cur_comp, "Calcio", "Brasile YouTube", dt=dt_it)
                for nc, lyt in yt_chans:
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), nc, ev_it.lower())
                    if k not in seen:
                        seen.add(k); ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp_it, "evento": ev_it, "paese": "Brasile YouTube", "canale": nc, "link": lyt, "tipo": "free", "_live": True, "_raw": f"{cur_comp} {ev_raw}"})
                for cn, cp, cl, ct in tv_chans:
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_it.lower())
                    if k not in seen:
                        seen.add(k); ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp_it, "evento": ev_it, "paese": cp, "canale": cn, "link": cl, "tipo": ct, "_live": True, "_raw": f"{cur_comp} {ev_raw}"})
        except Exception:
            pass
    print(f"✅ Futebol na TV BR: {len(ris)} eventi")
    return ris


def scarica_portal_midia_esporte_br(): return []
def scarica_gfesporte_br(): return []
def scarica_mantosdofutebol_br(): return []
def scarica_futnatv_br(): return []
def scarica_olimpiadatododia_br(): return []


def scarica_sporekrani_tr():
    risultati, seen, now_tr = [], set(), NOW.astimezone(TR_TZ)
    tr_ch_specs = [("TRT 1", "https://www.trtizle.com/canli/tv/trt-1", "free", False, r"\btrt\s*1\b|trt1"), ("TRT Spor Yıldız", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", "free", True, r"trt\s*spor\s*y"), ("TRT Spor", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", "free", True, r"trt\s*spor(?!\s*y)"), ("HT Spor", "https://www.htspor.com/", "free", True, r"ht\s*spor"), ("A Spor", "https://www.aspor.com.tr/webtv/canli-yayin", "free", True, r"\ba\s*spor\b"), ("TV8,5", "https://www.tv8bucuk.com/", "free", False, r"tv8[,.]5")]
    try:
        r = http_get("https://www.sporekrani.com/", timeout=12, impersonate=True)
        if r.status_code == 200:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_tr.date()
            for i, ln in enumerate(lines):
                if ln.lower() in ("bugün", "bugun"): cur_date = now_tr.date(); continue
                if ln.lower() in ("yarın", "yarin"): cur_date = (now_tr + timedelta(days=1)).date(); continue
                mt = re.match(r"^(\d{1,2})[:.](\d{2})$", ln)
                if not mt or i + 2 >= len(lines): continue
                blk = " ".join(lines[i + 1:min(len(lines), i + 5)])
                matched_tr = [(cn, cl, ct, so) for cn, cl, ct, so, pat in tr_ch_specs if re.search(pat, blk.lower()) and not is_channel_blocked(cn, "Turchia")]
                if not matched_tr: continue
                sport = classifica_sport(blk, blk, matched_tr[0][3], paese="Turchia", canale=matched_tr[0][0])
                if sport and sport != "Match Sconosciuto":
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=TR_TZ).astimezone(ROME_TZ)
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(lines[i + 1], lines[i + 2], blk, "", sport, "Turchia", dt=dt_it)
                        for cn, cl, ct, _ in matched_tr:
                            k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_clean.lower())
                            if k not in seen: seen.add(k); risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Turchia", "canale": cn, "link": cl, "tipo": ct, "_live": True, "_raw": blk})
    except Exception:
        pass
    return risultati


def scarica_sudafrica_free(): return []
def scarica_azerbaijan(): return []
scarica_azerbaijan_e_armenia = scarica_azerbaijan
def scarica_idman_az(): return []
def scarica_qazsport_kz(): return []


def scarica_cbc_sports_ca():
    risultati, seen, now_et = [], set(), NOW.astimezone(ET_TZ)
    print("🇨🇦 Controllo CBC Sports Streaming Schedule (Canada free)...")
    try:
        r = http_get("https://www.cbc.ca/sports/streaming-schedule", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-CA,en;q=0.9"}, timeout=16, impersonate=True)
        if r.status_code == 200:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_et.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                md = re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)\s+(\d{1,2})\b", low) or re.search(r"^(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)\s+(\d{1,2})$", low)
                if md and len(ln) < 35:
                    m_num = MESI_MONDO[md.group(1)]
                    cur_date = datetime(now_et.year + (1 if now_et.month == 12 and m_num == 1 else 0), m_num, int(md.group(2))).date(); continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)?\s*(?:et|est|edt)?$", low)
                if not mt or i + 1 >= len(lines):
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3):
                    ampm = mt.group(3).replace(".", "")
                    if ampm == "pm" and hh != 12: hh += 12
                    elif ampm == "am" and hh == 12: hh = 0
                tit = " ".join(lines[i + 1:min(len(lines), i + 3)]).strip()
                tit = re.sub(r"\b(?:today|tomorrow|live\s+now|streaming\s+now)\b", " ", tit, flags=re.I)
                tit = re.sub(r"\s+", " ", tit).strip(" -–—•")
                if len(tit) < 5 or re.search(REPLAY_REGEX, tit.lower()):
                    continue
                sport = classifica_sport(tit, tit, True, paese="Canada", canale="CBC Sports (Stream)")
                if sport and sport != "Match Sconosciuto":
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(tit, "", tit, "", sport, "Canada", dt=dt_it)
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                        if k not in seen:
                            seen.add(k); risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": sport, "competizione": comp, "evento": ev_clean, "paese": "Canada", "canale": "CBC Sports (Stream)", "link": "https://www.cbc.ca/sports/streaming-schedule", "tipo": "free", "_live": True, "_raw": tit})
    except Exception:
        pass
    print(f"✅ CBC Sports CA (Stream): {len(risultati)} eventi")
    return risultati


def scarica_abema_e_dazn_jp(real_fixtures=None):
    risultati, seen = [], set()
    all_fx = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("comp") != "__EXCLUDED__"]
    try:
        r_ab = http_get("https://api.abema.io/v1/broadcast/slots", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept": "application/json"}, timeout=10, impersonate=True)
        if r_ab.status_code == 200 and r_ab.text.strip().startswith("{"):
            for sl in (r_ab.json().get("slots") or []):
                flags = sl.get("flags") or {}
                if not (flags.get("timeshiftFree") or flags.get("free") or not flags.get("premium")):
                    continue
                txt = f"{sl.get('title') or ''} {sl.get('content') or ''}"
                if "無料" in txt or "free" in txt.lower():
                    txt_n = norm_team_py(txt)
                    for fx in all_fx:
                        if fx.get("t1") and fx.get("t2") and norm_team_py(fx["t1"]) in txt_n and norm_team_py(fx["t2"]) in txt_n:
                            k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), f"{fx['t1']} - {fx['t2']}".lower())
                            if k not in seen:
                                seen.add(k); risultati.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": fx["sport"], "competizione": fx.get("comp") or fx["sport"], "evento": f"{fx['t1']} - {fx['t2']}", "paese": "Giappone ABEMA Free", "canale": "ABEMA Free (JP)", "link": "https://abema.tv/", "tipo": "free", "_live": True, "_raw": txt[:150]})
    except Exception:
        pass
    return risultati


def scarica_plus_fifa_free(real_fixtures=None):
    risultati, seen = [], set()
    for fx in (real_fixtures or []):
        if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("sport") == "Calcio" and fx.get("comp") in ("Mondiali Under 17", "Mondiali Under 20", "FIFA Intercontinental Cup"):
            ev_tit = f"{fx['t1']} - {fx['t2']}"
            k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_tit.lower())
            if k not in seen:
                seen.add(k); risultati.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Calcio", "competizione": fx["comp"], "evento": ev_tit, "paese": "Europa", "canale": "FIFA+", "link": "https://www.plus.fifa.com/", "tipo": "free", "_live": True, "_raw": f"{fx['comp']} {ev_tit}"})
    print(f"✅ FIFA+ Free: {len(risultati)} eventi")
    return risultati


def scarica_cricket_fixtures(start_ref):
    out, seen = [], set()

    def add_crk(dt_c, comp_c, t1, t2):
        if not dt_c or not (start_ref <= dt_c <= MAX_DT):
            return
        t1_c, t2_c = re.sub(r"\b(?:women|men|xi)\b", "", t1 or "", flags=re.I).strip(), re.sub(r"\b(?:women|men|xi)\b", "", t2 or "", flags=re.I).strip()
        t1_it, t2_it = traduci_squadra_it(t1_c, True), traduci_squadra_it(t2_c, True)
        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
        if len(k1) >= 2 and len(k2) >= 2 and k1 != k2:
            pair = tuple(sorted((k1, k2)))
            uk = (dt_c.strftime("%Y-%m-%d"), pair)
            if uk not in seen:
                seen.add(uk); out.append({"dt": dt_c, "sport": "Cricket", "comp": comp_c, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set()})

    for url in ("https://site.api.espn.com/apis/personalized/v2/scoreboard/header?sport=cricket", "https://site.api.espn.com/apis/site/v2/sports/cricket/8044/scoreboard"):
        try:
            r = http_get(url, timeout=12, impersonate=False)
            if r.status_code != 200 or not r.text.strip().startswith("{"):
                continue
            js = r.json()
            for sp in (js.get("sports") or []):
                for lg in (sp.get("leagues") or []):
                    comp_raw = (lg.get("name") or lg.get("shortName") or "Cricket").strip()
                    comp_c = "Big Bash League" if re.search(r"big\s*bash|bbl", comp_raw, re.I) else traduci_testo_it(comp_raw)
                    for ev in (lg.get("events") or []):
                        dt_s, comps = ev.get("date") or "", ev.get("competitors") or []
                        if dt_s and len(comps) >= 2:
                            add_crk(datetime.fromisoformat(dt_s.replace("Z", "+00:00")).astimezone(ROME_TZ), comp_c, (comps[0].get("displayName") or comps[0].get("name") or "").strip(), (comps[1].get("displayName") or comps[1].get("name") or "").strip())
            for ev in (js.get("events") or []):
                dt_s, comps = ev.get("date") or "", ((ev.get("competitions") or [{}])[0].get("competitors") or [])
                if dt_s and len(comps) >= 2:
                    add_crk(datetime.fromisoformat(dt_s.replace("Z", "+00:00")).astimezone(ROME_TZ), "Big Bash League", ((comps[0].get("team") or {}).get("displayName") or "").strip(), ((comps[1].get("team") or {}).get("displayName") or "").strip())
        except Exception:
            pass
    print(f"✅ Cricket Real Fixtures: {len(out)} partite")
    return out


def scarica_icc_tv_cricket(real_fixtures=None):
    risultati, seen = [], set()
    crk_fx = [fx for fx in (real_fixtures or []) if fx.get("sport") == "Cricket" and MIN_DT <= fx["dt"] <= MAX_DT]
    by_crk = {}
    for fx in crk_fx:
        for pk in fx.get("keys_list", []):
            by_crk.setdefault(pk, []).append(fx)

    for url in ("https://www.icc-cricket.com/icc-tv", "https://www.icc-cricket.com/fixtures-results"):
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=14, impersonate=True)
            if r.status_code != 200:
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            nd = sp.find("script", id="__NEXT_DATA__")
            if nd and nd.string:
                def walk_icc(obj):
                    if isinstance(obj, dict):
                        dt_raw, teams = obj.get("startDate") or obj.get("matchDate") or obj.get("utcDate") or obj.get("dateTime") or "", obj.get("teams") or obj.get("competitors") or []
                        t1 = t2 = ""
                        if isinstance(teams, list) and len(teams) >= 2 and isinstance(teams[0], dict):
                            t1, t2 = (teams[0].get("name") or teams[0].get("shortName") or (teams[0].get("team") or {}).get("name") or "").strip(), (teams[1].get("name") or teams[1].get("shortName") or (teams[1].get("team") or {}).get("name") or "").strip()
                        if dt_raw and t1 and t2 and "T" in str(dt_raw):
                            try:
                                dt_it = datetime.fromisoformat(str(dt_raw).replace("Z", "+00:00")).astimezone(ROME_TZ)
                                if MIN_DT <= dt_it <= MAX_DT:
                                    t1_it, t2_it = traduci_squadra_it(t1, True), traduci_squadra_it(t2, True)
                                    comp_s = obj.get("seriesName") or obj.get("tournamentName") or "ICC Cricket"
                                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), t1_it, t2_it)
                                    if k not in seen:
                                        seen.add(k); risultati.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Cricket", "competizione": traduci_testo_it(str(comp_s)), "evento": f"{t1_it} - {t2_it}", "paese": "Europa", "canale": "ICC.tv", "link": "https://www.icc-cricket.com/icc-tv", "tipo": "free", "_live": True, "_raw": f"cricket icc {comp_s} {t1} vs {t2}"})
                            except Exception:
                                pass
                        for v in obj.values(): walk_icc(v)
                    elif isinstance(obj, list):
                        for v in obj: walk_icc(v)
                walk_icc(json.loads(nd.string))

            if "icc-tv" in url:
                txt_icc = sp.get_text("\n")
                for ln in txt_icc.splitlines():
                    m_vs = re.search(r"([A-Za-z\s]{3,28}?)\s+\bv\.?\s+([A-Za-z\s]{3,28})", ln)
                    if m_vs:
                        t1_it, t2_it = traduci_squadra_it(m_vs.group(1).strip(), True), traduci_squadra_it(m_vs.group(2).strip(), True)
                        pair = tuple(sorted((norm_team_py(t1_it), norm_team_py(t2_it))))
                        if pair in by_crk:
                            fx0 = by_crk[pair][0]
                            k = (fx0["dt"].strftime("%Y-%m-%d"), fx0["dt"].strftime("%H:%M"), fx0["t1"], fx0["t2"])
                            if k not in seen:
                                seen.add(k); risultati.append({"data": fx0["dt"].strftime("%Y-%m-%d"), "ora": fx0["dt"].strftime("%H:%M"), "sport": "Cricket", "competizione": fx0.get("comp") or "ICC Cricket", "evento": f"{fx0['t1']} - {fx0['t2']}", "paese": "Europa", "canale": "ICC.tv", "link": "https://www.icc-cricket.com/icc-tv", "tipo": "free", "_live": True, "_raw": f"ICC.tv {ln}"})
        except Exception:
            pass

    for fx in crk_fx:
        comp_low = (fx.get("comp") or "").lower()
        if any(k in comp_low for k in ("icc", "qualifier", "play-off", "playoff", "league 2", "challenge")):
            k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), fx["t1"], fx["t2"])
            if k not in seen:
                seen.add(k); risultati.append({"data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"), "sport": "Cricket", "competizione": fx.get("comp") or "ICC Cricket", "evento": f"{fx['t1']} - {fx['t2']}", "paese": "Europa", "canale": "ICC.tv", "link": "https://www.icc-cricket.com/icc-tv", "tipo": "free", "_live": True, "_raw": f"ICC.tv {fx['comp']} {fx['t1']} - {fx['t2']}"})
    print(f"✅ ICC.tv Cricket: {len(risultati)} eventi")
    return risultati
