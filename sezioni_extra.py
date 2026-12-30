import json
import os
import time

from extra import (
    asia_free,
    calciomercato,
    dazn_abema,
    diritti_tv,
    fantasy_usa,
    fast_americas,
    notizie_sport,
    sport_usa,
    youtube_free,
)
from extra.common import now_roma, write_json_atomic


def _build_legacy_sport_gratis():
    """Mantiene aggiornato sport_gratis.json unendo i 4 moduli free dedicati."""
    merged = []
    seen = set()
    for path in (
        dazn_abema.OUTPUT_FILE,
        asia_free.OUTPUT_FILE,
        youtube_free.OUTPUT_FILE,
        fast_americas.OUTPUT_FILE,
    ):
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                for it in (json.load(f).get("notizie") or []):
                    u = it.get("url")
                    if u and u not in seen:
                        seen.add(u)
                        merged.append(it)
        except Exception:
            pass
    merged.sort(key=lambda x: x.get("ts", 0), reverse=True)
    merged = merged[:110]
    write_json_atomic(
        "sport_gratis.json",
        {"aggiornato": now_roma().strftime("%d/%m/%Y %H:%M"), "totale": len(merged), "notizie": merged},
    )
    print(f"🆓 Aggiornato sport_gratis.json (unione): {len(merged)} news")


def main():
    t0 = time.monotonic()
    jobs = [
        ("diritti_tv", diritti_tv.aggiorna),
        ("dazn_abema", dazn_abema.aggiorna),
        ("asia_free", asia_free.aggiorna),
        ("youtube_free", youtube_free.aggiorna),
        ("fast_americas", fast_americas.aggiorna),
        ("sport_gratis_merge", _build_legacy_sport_gratis),
        ("notizie_sport", notizie_sport.aggiorna),
        ("calciomercato", calciomercato.aggiorna),
        ("sport_usa", sport_usa.aggiorna),
        ("fantasy_usa", fantasy_usa.aggiorna),
    ]
    for name, fn in jobs:
        try:
            fn()
        except Exception as exc:
            print(f"⚠️ Errore nel modulo {name}: {type(exc).__name__}: {exc}")
    print(f"✅ Sezioni extra completate in {time.monotonic() - t0:.1f}s")


if __name__ == "__main__":
    main()
