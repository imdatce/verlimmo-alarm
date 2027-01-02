"""Provincie Antwerpen: gemeente ve deelgemeente adlarindan posta kodu bulma.

Bazi siteler ilan kartinda posta kodu yerine sadece gemeente adi yazar. Baska
bolgelerde de bulunan adlar (Halle, Vorst) bilerek listede yok: onlarin posta
kodu ilan sayfasindan okunur.
"""
import re
import unicodedata

_LISTE = """
2000 Antwerpen; 2040 Berendrecht, Lillo, Zandvliet; 2070 Burcht, Zwijndrecht; 2100 Deurne;
2110 Wijnegem; 2140 Borgerhout; 2150 Borsbeek; 2160 Wommelgem; 2170 Merksem; 2180 Ekeren;
2200 Herentals, Morkhoven, Noorderwijk; 2220 Hallaar, Heist-op-den-Berg; 2221 Booischot;
2222 Itegem, Wiekevorst; 2223 Schriek; 2230 Herselt, Ramsel; 2235 Houtvenne, Hulshout, Westmeerbeek;
2240 Massenhoven, Viersel, Zandhoven; 2242 Pulderbos; 2243 Pulle; 2250 Olen;
2260 Oevel, Tongerlo, Westerlo, Zoerle-Parwijs; 2270 Herenthout;
2275 Gierle, Lille, Poederlee, Wechelderzande; 2280 Grobbendonk; 2288 Bouwel; 2290 Vorselaar;
2300 Turnhout; 2310 Rijkevorsel; 2320 Hoogstraten; 2321 Meer; 2322 Minderhout; 2323 Wortel;
2328 Meerle; 2330 Merksplas; 2340 Beerse, Vlimmeren; 2350 Vosselaar; 2360 Oud-Turnhout;
2370 Arendonk; 2380 Ravels; 2381 Weelde; 2382 Poppel; 2387 Baarle-Hertog;
2390 Malle, Oostmalle, Westmalle; 2400 Mol; 2430 Eindhout, Laakdal; 2431 Varendonk, Veerle;
2440 Geel; 2450 Meerhout; 2460 Kasterlee, Lichtaart, Tielen; 2470 Retie; 2480 Dessel; 2490 Balen;
2491 Olmen; 2500 Koningshooikt, Lier; 2520 Broechem, Emblem, Oelegem, Ranst; 2530 Boechout;
2531 Vremde; 2540 Hove; 2547 Lint; 2550 Kontich, Waarloos; 2560 Bevel, Kessel, Nijlen; 2570 Duffel;
2580 Beerzel, Putte; 2590 Berlaar, Gestel; 2600 Berchem; 2610 Wilrijk; 2620 Hemiksem; 2627 Schelle;
2630 Aartselaar; 2640 Mortsel; 2650 Edegem; 2660 Hoboken; 2800 Mechelen, Walem; 2801 Heffen;
2811 Hombeek, Leest; 2812 Muizen; 2820 Bonheiden, Rijmenam;
2830 Blaasveld, Heindonk, Tisselt, Willebroek; 2840 Reet, Rumst, Terhagen; 2845 Niel; 2850 Boom;
2860 Sint-Katelijne-Waver; 2861 Onze-Lieve-Vrouw-Waver;
2870 Breendonk, Liezele, Puurs, Puurs-Sint-Amands, Ruisbroek; 2880 Bornem, Hingene, Mariekerke, Weert;
2890 Lippelo, Oppuurs, Sint-Amands; 2900 Schoten; 2910 Essen; 2920 Kalmthout; 2930 Brasschaat;
2940 Hoevenen, Stabroek; 2950 Kapellen; 2960 Brecht, Sint-Job, Sint-Job-in-'t-Goor, Sint-Lenaarts;
2970 Schilde, 's-Gravenwezel; 2980 Zoersel; 2990 Gooreind, Loenhout, Wuustwezel
"""


def sade(ad):
    """"Sint-Job-in-'t-Goor" -> "sint-job-in-t-goor" """
    ad = unicodedata.normalize("NFKD", ad).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]+", "-", ad.replace("'", "")).strip("-")


POSTCODELAR = {sade(ad): int(kod) for kod, adlar in
               (x.strip().split(" ", 1) for x in _LISTE.split(";")) for ad in adlar.split(",")}


def gemeente_postcode(ad):
    """Bilinmeyen gemeente icin None. "mechelen-hombeek" gibi adlarda son kisma bakar."""
    parcalar = sade(ad).split("-")
    return next((POSTCODELAR[x] for i in range(len(parcalar))
                 if (x := "-".join(parcalar[i:])) in POSTCODELAR), None)
