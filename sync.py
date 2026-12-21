#!/usr/bin/env python3
"""
Card Pack Machine - price updater.

Downloads the Pokemon catalog and market prices from TCGCSV (a free daily
mirror of TCGplayer data) and saves them to data.js next to this script.
Run it about once a day. TCGCSV only updates once a day (around noon Pacific),
so running it more often does nothing; the script skips the download if your
data is already current.

Needs Python 3 only (no extra packages).
"""
import json, os, re, sys, time, urllib.request
from datetime import datetime, timezone

BASE = "https://tcgcsv.com/tcgplayer/3"          # 3 = Pokemon (English)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data.js")
KEEP_CARDS = 25                                   # cards saved per set
HEADERS = {"User-Agent": "CardPackMachine/1.0 (personal daily sync)"}


def get(url, as_json=True):
    req = urllib.request.Request(url, headers=HEADERS)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read().decode("utf-8")
                return json.loads(data) if as_json else data
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(2 + attempt * 3)


def img(product, size):
    pid = product["productId"]
    return f"https://tcgplayer-cdn.tcgplayer.com/product/{pid}_{size}.jpg"


def ext(product, key):
    for e in product.get("extendedData") or []:
        if e.get("name") == key:
            return e.get("value")
    return None


BAD_PACK = re.compile(r"sleeved|art bundle|case|bundle|set of|blister|code|display|half", re.I)


def find_pack(products):
    """Pick the plain booster pack for the set, else a booster box."""
    packs = [p for p in products if "booster pack" in p["name"].lower() and not BAD_PACK.search(p["name"])]
    if packs:
        return min(packs, key=lambda p: len(p["name"])), "pack"
    boxes = [p for p in products if "booster box" in p["name"].lower() and not BAD_PACK.search(p["name"])]
    if boxes:
        return min(boxes, key=lambda p: len(p["name"])), "box"
    return None, None


def clean_set_name(name):
    # "ME06: Delta Reign" -> "Delta Reign", "SV: Scarlet & Violet 151" -> "Scarlet & Violet 151"
    return re.sub(r"^[A-Z0-9]{1,6}\s*:\s*", "", name).strip()


def main():
    try:
        remote = get("https://tcgcsv.com/last-updated.txt", as_json=False).strip()
    except Exception:
        remote = ""
    if os.path.exists(OUT) and remote and "--force" not in sys.argv:
        with open(OUT, encoding="utf-8") as f:
            head = f.read(400)
        if f'"source_updated":"{remote}"' in head:
            print("Prices are already up to date. (Use --force to download anyway.)")
            return

    print("Getting the list of Pokemon sets...")
    groups = get(f"{BASE}/groups")["results"]
    sets = []
    for i, g in enumerate(groups, 1):
        name = g["name"]
        print(f"[{i}/{len(groups)}] {name}")
        try:
            products = get(f"{BASE}/{g['groupId']}/products")["results"]
        except Exception as e:
            print("   skipped (couldn't download):", e)
            continue
        pack, kind = find_pack(products)
        if not pack:          # promos, trainer kits, etc. have no packs: leave them out
            continue
        time.sleep(0.15)
        try:
            prices = get(f"{BASE}/{g['groupId']}/prices")["results"]
        except Exception as e:
            print("   skipped prices:", e)
            prices = []

        best = {}             # productId -> (price, subtype)
        for pr in prices:
            val = pr.get("marketPrice") or pr.get("midPrice")
            if val is None:
                continue
            pid = pr["productId"]
            if pid not in best or val > best[pid][0]:
                best[pid] = (val, pr.get("subTypeName") or "")

        cards = []
        for p in products:
            number = ext(p, "Number")
            if not number or p["productId"] not in best:   # only single cards have a Number
                continue
            price, sub = best[p["productId"]]
            cards.append({
                "name": p.get("cleanName") or p["name"],
                "number": number,
                "rarity": ext(p, "Rarity") or "",
                "price": round(price, 2),
                "variant": sub,
                "img": img(p, "in_1000x1000"),
                "url": p.get("url") or f"https://www.tcgplayer.com/product/{p['productId']}",
            })
        cards.sort(key=lambda c: c["price"], reverse=True)
        pack_price = best.get(pack["productId"], (None, ""))[0]

        sets.append({
            "id": g["groupId"],
            "name": clean_set_name(name),
            "code": g.get("abbreviation") or "",
            "date": (g.get("publishedOn") or "")[:10],
            "pack": {
                "name": pack["name"],
                "kind": kind,
                "img": img(pack, "in_1000x1000"),
                "url": pack.get("url") or f"https://www.tcgplayer.com/product/{pack['productId']}",
                "price": round(pack_price, 2) if pack_price else None,
            },
            "cardCount": len([p for p in products if ext(p, "Number")]),
            "cards": cards[:KEEP_CARDS],
        })
        time.sleep(0.15)

    sets.sort(key=lambda s: s["date"], reverse=True)
    payload = {
        "source_updated": remote,
        "saved": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "sets": sets,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("window.PACK_DATA = ")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    print(f"\nDone! Saved {len(sets)} sets to data.js. Open 'Card Pack Machine.html' to play.")


if __name__ == "__main__":
    main()
