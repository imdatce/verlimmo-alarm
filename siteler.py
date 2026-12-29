"""Takip edilen siteler ve her birinin okuma kurali.

Her sitenin bir "oku" fonksiyonu vardir. Bu fonksiyon {ilan_no: ilan} dondurur.
Bir ilan: url, baslik, adres, fiyat (sayi ya da None), postcode, slaapkamer.

Bilerek eklenmeyenler (site kendi robots.txt dosyasinda bu tur programlara
izin vermiyor ya da erisim engelleniyor): zimmo.be, immopoint.be, vastgoed03.be.
"""
import html
import json
import re
import urllib.request
from urllib.parse import quote, urljoin

UA = "Mozilla/5.0 (listing-alert)"


def getir(url, tekrar=1):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.read().decode("utf-8", errors="replace")
    except OSError:  # URLError ve zaman asimi dahil
        if tekrar:
            return getir(url, tekrar - 1)
        raise


# ---- metinden bilgi cikarma --------------------------------------------------
FIYAT_RE = re.compile(r"€\s*(\d{1,3}(?:[.\s]\d{3})+|\d+)|(\d{1,3}(?:[.\s]\d{3})+)\s*€")
# Bazi sitelerde posta kodu ile gemeente ayri kutulardadir: "2170 | Merksem"
POSTCODE_RE = re.compile(r"(?<![\d.])([1-9]\d{3})(?:\s+|\s*\|\s*)([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'-]{2,})")
SLAAPKAMER_RE = re.compile(r"(\d+)(?:\s*-\s*\d+)?\s*(?:slpkr|slpk|slk|slp|slaapkamer)", re.I)
BASLIK_RE = re.compile(r"<h[2-4]\b[^>]*>(.*?)</h[2-4]>", re.S)
GIZLI_RE = re.compile(r"<(script|style|svg|noscript)\b.*?</\1>", re.S)


def duz_metin(parca):
    metin = html.unescape(re.sub(r"<[^>]*>", "|", GIZLI_RE.sub("|", parca)))
    return [re.sub(r"\s+", " ", p).strip() for p in metin.split("|") if p.strip()]


def fiyat_bul(metin):
    m = FIYAT_RE.search(metin)
    return int(re.sub(r"\D", "", m.group(1) or m.group(2))) if m else None


def ilan(url, baslik="", adres="", fiyat=None, postcode=None, slaapkamer=None):
    return {"url": quote(url, safe=":/?&=%#()+,;@!~"), "baslik": baslik, "adres": adres,
            "fiyat": fiyat, "postcode": postcode, "slaapkamer": slaapkamer}


def slug_basligi(url):
    parcalar = [p for p in url.split("?")[0].split("/") if re.search(r"[a-z]{3}", p, re.I)]
    return re.sub(r"^\d+-", "", parcalar[-1]).replace("-", " ").strip().capitalize()


def karttan_ilan(url, parca):
    """Ilan kartinin HTML'inden bilgileri okur. Satilmissa None dondurur."""
    metinler = duz_metin(parca)
    if any(m.lower() == "verkocht" for m in metinler):
        return None
    tum = " | ".join(metinler)
    # Fiyat ve adres bazen sadece resmin alt/title yazisinda bulunur
    genis = tum + " | " + html.unescape(" | ".join(re.findall(r'(?:alt|title)="([^"]*)"', parca)))
    p = POSTCODE_RE.search(tum) or POSTCODE_RE.search(genis)
    adres = next((f"{a} {b}" if re.search(r"\b[1-9]\d{3}$", a) else a
                  for a, b in zip(metinler, metinler[1:] + [""])
                  if (m := POSTCODE_RE.search(f"{a} | {b}")) and m.start() < len(a)
                  and "€" not in a), "")[:90]
    # Posta kodu yoksa buyuk harfli gemeente adi (Coprimmo: "BERCHEM")
    adres = adres or next((m for m in metinler if re.fullmatch(r"(?!EPC)[A-Z][A-Z '-]{3,30}", m)), "")
    url_pc = re.search(r"/([1-9]\d{3})-[a-z]", url)
    baslik = next((b for b in (" ".join(duz_metin(x)) for x in BASLIK_RE.findall(parca))
                   if b and "€" not in b and "cookie" not in b.lower()), "") or slug_basligi(url)
    s = SLAAPKAMER_RE.search(tum)
    fiyat = fiyat_bul(tum) or fiyat_bul(genis) or next(  # Leximmo € yazmaz: "320 000"
        (int(re.sub(r"\D", "", m)) for m in metinler if re.fullmatch(r"\d{2,3}(?:\s\d{3})+", m)), None)
    return ilan(url, baslik[:90], adres or (f"{p.group(1)} {p.group(2)}" if p else ""),
                fiyat,
                int(p.group(1)) if p else int(url_pc.group(1)) if url_pc else None,
                int(s.group(1)) if s else None)


def kartlari_oku(sayfa, taban, desen):
    """desen: tam baglantiyi 1. grupta, ilan numarasini "no" grubunda yakalar."""
    eslesmeler = list(re.finditer(desen, sayfa))
    sonuc, bakilan = {}, set()
    for i, m in enumerate(eslesmeler):
        no = m.group("no")
        if no in bakilan:
            continue
        bakilan.add(no)
        # Kart, bir sonraki farkli ilana kadar surer
        son = next((sayfa.rfind("<", 0, x.start()) for x in eslesmeler[i + 1:]
                    if x.group("no") != no), len(sayfa))
        bas = sayfa.rfind("<", 0, m.start())
        bilgi = karttan_ilan(urljoin(taban, html.unescape(m.group(1))),
                             sayfa[bas: min(son, m.start() + 25000)])
        if bilgi:
            # Kart bos geldiyse (Immoscoop'ta alttaki kartlar) ayrinti sonradan okunur
            bilgi["eksik"] = not bilgi["fiyat"] and not bilgi["adres"]
            sonuc[no] = bilgi
    return sonuc


# ---- okuma kurallari ---------------------------------------------------------
def liste(desen, *sayfalar):
    """Duz HTML liste sayfalari."""
    def oku():
        sonuc = {}
        for url in sayfalar:
            for no, bilgi in kartlari_oku(getir(url), url, desen).items():
                sonuc.setdefault(no, bilgi)
        return sonuc
    return oku


def liste_ve_sitemap(desen, sayfa, sitemap, sitemap_desen):
    """Liste sayfasi yeniye gore sirali degilse: tam liste sitemap'ten gelir.
    Sitemap'te fiyat/adres yoktur; alarm.py bunu ilan sayfasindan tamamlar."""
    def oku():
        sonuc = kartlari_oku(getir(sayfa), sayfa, desen)
        if not sonuc:
            return {}
        sm = {m.group("no"): m.group(1) for m in re.finditer(sitemap_desen, getir(sitemap))}
        if not sm:
            raise ValueError("sitemap bos ya da degismis")
        for no, url in sm.items():
            if no not in sonuc:
                # Bazi sitemap'ler "www" olmadan yazar; site www'li adresi kullanir
                url = re.sub(r"^https://[^/]+", re.match(r"https://[^/]+", sayfa).group(0), url)
                sonuc[no] = dict(karttan_ilan(url, ""), eksik=True)
        return sonuc
    return oku


def area():
    ilk = getir("https://www.area.be/nl/te-koop/")
    desen = r'href="(/nl/te-koop/[^"/]+/[^"/]+/[^"/]+/(?P<no>\d+)/)"'
    sonuc = kartlari_oku(ilk, "https://www.area.be", desen)
    son = max([int(n) for n in re.findall(r"/nl/te-koop/page-(\d+)/", ilk)] or [1])
    for n in range(2, min(son, 15) + 1):
        url = f"https://www.area.be/nl/te-koop/page-{n}/"
        for no, bilgi in kartlari_oku(getir(url), url, desen).items():
            sonuc.setdefault(no, bilgi)
    return sonuc


def era():
    """Stad Antwerpen'in tum sayfalari + tum ulkenin en yeni 3 sayfasi.

    ERA her sayfaya rastgele secilmis eski ilanlar da koyar. Stad listesinin
    tamami okunmazsa bu eski ilanlar "yeni" sanilir.
    """
    desen = r'<article[^>]*\babout="(/nl/te-koop/(?P<no>[^"/]+/[^"/]+/[^"/]+))"'
    stad = "https://www.era.be/nl/te-koop/antwerpen"
    ilk = getir(stad)
    son = max([int(n) for n in re.findall(r"[?&;]page=(\d+)", ilk)] or [1])
    sonuc = kartlari_oku(ilk, stad, desen)
    for url in ([f"{stad}?page={n}" for n in range(2, min(son, 12) + 1)]
                + ["https://www.era.be/nl/te-koop" + s for s in ("", "?page=2", "?page=3")]):
        for no, bilgi in kartlari_oku(getir(url), url, desen).items():
            sonuc.setdefault(no, bilgi)
    return sonuc


def immodelaet():
    """Ilan verisi sayfanin icinde JSON olarak durur, en yeni ustte."""
    sayfa = getir("https://www.immodelaet.be/aanbod?te=koop").replace('\\"', '"')
    sonuc = {}
    for parca in re.split(r'(?="externalId":")', sayfa)[1:]:
        def al(ad):
            m = re.search(rf'"{ad}":(?:"([^"]*)"|(\d+))', parca)
            return (m.group(1) or m.group(2) or "") if m else ""
        if al("for") != "sale" or not al("slug"):
            continue
        zipkod = al("zip")
        sonuc[al("externalId")] = ilan(
            "https://www.immodelaet.be/pand/" + al("slug"), al("title"),
            f'{al("street")} {al("houseNumber")}, {zipkod} {al("city")}',
            int(al("price") or 0) or None, int(zipkod) if zipkod.isdigit() else None,
            int(al("bedrooms") or 0) or None)
    return sonuc


def copandi():
    """Sitenin kendi liste sayfasinin kullandigi acik JSON adresi, en yeni ustte."""
    veri = json.loads(getir("https://copandi.be/api/estates?purposes[]=FOR_SALE"
                            "&sort=published_at-desc&per_page=48&page=1"))
    sonuc = {}
    for e in veri["data"]:
        yol = (e.get("site_urls") or {}).get("nl")
        if not yol or e.get("purpose") not in ("FOR_SALE", "NEW_BUILD"):
            continue
        zipkod = str(e.get("zip") or "")
        sonuc[str(e["id"])] = ilan(
            "https://copandi.be" + yol, e.get("name") or "",
            f'{e.get("street") or ""} {e.get("number") or ""}, {zipkod} {e.get("city") or ""}',
            int(e["price"]) if e.get("price") else None,
            int(zipkod) if zipkod.isdigit() else None, e.get("bedroom_count") or None)
    return sonuc


# ---- site listesi ------------------------------------------------------------
SITELER = {
    "verlimmo": {"ad": "Verlimmo", "liste": "https://verlimmo.be/aanbod/te-koop", "oku": liste(
        r'href="(/aanbod/te-koop/[a-z0-9-]+/[a-z0-9-]+/(?P<no>\d+))"', "https://verlimmo.be/")},
    "livitas": {"ad": "Livitas", "liste": "https://www.livitas.be/ons-aanbod/", "oku": liste(
        r'href="(https://www\.livitas\.be/[a-z0-9-]*te-koop[a-z0-9-]*/(?P<no>\d+)/)"',
        "https://www.livitas.be/ons-aanbod/", "https://www.livitas.be/ons-aanbod/pagina-2/")},
    "area": {"ad": "Area", "liste": "https://www.area.be/nl/te-koop/", "oku": area},
    "era": {"ad": "ERA", "liste": "https://www.era.be/nl/te-koop", "oku": era},
    "heylen": {"ad": "Heylen", "liste": "https://www.heylenvastgoed.be/kopen",
               "oku": liste_ve_sitemap(
                   r'href="(/kopen/[a-z0-9-]+-te-koop-[^"/]*/(?P<no>\d+))"',
                   "https://www.heylenvastgoed.be/kopen",
                   "https://www.heylenvastgoed.be/sitemap.xml",
                   r"<loc>(https://heylenvastgoed\.be/kopen/[^<\"/]+/(?P<no>\d+))</loc>")},
    "leximmo": {"ad": "Leximmo", "liste": "https://www.leximmo.be/nl/te-huur-te-koop/", "oku": liste(
        r'href="(/nl/[^"/]+/te-koop/[^"/]+/(?P<no>\d+)/[^"]*)"',
        "https://www.leximmo.be/nl/te-huur-te-koop/")},
    "meeusen": {"ad": "Meeusen", "liste": "https://www.meeusenvastgoed.be/te-koop", "oku": liste(
        r'href="(https://www\.meeusenvastgoed\.be/te-koop/(?P<no>\d+)-[^"]*)"',
        "https://www.meeusenvastgoed.be/te-koop")},
    "copandi": {"ad": "Copandi", "liste": "https://copandi.be/te-koop", "oku": copandi},
    # Coprimmo: liste sayfasi bos gelir; ana sayfadaki "Nieuwste aanbod" okunur. goal=1 kiralik demek.
    "coprimmo": {"ad": "Coprimmo", "liste": "https://www.coprimmo.be/nl/te-koop", "oku": liste(
        r'href="(/nl/component/properties/\?id=(?P<no>\d+)&amp;view=detail(?!&amp;goal=1)[^"]*)"',
        "https://www.coprimmo.be/nl/")},
    "dewaele": {"ad": "Dewaele", "liste": "https://www.dewaele.com/nl/te-koop",
                "oku": liste_ve_sitemap(
                    r'href="(/nl/te-koop/\d[^"]*-(?P<no>\d+))"',
                    "https://www.dewaele.com/nl/te-koop",
                    "https://www.dewaele.com/nl/sitemap_properties.xml?page=1",
                    r"<loc>(https://www\.dewaele\.com/nl/te-koop/\d[^<]*-(?P<no>\d+))</loc>")},
    "immodelaet": {"ad": "Immo De Laet", "liste": "https://www.immodelaet.be/aanbod?te=koop",
                   "oku": immodelaet},
    "immoscoop": {"ad": "Immoscoop",
                  "liste": "https://www.immoscoop.be/zoeken/te-koop/antwerpen", "oku": liste(
                      r'href="(/te-koop/\d{4}-[a-z0-9-]+/(?P<no>[0-9A-Z]+))"',
                      "https://www.immoscoop.be/zoeken/te-koop/antwerpen",
                      "https://www.immoscoop.be/zoeken/te-koop/antwerpen?page=2")},
    "vastgoedchase": {"ad": "Vastgoed Chase", "liste": "https://www.vastgoedchase.be/nl/te-koop",
                      "oku": liste(r'href="(/nl/te-koop/(?P<no>\d+)/[^"]*)"',
                                   "https://www.vastgoedchase.be/nl/te-koop")},
    "jamar": {"ad": "Jamar", "liste": "https://jamar.immo/te-koop/", "oku": liste(
        r'href="(https://jamar\.immo/te-koop/(?P<no>[^"/]+)/)"', "https://jamar.immo/te-koop/")},
}


# Ilan sayfasinin altindaki "benzer ilanlar" bolumu baska evlerin bilgisidir
BENZER_RE = re.compile(r"\| (?:Gelijkaardige|Vergelijkbare|Gerelateerde|Misschien ook|Andere panden|"
                       r"Bekijk ook|Ook interessant)", re.I)
# "voortuin" ve "tuinhuis" bahce sayilmaz; "stadstuin" ve "tuintje" sayilir
TUIN_RE = re.compile(r"(?<!voor)(?<!kinder)(?<!winter)tuin(?:tje|en)?\b", re.I)
TUIN_YOK_RE = re.compile(r"\b(?:geen|zonder)\s+(?:\w+\s+)?tuin\b|\btuin\s*[|:]+\s*nee[n]?\b", re.I)


def tuin_bul(metin):
    """True: tuin var, False: yok diyor, None: ilanda yazmiyor."""
    kalan = TUIN_YOK_RE.sub(" ", metin)
    if TUIN_RE.search(kalan):
        return True
    return False if kalan != metin else None


def ayrinti_ekle(bilgi):
    """Ilan sayfasini acar: tuin bilgisini ve listede eksik kalanlari okur."""
    sayfa = getir(bilgi["url"])
    m = re.search(r"<title>([^<]*)", sayfa)
    baslik = html.unescape(m.group(1)).strip() if m else ""
    govde = " | ".join(duz_metin(sayfa[max(sayfa.find("<body"), 0):]))
    govde = BENZER_RE.split(govde)[0]
    # Meeusen aciklamayi sadece meta etiketine yazar
    meta = " | ".join(html.unescape(x) for x in re.findall(
        r'<meta[^>]*(?:name|property)="(?:og:)?description"[^>]*content="([^"]*)"', sayfa))
    yeni = dict(bilgi, tuin=tuin_bul(f"{baslik} | {bilgi['baslik']} | {meta} | {govde}"))
    if not bilgi.get("eksik"):
        return yeni
    p = POSTCODE_RE.search(baslik)
    fiyatlar = [f for f in (fiyat_bul(x.group(0)) for x in FIYAT_RE.finditer(govde)) if f and f >= 20000]
    s = SLAAPKAMER_RE.search(govde)
    yeni.update(baslik=(baslik or bilgi["baslik"])[:90], eksik=False,
                postcode=bilgi["postcode"] or (int(p.group(1)) if p else None),
                fiyat=bilgi["fiyat"] or (fiyatlar[0] if fiyatlar else None),
                slaapkamer=bilgi["slaapkamer"] or (int(s.group(1)) if s else None))
    return yeni
