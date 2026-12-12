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


def scarica_livesportsontv_usa_canada(real_fixtures=None):
    risultati = []
    print("🇺🇸 Controllo LiveSportsOnTV (USA)...")
    channels = [
        ("https://www.livesportsontv.com/channel/yahoo-sports-network", "Yahoo Sports Network", "USA", "https://www.yahoosports.tv/", "free"),
        ("https://www.livesportsontv.com/channel/fanduel-tv-extra", "FanDuel TV Extra", "USA", "https://www.fanduel.com/watch", "free"),
        ("https://www.livesportsontv.com/channel/cbs-sports-golazo-network", "CBS Sports Golazo", "USA", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free"),
        ("https://www.livesportsontv.com/channel/bein-sports-xtra", "beIN SPORTS XTRA", "USA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free"),
        ("https://www.livesportsontv.com/channel/fifa-plus", "FIFA+", "USA", "https://www.plus.fifa.com/", "free"),
        ("https://www.livesportsontv.com/channel/telemundo-deportes-ahora", "Telemundo Deportes Ahora", "USA", "https://www.youtube.com/@deportes", "free"),
        ("https://www.livesportsontv.com/channel/fubo-sports-network", "Fubo Sports Network", "USA", "https://www.fubosportsnetwork.com/", "free"),
        ("https://www.livesportsontv.com/channel/t2", "Tennis Channel 2", "USA", "https://www.tennischannel.com/", "free"),
        ("https://www.livesportsontv.com/channel/the-roku-sports-channel", "Roku Sports Channel", "USA", "https://therokuchannel.roku.com/", "free"),
        ("https://www.livesportsontv.com/channel/fandango", "Fandango (USA)", "USA", "https://athome.fandango.com/content/browse/uxpage/Bundesliga/244140", "free"),
        ("https://www.livesportsontv.com/channel/the-cw", "The CW", "USA", "https://www.cwtv.com/", "free"),
        ("https://www.livesportsontv.com/channel/espn", "ESPN", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/espn2", "ESPN2", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/espn-deportes", "ESPN Deportes", "USA", "https://www.espn.com/watch/", "pay"),
        ("https://www.livesportsontv.com/channel/fs1", "FS1", "USA", "https://www.foxsports.com/", "pay"),
        ("https://www.livesportsontv.com/channel/fs2", "FS2", "USA", "https://www.foxsports.com/", "pay"),
        ("https://www.livesportsontv.com/channel/fox-deportes", "FOX Deportes", "USA", "https://www.foxdeportes.com/", "pay"),
        ("https://www.livesportsontv.com/channel/nba-tv", "NBA TV", "USA", "https://www.nba.com/watch/nbatv", "pay"),
        ("https://www.livesportsontv.com/channel/nfl-network", "NFL Network", "USA", "https://www.nfl.com/network/", "pay"),
        ("https://www.livesportsontv.com/channel/nhl-network", "NHL Network", "USA", "https://www.nhl.com/info/nhl-network", "pay"),
        ("https://www.livesportsontv.com/channel/mlb-network", "MLB Network", "USA", "https://www.mlb.com/network", "pay"),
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
        if is_channel_blocked(ch_name, paese):
            return out
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=14)
            if r.status_code != 200:
                print(f"⚠️ LiveSportsOnTV {ch_name} HTTP {r.status_code}")
                return out
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_et.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                if low == "today":
                    cur_date = now_et.date()
                    continue
                if low == "tomorrow":
                    cur_date = (now_et + timedelta(days=1)).date()
                    continue
                md = re.search(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\b", low)
                md2 = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b", low)
                if (md or md2) and len(ln) < 30:
                    m_num, d_num = mesi_en[md.group(2) if md else md2.group(1)], int(md.group(1) if md else md2.group(2))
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

                ev_title, comp_hint = "", ""
                if len(chunk) >= 3 and re.match(r"^(?:vs\.?|v|@|x|×|-|–)$", chunk[1].strip(), re.I):
                    ev_title = f"{chunk[0]} - {chunk[2]}"
                    if len(chunk) >= 4 and len(chunk[3]) < 55 and ch_name.split()[0].lower() not in chunk[3].lower():
                        comp_hint = chunk[3]
                else:
                    for cand in chunk:
                        if not ev_title and (re.search(r"(\bvs\.?\b|\s-\s|\bx\b|\s@\s)", cand.lower()) or len(cand) >= 5):
                            ev_title = cand
                        elif ev_title and not comp_hint and len(cand) < 45 and ch_name.split()[0].lower() not in cand.lower():
                            comp_hint = cand
                            break

                if not ev_title or re.search(r"\b(?:center|arena|stadium|pavilion|fieldhouse|coliseum|pre-?game|post-?game|halftime)\b|\bin\s*$", ev_title, re.I):
                    continue
                sport = classifica_sport(f"{ev_title} {comp_hint}".strip(), f"{ev_title} {comp_hint}".strip(), True, paese=paese, canale=ch_name)
                if not sport:
                    continue
                try:
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                except Exception:
                    continue
                pair = extract_team_pair_py(ev_title)
                if pair and pair in by_pair_fx:
                    cand_real = [fx["dt"] for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_it).total_seconds()) <= 36000]
                    if cand_real:
                        dt_it = min(cand_real, key=lambda d: abs((d - dt_it).total_seconds()))
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(ev_title, comp_hint, "", "", sport, paese, dt=dt_it)
                    out.append({
                        "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                        "sport": sport, "competizione": comp, "evento": ev_clean,
                        "paese": paese, "canale": ch_name, "link": ch_link,
                        "tipo": tipo, "_live": True, "_raw": f"{ev_title} {comp_hint}",
                    })
        except Exception:
            pass
        return out

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    futs = {ex.submit(fetch_ch, c): c[1] for c in channels}
    done, not_done = concurrent.futures.wait(futs, timeout=35)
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
        ("Telemundo Deportes Ahora", "https://www.youtube.com/@deportes", "free", r"telemundo\s+deportes\s+ahora"),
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
        ("L'Équipe", "https://www.lequipe.fr/tv/", "free", r"l['’]?[ée]quipe"),
        ("RMC Sport 1", "https://rmcsport.bfmtv.com/", "pay", r"rmc\s*sport\s*1"),
        ("RMC Sport 2", "https://rmcsport.bfmtv.com/", "pay", r"rmc\s*sport\s*2"),
    ]),
    "it": ("Italia", [
        ("Como TV", "https://tv.comofootball.com/", "free", r"como\s*tv"),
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
        ("Sportdigital", "https://www.sportdigital.de/", "pay", r"sportdigital"),
    ]),
    "pt": ("Portogallo", [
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
        ("TVP 1", "https://sport.tvp.pl/", "free", r"^tvp\s*1\b"),
        ("TVP 2", "https://sport.tvp.pl/", "free", r"^tvp\s*2\b"),
        ("TVP Sport", "https://sport.tvp.pl/", "free", r"tvp\s*sport"),
        ("Polsat", "https://www.polsatsport.pl/", "free", r"^polsat$"),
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
        ("HT Spor", "https://www.htspor.com/", "free", r"ht\s*spor"),
        ("A Spor", "https://www.aspor.com.tr/webtv/canli-yayin", "free", r"\ba\s*spor\b"),
        ("TV8,5", "https://www.tv8bucuk.com/", "free", r"tv8[,.]5"),
        ("S Sport 2", "https://www.ssportplus.com/", "pay", r"s\s*sport\s*2"),
        ("S Sport", "https://www.ssportplus.com/", "pay", r"s\s*sport(?!\s*2)"),
    ]),
    "gb": ("Inghilterra", [
        ("BBC One", "https://www.bbc.co.uk/iplayer/live/bbcone", "free", r"bbc\s*one"),
        ("BBC Two", "https://www.bbc.co.uk/iplayer/live/bbctwo", "free", r"bbc\s*two"),
        ("ITV1", "https://www.itv.com/", "free", r"itv\s*1"),
        ("ITV4", "https://www.itv.com/", "free", r"itv\s*4"),
        ("Channel 4", "https://www.channel4.com/", "free", r"channel\s*4"),
        ("Sky Sports Main Event", "https://www.skysports.com/", "pay", r"sky\s*sports\s*main\s*event"),
        ("Sky Sports Premier League", "https://www.skysports.com/", "pay", r"sky\s*sports\s*premier\s*league"),
        ("Sky Sports Football", "https://www.skysports.com/", "pay", r"sky\s*sports\s*football"),
        ("Sky Sports Cricket", "https://www.skysports.com/", "pay", r"sky\s*sp\w*\s*cricket"),
        *[(f"TNT Sports {i}", "https://www.tntsports.co.uk/", "pay", rf"tnt\s*sports\s*{i}\b") for i in range(1, 5)],
        ("Premier Sports 1", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*1"),
        ("Premier Sports 2", "https://www.premiersports.com/", "pay", r"premier\s*sports\s*2"),
        ("Viaplay Sports 1", "https://www.premiersports.com/", "pay", r"viaplay\s*sports\s*1"),
        ("Viaplay Sports 2", "https://www.premiersports.com/", "pay", r"viaplay\s*sports\s*2"),
        ("Prime Video UK", "https://www.amazon.co.uk/gp/video/storefront", "pay", r"prime\s*video|amazon\s*prime"),
    ]),
    "cz": ("Rep. Ceca", [("ČT sport", "https://sport.ceskatelevize.cz/", "free", r"[čc]t\s*sport"), ("Sport 1 CZ", "https://www.sport1tv.cz/", "pay", r"^sport\s*1\b"), ("Sport 2 CZ", "https://www.sport1tv.cz/", "pay", r"^sport\s*2\b")]),
    "sk": ("Slovacchia", [("Jednotka", "https://www.stvr.sk/televizia/live-1", "free", r"jednotka"), ("Dvojka", "https://www.stvr.sk/televizia/live-2", "free", r"dvojka"), ("Dajto", "https://voyo.markiza.sk/", "free", r"dajto"), ("TV JOJ", "https://videoportal.joj.sk/", "free", r"^(?:tv\s*)?joj\b(?!\s*[sš]port)")]),
    "lt": ("Lituania", [("LRT Televizija", "https://www.lrt.lt/mediateka/tiesiogiai/lrt-televizija", "free", r"lrt\s*televizija|^lrt$"), ("LRT Plius", "https://www.lrt.lt/mediateka/tiesiogiai/lrt-plius", "free", r"lrt\s*plius"), ("LNK", "https://lnk.lt/", "free", r"^lnk\b"), ("TV3 LT", "https://play.tv3.lt/", "free", r"tv\s*3"), ("TV6 LT", "https://play.tv3.lt/", "free", r"tv\s*6"), ("BTV LT", "https://lnk.lt/", "free", r"^btv\b")]),
    "lv": ("Lettonia", [("LTV1", "https://ltv.lsm.lv/lv/tiesraide/ltv1", "free", r"ltv\s*1"), ("LTV7", "https://ltv.lsm.lv/lv/tiesraide/ltv7", "free", r"ltv\s*7"), ("TV3 LV", "https://play.tv3.lv/", "free", r"tv\s*3"), ("TV6 LV", "https://play.tv3.lv/", "free", r"tv\s*6")]),
    "ru": ("Russia", [("Match TV", "https://matchtv.ru/on-air", "free", r"^match\s*tv$|^match!$|^матч!\s*(?:тв)?$")]),
    "hu": ("Ungheria", [("M4 Sport", "https://mediaklikk.hu/m4-sport/", "free", r"m4\s*sport"), ("Sport 1 HU", "https://www.sport1tv.hu/", "pay", r"^sport\s*1\b"), ("Sport 2 HU", "https://www.sport1tv.hu/", "pay", r"^sport\s*2\b")]),
    "gr": ("Grecia", [*[(f"Magenta Sport {i}", "https://www.magentatv.gr/", "pay", rf"(?:magenta|cosmote)\s*sports?\s*{i}\b") for i in range(1, 10)], ("ERT 1", "https://www.ertflix.gr/", "free", r"ert\s*1|ερτ\s*1"), ("ERT 2", "https://www.ertflix.gr/", "free", r"ert\s*2|ερτ\s*2"), ("ERT 3", "https://www.ertflix.gr/", "free", r"ert\s*3|ερτ\s*3"), ("ERT Sports 1", "https://www.ertflix.gr/", "free", r"ert\s*sports|ερτ\s*σπορ"), ("ANT1", "https://www.antenna.gr/live", "free", r"ant1|αντ1"), ("OPEN", "https://www.tvopen.gr/live", "free", r"\bopen\b"), ("MEGA", "https://www.megatv.com/live/", "free", r"\bmega\b")]),
    "ro": ("Romania", [("TVR 1", "https://www.tvrplus.ro/", "free", r"tvr\s*1"), ("TVR 2", "https://www.tvrplus.ro/", "free", r"tvr\s*2"), ("TVR Sport", "https://www.tvrplus.ro/", "free", r"tvr\s*sport"), ("Pro TV", "https://voyo.ro/", "free", r"pro\s*tv|protv"), *[(f"Digi Sport {i}", f"https://www.digisport.ro/live/digisport-{i}", "pay", rf"digi\s*sport\s*{i}\b") for i in range(1, 5)], *[(f"Prima Sport {i}", "https://www.primaplay.ro/", "pay", rf"prima\s*sport\s*{i}\b") for i in range(1, 6)]]),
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
    "br": ("Brasile", [("TV Globo", "https://globoplay.globo.com/", "free", r"globo(?!play)"), ("SBT", "https://www.sbt.com.br/ao-vivo", "free", r"\bsbt\b"), ("Record", "https://www.playplus.com/", "free", r"\brecord\b"), ("Band", "https://www.band.uol.com.br/ao-vivo", "free", r"\bband\b(?!\s*sports)"), ("Xsports", "https://www.xsports.com.br/", "free", r"\bxsports\b")]),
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
    "vn": ("Vietnam", [("VTV5", "https://vtvgo.vn/xem-truc-tuyen-kenh-vtv5-5.html", "free", r"vtv\s*5"), ("VTV2", "https://vtvgo.vn/xem-truc-tuyen-kenh-vtv2-2.html", "free", r"vtv\s*2"), ("VTV3", "https://vtvgo.vn/xem-truc-tuyen-kenh-vtv3-3.html", "free", r"vtv\s*3"), ("VTV Cần Thơ", "https://vtvgo.vn/", "free", r"vtv\s*(?:cần\s*thơ|can\s*tho|6)")]),
    "kz": ("Kazakistan", [("Qazsport", "https://qazsporttv.kz/ru/live", "free", r"qazsport|kazsport"), ("Qazaqstan", "https://qazaqstan.tv/live", "free", r"qazaqstan")]),
    "ir": ("Iran", [("Persiana Sports 1", "https://www.google.com/search?q=Persiana+Sports+1+live", "free", r"persiana\s*sports?\s*(?:1|$)"), ("Persiana Sports 2", "https://www.google.com/search?q=Persiana+Sports+2+live", "free", r"persiana\s*sports?\s*2"), ("Persiana Sports 3", "https://www.google.com/search?q=Persiana+Sports+3+live", "free", r"persiana\s*sports?\s*3")]),
    "ae": ("Emirati Arabi", [("AD Sports 1", "https://adsports.ae/", "free", r"(?:ad|abu\s*dhabi)\s*sports\s*1"), ("AD Sports 2", "https://adsports.ae/", "free", r"(?:ad|abu\s*dhabi)\s*sports\s*2"), ("Dubai Sports 1", "https://www.awaan.ae/", "free", r"dubai\s*sports(?:\s*1)?\b"), ("Dubai Sports 2", "https://www.awaan.ae/", "free", r"dubai\s*sports\s*2")]),
}


def _scrape_livesoccertv_channel(url, ch_name, paese, ch_link, by_pair_fx, tipo="free"):
    out = []
    if is_channel_blocked(ch_name, paese):
        return out
    try:
        r_ls = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}, timeout=14, impersonate=True)
        if r_ls.status_code != 200 or "attention required" in r_ls.text.lower() or "just a moment" in r_ls.text.lower():
            return out
        mesi_it_en = {
            "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6,
            "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
            "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
            "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
        }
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
            try:
                dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
            except Exception:
                continue
            if pair in by_pair_fx:
                cand_real = [fx["dt"] for fx in by_pair_fx[pair] if abs((fx["dt"] - dt_it).total_seconds()) <= 36000]
                if cand_real:
                    dt_it = min(cand_real, key=lambda d: abs((d - dt_it).total_seconds()))
            if MIN_DT <= dt_it <= MAX_DT:
                comp, ev_clean = arricchisci_epg(ev_cand, "", "", "", "Calcio", paese, dt=dt_it)
                out.append({
                    "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                    "sport": "Calcio", "competizione": comp, "evento": ev_clean,
                    "paese": paese, "canale": ch_name, "link": ch_link,
                    "tipo": tipo, "_live": True, "_raw": ev_cand,
                })
    except Exception:
        pass
    return out


def scarica_fotmob_multi_e_livesoccertv(real_fixtures=None):
    risultati = []
    print("🌍 Controllo FotMob Multi-Paese & LiveSoccerTV (Europa, Asia, Africa, Americhe)...")

    def fetch_fotmob_cc(cc):
        paese, tv_specs = FOTMOB_COUNTRY_SPECS[cc]
        local = []
        urls = [f"https://www.fotmob.com/it/tv-guide/{cc}"] + (["https://www.fotmob.com/it/tv-guide/us/cbs-sports-golazo", "https://www.fotmob.com/it/tv-guide/us/vix-gratis"] if cc == "us" else [])
        for url in urls:
            is_vix_free_page = url.endswith("/vix-gratis")
            specs_eff = [("ViX Gratis", "https://vix.com/", "free", r"vix")] if is_vix_free_page else tv_specs
            try:
                r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}, timeout=16)
                if r.status_code != 200:
                    continue
                nd = BeautifulSoup(r.text, "html.parser").find("script", id="__NEXT_DATA__")
                if not nd or not nd.string:
                    continue
                fallback = (json.loads(nd.string).get("props", {}).get("pageProps", {}) or {}).get("fallback", {})
                tv_groups = fallback.get(f"tvguide-groups:{cc}") or next((fv for fk, fv in fallback.items() if fk.startswith("tvguide-groups:") and isinstance(fv, dict)), None)
                if not isinstance(tv_groups, dict):
                    continue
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
                            raw_chans = []
                            for ck in ("channels", "tv", "tvs", "tvChannels", "tvListings", "broadcasters"):
                                val = mt.get(ck)
                                if isinstance(val, list):
                                    for item in val:
                                        if isinstance(item, str):
                                            raw_chans.append(item)
                                        elif isinstance(item, dict) and (item.get("name") or item.get("channelName") or item.get("title")):
                                            raw_chans.append(item.get("name") or item.get("channelName") or item.get("title"))
                            if not raw_chans and not is_vix_free_page:
                                continue
                            if is_vix_free_page and not raw_chans:
                                raw_chans = ["ViX Gratis"]
                            comp, ev_clean = arricchisci_epg(ev_title, comp_name, "", "", "Calcio", paese, dt=dt_it)
                            seen_match_ch, pay_added = set(), 0
                            for ch_raw in raw_chans:
                                ch_low = ch_raw.strip().lower()
                                for cname, clink, ctipo, pat in specs_eff:
                                    if cname not in seen_match_ch and re.search(pat, ch_low):
                                        if is_channel_blocked(cname, paese):
                                            break
                                        if cname == "Prime Video UK" and re.search(r"\b(?:ligue\s*1|bundesliga|ppv)\b", f"{comp_name} {ev_title}".lower()):
                                            break
                                        if cc in ("hr", "rs", "ba", "gr") and ctipo == "pay" and pay_added >= 4:
                                            break
                                        seen_match_ch.add(cname)
                                        if ctipo == "pay":
                                            pay_added += 1
                                        local.append({
                                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                                            "sport": "Calcio", "competizione": comp, "evento": ev_clean,
                                            "paese": paese, "canale": cname, "link": clink,
                                            "tipo": ctipo, "_live": True, "_raw": f"{comp_name} {ev_title}",
                                        })
                                        break
                if local and cc != "us":
                    break
            except Exception:
                pass
        return cc, local

    fm_stats = {}
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=10)
    futs = {ex.submit(fetch_fotmob_cc, cc): cc for cc in FOTMOB_COUNTRY_SPECS}
    done, not_done = concurrent.futures.wait(futs, timeout=55)
    for fut in done:
        try:
            cc, loc = fut.result()
            if loc:
                fm_stats[cc] = len(loc)
                risultati.extend(loc)
        except Exception:
            pass
    if not_done:
        print(f"⚠️ Timeout FotMob Multi ({len(not_done)}): {', '.join(sorted(futs[f] for f in not_done))}")
    ex.shutdown(wait=False, cancel_futures=True)

    by_pair_fx = {}
    for fx in (real_fixtures or []):
        if fx["sport"] == "Calcio":
            for pk in fx["keys_list"]:
                by_pair_fx.setdefault(pk, []).append(fx)

    ls_targets = [
        ("https://www.livesoccertv.com/it/channels/telemundo-deportes-ahora/", "Telemundo Deportes Ahora", "USA", "https://www.youtube.com/@deportes", "free"),
        ("https://www.livesoccertv.com/it/channels/tubi-mexico/", "Tubi MX", "Messico", "https://tubitv.com/live", "free"),
        ("https://www.livesoccertv.com/it/channels/como-tv/", "Como TV", "Italia", "https://tv.comofootball.com/", "free"),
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
    ex_ls = concurrent.futures.ThreadPoolExecutor(max_workers=6)
    ls_futs = {ex_ls.submit(_scrape_livesoccertv_channel, u, cn, cp, cl, by_pair_fx, ct): cn for u, cn, cp, cl, ct in ls_targets}
    done_ls, not_done_ls = concurrent.futures.wait(ls_futs, timeout=28)
    for fut in done_ls:
        try:
            res_ls = fut.result()
            ls_count += len(res_ls)
            risultati.extend(res_ls)
        except Exception:
            pass
    if not_done_ls:
        print(f"⚠️ Timeout LiveSoccerTV ({len(not_done_ls)}): {', '.join(ls_futs[f] for f in not_done_ls)}")
    ex_ls.shutdown(wait=False, cancel_futures=True)

    print(f"✅ FotMob Multi {fm_stats} + LiveSoccerTV (+{ls_count}): {len(risultati)} eventi")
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
        ("Yahoo Sports Network", "https://www.yahoosports.tv/", "free", r"\byahoo\s*sports\b"),
        ("FanDuel TV Extra", "https://www.fanduel.com/watch", "free", r"\bfanduel\s*tv\s*extra\b"),
        ("CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free", r"\bgolazo\b"),
        ("beIN SPORTS XTRA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free", r"\bbein\s+sports\s+xtra\b"),
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"\bfifa\s*\+"),
        ("Telemundo Deportes Ahora", "https://www.youtube.com/@deportes", "free", r"\btelemundo\s+deportes\s+ahora\b"),
        ("Fubo Sports Network", "https://www.fubosportsnetwork.com/", "free", r"\bfubo\s*sports\s*network\b"),
        ("ESPN Deportes", "https://www.espn.com/watch/", "pay", r"\bespn\s+deportes\b"),
        ("ESPN", "https://www.espn.com/watch/", "pay", r"\bespn\b(?![+\s]*(?:2|deportes))"),
        ("ESPN2", "https://www.espn.com/watch/", "pay", r"\bespn\s*2\b"),
        ("FOX Deportes", "https://www.foxdeportes.com/", "pay", r"\bfox\s+deportes\b"),
        ("FS1", "https://www.foxsports.com/", "pay", r"\bfs1\b|\bfox\s+sports\s+1\b"),
        ("FS2", "https://www.foxsports.com/", "pay", r"\bfs2\b|\bfox\s+sports\s+2\b"),
    ]
    try:
        r = http_get("https://worldsoccertalk.com/wp-json/wp/v2/posts?per_page=10&orderby=date&order=desc", timeout=20)
        if r.status_code == 200 and r.text.strip().startswith("["):
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True)
                content = BeautifulSoup(p.get("content", {}).get("rendered", ""), "html.parser").get_text("\n")
                pair = extract_team_pair_py(tit)
                if not pair or pair not in by_pair_fx:
                    continue
                fx_list = [fx for fx in by_pair_fx[pair] if MIN_DT <= fx["dt"] <= MAX_DT]
                if not fx_list or classifica_sport(tit, f"{tit} {content[:500]}", True, paese="USA") != "Calcio":
                    continue
                fx0, low_c = fx_list[0], content[:1500].lower()
                for cname, clink, ctipo, pat in us_specs:
                    if re.search(pat, low_c) and not is_channel_blocked(cname, "USA"):
                        risultati.append({
                            "data": fx0["dt"].strftime("%Y-%m-%d"), "ora": fx0["dt"].strftime("%H:%M"),
                            "sport": "Calcio", "competizione": fx0["comp"] or "Calcio", "evento": f"{fx0['t1']} - {fx0['t2']}",
                            "paese": "USA", "canale": cname, "link": clink,
                            "tipo": ctipo, "_live": True, "_raw": tit,
                        })
        elif r.status_code != 200:
            print(f"⚠️ WorldSoccerTalk HTTP {r.status_code}")
    except Exception as e:
        print(f"⚠️ Errore WorldSoccerTalk: {e}")
    print(f"✅ WorldSoccerTalk USA: {len(risultati)} eventi")
    return risultati


def _scarica_yahoo_euroleague_articles(real_fixtures=None):
    out, seen = [], set()
    el_fx = [fx for fx in (real_fixtures or []) if fx.get("sport") == "Basket & NBA" and fx.get("comp") in ("Eurolega", "Eurocup") and MIN_DT <= fx["dt"] <= MAX_DT]
    by_el_pair = {}
    for fx in el_fx:
        for pk in fx.get("keys_list", []):
            by_el_pair.setdefault(pk, []).append(fx)
    mesi_en = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}

    art_urls = set()
    for hub in ("https://sports.yahoo.com/euroleague/", "https://sports.yahoo.com/nba/", "https://sports.yahoo.com/"):
        try:
            rh = http_get(hub, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=15)
            if rh.status_code != 200:
                continue
            for a in BeautifulSoup(rh.text, "html.parser").find_all("a", href=True):
                h = urljoin("https://sports.yahoo.com/", a["href"])
                low_h = h.lower()
                if "euroleague" in low_h and ("yahoo-sports-network" in low_h or "how-to-watch" in low_h or "schedule" in low_h):
                    art_urls.add(h.split("?")[0])
        except Exception:
            pass

    yq_gn = quote_plus('"Yahoo Sports Network" EuroLeague when:7d')
    yq_bn = quote_plus('"Yahoo Sports Network" EuroLeague')
    for rss_q in (
        f"https://news.google.com/rss/search?q={yq_gn}&hl=en-US&gl=US&ceid=US:en",
        f"https://www.bing.com/news/search?q={yq_bn}&format=rss",
    ):
        try:
            rr = http_get(rss_q, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=14, impersonate=False)
            if rr.status_code != 200 or "<item>" not in rr.text:
                continue
            for it in ET.fromstring(rr.content).findall("./channel/item")[:10]:
                tit = html_lib.unescape(it.findtext("title") or "")
                desc = html_lib.unescape(it.findtext("description") or "")
                lnk = (it.findtext("link") or "").strip()
                txt_full = f"{tit} {desc}"
                txt_n = norm_team_py(txt_full)
                txt_words = {norm_team_py(w) for w in re.findall(r"[A-Za-zÀ-ÿ0-9]{2,}", txt_full)}
                for fx in el_fx:
                    k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
                    m1 = (k1 in txt_n) if len(k1) >= 4 else (len(k1) >= 2 and k1 in txt_words)
                    m2 = (k2 in txt_n) if len(k2) >= 4 else (len(k2) >= 2 and k2 in txt_words)
                    if m1 and m2:
                        ev_clean = f"{fx['t1']} - {fx['t2']}"
                        k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_clean.lower())
                        if k not in seen:
                            seen.add(k)
                            out.append({
                                "data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"),
                                "sport": "Basket & NBA", "competizione": fx.get("comp") or "Eurolega", "evento": ev_clean,
                                "paese": "USA", "canale": "Yahoo Sports Network", "link": "https://www.yahoosports.tv/",
                                "tipo": "free", "_live": True, "_raw": f"Eurolega {ev_clean}",
                            })
                if "bing.com" in rss_q and lnk.startswith("http") and "euroleague" in f"{tit} {desc}".lower():
                    art_urls.add(lnk)
        except Exception:
            pass

    for u in list(art_urls)[:5]:
        try:
            ra = http_get(u, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=16)
            if ra.status_code != 200:
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(ra.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = NOW.astimezone(ET_TZ).date()
            for ln in lines:
                low = ln.lower()
                md = re.search(r"\b(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sept|sep|october|oct|november|nov|december|dec)\.?\s+(\d{1,2})\b", low)
                if md:
                    m_num, d_num = mesi_en[md.group(1)], int(md.group(2))
                    yr = NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0)
                    try:
                        cur_date = datetime(yr, m_num, d_num).date()
                    except Exception:
                        pass
                pair = extract_team_pair_py(ln)
                if not pair:
                    continue
                mt = re.search(r"\b(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)\s*(?:et|est|edt)?\b", low)
                dt_it = None
                if mt:
                    hh, mm = int(mt.group(1)), int(mt.group(2))
                    ampm = mt.group(3).replace(".", "")
                    if ampm == "pm" and hh != 12:
                        hh += 12
                    elif ampm == "am" and hh == 12:
                        hh = 0
                    try:
                        dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                    except Exception:
                        dt_it = None
                if pair in by_el_pair:
                    cands = [fx for fx in by_el_pair[pair] if MIN_DT <= fx["dt"] <= MAX_DT]
                    if cands:
                        fx0 = min(cands, key=lambda f: abs((f["dt"] - (dt_it or f["dt"])).total_seconds()))
                        if not dt_it or abs((fx0["dt"] - dt_it).total_seconds()) <= 43200:
                            dt_it = fx0["dt"]
                            ev_clean = f"{fx0['t1']} - {fx0['t2']}"
                            comp = fx0["comp"] or "Eurolega"
                        else:
                            continue
                    else:
                        continue
                elif dt_it and MIN_DT <= dt_it <= MAX_DT:
                    m_s = estrai_match_da_testo(ln)
                    if not m_s:
                        continue
                    comp, ev_clean = "Eurolega", traduci_evento_it(m_s)
                else:
                    continue
                k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                if k not in seen:
                    seen.add(k)
                    out.append({
                        "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                        "sport": "Basket & NBA", "competizione": comp, "evento": ev_clean,
                        "paese": "USA", "canale": "Yahoo Sports Network", "link": "https://www.yahoosports.tv/",
                        "tipo": "free", "_live": True, "_raw": f"Eurolega {ev_clean}",
                    })
        except Exception:
            pass
    return out


def scarica_streamlister_fast(real_fixtures=None):
    risultati, seen = [], set()
    print("🇺🇸 Controllo StreamLister & Yahoo Sports Network (FAST USA)...")
    valid_fast_specs = [
        ("Yahoo Sports Network", "https://www.yahoosports.tv/", "free", r"yahoo!?\s*sports\s*network"),
        ("CBS Sports Golazo", "https://www.cbssports.com/watch/cbs-sports-golazo-network/", "free", r"cbs\s*sports\s*golazo"),
        ("beIN SPORTS XTRA", "https://www.beinsports.com/en-us/bein-sports-xtra", "free", r"bein\s*sports?\s*xtra"),
        ("FIFA+", "https://www.plus.fifa.com/", "free", r"fifa\+|fifa\s*plus"),
        ("Telemundo Deportes Ahora", "https://www.youtube.com/@deportes", "free", r"telemundo\s+deportes\s+ahora"),
        ("Fubo Sports Network", "https://www.fubosportsnetwork.com/", "free", r"fubo\s*sports?\s*network"),
        ("Tennis Channel 2", "https://www.tennischannel.com/", "free", r"tennis\s*channel\s*2|\bt2\b"),
        ("Roku Sports Channel", "https://therokuchannel.roku.com/", "free", r"roku\s*sports\s*channel"),
    ]
    urls = {
        "https://streamlister.com/basketball",
        "https://streamlister.com/soccer",
        "https://streamlister.com/tennis",
        "https://streamlister.com/channel/yahoo-sports-network",
    }
    try:
        rh = http_get("https://streamlister.com/", timeout=14, impersonate=True)
        if rh.status_code == 200:
            for a in BeautifulSoup(rh.text, "html.parser").find_all("a", href=True):
                h = urljoin("https://streamlister.com/", a["href"])
                if any(k in h.lower() for k in ("/basketball", "/soccer", "/tennis", "/motorsport", "/euroleague", "yahoo-sports")):
                    urls.add(h)
        else:
            print(f"⚠️ StreamLister home HTTP {rh.status_code}")
    except Exception as e:
        print(f"⚠️ Errore StreamLister home: {e}")

    for url in sorted(urls):
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=16, impersonate=True)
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
                        dt_it = datetime.strptime(f"{date_part} {mdt.group(2).upper()}", fmt).replace(tzinfo=ET_TZ).astimezone(ROME_TZ)
                        break
                    except Exception:
                        pass
                if not dt_it or not (MIN_DT <= dt_it <= MAX_DT):
                    continue
                ch_line, match_line = lines[i - 1], lines[i - 2]
                split_parts = re.split(r"\s+(?:—|-|\||•)\s+", ch_line, maxsplit=1)
                if len(split_parts) != 2:
                    continue
                ch_str, league_str = split_parts[0].strip(), split_parts[1].strip()
                matched_fast = [(cn, cl, ct) for cn, cl, ct, pat in valid_fast_specs if re.search(pat, ch_str, re.I) and not is_channel_blocked(cn, "USA")]
                if not matched_fast:
                    continue
                ev_raw = re.sub(r"\s+(?:at|vs\.?)\s+", " - ", match_line, flags=re.I)
                sport_txt = f"{league_str} {ev_raw}".strip()
                sport = classifica_sport(sport_txt, sport_txt, True, paese="USA")
                if not sport or sport == "Match Sconosciuto":
                    continue
                comp, ev_clean = arricchisci_epg(ev_raw, league_str, "", league_str, sport, "USA", dt=dt_it)
                for cn, cl, ct in matched_fast:
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "USA", "canale": cn, "link": cl,
                            "tipo": ct, "_live": True, "_raw": sport_txt,
                        })
        except Exception:
            pass

    for y_ev in _scarica_yahoo_euroleague_articles(real_fixtures):
        k = (y_ev["data"], y_ev["ora"], y_ev["canale"], y_ev["evento"].lower())
        if k not in seen:
            seen.add(k)
            risultati.append(y_ev)

    print(f"✅ StreamLister + Yahoo FAST USA: {len(risultati)} eventi")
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
        ("Telemundo Deportes Ahora", "USA", "deportes", "https://www.youtube.com/@deportes", True, ""),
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
        ("N Sports (YouTube)", "Brasile YouTube", "NSports", "https://www.youtube.com/@NSports", True, ""),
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
            r = http_get(f"https://www.youtube.com/@{handle}/streams?hl=en&ucbcb=1", headers=YT_HEADERS, timeout=16, impersonate=True)
            if r.status_code != 200:
                return out
            yt_data = None
            for sc in BeautifulSoup(r.text, "html.parser").find_all("script"):
                st = sc.string or sc.get_text() or ""
                idx = st.find("var ytInitialData =")
                if idx != -1:
                    brace = st.find("{", idx)
                    if brace != -1:
                        yt_data, _ = json.JSONDecoder().raw_decode(st, brace)
                        break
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
                        st_style = ((ov.get("thumbnailOverlayTimeStatusRenderer") or {}).get("style") or "").upper()
                        if st_style == "LIVE":
                            is_live = True
                        elif st_style == "UPCOMING":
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
                        start_ts = m_ts.group(1)
                        is_up = True
                    elif "upcoming" in dump_low or "scheduled for" in dump_low or "premiere" in dump_low:
                        is_up = True

                if not title or not (is_live or is_up) or is_members:
                    continue
                low_t = title.lower()
                if re.search(r"\b(?:24/7|en\s+vivo\s+todo|ao\s+vivo\s+24|r[áa]dio|podcast|cortes|react|coletiva|highlights|melhores\s+momentos|telefe\s+noticias|gran\s+hermano|masterchef|telediario|noticiero|sportyshow|beat\s+the\s+clock|sporty\s+football\s+daily)\b", low_t):
                    continue

                dt_it = None
                if start_ts:
                    try:
                        dt_it = datetime.fromtimestamp(int(start_ts), tz=timezone.utc).astimezone(ROME_TZ)
                    except Exception:
                        dt_it = None
                if not dt_it:
                    dt_it = _parse_yt_start_time(acc_lbl) or (NOW if is_live else None)
                if not dt_it or not (MIN_DT <= dt_it <= MAX_DT):
                    continue

                if handle == "FIBA":
                    is_it_youth = bool(re.search(r"\b(?:italy|italia|ita)\b", low_t)) and bool(re.search(r"\b(?:u-?1[4-9]|u-?2[0-3]|under\s*(?:1[4-9]|2[0-3])|youth)\b", low_t))
                    if not is_it_youth or not estrai_match_da_testo(title):
                        continue
                    ev_clean = traduci_evento_it(estrai_match_da_testo(title) or title)
                    comp = "Europei Giovanili" if re.search(r"euro", low_t) else ("Mondiali Giovanili" if re.search(r"world", low_t) else "Nazionali Giovanili")
                    out.append({
                        "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                        "sport": "Basket & NBA", "competizione": comp, "evento": ev_clean,
                        "paese": paese, "canale": ch_name, "link": f"https://www.youtube.com/watch?v={vid}" if vid else ch_url,
                        "tipo": "free", "_live": True, "_raw": title,
                    })
                    continue

                if handle == "itatiaiaesporte" and (not re.search(r"(\bx\b|vs\.?|\s-\s)", low_t) or not re.search(r"com\s+imagens", low_t)):
                    continue
                if handle == "OnTimeSports" and not re.search(r"(\bx\b|vs\.?|\s[-–—]\s)", low_t):
                    continue
                if handle in ("telefe", "TVPublicaArgentina", "golcaracol", "DeportesRCN", "sportytvafrica", "CAFTV", "OFCfootball", "RCTISports") and not estrai_match_da_testo(title):
                    continue
                if handle in ("legavolleyfemminile", "BasketballCL", "nbabrasil", "PowerVolleyball") and not (estrai_match_da_testo(title) or re.search(r"(\bx\b|\bvs\.?\b|\s+[-–—]\s+)", low_t)):
                    continue

                clean_yt_tit = re.sub(r"\|\s*(?:cnn\s*esportes|caz[ée]\s*tv|ge\s*tv|canal\s*goat|tnt\s*sports.*|xsports.*|sportynet.*)\s*$", "", title, flags=re.I).strip()
                clean_yt_tit = re.sub(r"\b(?:com\s+imagens(?:\s+e\s+narra[çc][ãa]o[^|]*)?|e\s+narra[çc][ãa]o\s+em\s+portugu[êe]s)\b.*$", "", clean_yt_tit, flags=re.I).strip()
                clean_yt_tit = re.sub(r"\s+[-–—]\s*\d{1,2}/\d{1,2}(?:/202\d)?\s*$", "", clean_yt_tit).strip()
                sport_txt = f"{default_sport} {clean_yt_tit}".strip()
                if handle == "CayoTV" and re.search(r"\bnfl\b", low_t):
                    sport_txt = f"Football Americano {clean_yt_tit}"
                sport = classifica_sport(sport_txt, sport_txt, sport_only, paese=paese, canale=ch_name)
                if not sport:
                    continue
                if sport == "Match Sconosciuto" and not extract_team_pair_py(clean_yt_tit):
                    continue
                comp, ev_clean = arricchisci_epg(clean_yt_tit, "", "", "", sport, paese, dt=dt_it)
                out.append({
                    "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                    "sport": sport, "competizione": comp, "evento": ev_clean,
                    "paese": paese, "canale": ch_name, "link": f"https://www.youtube.com/watch?v={vid}" if vid else ch_url,
                    "tipo": "free", "_live": True, "_raw": title,
                })
        except Exception:
            pass
        return out

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    futs = {ex.submit(fetch_yt, item): item[2] for item in yt_channels}
    done, not_done = concurrent.futures.wait(futs, timeout=45)
    for fut in done:
        try:
            risultati.extend(fut.result())
        except Exception:
            pass
    if not_done:
        print(f"⚠️ Timeout YouTube ({len(not_done)}): {', '.join(futs[f] for f in not_done)}")
    ex.shutdown(wait=False, cancel_futures=True)
    print(f"✅ YouTube Streams: {len(risultati)} eventi")
    return risultati


BR_TV_SPECS = [
    ("TV Globo", "Brasile", "https://globoplay.globo.com/", "free", r"\b(?:tv\s+)?globo\b(?!\s*play)"),
    ("SBT", "Brasile", "https://www.sbt.com.br/ao-vivo", "free", r"\bsbt\b(?!\s*sports)"),
    ("Record", "Brasile", "https://www.playplus.com/", "free", r"\brecord\b"),
    ("Band", "Brasile", "https://www.band.uol.com.br/ao-vivo", "free", r"\bband\b(?!\s*sports)"),
    ("Xsports", "Brasile", "https://www.xsports.com.br/", "free", r"\b(?:x\s*sports|xsports)\b"),
    ("TV Brasil", "Brasile", "https://play.ebc.com.br/", "free", r"\btv\s*brasil\b"),
]

BR_INLINE_CH_SPLIT_RE = re.compile(
    r"\s+(?=(?:onde\s+assistir\b|transmiss[ãa]o\b|youtube\b|caz[ée]\s*tv\b|ge\s*tv\b|canal\s*goat\b|xsports\b|x\s*sports\b|"
    r"sportynet\b|n\s*sports\b|tnt\s*sports\b|espn\b|tv\s*globo\b|globo\b|sbt\b|record\b|band\b|tv\s*brasil\b|"
    r"disney\+|sportv\b|premiere\b|onefootball\b|paramount\+|hbo\s*max\b))",
    re.I,
)


def risolvi_canali_br(testo, comp_hint="", sport_hint=""):
    t = (testo or "").lower()
    t_clean = re.sub(r"[^,/|]*\b(?:metr[óo]poles|fpef|bandsports|band\s+sports|premiere|onefootball|ppv|claro\s*sports)\b[^,/|]*", "", t) if re.search(CANALI_BR_ESCLUSI_REGEX, t) else t
    trovati, visti = [], set()
    for nome, link, pats in CANALI_BR_INFO:
        if any(re.search(p, t_clean) for p in pats) and nome not in visti and not is_channel_blocked(nome, "Brasile YouTube"):
            visti.add(nome)
            trovati.append((nome, link))
    for m in re.finditer(r"youtube\s*\(([^)]+)\)", testo or "", re.I):
        ex = m.group(1).strip()
        if ex and not re.search(CANALI_BR_ESCLUSI_REGEX, ex.lower()):
            mapped = next((nm for nm, _, ps in CANALI_BR_INFO if any(re.search(p, ex.lower()) for p in ps)), f"{ex} (YouTube)")
            if mapped not in visti and not is_channel_blocked(mapped, "Brasile YouTube"):
                lnk = next((lk for nm, lk, _ in CANALI_BR_INFO if nm == mapped), f"https://www.youtube.com/results?search_query={quote_plus(ex)}")
                visti.add(mapped)
                trovati.append((mapped, lnk))
    if not trovati and sport_hint == "Calcio" and re.search(r"\byoutube\b", t_clean) and re.search(r"\bchampions\s+league\b", (comp_hint or "").lower()):
        visti.add("TNT Sports (YouTube)")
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
    m = re.search(r"\((\d{1,2})(?:/\d{1,2})?\)", title_text or "")
    if m:
        g = int(m.group(1))
        for d in (0, 1, -1):
            c = pub_dt + timedelta(days=d)
            if c.day == g:
                return c
    return pub_dt


def normalizza_sez_br(sez):
    s = (sez or "").lower()
    for pat, lbl in (
        ("copa da it", "Coppa Italia"), ("copa do rei", "Coppa del Re"), ("copa da alemanha", "Coppa di Germania"),
        ("copa da fran", "Coppa di Francia"), ("copa do brasil", "Coppa del Brasile"),
        ("alem", "Bundesliga"), ("espanh", "LaLiga"), ("laliga", "LaLiga"), ("italian", "Serie A"),
        ("franc", "Ligue 1"), ("ingl", "Premier League"), ("portug", "Liga Portugal"), ("holand", "Eredivisie"),
        ("euroliga", "Eurolega"), ("champions", "Champions League"),
    ):
        if pat in s:
            return lbl
    if "vôlei" in s or "volei" in s:
        return "Pallavolo"
    if "basquete" in s:
        return "Basket"
    if "nhl" in s or "hóquei" in s or "hoquei" in s or "hockey" in s:
        return "NHL"
    if "mlb" in s or "beisebol" in s or "baseball" in s:
        return "MLB"
    return sez


def estrai_br_html(html_txt, base_dt):
    ris, sez = [], ""
    sez_keywords = (
        "futebol", "campeonato", "eliminat", "copa ", "taça", "liga ", "euroliga", "champions", "vôlei", "volei",
        "basquete", "nba", "nbb", "tênis", "tenis", "automobilismo", "fórmula 1", "formula 1", "motogp", "nfl",
        "nhl", "hóquei", "hoquei", "hockey", "mlb", "beisebol", "baseball", "handebol", "rugby", "natação",
        "natacao", "atletismo", "brasileirão", "laliga", "bundesliga", "premier league", "ligue 1", "mundial",
    )
    sp = BeautifulSoup(html_txt or "", "html.parser")
    raw_lines = []
    for tr in sp.find_all("tr"):
        cols = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip() for c in tr.find_all(["td", "th"])]
        cols = [c for c in cols if c]
        if len(cols) >= 3 and re.match(r"^\d{1,2}[h:]\d{2}$", cols[0], re.I):
            raw_lines.append(" – ".join(cols))
    for rl in sp.get_text("\n").splitlines():
        raw_lines.append(rl)

    seen_br = set()
    for rl in raw_lines:
        line = re.sub(r"\s+", " ", rl).strip()
        if not line:
            continue
        if len(line) < 65 and not re.search(r"\d{1,2}[h:]\d{2}\s*[–—\-|.]", line):
            if any(k in line.lower() for k in sez_keywords):
                sez = normalizza_sez_br(line)
            elif len(line.split()) <= 4 and re.match(r"^[A-ZÀ-ÖØ-Þ0-9\s/().&-]+$", line):
                sez = ""
            continue
        m_url = re.search(r"https?://(?:www\.)?(?:youtube\.com/watch\?v=[\w-]+|youtu\.be/[\w-]+)", line)
        direct_yt = m_url.group(0) if m_url else ""
        clean_ln = re.sub(r"https?://\S+", "", line).strip()

        m = re.search(r"(\d{1,2})[h:](\d{2})?\s*[–—\-|.]\s*(.+?)\s+[–—\-|]\s+(.+)$", clean_ln)
        if m:
            hh_s, mm_s, corpo, ch_part = m.group(1), m.group(2), m.group(3).strip(), m.group(4).strip()
        else:
            m2 = re.search(r"(\d{1,2})[h:](\d{2})?\s*[–—\-|.]\s*(.+)$", clean_ln)
            if not m2:
                continue
            hh_s, mm_s, rest = m2.group(1), m2.group(2), m2.group(3).strip()
            parts_inline = BR_INLINE_CH_SPLIT_RE.split(rest, maxsplit=1)
            if len(parts_inline) != 2:
                continue
            corpo, ch_part = parts_inline[0].strip(" .,-–—"), parts_inline[1].strip()

        has_colon = ":" in corpo
        comp, ev = ([x.strip() for x in corpo.split(":", 1)] if has_colon else (sez or "Sport Brasile", corpo))
        mp = re.search(r"\(([^)]+)\)\s*$", ev)
        if mp and "youtube" not in mp.group(1).lower():
            if not comp or comp in ("Sport Brasile", "Bundesliga", "LaLiga", "Serie A", "Ligue 1", "Premier League", "Pallavolo", "Basket"):
                comp = mp.group(1).strip()
            ev = re.sub(r"\s*\([^)]+\)\s*$", "", ev).strip()
        sport_src = f"{sez} {comp} {ev}".strip() if sez and sez.lower() not in f"{comp} {ev}".lower() else f"{comp} {ev}".strip()
        sport = classifica_sport(sport_src, sport_src, True, paese="Brasile YouTube")
        if not sport or sport == "Match Sconosciuto":
            continue

        yt_chans = risolvi_canali_br(ch_part, comp_hint=f"{sez} {corpo}", sport_hint=sport)
        tv_chans = [(cn, cp, cl, ct) for cn, cp, cl, ct, pat in BR_TV_SPECS if re.search(pat, ch_part.lower()) and not is_channel_blocked(cn, cp)]
        if not yt_chans and not tv_chans:
            continue

        try:
            dt_it = datetime(base_dt.year, base_dt.month, base_dt.day, int(hh_s), int(mm_s or "0"), tzinfo=BR_TZ).astimezone(ROME_TZ)
        except Exception:
            continue
        if not (MIN_DT <= dt_it <= MAX_DT):
            continue
        comp_it, ev_it = traduci_testo_it(comp), traduci_evento_it(ev)
        comp_it, ev_it = arricchisci_epg(ev_it, comp_it, sport_src, comp_it, sport, "Brasile YouTube", dt=dt_it)
        for nc, lyt in yt_chans:
            k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), nc, ev_it.lower())
            if k not in seen_br:
                seen_br.add(k)
                ris.append({
                    "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                    "sport": sport, "competizione": comp_it, "evento": ev_it,
                    "paese": "Brasile YouTube", "canale": nc, "link": direct_yt or lyt,
                    "tipo": "free", "_live": True, "_raw": sport_src,
                })
        for cn, cp, cl, ct in tv_chans:
            k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_it.lower())
            if k not in seen_br:
                seen_br.add(k)
                ris.append({
                    "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                    "sport": sport, "competizione": comp_it, "evento": ev_it,
                    "paese": cp, "canale": cn, "link": cl,
                    "tipo": ct, "_live": True, "_raw": sport_src,
                })
    return ris

def scarica_xsports_br():
    risultati, seen = [], set()
    now_br = NOW.astimezone(BR_TZ)
    print("🇧🇷 Controllo Xsports Brasil (Programação Completa)...")
    try:
        r = http_get("https://www.xsports.com.br/", timeout=18, impersonate=True)
        if r.status_code == 200:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_br.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                md = re.search(r"\b(\d{2})/(\d{2})\b", ln)
                if md and len(ln) < 35:
                    g, m_num = int(md.group(1)), int(md.group(2))
                    yr = now_br.year + (1 if now_br.month == 12 and m_num == 1 else 0)
                    try:
                        cur_date = datetime(yr, m_num, g).date()
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{1,2})[h:](\d{2})(?:\s*[-–—]\s*\d{1,2}[h:]\d{2})?$", low)
                if not mt or i + 1 >= len(lines):
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                blk_parts = []
                for off in range(1, 5):
                    if i + off >= len(lines):
                        break
                    nxt = lines[i + off]
                    if re.match(r"^\d{1,2}[h:]\d{2}\b", nxt, re.I) or re.match(r"^\d{2}/\d{2}$", nxt):
                        break
                    blk_parts.append(nxt)
                blk = " ".join(blk_parts).strip()
                blk_low = blk.lower()
                if ("ao vivo" not in blk_low and "live" not in blk_low) or re.search(REPLAY_REGEX, blk_low):
                    continue
                blk_clean = re.sub(r"\b(?:ao\s+vivo|live|youtube)\b", " ", blk, flags=re.I)
                blk_clean = re.sub(r"\s+", " ", blk_clean).strip(" -–—:|•")
                sport = classifica_sport(blk_clean, blk_clean, True, paese="Brasile YouTube", canale="Xsports")
                if not sport or (sport == "Match Sconosciuto" and not extract_team_pair_py(blk_clean)):
                    continue
                try:
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=BR_TZ).astimezone(ROME_TZ)
                except Exception:
                    continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(blk_clean, "", "", "", sport, "Brasile", dt=dt_it)
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Brasile", "canale": "Xsports", "link": "https://www.xsports.com.br/",
                            "tipo": "free", "_live": True, "_raw": blk_clean,
                        })
                        if re.search(r"\b(?:champions\s+league|liga\s+dos\s+campe[õo]es|v[ôo]lei|pallavolo|mundial\s+de\s+clubes|club\s+world|mondiale\s+per\s+club|eurolega|euroleague)\b", f"{comp} {blk_clean}".lower()):
                            risultati.append({
                                "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                                "sport": sport, "competizione": comp, "evento": ev_clean,
                                "paese": "Brasile YouTube", "canale": "Xsports (YouTube)", "link": "https://www.youtube.com/@xsports.brasil",
                                "tipo": "free", "_live": True, "_raw": blk_clean,
                            })
        else:
            print(f"⚠️ Xsports BR HTTP {r.status_code}")
    except Exception as e:
        print(f"⚠️ Errore Xsports BR: {e}")
    print(f"✅ Xsports Brasil: {len(risultati)} eventi")
    return risultati


def scarica_portal_midia_esporte_br():
    risultati, art_urls, seen_u, now_br = [], [], set(), NOW.astimezone(BR_TZ)
    print("🇧🇷 Controllo Portal Mídia Esporte...")
    for page_url in ("https://www.portalmidiaesporte.com/search/label/Agenda%20do%20YouTube", "https://www.portalmidiaesporte.com/"):
        try:
            r = http_get(page_url, timeout=20, impersonate=True)
            if r.status_code != 200:
                print(f"⚠️ PortalMidia {page_url} HTTP {r.status_code}")
                continue
            for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
                h = urljoin(page_url, a["href"])
                if h not in seen_u and "portalmidiaesporte.com/202" in h.lower() and any(k in h.lower() for k in ("agenda", "lives", "youtube", "onde-assistir", "jogos")):
                    seen_u.add(h)
                    art_urls.append(h)
        except Exception as e:
            print(f"⚠️ Errore PortalMidia {page_url}: {e}")
    for u in art_urls[:6]:
        try:
            rp = http_get(u, timeout=18, impersonate=True)
            if rp.status_code != 200:
                continue
            sp = BeautifulSoup(rp.text, "html.parser")
            h1 = sp.find("h1") or sp.find("h3", class_="post-title")
            tit = h1.get_text(" ", strip=True) if h1 else u
            if not re.search(r"(\d{1,2}\s+de\s+[a-zç]+|\d{1,2}/\d{1,2}|\(\d{1,2}(?:/\d{1,2})?\)|hoje|agenda)", tit.lower()):
                continue
            pub_t, pub_dt = sp.find("time") or sp.find(class_=re.compile(r"published|date-header")), now_br
            if pub_t:
                dt_attr = pub_t.get("datetime") or pub_t.get("title") or ""
                if re.match(r"^202\d-\d{2}-\d{2}", dt_attr):
                    try:
                        pub_dt = datetime.fromisoformat(dt_attr[:19]).replace(tzinfo=BR_TZ)
                    except Exception:
                        pass
            target_dt = risolvi_data_post_br(pub_dt, tit, u)
            if target_dt.date() >= now_br.date() - timedelta(days=1):
                risultati.extend(estrai_br_html(str(sp.find(class_=re.compile(r"post-body|entry-content")) or sp), target_dt))
        except Exception:
            pass
    print(f"✅ Portal Mídia Esporte: {len(risultati)} eventi")
    return risultati


def scarica_auvaromaia_br():
    ris = []
    try:
        r = http_get("https://auvaromaia.com/wp-json/wp/v2/posts?search=Agenda+esportiva&orderby=date&order=desc&per_page=7", timeout=22)
        if r.status_code == 200 and r.text.strip().startswith("["):
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text()
                if "agenda esportiva" in tit.lower():
                    target_dt = risolvi_data_post_br(datetime.fromisoformat(p["date"][:19]).replace(tzinfo=BR_TZ), tit)
                    if target_dt.date() >= NOW.astimezone(BR_TZ).date() - timedelta(days=1):
                        ris.extend(estrai_br_html(p.get("content", {}).get("rendered", ""), target_dt))
    except Exception:
        pass
    if not ris:
        try:
            r = http_get("https://auvaromaia.com/feed/", timeout=22)
            if r.status_code == 200:
                ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
                for it in ET.fromstring(r.content).findall("./channel/item"):
                    tit = it.findtext("title") or ""
                    if "agenda esportiva" in tit.lower():
                        try:
                            pdt = parsedate_to_datetime(it.findtext("pubDate") or "").astimezone(BR_TZ)
                        except Exception:
                            pdt = NOW.astimezone(BR_TZ)
                        target_dt = risolvi_data_post_br(pdt, tit)
                        if target_dt.date() >= NOW.astimezone(BR_TZ).date() - timedelta(days=1):
                            ris.extend(estrai_br_html(it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or "", target_dt))
        except Exception as e:
            print(f"⚠️ Errore AuvaroMaia: {e}")
    print(f"✅ AuvaroMaia: {len(ris)} eventi")
    return ris


def scarica_gfesporte_br():
    ris, now_br = [], NOW.astimezone(BR_TZ)
    try:
        r = http_get("https://www.gfesporte.com.br/feed/", timeout=22, impersonate=True)
        if r.status_code == 200:
            try:
                ns = {"c": "http://purl.org/rss/1.0/modules/content/"}
                for it in ET.fromstring(r.content).findall("./channel/item"):
                    tit = it.findtext("title") or ""
                    if any(k in tit.lower() for k in ("agenda", "programação", "programacao", "jogos")):
                        try:
                            pdt = parsedate_to_datetime(it.findtext("pubDate") or "").astimezone(BR_TZ)
                        except Exception:
                            pdt = now_br
                        target_dt = risolvi_data_post_br(pdt, tit)
                        if target_dt.date() >= now_br.date() - timedelta(days=1):
                            ris.extend(estrai_br_html(it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or "", target_dt))
            except ET.ParseError:
                sp_rss = BeautifulSoup(r.text, "html.parser")
                for it in sp_rss.find_all("item")[:8]:
                    tit = (it.find("title").get_text(" ", strip=True) if it.find("title") else "")
                    if any(k in tit.lower() for k in ("agenda", "programação", "programacao", "jogos")):
                        pdt = now_br
                        if it.find("pubdate"):
                            try:
                                pdt = parsedate_to_datetime(it.find("pubdate").get_text(strip=True)).astimezone(BR_TZ)
                            except Exception:
                                pass
                        target_dt = risolvi_data_post_br(pdt, tit)
                        body_el = it.find("content:encoded") or it.find("description")
                        if body_el and target_dt.date() >= now_br.date() - timedelta(days=1):
                            ris.extend(estrai_br_html(body_el.get_text(), target_dt))
    except Exception as e:
        print(f"⚠️ Errore GFEsporte RSS: {e}")
    if not ris:
        try:
            r = http_get("https://www.gfesporte.com.br/", timeout=22, impersonate=True)
            if r.status_code == 200:
                links, visti = [], set()
                for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
                    href, txt = urljoin("https://www.gfesporte.com.br/", a["href"]), a.get_text(" ", strip=True)
                    if ("programacao-esportiva" in href.lower() or "agenda esportiva" in txt.lower() or "programação esportiva" in txt.lower() or "jogos de hoje" in txt.lower()) and href not in visti:
                        visti.add(href)
                        links.append((href, txt))
                for u, txt in links[:6]:
                    rp = http_get(u, timeout=20, impersonate=True)
                    if rp.status_code == 200:
                        sp_gf = BeautifulSoup(rp.text, "html.parser")
                        h1 = sp_gf.find("h1")
                        tit_gf = h1.get_text(" ", strip=True) if h1 else txt
                        target_dt = risolvi_data_post_br(now_br, tit_gf)
                        if target_dt.date() >= now_br.date() - timedelta(days=1):
                            ris.extend(estrai_br_html(rp.text, target_dt))
        except Exception as e:
            print(f"⚠️ Errore GFEsporte HTML: {e}")
    print(f"✅ GFEsporte: {len(ris)} eventi")
    return ris


def scarica_mantosdofutebol_br():
    ris, now_br = [], NOW.astimezone(BR_TZ)
    try:
        r = http_get("https://mantosdofutebol.com.br/wp-json/wp/v2/posts?search=Futebol+Hoje+na+TV&orderby=date&order=desc&per_page=5", timeout=18, impersonate=True)
        if r.status_code == 200 and r.text.strip().startswith("["):
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text(" ", strip=True)
                if any(k in tit.lower() for k in ("futebol hoje", "jogos ao vivo", "onde assistir")):
                    try:
                        pdt = datetime.fromisoformat(p["date"][:19]).replace(tzinfo=BR_TZ)
                    except Exception:
                        pdt = now_br
                    target_dt = risolvi_data_post_br(pdt, tit)
                    if target_dt.date() >= now_br.date() - timedelta(days=1):
                        ris.extend(estrai_br_html(p.get("content", {}).get("rendered", ""), target_dt))
        elif r.status_code != 200:
            print(f"⚠️ MantosDoFutebol HTTP {r.status_code}")
    except Exception as e:
        print(f"⚠️ Errore MantosDoFutebol: {e}")
    print(f"✅ Mantos do Futebol BR: {len(ris)} eventi")
    return ris


def scarica_futnatv_br():
    ris, now_br = [], NOW.astimezone(BR_TZ)
    try:
        r = http_get("https://futnatv.net/", timeout=15, impersonate=True)
        if r.status_code == 200 and "just a moment" not in r.text.lower():
            ris.extend(estrai_br_html(r.text, now_br))
        elif r.status_code != 200:
            print(f"⚠️ FutnaTV BR HTTP {r.status_code}")
    except Exception as e:
        print(f"⚠️ Errore FutnaTV BR: {e}")
    print(f"✅ FutnaTV BR: {len(ris)} eventi")
    return ris


def scarica_futebolnatv_br():
    ris, seen = [], set()
    now_br = NOW.astimezone(BR_TZ)
    pages = [("https://www.futebolnatv.com.br/jogos-hoje/", now_br.date()), ("https://www.futebolnatv.com.br/jogos-amanha/", (now_br + timedelta(days=1)).date())]
    for url, d_br in pages:
        try:
            r = http_get(url, timeout=18, impersonate=True)
            if r.status_code != 200:
                print(f"⚠️ Futebol na TV {url} HTTP {r.status_code}")
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            for img in sp.find_all("img"):
                img.decompose()
            lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
            cur_comp = "Calcio"
            for i, ln in enumerate(lines):
                if re.search(r"^(?:campeonato|champions|europa|conference|liga|copa|brasileir|premier|laliga|bundesliga|ligue|eredivisie|serie\s*a|supercopa|ta[çc]a)", ln.lower()) and len(ln) < 70:
                    cur_comp = normalizza_sez_br(re.split(r"\s+[-–]\s+Rodada", ln, maxsplit=1, flags=re.I)[0].strip())
                    continue
                mt = re.match(r"^(\d{2}):(\d{2})$", ln)
                if not mt or i + 3 >= len(lines):
                    continue
                t1 = re.sub(r"^(.+?)\s+\1$", r"\1", lines[i + 1]).strip()
                if i + 4 < len(lines) and lines[i + 2].lower() in ("x", "vs", "vs.", "-"):
                    t2 = re.sub(r"^(.+?)\s+\1$", r"\1", lines[i + 3]).strip()
                    ch_line = lines[i + 4]
                else:
                    t2 = re.sub(r"^(.+?)\s+\1$", r"\1", lines[i + 2]).strip()
                    ch_line = lines[i + 3]
                if re.match(r"^\d{2}:\d{2}$", t2) or len(t1) < 2 or len(t2) < 2 or len(ch_line) < 2:
                    continue
                ev_raw = f"{t1} - {t2}"
                sport = classifica_sport(f"futebol {cur_comp} {ev_raw}", f"futebol {cur_comp} {ev_raw}", True, paese="Brasile YouTube")
                if sport != "Calcio":
                    continue
                yt_chans = risolvi_canali_br(ch_line, comp_hint=cur_comp, sport_hint="Calcio")
                tv_chans = [(cn, cp, cl, ct) for cn, cp, cl, ct, pat in BR_TV_SPECS if re.search(pat, ch_line.lower()) and not is_channel_blocked(cn, cp)]
                if not yt_chans and not tv_chans:
                    continue
                try:
                    dt_it = datetime(d_br.year, d_br.month, d_br.day, int(mt.group(1)), int(mt.group(2)), tzinfo=BR_TZ).astimezone(ROME_TZ)
                except Exception:
                    continue
                if not (MIN_DT <= dt_it <= MAX_DT):
                    continue
                comp_it, ev_it = traduci_testo_it(cur_comp), traduci_evento_it(ev_raw)
                for nc, lyt in yt_chans:
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), nc, ev_it.lower())
                    if k not in seen:
                        seen.add(k)
                        ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp_it, "evento": ev_it, "paese": "Brasile YouTube", "canale": nc, "link": lyt, "tipo": "free", "_live": True, "_raw": f"{cur_comp} {ev_raw}"})
                for cn, cp, cl, ct in tv_chans:
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_it.lower())
                    if k not in seen:
                        seen.add(k)
                        ris.append({"data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"), "sport": "Calcio", "competizione": comp_it, "evento": ev_it, "paese": cp, "canale": cn, "link": cl, "tipo": ct, "_live": True, "_raw": f"{cur_comp} {ev_raw}"})
        except Exception as e:
            print(f"⚠️ Errore Futebol na TV {url}: {e}")
    print(f"✅ Futebol na TV BR: {len(ris)} eventi")
    return ris


def scarica_olimpiadatododia_br():
    ris, now_br = [], NOW.astimezone(BR_TZ)
    try:
        r = http_get("https://www.olimpiadatododia.com.br/wp-json/wp/v2/posts?search=Agenda+esportiva&orderby=date&order=desc&per_page=4", timeout=18)
        if r.status_code == 200 and r.text.strip().startswith("["):
            for p in r.json():
                tit = BeautifulSoup(p.get("title", {}).get("rendered", ""), "html.parser").get_text()
                if "agenda" in tit.lower():
                    target_dt = risolvi_data_post_br(datetime.fromisoformat(p["date"][:19]).replace(tzinfo=BR_TZ), tit)
                    if target_dt.date() >= now_br.date() - timedelta(days=1):
                        ris.extend(estrai_br_html(p.get("content", {}).get("rendered", ""), target_dt))
        elif r.status_code != 200:
            print(f"⚠️ Olimpíada Todo Dia HTTP {r.status_code}")
    except Exception as e:
        print(f"⚠️ Errore Olimpíada Todo Dia: {e}")
    print(f"✅ Olimpíada Todo Dia BR: {len(ris)} eventi")
    return ris


def scarica_sporekrani_tr():
    risultati, seen = [], set()
    print("🇹🇷 Controllo SporEkranı (Canali gratis Turchia)...")
    tr_ch_specs = [
        ("TRT 1", "https://www.trtizle.com/canli/tv/trt-1", "free", False, r"\btrt\s*1\b|trt1"),
        ("TRT Spor Yıldız", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor-yildiz", "free", True, r"trt\s*spor\s*y"),
        ("TRT Spor", "https://www.trtspor.com.tr/canli-yayin-izle/trt-spor", "free", True, r"trt\s*spor(?!\s*y)"),
        ("HT Spor", "https://www.htspor.com/", "free", True, r"ht\s*spor"),
        ("A Spor", "https://www.aspor.com.tr/webtv/canli-yayin", "free", True, r"\ba\s*spor\b"),
        ("TV8,5", "https://www.tv8bucuk.com/", "free", False, r"tv8[,.]5"),
        ("TV8 TR", "https://www.tv8.com.tr/canli-yayin", "free", False, r"\btv8\b(?![,.]5)"),
        ("ATV", "https://www.atv.com.tr/canli-yayin", "free", False, r"\batv\b"),
    ]
    now_tr = NOW.astimezone(TR_TZ)
    mesi_tr = {"ocak": 1, "şubat": 2, "subat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "mayis": 5, "haziran": 6, "temmuz": 7, "ağustos": 8, "agustos": 8, "eylül": 9, "eylul": 9, "ekim": 10, "kasım": 11, "kasim": 11, "aralık": 12, "aralik": 12}

    try:
        r = http_get("https://www.sporekrani.com/", timeout=18, impersonate=True)
        if r.status_code == 200:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_tr.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                if low in ("bugün", "bugun"):
                    cur_date = now_tr.date()
                    continue
                if low in ("yarın", "yarin"):
                    cur_date = (now_tr + timedelta(days=1)).date()
                    continue
                md = re.search(r"\b(\d{1,2})\s+(ocak|[şs]ubat|mart|nisan|may[ıi]s|haziran|temmuz|a[ğg]ustos|eyl[üu]l|ekim|kas[ıi]m|aral[ıi]k)\b", low)
                if md and len(ln) < 35:
                    m_num = mesi_tr[md.group(2)]
                    yr = now_tr.year + (1 if now_tr.month == 12 and m_num == 1 else 0)
                    try:
                        cur_date = datetime(yr, m_num, int(md.group(1))).date()
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{1,2})[:.](\d{2})$", ln)
                if not mt or i + 2 >= len(lines):
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                blk_parts = []
                for off in range(1, 6):
                    if i + off >= len(lines):
                        break
                    nxt = lines[i + off]
                    if re.match(r"^\d{1,2}[:.]\d{2}$", nxt):
                        break
                    blk_parts.append(nxt)
                blk = " ".join(blk_parts)
                blk_low = blk.lower()
                if re.search(r"\b(?:programlar|binicilik|basketbol\s+s[üu]per\s+ligi|sultanlar\s+ligi|efeler\s+ligi|trendyol\s+1\.?\s*lig|kad[ıi]nlar\s+futbol)\b", blk_low):
                    continue
                matched_tr = [(cn, cl, ct, so) for cn, cl, ct, so, pat in tr_ch_specs if re.search(pat, blk_low) and not is_channel_blocked(cn, "Turchia")]
                if not matched_tr:
                    continue
                ev_line = blk_parts[0]
                comp_hint = blk_parts[1] if len(blk_parts) > 1 else ""
                full_t = f"{ev_line} {comp_hint}".strip()
                if "cev" in comp_hint.lower() or "voleybol" in comp_hint.lower():
                    full_t = f"Pallavolo {full_t}"
                sport = classifica_sport(full_t, full_t, matched_tr[0][3], paese="Turchia", cats_text=comp_hint, canale=matched_tr[0][0])
                if not sport or sport == "Match Sconosciuto":
                    continue
                try:
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=TR_TZ).astimezone(ROME_TZ)
                except Exception:
                    continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(ev_line, comp_hint, full_t, comp_hint, sport, "Turchia", dt=dt_it)
                    for cn, cl, ct, _ in matched_tr:
                        k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_clean.lower())
                        if k not in seen:
                            seen.add(k)
                            risultati.append({
                                "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                                "sport": sport, "competizione": comp, "evento": ev_clean,
                                "paese": "Turchia", "canale": cn, "link": cl,
                                "tipo": ct, "_live": True, "_raw": full_t,
                            })
        else:
            print(f"⚠️ SporEkranı HTTP {r.status_code}")
    except Exception as e:
        print(f"⚠️ Errore SporEkrani TR: {e}")
    print(f"✅ SporEkranı TR Free: {len(risultati)} eventi")
    return risultati


def scarica_sudafrica_free():
    risultati, seen = [], set()
    print("🇿🇦 Controllo SABC Sport & Openview/SportyTV (Sudafrica)...")
    mesi_en = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}
    now_za = NOW.astimezone(ZA_TZ)
    za_chans = [
        ("SportyTV", "https://www.openview.co.za/", True, r"sporty\s*tv"),
        ("SABC Sport", "https://www.sabcplus.com/", True, r"sabc\s*sport"),
        ("SABC 1", "https://www.sabcplus.com/", False, r"sabc\s*1"),
        ("SABC 2", "https://www.sabcplus.com/", False, r"sabc\s*2"),
        ("SABC 3", "https://www.sabcplus.com/", False, r"sabc\s*3|\bs3\b"),
        ("e.tv", "https://www.etv.co.za/", False, r"\be\.tv\b"),
    ]
    for url in ("https://www.sabcsport.com/tv-schedule", "https://www.openview.co.za/tv-guide"):
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=16, impersonate=True)
            if r.status_code != 200:
                print(f"⚠️ Sudafrica {url} HTTP {r.status_code}")
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date = now_za.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                md = re.search(r"\b(\d{1,2})\s+(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)\b", low)
                if md and len(ln) < 35:
                    m_num = mesi_en[md.group(2)]
                    yr = now_za.year + (1 if now_za.month == 12 and m_num == 1 else 0)
                    try:
                        cur_date = datetime(yr, m_num, int(md.group(1))).date()
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})(?:\s*[-–—]\s*\d{1,2}:\d{2})?(?:\s*(.*))?$", ln)
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                blk_parts = [mt.group(3).strip()] if mt.group(3) else []
                for off in range(1, 5):
                    if i + off >= len(lines):
                        break
                    nxt = lines[i + off]
                    if re.match(r"^\d{1,2}:\d{2}\b", nxt) or len(nxt) > 120:
                        break
                    blk_parts.append(nxt)
                blk = " ".join(p for p in blk_parts if p).strip()
                blk_low = blk.lower()
                if re.search(REPLAY_REGEX, blk_low) or "retro" in blk_low or "lfctv" in blk_low or "gallop" in blk_low:
                    continue
                matched_ch = next(((cn, cl, so) for cn, cl, so, pat in za_chans if re.search(pat, blk_low)), None)
                if not matched_ch:
                    if "sabcsport.com" in url:
                        matched_ch = ("SABC Sport", "https://www.sabcplus.com/", True)
                    else:
                        continue
                cn, cl, so = matched_ch
                has_live = bool(re.search(LIVE_WORDS_REGEX, blk_low))
                if not has_live and not extract_team_pair_py(blk):
                    continue
                blk_clean = re.sub(r"\b(?:sabc\s*sport|sabc\s*[123]|sporty\s*tv|e\.tv|live)\b", " ", blk, flags=re.I)
                blk_clean = re.sub(r"\s+", " ", blk_clean).strip(" -–—:|•")
                sport = classifica_sport(blk_clean, blk_clean, so, paese="Sudafrica", canale=cn)
                if not sport or sport == "Match Sconosciuto":
                    continue
                try:
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ZA_TZ).astimezone(ROME_TZ)
                except Exception:
                    continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(blk_clean, "", "", "", sport, "Sudafrica", dt=dt_it)
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), cn, ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Sudafrica", "canale": cn, "link": cl,
                            "tipo": "free", "_live": has_live, "_raw": blk_clean,
                        })
        except Exception as e:
            print(f"⚠️ Errore Sudafrica {url}: {e}")
    print(f"✅ Sudafrica Free (SABC + SportyTV): {len(risultati)} eventi")
    return risultati


def _scarica_epg_pw_channel(channel_id, nome_canale, paese, link, tipo="free", sport_only=False):
    ris = []
    if is_channel_blocked(nome_canale, paese):
        return ris
    try:
        r = requests.get(f"https://epg.pw/api/epg.xml?channel_id={channel_id}&timezone=None", headers={"User-Agent": "Mozilla/5.0"}, timeout=25)
        if not r.ok or "<programme" not in r.text:
            return ris
        for elem in ET.fromstring(r.content).findall(".//programme"):
            s = (elem.attrib.get("start") or "").strip()
            if s and " " not in s:
                s = s[:14] + " +0000"
            try:
                dt = datetime.strptime(s, "%Y%m%d%H%M%S %z").astimezone(ROME_TZ)
            except Exception:
                dt = None
            if not dt or not (MIN_DT <= dt <= MAX_DT):
                continue
            title, sub_title, desc = (elem.findtext("title") or "").strip(), (elem.findtext("sub-title") or "").strip(), (elem.findtext("desc") or "").strip()
            cats = " ".join((c.text or "") for c in elem.findall("category"))
            if re.search(NON_SPORT_CATS_REGEX, f"{title} {sub_title} {cats} {desc[:200]}".lower()):
                continue
            has_live = bool(re.search(LIVE_WORDS_REGEX, f"{title} {sub_title} {desc[:250]}".lower()))
            sport = classifica_sport(f"{title} {sub_title}".strip(), f"{title} {sub_title} {cats} {desc}".strip(), sport_only, paese=paese, cats_text=cats, canale=nome_canale)
            if sport and title:
                comp, ev_clean = arricchisci_epg(title, sub_title, desc, cats, sport, paese, dt=dt)
                ris.append({
                    "data": dt.strftime("%Y-%m-%d"), "ora": dt.strftime("%H:%M"),
                    "sport": sport, "competizione": comp, "evento": ev_clean,
                    "paese": paese, "canale": nome_canale, "link": link,
                    "tipo": tipo, "_live": has_live, "_raw": f"{title} {sub_title} {desc}",
                })
    except Exception:
        pass
    return ris


def scarica_azerbaijan():
    risultati = []
    print("🇦🇿 Controllo CBC Sport & İctimai TV (Azerbaigian; Armenia rimossa)...")
    risultati.extend(_scarica_epg_pw_channel(571303, "İctimai TV", "Azerbaigian", "https://itv.az/live", "free", False) or _scarica_epg_pw_channel(6422, "İctimai TV", "Azerbaigian", "https://itv.az/live", "free", False))
    mesi_az = {"yanvar": 1, "fevral": 2, "mart": 3, "aprel": 4, "may": 5, "iyun": 6, "iyul": 7, "avqust": 8, "sentyabr": 9, "oktyabr": 10, "noyabr": 11, "dekabr": 12}
    try:
        r = http_get("https://cbcsport.az/teleproqram/", timeout=20)
        if r.status_code == 200:
            cur_date, prev_hh, rollover = NOW.astimezone(BAKU_TZ).date(), None, 0
            for raw in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines():
                ln = re.sub(r"\s+", " ", raw).strip()
                if not ln:
                    continue
                md = re.search(r"\b(\d{1,2})\s+(yanvar|fevral|mart|aprel|may|iyun|iyul|avqust|sentyabr|oktyabr|noyabr|dekabr)\b", ln.lower())
                if md and len(ln) < 40:
                    m_num = mesi_az[md.group(2)]
                    try:
                        cur_date = datetime(NOW.year + (1 if NOW.month == 12 and m_num == 1 else 0), m_num, int(md.group(1))).date()
                        prev_hh, rollover = None, 0
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{2}):(\d{2})\s+(.+)$", ln)
                if not mt:
                    continue
                hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                if prev_hh is not None and hh < prev_hh and hh < 7:
                    rollover += 1
                prev_hh = hh
                has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower()))
                sport = classifica_sport(tit, tit, True, paese="Azerbaigian", canale="CBC Sport")
                if sport:
                    d_real = cur_date + timedelta(days=rollover)
                    dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=BAKU_TZ).astimezone(ROME_TZ)
                    if MIN_DT <= dt_it <= MAX_DT:
                        comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Azerbaigian", dt=dt_it)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Azerbaigian", "canale": "CBC Sport", "link": "https://cbcsport.az/canli/",
                            "tipo": "free", "_live": has_live, "_raw": tit,
                        })
        else:
            print(f"⚠️ CBC Sport AZ HTTP {r.status_code}")
    except Exception as e:
        print(f"⚠️ Errore CBC Sport AZ: {e}")
    print(f"✅ Azerbaigian: {len(risultati)} eventi")
    return risultati


scarica_azerbaijan_e_armenia = scarica_azerbaijan


def scarica_idman_az():
    risultati, seen = [], set()
    now_az = NOW.astimezone(BAKU_TZ)
    try:
        r = http_get("https://idmantv.az/", timeout=15, impersonate=True)
        if r.status_code == 200:
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            cur_date, prev_hh, rollover = now_az.date(), None, 0
            for i, ln in enumerate(lines):
                mt = re.match(r"^(\d{2}):(\d{2})\s*(.*)$", ln)
                if not mt:
                    continue
                hh, mm, tit = int(mt.group(1)), int(mt.group(2)), mt.group(3).strip()
                if not tit and i + 1 < len(lines):
                    tit = lines[i + 1].strip()
                if len(tit) < 5:
                    continue
                if prev_hh is not None and hh < prev_hh and hh < 7:
                    rollover += 1
                prev_hh = hh
                has_live = bool(re.search(LIVE_WORDS_REGEX, tit.lower())) or "canli" in tit.lower()
                sport = classifica_sport(tit, tit, True, paese="Azerbaigian", canale="İdman TV")
                if not sport or sport == "Match Sconosciuto":
                    continue
                d_real = cur_date + timedelta(days=rollover)
                dt_it = datetime(d_real.year, d_real.month, d_real.day, hh, mm, tzinfo=BAKU_TZ).astimezone(ROME_TZ)
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "Azerbaigian", dt=dt_it)
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Azerbaigian", "canale": "İdman TV", "link": "https://idmantv.az/",
                            "tipo": "free", "_live": has_live, "_raw": tit,
                        })
        else:
            print(f"⚠️ İdman TV AZ HTTP {r.status_code}")
    except Exception as e:
        print(f"⚠️ Errore İdman TV AZ: {e}")
    print(f"✅ İdman TV AZ: {len(risultati)} eventi")
    return risultati


def scarica_qazsport_kz():
    risultati, seen = [], set()
    now_kz = NOW.astimezone(ALMATY_TZ)
    print("🇰🇿 Controllo Qazsport (Kazakistan free)...")
    for off in (0, 1, 2):
        d_kz = (now_kz + timedelta(days=off)).date()
        url = "https://qazsporttv.kz/ru/teleprogramma/" if off == 0 else f"https://qazsporttv.kz/ru/teleprogramma/{d_kz.strftime('%Y-%m-%d')}/"
        try:
            r = http_get(url, timeout=16, impersonate=True)
            if r.status_code != 200:
                print(f"⚠️ Qazsport {url} HTTP {r.status_code}")
                continue
            lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(r.text, "html.parser").get_text("\n").splitlines() if x.strip()]
            for i, ln in enumerate(lines):
                mt = re.match(r"^(\d{2}):(\d{2})(?:\s*(.*))?$", ln)
                if not mt:
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                blk_parts = [mt.group(3).strip()] if mt.group(3) else []
                for j in range(1, 4):
                    if i + j >= len(lines):
                        break
                    nxt = lines[i + j]
                    if re.match(r"^\d{2}:\d{2}\b", nxt) or len(nxt) > 140:
                        break
                    blk_parts.append(nxt)
                blk = " ".join(p for p in blk_parts if p).strip()
                blk_low = blk.lower()
                if not re.search(r"\b(?:live|прямой\s+эфир|тікелей\s+эфир)\b", blk_low):
                    continue
                blk_clean = re.sub(r"\b(?:live|прямой\s+эфир|тікелей\s+эфир)\b", " ", blk, flags=re.I)
                blk_clean = re.sub(r"\s+", " ", blk_clean).strip(" -–—:|•")
                if len(blk_clean) < 5:
                    continue
                sport = classifica_sport(blk_clean, blk_clean, True, paese="Kazakistan", canale="Qazsport")
                if not sport or sport == "Match Sconosciuto":
                    continue
                dt_it = datetime(d_kz.year, d_kz.month, d_kz.day, hh, mm, tzinfo=ALMATY_TZ).astimezone(ROME_TZ)
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(blk_clean, "", "", "", sport, "Kazakistan", dt=dt_it)
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Kazakistan", "canale": "Qazsport", "link": "https://qazsporttv.kz/ru/live",
                            "tipo": "free", "_live": True, "_raw": blk_clean,
                        })
        except Exception as e:
            print(f"⚠️ Errore Qazsport KZ {url}: {e}")
    print(f"✅ Qazsport KZ: {len(risultati)} eventi")
    return risultati


def scarica_cbc_sports_ca():
    risultati, seen = [], set()
    print("🇨🇦 Controllo CBC Sports Streaming Schedule (Canada free)...")
    mesi_en = {"jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12}
    now_et = NOW.astimezone(ET_TZ)
    try:
        r = http_get("https://www.cbc.ca/sports/streaming-schedule", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-CA,en;q=0.9"}, timeout=18, impersonate=True)
        if r.status_code == 200:
            sp = BeautifulSoup(r.text, "html.parser")
            lines = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()]
            cur_date = now_et.date()
            for i, ln in enumerate(lines):
                low = ln.lower()
                md = re.search(r"\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)\s+(\d{1,2})\b", low) or re.search(r"^(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|august|aug|september|sep|october|oct|november|nov|december|dec)\s+(\d{1,2})$", low)
                if md and len(ln) < 35:
                    m_num = mesi_en[md.group(1)]
                    yr = now_et.year + (1 if now_et.month == 12 and m_num == 1 else 0)
                    try:
                        cur_date = datetime(yr, m_num, int(md.group(2))).date()
                    except Exception:
                        pass
                    continue
                mt = re.match(r"^(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)?\s*(?:et|est|edt)?$", low)
                if not mt or i + 1 >= len(lines):
                    continue
                hh, mm = int(mt.group(1)), int(mt.group(2))
                if mt.group(3):
                    ampm = mt.group(3).replace(".", "")
                    if ampm == "pm" and hh != 12:
                        hh += 12
                    elif ampm == "am" and hh == 12:
                        hh = 0
                if not (0 <= hh <= 23 and 0 <= mm <= 59):
                    continue
                blk_parts = []
                for off in range(1, 4):
                    if i + off >= len(lines):
                        break
                    nxt = lines[i + off]
                    if re.match(r"^\d{1,2}:\d{2}\s*(?:a\.?m\.?|p\.?m\.?)?", nxt, re.I) or len(nxt) > 130:
                        break
                    blk_parts.append(nxt)
                tit = " ".join(blk_parts).strip()
                if len(tit) < 5 or re.search(REPLAY_REGEX, tit.lower()):
                    continue
                sport = classifica_sport(tit, tit, True, paese="Canada", canale="CBC Sports (Stream)")
                if not sport or sport == "Match Sconosciuto":
                    continue
                try:
                    dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm, tzinfo=ET_TZ).astimezone(ROME_TZ)
                except Exception:
                    continue
                if MIN_DT <= dt_it <= MAX_DT:
                    comp, ev_clean = arricchisci_epg(tit, "", tit, "", sport, "Canada", dt=dt_it)
                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), ev_clean.lower())
                    if k not in seen:
                        seen.add(k)
                        risultati.append({
                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                            "sport": sport, "competizione": comp, "evento": ev_clean,
                            "paese": "Canada", "canale": "CBC Sports (Stream)", "link": "https://www.cbc.ca/sports/streaming-schedule",
                            "tipo": "free", "_live": True, "_raw": tit,
                        })
    except Exception as e:
        print(f"⚠️ Errore CBC Sports CA: {e}")
    print(f"✅ CBC Sports CA (Stream): {len(risultati)} eventi")
    return risultati


def scarica_abema_e_dazn_jp(real_fixtures=None):
    risultati, seen = [], set()
    print("🇯🇵 Controllo ABEMA TV Free & DAZN Free Giappone (API + ABEMA Times + DAZN JP + RSS)...")
    all_fx = [fx for fx in (real_fixtures or []) if MIN_DT <= fx["dt"] <= MAX_DT and fx.get("comp") != "__EXCLUDED__"]
    by_pair_fx = {}
    for fx in all_fx:
        for pk in fx.get("keys_list", []):
            by_pair_fx.setdefault(pk, []).append(fx)

    jp_team_map = {
        "ラツィオ": "lazio", "ローマ": "roma", "インテル": "inter", "ミラン": "milan", "ユベントス": "juventus",
        "ナポリ": "napoli", "アタランタ": "atalanta", "フィオレンティーナ": "fiorentina", "ボローニャ": "bologna",
        "トリノ": "torino", "ウディネーゼ": "udinese", "パルマ": "parma", "レッチェ": "lecce", "ヴェローナ": "verona",
        "カリアリ": "cagliari", "コモ": "como", "ヴェネツィア": "venezia", "フロジノーネ": "frosinone", "サッスオーロ": "sassuolo",
        "ジェノア": "genoa", "エンポリ": "empoli", "モンツァ": "monza", "クレモネーゼ": "cremonese", "ピサ": "pisa",
        "バイエルン": "bayern", "ドルトムント": "dortmund", "レバークーゼン": "leverkusen", "ライプツィヒ": "leipzig",
        "シュトゥットガルト": "stuttgart", "フランクフルト": "eintrachtfrankfurt", "ボルシアmg": "gladbach", "フライブルク": "freiburg",
        "マインツ": "mainz", "ブレーメン": "werderbremen", "ウニオン・ベルリン": "unionberlin", "アウクスブルク": "augsburg",
        "ハンブルガー": "hamburger", "シャルケ": "schalke04", "ヴォルフスブルク": "wolfsburg", "ホッフェンハイム": "hoffenheim", "ケルン": "koln",
        "psg": "psg", "パリ・サンジェルマン": "psg", "マルセイユ": "marseille", "モナコ": "monaco", "リヨン": "lyon",
        "レンヌ": "rennes", "リール": "lille", "ニース": "nice", "ストラスブール": "strasbourg", "トゥールーズ": "toulouse", "ランス": "lens", "ブレスト": "brest", "オセール": "auxerre",
        "アーセナル": "arsenal", "リバプール": "liverpool", "マンチェスター・c": "mancity", "マンチェスター・シティ": "mancity",
        "マンチェスター・u": "manunited", "マンチェスター・ユナイテッド": "manunited", "チェルシー": "chelsea", "トッテナム": "tottenham",
        "ニューカッスル": "newcastle", "ブライトン": "brighton", "アストン・ビラ": "astonvilla", "ウェストハム": "westham", "ボーンマス": "bournemouth", "ウルブズ": "wolverhampton",
        "バルセロナ": "barcelona", "レアル・マドリード": "realmadrid", "アトレティコ": "atleticomadrid",
        "ソシエダ": "realsociedad", "ビルバオ": "athleticbilbao", "ビジャレアル": "villarreal", "ベティス": "realbetis", "セビージャ": "sevilla", "バレンシア": "valencia", "ジローナ": "girona",
        "レイカーズ": "losangeleslakers", "ウォリアーズ": "goldenstatewarriors", "セルティックス": "bostonceltics", "ニックス": "newyorkknicks", "バックス": "milwaukeebucks", "ナゲッツ": "denvernuggets",
    }

    def emit_jp_raw(dt_ev, sport, comp, ev_tit, paese_jp, ch_jp, link_jp, raw_t=""):
        k = (dt_ev.strftime("%Y-%m-%d"), dt_ev.strftime("%H:%M"), paese_jp, ev_tit.lower())
        if k not in seen:
            seen.add(k)
            risultati.append({
                "data": dt_ev.strftime("%Y-%m-%d"), "ora": dt_ev.strftime("%H:%M"),
                "sport": sport, "competizione": comp or sport, "evento": ev_tit,
                "paese": paese_jp, "canale": ch_jp, "link": link_jp,
                "tipo": "free", "_live": True, "_raw": raw_t or f"{comp} {ev_tit}",
            })

    def emit_jp(fx, paese_jp, ch_jp, link_jp):
        emit_jp_raw(fx["dt"], fx["sport"], fx.get("comp") or fx["sport"], f"{fx['t1']} - {fx['t2']}", paese_jp, ch_jp, link_jp)

    def scan_jp_text(txt, src_mode, force_free=False):
        clean = re.sub(r"\s+", " ", BeautifulSoup(txt or "", "html.parser").get_text(" ")).strip()
        low = clean.lower()
        has_abema = ("abema" in low or src_mode == "abema_api") and (force_free or bool(re.search(r"無料|free|生中継", low)))
        has_dazn_free = ("dazn" in low or src_mode == "dazn_api") and (force_free or bool(re.search(r"freemium|無料|タダ", low)))
        if not (has_abema or has_dazn_free):
            return
        found_keys = {v for jp_k, v in jp_team_map.items() if jp_k in low}
        txt_norm = norm_team_py(clean)
        txt_words = {norm_team_py(w) for w in re.findall(r"[A-Za-zÀ-ÿ0-9]{2,}", clean)}
        for fx in all_fx:
            if fx.get("sport") not in ("Calcio", "Basket & NBA", "Baseball", "Football Americano", "Tennis", "Rugby", "Pallavolo"):
                continue
            k1, k2 = norm_team_py(fx["t1"]), norm_team_py(fx["t2"])
            m1 = (k1 in found_keys) or (k1 in txt_norm if len(k1) >= 4 else (len(k1) >= 2 and k1 in txt_words))
            m2 = (k2 in found_keys) or (k2 in txt_norm if len(k2) >= 4 else (len(k2) >= 2 and k2 in txt_words))
            if not (m1 and m2):
                continue
            if has_abema and src_mode in ("both", "abema", "abema_api"):
                emit_jp(fx, "Giappone ABEMA Free", "ABEMA Free (JP)", "https://abema.tv/")
            if has_dazn_free and src_mode in ("both", "dazn", "dazn_api"):
                emit_jp(fx, "DAZN Free Giappone", "DAZN Freemium (JP)", "https://www.dazn.com/ja-JP/home")

    jp_diag = []
    # 1) Test diretto API DAZN JP (discovery.indazn.com)
    d0, d1 = MIN_DT.strftime("%Y-%m-%d"), (MIN_DT + timedelta(days=2)).strftime("%Y-%m-%d")
    try:
        r_dz_api = http_get(
            f"https://epg.discovery.indazn.com/jp/v3/epgWithDatesRange?country=jp&languageCode=ja&openBrowse=true&timeZoneOffset=0&startDate={d0}&endDate={d1}",
            headers={**HEADERS, "Accept": "application/json", "Origin": "https://www.dazn.com", "Referer": "https://www.dazn.com/"},
            timeout=12, impersonate=True,
        )
        if r_dz_api.status_code == 200 and r_dz_api.text.strip().startswith(("{", "[")):
            tiles = []
            def walk_dz(obj):
                if isinstance(obj, dict):
                    if ("Title" in obj or "title" in obj) and ("Start" in obj or "StartDate" in obj or "startDate" in obj):
                        tiles.append(obj)
                    for v in obj.values():
                        walk_dz(v)
                elif isinstance(obj, list):
                    for v in obj:
                        walk_dz(v)
            walk_dz(r_dz_api.json())
            dz_free = 0
            for it in tiles:
                lbls = " ".join(str(x) for x in (it.get("Labels") or it.get("Badges") or it.get("Tags") or []))
                acc = str(it.get("AccessLevel") or it.get("accessLevel") or it.get("Entitlement") or it.get("entitlement") or "").upper()
                if not (it.get("IsFree") is True or it.get("isFree") is True or it.get("FreeToWatch") is True or acc in ("FREE", "FREEMIUM", "OPEN", "AVOD") or re.search(r"free|freemium|無料", lbls, re.I)):
                    continue
                tit = (it.get("Title") or it.get("title") or "").strip()
                dt_s = str(it.get("Start") or it.get("StartDate") or it.get("startDate") or "").strip()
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
                        emit_jp(matched[0], "DAZN Free Giappone", "DAZN Freemium (JP)", "https://www.dazn.com/ja-JP/home")
                        dz_free += 1
                        continue
                sport = classifica_sport(tit, tit, True, paese="DAZN Free Giappone", canale="DAZN Freemium (JP)")
                if sport and sport != "Match Sconosciuto":
                    comp, ev_clean = arricchisci_epg(tit, "", "", "", sport, "DAZN Free Giappone", dt=dt_ev)
                    emit_jp_raw(dt_ev, sport, comp, ev_clean, "DAZN Free Giappone", "DAZN Freemium (JP)", "https://www.dazn.com/ja-JP/home", tit)
                    dz_free += 1
            jp_diag.append(f"DAZN_JP:200({len(tiles)}/{dz_free}free)")
        else:
            jp_diag.append(f"DAZN_JP:HTTP {r_dz_api.status_code}")
    except Exception as e:
        jp_diag.append(f"DAZN_JP:ERR({type(e).__name__})")

    # 2) ABEMA API + pagine times.abema.tv
    try:
        r_ab = http_get("https://api.abema.io/v1/broadcast/slots", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept": "application/json"}, timeout=12, impersonate=True)
        if r_ab.status_code == 200 and r_ab.text.strip().startswith("{"):
            slots = r_ab.json().get("slots") or []
            jp_diag.append(f"ABEMA_API:200({len(slots)}slots)")
            for sl in slots:
                if not isinstance(sl, dict):
                    continue
                flags = sl.get("flags") or {}
                if not (flags.get("timeshiftFree") or flags.get("free") or not flags.get("premium")):
                    continue
                tit, desc, ch_id = (sl.get("title") or "").strip(), (sl.get("content") or "").strip(), (sl.get("channelId") or "").lower()
                if "sports" in ch_id or re.search(r"無料|サッカー|premier|bundesliga|serie|ligue|laliga|nba|mlb|f1|motogp|vs", f"{tit} {desc}", re.I):
                    scan_jp_text(f"ABEMA 無料 {tit} {desc}", "abema_api", force_free=True)
        else:
            jp_diag.append(f"ABEMA_API:HTTP {r_ab.status_code}")
    except Exception as e:
        jp_diag.append(f"ABEMA_API:ERR({type(e).__name__})")

    for ab_page in ("https://abema.tv/sports", "https://times.abema.tv/sports"):
        try:
            rp = http_get(ab_page, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "ja,en;q=0.8"}, timeout=14, impersonate=True)
            if rp.status_code == 200:
                scan_jp_text(rp.text[:60000], "abema", force_free=False)
        except Exception:
            pass

    try:
        r_dz = http_get("https://www.dazn.com/ja-JP/news", headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "ja,en;q=0.8"}, timeout=14, impersonate=True)
        if r_dz.status_code == 200:
            for a in BeautifulSoup(r_dz.text, "html.parser").find_all("a", href=True):
                txt_a = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                if re.search(r"無料|freemium", txt_a, re.I):
                    scan_jp_text(f"DAZN {txt_a}", "dazn", force_free=True)
                    u_a = urljoin("https://www.dazn.com/", a["href"])
                    if "/news/" in u_a:
                        ra = http_get(u_a, timeout=12, impersonate=True)
                        if ra.status_code == 200:
                            scan_jp_text(ra.text[:35000], "dazn", force_free=True)
    except Exception:
        pass

    jp_feeds = [
        ("abema", f"https://news.google.com/rss/search?q={quote_plus('ABEMA 無料 (セリエA OR ブンデスリーガ OR プレミア OR リーグ・アン OR NBA OR MLB) when:5d')}&hl=ja&gl=JP&ceid=JP:ja"),
        ("dazn", f"https://news.google.com/rss/search?q={quote_plus('DAZN (Freemium OR 無料) (セリエA OR ラ・リーガ OR リーグ・アン OR ブンデスリーガ) when:5d')}&hl=ja&gl=JP&ceid=JP:ja"),
        ("both", f"https://www.bing.com/news/search?q={quote_plus('ABEMA 無料 セリエA ブンデスリーガ')}&format=rss"),
    ]
    for mode, rss_u in jp_feeds:
        try:
            r = http_get(rss_u, headers={"User-Agent": YT_HEADERS["User-Agent"]}, timeout=14, impersonate=False)
            if r.status_code == 200 and "<item>" in r.text:
                for it in ET.fromstring(r.content).findall("./channel/item")[:10]:
                    tit = html_lib.unescape(it.findtext("title") or "")
                    desc = html_lib.unescape(it.findtext("description") or "")
                    scan_jp_text(f"{tit} {desc}", mode)
        except Exception:
            pass
    if jp_diag:
        print(f"ℹ️ JP API check: {', '.join(jp_diag)}")
    print(f"✅ Giappone Free (ABEMA + DAZN Freemium): {len(risultati)} eventi")
    return risultati


def scarica_plus_fifa_free(real_fixtures=None):
    risultati, seen = [], set()
    for fx in (real_fixtures or []):
        if not (MIN_DT <= fx["dt"] <= MAX_DT):
            continue
        if fx.get("sport") == "Calcio" and fx.get("comp") in ("Mondiali Under 17", "Mondiali Under 20", "FIFA Intercontinental Cup"):
            ev_tit = f"{fx['t1']} - {fx['t2']}"
            k = (fx["dt"].strftime("%Y-%m-%d"), fx["dt"].strftime("%H:%M"), ev_tit.lower())
            if k not in seen:
                seen.add(k)
                risultati.append({
                    "data": fx["dt"].strftime("%Y-%m-%d"), "ora": fx["dt"].strftime("%H:%M"),
                    "sport": "Calcio", "competizione": fx["comp"], "evento": ev_tit,
                    "paese": "Europa", "canale": "FIFA+", "link": "https://www.plus.fifa.com/",
                    "tipo": "free", "_live": True, "_raw": f"{fx['comp']} {ev_tit}",
                })
    print(f"✅ FIFA+ Free: {len(risultati)} eventi")
    return risultati


def scarica_cricket_fixtures(start_ref):
    out, seen = [], set()

    def add_crk(dt_c, comp_c, t1, t2):
        if not dt_c or not (start_ref <= dt_c <= MAX_DT):
            return
        t1_c = re.sub(r"\b(?:women|men|xi)\b", "", t1 or "", flags=re.I).strip()
        t2_c = re.sub(r"\b(?:women|men|xi)\b", "", t2 or "", flags=re.I).strip()
        t1_it, t2_it = traduci_squadra_it(t1_c, True), traduci_squadra_it(t2_c, True)
        k1, k2 = norm_team_py(t1_it), norm_team_py(t2_it)
        if len(k1) < 2 or len(k2) < 2 or k1 == k2:
            return
        pair = tuple(sorted((k1, k2)))
        uk = (dt_c.strftime("%Y-%m-%d"), pair)
        if uk in seen:
            return
        seen.add(uk)
        out.append({"dt": dt_c, "sport": "Cricket", "comp": comp_c, "t1": t1_it, "t2": t2_it, "keys_list": [pair], "team_keys": {k1, k2}, "nets": set()})

    try:
        r = http_get("https://site.api.espn.com/apis/personalized/v2/scoreboard/header?sport=cricket", timeout=12, impersonate=False)
        if r.status_code == 200 and r.text.strip().startswith("{"):
            for sp in (r.json().get("sports") or []):
                for lg in (sp.get("leagues") or []):
                    comp_c = traduci_testo_it((lg.get("name") or lg.get("shortName") or "Cricket").strip())
                    for ev in (lg.get("events") or []):
                        dt_s, comps = ev.get("date") or "", ev.get("competitors") or []
                        if not dt_s or len(comps) < 2:
                            continue
                        try:
                            dt_c = datetime.fromisoformat(dt_s.replace("Z", "+00:00")).astimezone(ROME_TZ)
                        except Exception:
                            continue
                        t1 = (comps[0].get("displayName") or comps[0].get("name") or "").strip()
                        t2 = (comps[1].get("displayName") or comps[1].get("name") or "").strip()
                        add_crk(dt_c, comp_c, t1, t2)
    except Exception:
        pass
    print(f"✅ Cricket Real Fixtures: {len(out)} partite")
    return out


def scarica_icc_tv_cricket():
    risultati, seen = [], set()
    print("🏏 Controllo ICC.tv (Cricket)...")
    for url in ("https://www.icc-cricket.com/icc-tv/whats-on", "https://www.icc-cricket.com/icc-tv", "https://www.icc-cricket.com/fixtures-results"):
        try:
            r = http_get(url, headers={"User-Agent": YT_HEADERS["User-Agent"], "Accept-Language": "en-US,en;q=0.9"}, timeout=18, impersonate=True)
            if r.status_code != 200:
                print(f"⚠️ ICC.tv {url} HTTP {r.status_code}")
                continue
            sp = BeautifulSoup(r.text, "html.parser")
            nd = sp.find("script", id="__NEXT_DATA__")
            if nd and nd.string:
                def walk_icc(obj):
                    if isinstance(obj, dict):
                        dt_raw, teams = obj.get("startDate") or obj.get("matchDate") or obj.get("utcDate") or obj.get("dateTime") or "", obj.get("teams") or obj.get("competitors") or []
                        t1 = t2 = ""
                        if isinstance(teams, list) and len(teams) >= 2 and isinstance(teams[0], dict) and isinstance(teams[1], dict):
                            t1 = (teams[0].get("name") or teams[0].get("shortName") or (teams[0].get("team") or {}).get("name") or "").strip()
                            t2 = (teams[1].get("name") or teams[1].get("shortName") or (teams[1].get("team") or {}).get("name") or "").strip()
                        if not (t1 and t2):
                            h_o, a_o = obj.get("homeTeam") or obj.get("team1"), obj.get("awayTeam") or obj.get("team2")
                            if isinstance(h_o, dict) and isinstance(a_o, dict):
                                t1, t2 = (h_o.get("name") or h_o.get("shortName") or "").strip(), (a_o.get("name") or a_o.get("shortName") or "").strip()
                        if dt_raw and t1 and t2 and "T" in str(dt_raw):
                            try:
                                dt_it = datetime.fromisoformat(str(dt_raw).replace("Z", "+00:00")).astimezone(ROME_TZ)
                                if MIN_DT <= dt_it <= MAX_DT:
                                    comp_s = obj.get("seriesName") or obj.get("tournamentName") or obj.get("competition") or "ICC Cricket"
                                    if isinstance(comp_s, dict):
                                        comp_s = comp_s.get("name") or "ICC Cricket"
                                    t1_it, t2_it = traduci_squadra_it(t1, True), traduci_squadra_it(t2, True)
                                    ev_only = f"{t1_it} - {t2_it}"
                                    k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), t1_it, t2_it)
                                    if k not in seen:
                                        seen.add(k)
                                        risultati.append({
                                            "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                                            "sport": "Cricket", "competizione": traduci_testo_it(str(comp_s)),
                                            "evento": ev_only,
                                            "paese": "Europa", "canale": "ICC.tv", "link": "https://www.icc-cricket.com/icc-tv/whats-on",
                                            "tipo": "free", "_live": True, "_raw": f"cricket icc {comp_s} {t1} vs {t2}",
                                        })
                            except Exception:
                                pass
                        for v in obj.values():
                            walk_icc(v)
                    elif isinstance(obj, list):
                        for v in obj:
                            walk_icc(v)
                walk_icc(json.loads(nd.string))

            if not risultati and "icc-tv" in url:
                lines, cur_date = [re.sub(r"\s+", " ", x).strip() for x in sp.get_text("\n").splitlines() if x.strip()], datetime.now(timezone.utc).date()
                for i, ln in enumerate(lines):
                    md = re.search(r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\s+(\d{1,2})\b", ln.lower())
                    if md and len(ln) < 25:
                        g = int(md.group(1))
                        for off in range(-2, 10):
                            cand_d = (datetime.now(timezone.utc) + timedelta(days=off)).date()
                            if cand_d.day == g:
                                cur_date = cand_d
                                break
                        continue
                    mt = re.match(r"^(\d{1,2}):(\d{2})$", ln)
                    if mt and i + 2 < len(lines):
                        t1, t2 = lines[i + 1], lines[i + 2]
                        if re.match(r"^[A-Za-zÀ-ÿ0-9 .'-]{2,25}$", t1) and re.match(r"^[A-Za-zÀ-ÿ0-9 .'-]{2,25}$", t2) and not re.search(r"\d{2}:\d{2}|match|watch|free|icc", f"{t1} {t2}".lower()):
                            comp_s = lines[i + 3] if i + 3 < len(lines) and len(lines[i + 3]) < 70 else "ICC Cricket"
                            dt_it = datetime(cur_date.year, cur_date.month, cur_date.day, int(mt.group(1)), int(mt.group(2)), tzinfo=timezone.utc).astimezone(ROME_TZ)
                            if MIN_DT <= dt_it <= MAX_DT:
                                t1_it, t2_it = traduci_squadra_it(t1, True), traduci_squadra_it(t2, True)
                                ev_only = f"{t1_it} - {t2_it}"
                                k = (dt_it.strftime("%Y-%m-%d"), dt_it.strftime("%H:%M"), t1_it, t2_it)
                                if k not in seen:
                                    seen.add(k)
                                    risultati.append({
                                        "data": dt_it.strftime("%Y-%m-%d"), "ora": dt_it.strftime("%H:%M"),
                                        "sport": "Cricket", "competizione": traduci_testo_it(comp_s),
                                        "evento": ev_only,
                                        "paese": "Europa", "canale": "ICC.tv", "link": "https://www.icc-cricket.com/icc-tv/whats-on",
                                        "tipo": "free", "_live": True, "_raw": f"cricket icc {comp_s} {t1} vs {t2}",
                                    })
        except Exception as e:
            print(f"⚠️ Errore ICC.tv {url}: {e}")
    print(f"✅ ICC.tv Cricket: {len(risultati)} eventi")
    return risultati
