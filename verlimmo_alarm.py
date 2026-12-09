#!/usr/bin/env python3
"""verlimmo.be'ye yeni satilik ilan eklenince ntfy ile telefona bildirim gonderir.

Sadece Python 3 standart kutuphanesi kullanir, ek kurulum gerekmez.
Her calistirildiginda bir kez kontrol eder; zamanlayici (Gorev Zamanlayici / cron)
ile birkac dakikada bir calistirin.
"""
import html
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

# ---- AYARLAR ----------------------------------------------------------------
# ntfy konu adi: NTFY_TOPIC ortam degiskeninden (GitHub Secret) ya da
# bu klasordeki ntfy_konu.txt dosyasindan okunur. Gizli tutun.
_TOPIC_FILE = Path(__file__).with_name("ntfy_konu.txt")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC") or (
    _TOPIC_FILE.read_text().strip() if _TOPIC_FILE.exists() else "")
SITE = "https://verlimmo.be"
# -----------------------------------------------------------------------------

STATE_FILE = Path(__file__).with_name("gorulen_ilanlar.json")
UA = "Mozilla/5.0 (listing-alert)"
LINK_RE = re.compile(r'href="(/aanbod/te-koop/[a-z0-9-]+/[a-z0-9-]+/(\d+))"')


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def parse_listings(page):
    listings = {}
    for m in LINK_RE.finditer(page):
        path, lid = m.group(1), m.group(2)
        if lid in listings:
            continue
        start = page.find(">", m.end()) + 1
        chunk = page[start: start + 1500]
        text = html.unescape(re.sub(r"<[^>]+>", "|", chunk))
        parts = [p.strip() for p in text.split("|") if p.strip()]
        price = next((p for p in parts if "€" in p), "")
        address = parts[0] if parts and "€" not in parts[0] else ""
        listings[lid] = {"url": SITE + path, "address": address, "price": price}
    return listings


def notify(title, message, click=None, priority="high"):
    headers = {"Title": title.encode("utf-8"), "Priority": priority, "Tags": "house"}
    if click:
        headers["Click"] = click
    req = urllib.request.Request(
        f"https://ntfy.sh/{NTFY_TOPIC}", data=message.encode("utf-8"), headers=headers
    )
    urllib.request.urlopen(req, timeout=30).read()


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return None


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    if not NTFY_TOPIC:
        print("NTFY_TOPIC ayarlanmamis (ortam degiskeni ya da ntfy_konu.txt).", file=sys.stderr)
        return 2
    state = load_state()
    try:
        listings = parse_listings(fetch(SITE + "/"))
    except Exception as e:  # ag hatasi vb.: sessizce sonraki calismayi bekle
        print(f"Hata: {e}", file=sys.stderr)
        return 1

    if not listings:
        # Site yapisi degismis olabilir; bunu sadece bir kez bildir
        if state is not None and not state.get("uyari_gonderildi"):
            notify("Verlimmo alarmi", "Sitede ilan bulunamadi; site yapisi degismis olabilir.",
                   priority="default")
            state["uyari_gonderildi"] = True
            save_state(state)
        return 1

    if state is None:
        # Ilk calisma: mevcut ilanlari kaydet, bildirim yagmuru yapma
        save_state({"gorulen": sorted(listings), "uyari_gonderildi": False})
        notify("Verlimmo alarmi kuruldu",
               f"{len(listings)} mevcut ilan kaydedildi. Yeni ilanlarda bildirim gelecek.",
               click=SITE + "/aanbod/te-koop", priority="default")
        print(f"Ilk calisma: {len(listings)} ilan kaydedildi.")
        return 0

    seen = set(state["gorulen"])
    new = [lid for lid in listings if lid not in seen]
    for lid in new:
        l = listings[lid]
        notify(f"Yeni ilan: {l['price'] or 'fiyat yok'}", l["address"] or l["url"], click=l["url"])
        print(f"Yeni: {l['address']} {l['price']} {l['url']}")
    state["gorulen"] = sorted(seen | set(listings))
    state["uyari_gonderildi"] = False
    save_state(state)
    if not new:
        print("Yeni ilan yok.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
