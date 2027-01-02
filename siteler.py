"""Takip edilen siteler ve her birinin okuma kurali.

Her sitenin bir "oku" fonksiyonu vardir. Bu fonksiyon {ilan_no: ilan} dondurur.
Bir ilan: url, baslik, adres, fiyat (sayi ya da None), postcode, slaapkamer.

Bilerek eklenmeyenler (site kendi robots.txt dosyasinda bu tur programlara
izin vermiyor ya da erisim engelleniyor): zimmo.be, immopoint.be, vastgoed03.be,
deboerenpartners.be. immogy.be ise ilanlari sayfaya ancak tarayicida yukler.
"""
import html
import json
import re
import urllib.request
from urllib.parse import quote, urljoin

from gemeenten import gemeente_postcode, sade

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
# Kartin altindaki sayfa basliklari: "Niet gevonden wat u zocht? Blijf op de hoogte"
BASLIK_DEGIL_RE = re.compile(r"cookie|op de hoogte|vertel ons|handige links|niet gevonden", re.I)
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
                   if b and "€" not in b and not BASLIK_DEGIL_RE.search(b)), "") or slug_basligi(url)
    s = SLAAPKAMER_RE.search(tum)
    fiyat = fiyat_bul(tum) or fiyat_bul(genis) or next(  # Leximmo € yazmaz: "320 000"
        (int(re.sub(r"\D", "", m)) for m in metinler if re.fullmatch(r"\d{2,3}(?:\s\d{3})+", m)), None)
    return ilan(url, baslik[:90], adres or (f"{p.group(1)} {p.group(2)}" if p else ""),
                fiyat,
                int(p.group(1)) if p else int(url_pc.group(1)) if url_pc else None,
                int(s.group(1)) if s else None)


# "huis te Beringen": Janssen ve Resa gemeente'yi boyle yazar
TE_YER_RE = re.compile(r"[A-Za-z -]+ te ([A-Z][A-Za-zÀ-ÿ' -]{1,40})")


def yer_ekle(bilgi, m, parca):
    """Postcode'u desendeki "pc" ya da "yer" grubundan, yoksa "huis te X" yazisindan bulur.

    Listede olmayan bir gemeente ise adi saklanir; ayrinti_ekle() posta kodunu
    ilan sayfasinda arar.
    """
    gruplar = m.groupdict()
    if gruplar.get("pc"):
        bilgi["postcode"] = int(gruplar["pc"])
        return
    yer = gruplar.get("yer") or next(
        (x.group(1) for y in duz_metin(parca)[:20] if (x := TE_YER_RE.fullmatch(y))), None)
    if yer:
        bilgi["postcode"] = gemeente_postcode(yer)
        bilgi["yer"] = sade(yer)
        bilgi["adres"] = yer.replace("-", " ").title() if yer.islower() else yer


def kartlari_oku(sayfa, taban, desen, yerli=False, kart=None):
    """desen: tam baglantiyi 1. grupta, ilan numarasini "no" grubunda yakalar.

    yerli: kartta posta kodu yok, gemeente adi var (bkz. yer_ekle).
    kart: fiyat baglantidan once yaziliyorsa kartin baslangicini bulan desen.
    """
    if kart:
        baslar = [m.start() for m in re.finditer(kart, sayfa)]
        sonuc = {}
        for bas, son in zip(baslar, baslar[1:] + [len(sayfa)]):
            parca = sayfa[bas:min(son, bas + 25000)]
            m = re.search(desen, parca)
            bilgi = m and karttan_ilan(urljoin(taban, html.unescape(m.group(1))), parca)
            if bilgi:
                bilgi["eksik"] = not bilgi["fiyat"] and not bilgi["adres"]
                if yerli:
                    yer_ekle(bilgi, m, parca)
                sonuc.setdefault(m.group("no"), bilgi)
        return sonuc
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
        parca = sayfa[bas: min(son, m.start() + 25000)]
        bilgi = karttan_ilan(urljoin(taban, html.unescape(m.group(1))), parca)
        if bilgi:
            # Kart bos geldiyse (Immoscoop'ta alttaki kartlar) ayrinti sonradan okunur
            bilgi["eksik"] = not bilgi["fiyat"] and not bilgi["adres"]
            if yerli:
                yer_ekle(bilgi, m, parca)
            sonuc[no] = bilgi
    return sonuc


# ---- okuma kurallari ---------------------------------------------------------
def liste(desen, *sayfalar, **secenek):
    """Duz HTML liste sayfalari. secenek: kartlari_oku()'nun yerli ve kart ayarlari."""
    def oku():
        sonuc = {}
        for url in sayfalar:
            for no, bilgi in kartlari_oku(getir(url), url, desen, **secenek).items():
                sonuc.setdefault(no, bilgi)
        return sonuc
    return oku


def sayfali(desen, ilk, sablon, azami, **secenek):
    """Ilk sayfa + sablondaki 2, 3, ... sayfalari; yeni ilan gelmeyince durur.

    Listenin sadece basi okunsaydi, ustteki evler satilinca alttan kayan eski
    ilanlar "yeni" sanilirdi.
    """
    def oku():
        sonuc = kartlari_oku(getir(ilk), ilk, desen, **secenek)
        for n in range(2, azami + 1):
            url = sablon.format(n)
            yeni = kartlari_oku(getir(url), url, desen, **secenek)
            if not set(yeni) - set(sonuc):
                break
            sonuc = {**sonuc, **{n: b for n, b in yeni.items() if n not in sonuc}}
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


def ikoon():
    """Liste sayfasinin kullandigi acik JSON adresi (satilan ve kiraliklar da icinde)."""
    sonuc = {}
    for e in json.loads(getir("https://ikoon.be/api/estates"))["data"]:
        if e.get("purposeStatus") != "te-koop":
            continue
        yer = (e.get("zipCode") or "").strip()
        sonuc[str(e["id"])] = ilan(
            e["url"], e.get("title") or "", f"{yer} - {e.get('category') or ''} -",
            int(e["priceForSorting"]) if e.get("displayPrice") and e.get("priceForSorting") else None,
            int(yer[:4]) if yer[:4].isdigit() else None, e.get("bedrooms") or None)
    return sonuc


def viasofie():
    """WordPress'in acik JSON adresi, en yeni ustte. Fiyat ilan sayfasindan okunur."""
    sonuc = {}
    for e in json.loads(getir("https://viasofie.be/wp-json/wp/v2/panden-nieuw"
                              "?per_page=50&_fields=id,link,title,class_list")):
        siniflar = list(e["class_list"])
        if "verkocht-tekoop" not in siniflar or {"verkocht-verkocht", "in-optie-verkocht"} & set(siniflar):
            continue
        baslik = html.unescape(e["title"]["rendered"])
        p = POSTCODE_RE.search(baslik) or re.search(r"-([1-9]\d{3})-[a-z]", e["link"])
        tip = next((s[len("type-woning-"):] for s in siniflar if s.startswith("type-woning-")), "")
        sonuc[str(e["id"])] = dict(ilan(e["link"], baslik, f"{baslik} - {tip} -", None,
                                        int(p.group(1)) if p else None), eksik=True)
    return sonuc


def century21():
    """Liste sayfasi tarayicida yuklenir; ilanlar sitemap'ten gelir. Sitemap'te
    fiyat yoktur, ilan sayfasindan okunur. Tum ulke oldugu icin sadece provincie
    Antwerpen'deki huizen alinir."""
    sonuc = {}
    for m in re.finditer(r"<loc>(https://www\.century21\.be/nl/pand/te-koop/huis/([^/<]+)/([^<]+))</loc>",
                         getir("https://www.century21.be/sitemap/detail-pages/sitemap-0.xml")):
        kod = gemeente_postcode(m.group(2))
        if kod:
            yer = m.group(2).replace("-", " ").title()
            sonuc[m.group(3)] = dict(ilan(m.group(1), f"Huis te koop in {yer}", yer, None, kod), eksik=True)
    return sonuc


# ---- site listesi ------------------------------------------------------------
# City Immo, Verlat ve Domus ayni altyapiyi kullanir
ZABUN = r'href="(/nl/aanbod/(?P<no>\d+)/(?![^"]*verkocht)[^"]*-in-(?P<pc>\d{4})-(?P<yer>[^"/]+))"'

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
    # ---- 2027-01-02'de eklenenler ----
    "ikoon": {"ad": "Ikoon", "liste": "https://ikoon.be/te-koop", "oku": ikoon},
    "janssen": {"ad": "Janssen en Janssen", "liste": "https://janssenenjanssen.be/vastgoed/te-koop",
                "oku": sayfali(r'href="(/vastgoed/te-koop/(?P<no>\d+)/[^"]*)"',
                               "https://janssenenjanssen.be/vastgoed/te-koop",
                               "https://janssenenjanssen.be/vastgoed/te-koop?page={}", 14, yerli=True)},
    "vanhoof": {"ad": "Van Hoof", "liste": "https://vastgoedvanhoof.be/kopen/", "oku": liste(
        r'href="(https://vastgoedvanhoof\.be/pand/(?P<no>\d+)/)"', "https://vastgoedvanhoof.be/kopen/")},
    "viasofie": {"ad": "Via Sofie", "liste": "https://viasofie.be/te-koop/", "oku": viasofie},
    "mondo": {"ad": "Mondo", "liste": "https://mondovastgoed.be/kopen", "oku": liste(
        r'href="(/aanbod/[a-z-]+/te-koop/(?P<yer>[^"/]+)-(?P<pc>\d{4})/(?P<no>[^"/]+))"',
        "https://mondovastgoed.be/kopen", yerli=True, kart=r'<[a-z]+[^>]*class="[^"]*estate-card[ "]')},
    "immocs": {"ad": "Immo C&S", "liste": "https://www.immo-cs.be/te-koop", "oku": sayfali(
        r'href="(https://www\.immo-cs\.be/[a-z0-9-]*te-koop-in-[^"/]*/(?P<no>\d+))"',
        "https://www.immo-cs.be/te-koop", "https://www.immo-cs.be/te-koop/pagina-{}", 6)},
    "hansimmo": {"ad": "Hans Immo", "liste": "https://www.hansimmo.be/te-koop", "oku": sayfali(
        r'href="(https://www\.hansimmo\.be/[a-z0-9-]*te-koop-in-(?P<yer>[^"/]*)/(?P<no>\d+))"',
        "https://www.hansimmo.be/te-koop", "https://www.hansimmo.be/te-koop/pagina-{}", 6, yerli=True)},
    "vanreeth": {"ad": "Van Reeth", "liste": "https://www.vanreethvastgoed.be/aanbod/te-koop", "oku": liste(
        r'href="(https://www\.vanreethvastgoed\.be/[a-z0-9-]*te-koop-in-(?P<yer>[^"/]*)/(?P<no>\d+))"',
        "https://www.vanreethvastgoed.be/aanbod/te-koop", yerli=True)},
    "markasa": {"ad": "Markasa", "liste": "https://www.markasa.be/nl/te-koop/", "oku": sayfali(
        r'href="(/nl/te-koop/[^"/]+/[^"/]+/[^"/]+/(?P<no>\d+)/)"',
        "https://www.markasa.be/nl/te-koop/", "https://www.markasa.be/nl/te-koop/page-{}/", 9)},
    "arcasa": {"ad": "Arcasa", "liste": "https://www.arcasa.be/te-koop", "oku": liste(
        r'href="(/te-koop/(?P<no>\d+)-[^"]*-te-koop-in-(?P<yer>[^"/]+))"',
        "https://www.arcasa.be/te-koop", yerli=True)},
    "walls": {"ad": "Walls", "liste": "https://www.walls.be/tekoop", "oku": liste(
        r'href="(/tekoop/(?P<no>\d+)/[^"]*)"', "https://www.walls.be/tekoop")},
    "home4you": {"ad": "Home4You", "liste": "https://www.home4you.be/nl/te-koop/", "oku": sayfali(
        r'href="(/nl/te-koop/(?P<yer>[^"/]+)/[^"/]+/[^"/]+/(?P<no>\d+)/)"',
        "https://www.home4you.be/nl/te-koop/", "https://www.home4you.be/nl/te-koop/page-{}/", 9, yerli=True)},
    "sinjoor": {"ad": "Sinjoor", "liste": "https://sinjoor.be/te-koop", "oku": liste(
        r'href="(/te-koop/detail/(?P<no>\d+)/[^"]*)"', "https://sinjoor.be/te-koop")},
    "cityimmo": {"ad": "City Immo Group", "liste": "https://cityimmogroup.be/nl/te-koop", "oku": liste(
        ZABUN, "https://cityimmogroup.be/nl/te-koop", yerli=True)},
    "resa": {"ad": "Resa", "liste": "https://www.resa-vastgoed.be/nl/te-koop", "oku": liste(
        r'href="(/nl/te-koop\?view=detail&amp;id=(?P<no>\d+)[^"]*)"',
        "https://www.resa-vastgoed.be/nl/te-koop", yerli=True)},
    "provas": {"ad": "Provas", "liste": "https://provas.be/tekoop", "oku": liste(
        r'href="(https://provas\.be/te-koop/(?P<no>\d+)/[^"]*)"',
        "https://provas.be/tekoop", kart=r'<div class="c-card-property"')},
    # Wolf: 5. sayfadan sonrasi satilmis ilanlar
    "wolf": {"ad": "Wolf", "liste": "https://www.wolfvastgoed.be/te-koop", "oku": sayfali(
        r"href='(/detail/te-koop-(?P<yer>[^'/]*)/(?P<no>\d+))[^']*'",
        "https://www.wolfvastgoed.be/te-koop", "https://www.wolfvastgoed.be/te-koop?pageindex={}", 5,
        yerli=True)},
    "verlat": {"ad": "Verlat", "liste": "https://verlat.be/nl/te-koop", "oku": liste(
        ZABUN, "https://verlat.be/nl/te-koop", yerli=True)},
    "domus": {"ad": "Domus Immobilien", "liste": "https://domus-immobilien.be/nl/te-koop", "oku": liste(
        ZABUN, "https://domus-immobilien.be/nl/te-koop", yerli=True)},
    "century21": {"ad": "Century 21", "liste": "https://www.century21.be/nl/te-koop/huis", "oku": century21},
}


# Ilan sayfasinin altindaki "benzer ilanlar" bolumu baska evlerin bilgisidir
BENZER_RE = re.compile(r"\| (?:Gelijkaardige|Vergelijkbare|Gerelateerde|Misschien ook|Andere panden|"
                       r"Bekijk ook|Ook interessant)", re.I)
# "voortuin" ve "tuinhuis" bahce sayilmaz; "stadstuin" ve "tuintje" sayilir
TUIN_RE = re.compile(r"(?<!voor)(?<!kinder)(?<!winter)(?<!speel)(?<!samen)(?<!volks)(?<!dieren)(?<!planten)tuin(?:tje|en)?\b", re.I)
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
    m = re.search(r"<title[^>]*>([^<]*)", sayfa)
    baslik = html.unescape(m.group(1)).strip() if m else ""
    govde = " | ".join(duz_metin(sayfa[max(sayfa.find("<body"), 0):]))
    govde = BENZER_RE.split(govde)[0]
    # Meeusen aciklamayi sadece meta etiketine yazar
    meta = " | ".join(html.unescape(x) for x in re.findall(
        r'<meta[^>]*(?:name|property)="(?:og:)?description"[^>]*content="([^"]*)"', sayfa))
    # Walls haritasindaki yakin yerler: "4.4744 | Rozentuin |"
    govde = re.sub(r"\d\.\d{5,} \| [^|]+", "", govde)
    # Century 21 menusundeki "Huis met tuin" baglantisi ilan bilgisi degildir
    govde = re.sub(r"(op uw maat \| (?:Huis|Appartement) met) tuin", r"\1", govde)
    yeni = dict(bilgi, satildi="| Prijs | Verkocht |" in govde,
                sayfa_basligi=baslik, sayfa=govde[:6000], tuin=tuin_bul(f"{baslik} | {bilgi['baslik']} | {meta} | {govde}"))
    if bilgi.get("yer") and not bilgi["postcode"]:
        p = next((p for p in re.finditer(r"(?<![\d.])([1-9]\d{3})[\s|,-]+([A-Za-zÀ-ÿ'][A-Za-zÀ-ÿ' -]+)", govde)
                  if sade(p.group(2)).startswith(bilgi["yer"])), None)
        yeni["postcode"] = int(p.group(1)) if p else None
        # Adi bilinen ama provincie Antwerpen listesinde olmayan yer (Hamme)
        yeni["bolge_disi"] = not p and bilgi["yer"] not in ("halle", "vorst")
    if not bilgi.get("eksik"):
        return yeni
    p = POSTCODE_RE.search(baslik)
    fiyatlar = [f for f in (fiyat_bul(x.group(0)) for x in FIYAT_RE.finditer(govde)) if f and f >= 20000]
    s = SLAAPKAMER_RE.search(govde)
    yeni.update(baslik=(baslik or bilgi["baslik"])[:90], eksik=False,
                postcode=yeni["postcode"] or (int(p.group(1)) if p else None),
                fiyat=bilgi["fiyat"] or fiyat_bul(baslik) or (fiyatlar[0] if fiyatlar else None),
                slaapkamer=bilgi["slaapkamer"] or (int(s.group(1)) if s else None))
    return yeni
