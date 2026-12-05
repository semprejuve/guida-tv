import json, re, requests
from bs4 import BeautifulSoup
try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

def get_url(u):
    h = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/128.0.0.0", "Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}
    if cffi_requests:
        try: return cffi_requests.get(u, headers=h, timeout=20, impersonate="chrome").text
        except Exception: pass
    return requests.get(u, headers=h, timeout=20).text

# 1. DigitalNews HTML grezzo della riga
t_dn = get_url("https://www.digital-news.it/news/dazn/55235/dazn-a-dicembre-un-mese-di-grande-sport-in-streaming-gratis-senza-abbonamento")
for p in BeautifulSoup(t_dn, "html.parser").find_all("p"):
    if "19:00" in p.get_text() and "Firenze" in p.get_text():
        print("DN RAW HTML:", str(p)[:300]); break

# 2. QuestaSeraTV righe intorno a 20:00 o sport
t_qs = get_url("https://www.questaseratv.it/programmi-oggi-rai_sport.php")
l_qs = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(t_qs, "html.parser").get_text("\n").splitlines() if x.strip()]
for i, l in enumerate(l_qs):
    if re.match(r"^(?:1[89]|2[01]):\d{2}$", l):
        print("QSTV:", l_qs[i:i+4])

# 3. FotMob Golazo __NEXT_DATA__
t_fm = get_url("https://www.fotmob.com/it/tv-guide/us/cbs-sports-golazo")
nd = BeautifulSoup(t_fm, "html.parser").find("script", id="__NEXT_DATA__")
if nd and nd.string:
    data = json.loads(nd.string)
    print("FotMob props keys:", list((data.get("props", {}).get("pageProps") or {}).keys()))
    print("FotMob snippet:", nd.string[:350])

# 4. LiveSoccerTV Telemundo Ahora righe intorno agli orari
t_ls = get_url("https://www.livesoccertv.com/it/channels/telemundo-deportes-ahora/")
l_ls = [re.sub(r"\s+", " ", x).strip() for x in BeautifulSoup(t_ls, "html.parser").get_text("\n").splitlines() if x.strip()]
for i, l in enumerate(l_ls):
    if re.search(r"^\d{1,2}:\d{2}(?:am|pm)$", l, re.I):
        print("LSTV:", l_ls[max(0, i-1):i+4])
