#!/usr/bin/env python3
"""Emlak sitelerine yeni satilik ilan eklenince ntfy ile telefona bildirim gonderir.

Sadece Python 3 standart kutuphanesi kullanir. Her calistirildiginda bir kez
kontrol eder. Siteler siteler.py, filtreler ayarlar.json dosyasindadir.
"""
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import siteler

KLASOR = Path(__file__).parent
# ntfy konu adi gizlidir: GitHub Secret (NTFY_TOPIC) ya da ntfy_konu.txt
KONU_DOSYASI = KLASOR / "ntfy_konu.txt"
HAFIZA_DOSYASI = KLASOR / "gorulen_ilanlar.json"
AYAR_DOSYASI = KLASOR / "ayarlar.json"

UYARI_ESIGI = 3      # bir site art arda bu kadar kez okunamazsa 1 uyari gonder
OZET_ESIGI = 10      # tek seferde bundan fazla yeni ilan varsa tek ozet gonder
AYRINTI_SINIRI = 30  # bir calismada site basina en fazla bu kadar ilan sayfasi ac


class BildirimHatasi(Exception):
    pass


def konu_adi():
    return os.environ.get("NTFY_TOPIC") or (
        KONU_DOSYASI.read_text().strip() if KONU_DOSYASI.exists() else "")


def bildir(baslik, mesaj, link=None, oncelik="high"):
    basliklar = {"Title": baslik.encode("utf-8"), "Priority": oncelik, "Tags": "house"}
    if link:
        basliklar["Click"] = link
    istek = urllib.request.Request(f"https://ntfy.sh/{konu_adi()}",
                                   data=mesaj.encode("utf-8"), headers=basliklar)
    try:
        urllib.request.urlopen(istek, timeout=30).read()
    except Exception as e:
        raise BildirimHatasi(type(e).__name__) from None  # konu adi log'a yazilmasin


# ---- hafiza ------------------------------------------------------------------
def hafiza_oku():
    if not HAFIZA_DOSYASI.exists():
        return {"siteler": {}}
    veri = json.loads(HAFIZA_DOSYASI.read_text(encoding="utf-8"))
    if "siteler" not in veri:  # eski, tek siteli dosya
        veri = {"siteler": {"verlimmo": {"gorulen": veri["gorulen"], "hata": 0, "uyarildi": False}}}
    return veri


def hafiza_yaz(hafiza):
    gecici = HAFIZA_DOSYASI.with_suffix(".tmp")
    gecici.write_text(json.dumps(hafiza, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    gecici.replace(HAFIZA_DOSYASI)


# ---- filtre ------------------------------------------------------------------
def postcode_uygun(kod, kural):
    """kural: "2000-2999" ya da "2100, 2900-2999". Bos kural her yeri kabul eder."""
    if not kural or kod is None:
        return True
    for parca in str(kural).split(","):
        bas, _, son = parca.strip().partition("-")
        if int(bas) <= kod <= int(son or bas):
            return True
    return False


KONUT_RE = re.compile(r"huis|woning|woonst|appartement|studio|villa|etage|verdieping|penthouse|"
                      r"duplex|triplex|loft|bungalow|hoeve|gelijkvloers|flat|assistentie|slaapkamer|slpk", re.I)
KONUT_DISI_RE = re.compile(r"garage|parking|staanplaats|berging|grond|perceel|kantoor|handel|winkel|"
                           r"commercieel|industrie|bedrijf|loods|magazijn|horeca|kmo", re.I)


def konut_mu(ilan):
    """Sadece acikca konut olmayanlari eler (garage, grond, kantoor...)."""
    if ilan["slaapkamer"]:
        return True
    metin = ilan["baslik"] + " " + ilan["adres"] + " " + re.sub(r"^https?://[^/]+", "", ilan["url"])
    return bool(KONUT_RE.search(metin)) or not KONUT_DISI_RE.search(metin)


def uygun(ilan, ayar):
    """Bilinmeyen bilgi ilani elemez: kacirmaktansa fazla bildirmek daha iyi."""
    asgari, azami = ayar.get("en_dusuk_fiyat"), ayar.get("en_yuksek_fiyat")
    fiyat, asgari_oda = ilan["fiyat"], ayar.get("en_az_slaapkamer")
    return (postcode_uygun(ilan["postcode"], ayar.get("postcode"))
            and not (asgari and fiyat and fiyat < asgari)
            and not (azami and fiyat and fiyat > azami)
            and not (asgari_oda and ilan["slaapkamer"] and ilan["slaapkamer"] < asgari_oda)
            and not (ayar.get("sadece_konut") and not konut_mu(ilan)))


def fiyat_yaz(fiyat):
    return "€ " + f"{fiyat:,}".replace(",", ".") if fiyat else "fiyat yok"


# ---- bir sitenin kontrolu ----------------------------------------------------
def sorun_kaydet(site, kayit, hafiza, neden):
    kayit["hata"] = kayit.get("hata", 0) + 1
    print(f"{site['ad']}: okunamadi ({kayit['hata']}. kez): {neden}", file=sys.stderr)
    hafiza_yaz(hafiza)
    if kayit["hata"] >= UYARI_ESIGI and not kayit.get("uyarildi"):
        bildir(f"{site['ad']}: ilanlar okunamiyor",
               f"Site {kayit['hata']} kez art arda okunamadi. Tasarimi degismis olabilir. "
               "Duzelene kadar bu siteyi elle kontrol et.", site["liste"], "default")
        kayit["uyarildi"] = True
        hafiza_yaz(hafiza)


def siteyi_kontrol_et(anahtar, site, hafiza, ayar):
    """Yeni kurulan sitede kaydedilen ilan sayisini, digerlerinde None dondurur."""
    kayit = hafiza["siteler"].get(anahtar)
    try:
        ilanlar = site["oku"]()
        if not ilanlar:
            raise ValueError("sayfada ilan bulunamadi")
    except Exception as e:
        kayit = hafiza["siteler"].setdefault(anahtar, {"gorulen": None, "hata": 0, "uyarildi": False})
        sorun_kaydet(site, kayit, hafiza, f"{type(e).__name__}: {e}")
        return None

    if kayit is None or kayit["gorulen"] is None:
        # Ilk basarili okuma: mevcut ilanlari kaydet, bildirim yagmuru yapma
        hafiza["siteler"][anahtar] = {"gorulen": sorted(ilanlar), "hata": 0, "uyarildi": False}
        hafiza_yaz(hafiza)
        print(f"{site['ad']}: ilk calisma, {len(ilanlar)} ilan kaydedildi.")
        return len(ilanlar)

    if kayit.get("hata") or kayit.get("uyarildi"):
        kayit.update(hata=0, uyarildi=False)
        hafiza_yaz(hafiza)

    gorulen = set(kayit["gorulen"])

    def goruldu(nolar):
        gorulen.update(nolar)
        kayit["gorulen"] = sorted(gorulen)
        hafiza_yaz(hafiza)

    bildirilecek, elenen, ayrinti = {}, [], 0
    for no in (n for n in ilanlar if n not in gorulen):
        ilan = ilanlar[no]
        # Zaten bolge disi oldugu belli olanin sayfasini bosuna acma
        if ilan.get("eksik") and uygun(ilan, ayar) and ayrinti < AYRINTI_SINIRI:
            ayrinti += 1
            try:
                ilan = siteler.eksikleri_tamamla(ilan)
            except Exception as e:
                print(f"{site['ad']}: ayrinti okunamadi {ilan['url']} ({type(e).__name__})", file=sys.stderr)
        if uygun(ilan, ayar):
            bildirilecek[no] = ilan
        else:
            elenen.append(no)
    if elenen:
        goruldu(elenen)

    print(f"{site['ad']}: {len(ilanlar)} ilan, {len(bildirilecek)} yeni, {len(elenen)} filtreye takildi.")
    if len(bildirilecek) > OZET_ESIGI:
        bildir(f"{site['ad']}: {len(bildirilecek)} yeni ilan", "Listeyi acmak icin dokun.", site["liste"])
        goruldu(bildirilecek)
        return None
    for no, ilan in bildirilecek.items():
        oda = f"{ilan['slaapkamer']} slaapkamer" if ilan["slaapkamer"] else ""
        mesaj = "\n".join(x for x in (ilan["baslik"], ilan["adres"], oda) if x)
        bildir(f"{site['ad']}: {fiyat_yaz(ilan['fiyat'])}", mesaj or ilan["url"], ilan["url"])
        goruldu([no])  # her bildirimden hemen sonra kaydet: ayni ilan iki kez gelmez
    return None


def main():
    if not konu_adi():
        print("NTFY_TOPIC ayarlanmamis (ortam degiskeni ya da ntfy_konu.txt).", file=sys.stderr)
        return 2
    ayar = json.loads(AYAR_DOSYASI.read_text(encoding="utf-8")) if AYAR_DOSYASI.exists() else {}
    hafiza = hafiza_oku()
    kurulan, bildirim_hatasi = {}, False
    for anahtar, site in siteler.SITELER.items():
        try:
            sayi = siteyi_kontrol_et(anahtar, site, hafiza, ayar)
            if sayi is not None:
                kurulan[site["ad"]] = sayi
        except BildirimHatasi as e:
            # Gonderilemeyen ilan hafizaya yazilmadi: sonraki calismada yeniden denenir
            bildirim_hatasi = True
            print(f"{site['ad']}: bildirim gonderilemedi ({e})", file=sys.stderr)
    if kurulan:
        try:
            bildir("Yeni siteler takipte", ", ".join(f"{ad} ({n})" for ad, n in kurulan.items())
                   + "\nMevcut ilanlar kaydedildi. Yeni ilanlarda bildirim gelecek.", oncelik="default")
        except BildirimHatasi:
            bildirim_hatasi = True
    return 1 if bildirim_hatasi else 0


if __name__ == "__main__":
    sys.exit(main())
