import gzip
import io
import json
import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None


def get_url(url, lang="it-IT,it;q=0.9,en;q=0.8", use_cffi=True):
    hdrs = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/json,*/*;q=0.8",
        "Accept-Language": lang,
    }
    if use_cffi and cffi_requests is not None:
        try:
            r = cffi_requests.get(url, headers=hdrs, timeout=20, impersonate="chrome")
            return r.status_code, r.text
        except Exception:
            pass
    r = requests.get(url, headers=hdrs, timeout=20)
    return r.status_code, r.text


def test_italia_0():
    print("\n=== 1. ITALIA (SimoneSalvador + DigitalNews + QuestaSeraTV) ===")
    st, txt = get_url("https://simonesalvador.it/sport-in-tv-oggi")
    sp = BeautifulSoup(txt, "html.parser")
    art = sp.find("article") or sp
    lines = [re.sub(r"\s+", " ", x).strip() for x in art.get_text("\n").splitlines() if len(x.strip()) > 6]
    sample = [l for l in lines if re.search(r"\d{1,2}[:.]\d{2}|ore\s+\d|calcio|volley|tennis|sci|f1", l, re.I)][:8]
    print(f"SimoneSalvador status={st}, sample_lines={len(sample)}")
    for l in sample:
        print("  SS:", l[:130])

    st, txt = get_url("https://www.digital-news.it/news/dazn")
    links = [urljoin("https://www.digital-news.it/", a["href"]) for a in BeautifulSoup(txt, "html.parser").find_all("a", href=True) if "/news/" in a["href"] and "gratis" in (a.get_text() + a["href"]).lower()]
    if links:
        su, tu = get_url(links[0])
        sp_dn = BeautifulSoup(tu, "html.parser")
        art_dn = sp_dn.find("article") or sp_dn
        trs = art_dn.find_all("tr")
        ps = [p.get_text(" ", strip=True) for p in art_dn.find_all(["p", "li"]) if re.search(r"\d{2}/\d{2}/\d{4}", p.get_text())]
        print(f"DigitalNews gratis url={links[0]} -> trs={len(trs)}, p_con_data={len(ps)}")
        if trs:
            print("  DN tr[0]:", [c.get_text(" ", strip=True) for c in trs[0].find_all(["td", "th"])])
        if ps:
            print("  DN p[0]:", ps[0][:130])

    st, txt = get_url("https://www.questaseratv.it/")
    q_links = {a.get_text(" ", strip=True).lower(): urljoin("https://www.questaseratv.it/", a["href"]) for a in BeautifulSoup(txt, "html.parser").find_all("a", href=True)}
    rs_url = q_links.get("rai sport", "")
    print(f"QuestaSeraTV Rai Sport url={rs_url}")
    if rs_url:
        sq, tq = get_url(rs_url)
        lines_q = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(tq, "html.parser").get_text("\n").splitlines() if x.strip()]
        t_lines = [l for l in lines_q if re.search(r"\d{1,2}:\d{2}", l)][:6]
        print(f"  QSTV status={sq}, righe_con_ora={len(t_lines)}, sample_tot={lines_q[:10]}")
        for l in t_lines:
            print("  QSTV:", l[:130])


def test_usa_free_sources():
    print("\n=== 2. USA FREE (FotMob + LiveSoccerTV + LiveSportsOnTV + Pluto/Plex) ===")
    for label, u in (
        ("FotMob Golazo HTML", "https://www.fotmob.com/it/tv-guide/us/cbs-sports-golazo"),
        ("FotMob API US", "https://www.fotmob.com/api/data/tvlistings?countryCode=US"),
        ("LiveSoccerTV Telemundo Ahora", "https://www.livesoccertv.com/it/channels/telemundo-deportes-ahora/"),
        ("LiveSoccerTV Golazo", "https://www.livesoccertv.com/it/channels/cbs-sports-golazo-network/"),
    ):
        try:
            st, txt = get_url(u, "en-US,en;q=0.9")
            print(f"{label}: status={st}, len={len(txt)}")
            if st == 200:
                if "api/data/tvlistings" in u:
                    print("  FotMob API sample:", txt[:220].replace("\n", " "))
                else:
                    lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(txt, "html.parser").get_text("\n").splitlines() if re.search(r"vs\.?| - |\d{1,2}:\d{2}", x, re.I)]
                    print("  Sample righe:", lines[:6])
        except Exception as e:
            print(f"{label} err: {e}")

    for slug in ("telemundo-deportes-ahora", "telemundo", "cbs-sports-golazo-network", "bein-sports-xtra", "fox", "nbc", "cbs"):
        st, txt = get_url(f"https://www.livesportsontv.com/channel/{slug}", "en-US,en;q=0.9")
        lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(txt, "html.parser").get_text("\n").splitlines() if x.strip()]
        times = [i for i, l in enumerate(lines) if re.match(r"^\d{1,2}:\d{2}\s*(?:am|pm)?$", l, re.I)]
        sample = [" | ".join(lines[i:i+3]) for i in times[:3]]
        print(f"LiveSportsOnTV {slug}: status={st}, orari={len(times)}, sample={sample}")

    for label, epg in (("PLEX1", "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz"), ("PlutoUS", "https://i.mjh.nz/PlutoTV/us.xml.gz")):
        try:
            r = requests.get(epg, timeout=30)
            if r.ok:
                with gzip.GzipFile(fileobj=io.BytesIO(r.content)) as gz:
                    root = ET.fromstring(gz.read())
                chans = []
                for c in root.findall("channel"):
                    dns = " / ".join((d.text or "") for d in c.findall("display-name"))
                    if re.search(r"golazo|bein|fifa|dazn|fox|cbs|nbc|telemundo", dns, re.I):
                        chans.append(f"{c.attrib.get('id')}={dns}")
                print(f"{label}: canali trovati={len(chans)} -> {chans[:8]}")
        except Exception as e:
            print(f"{label} err: {e}")


def test_sat_yt_espn_rugby():
    print("\n=== 3. FORUM SAT + YOUTUBE + ESPN RUGBY ===")
    for name, u in (
        ("LinuxSat", "https://www.linuxsat-support.com/thread/14658-football-matches-available-with-emu/?action=lastPost"),
        ("SatUniverse", "https://www.sat-universe.com/index.php?threads/sus-todays-football-matches-available-fta-or-with-emu-europe-mena-asia-reception.118833/latest"),
        ("LiveOnSat", "https://liveonsat.com/2day.php"),
    ):
        st, txt = get_url(u, "en-US,en;q=0.9")
        lines = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(txt, "html.parser").get_text("\n").splitlines() if re.search(r"\d{1,2}[:.]\d{2}|vs| - ", x, re.I)]
        print(f"{name}: status={st}, len={len(txt)}, righe_match={len(lines)}, sample={lines[:3]}")

    for h in ("CazeTV", "TNTSportsBR", "legavolleyfemminile"):
        st, txt = get_url(f"https://www.youtube.com/@{h}/streams?hl=en", "en-US,en;q=0.9")
        has_init = "var ytInitialData =" in txt
        has_live = '"style":"LIVE"' in txt or '"style":"UPCOMING"' in txt or "upcomingEventData" in txt
        print(f"YT @{h}: status={st}, ytInitialData={has_init}, live_or_upcoming={has_live}")

    for lbl, lid in (("URC", "270559"), ("ChampionsCup", "270557"), ("Top14", "270563"), ("Premiership", "267979")):
        st, txt = get_url(f"https://site.api.espn.com/apis/site/v2/sports/rugby/{lid}/scoreboard")
        evs = json.loads(txt).get("events", []) if st == 200 else []
        print(f"ESPN Rugby {lbl}: status={st}, events={len(evs)}")


if __name__ == "__main__":
    test_italia_0()
    test_usa_free_sources()
    test_sat_yt_espn_rugby()
