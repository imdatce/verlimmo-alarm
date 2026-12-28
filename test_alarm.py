"""Calistir: python3 -m unittest -v   (internete baglanmaz, bildirim gondermez)"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import alarm
import siteler


def ilan(no, **k):
    return dict(siteler.ilan(f"https://x.be/{no}", f"Huis {no}", "2100 Deurne", 300000, 2100, 3), **k)


class Alarm(unittest.TestCase):
    def setUp(self):
        k = Path(tempfile.mkdtemp())
        self.dosya, self.ayar = k / "h.json", k / "a.json"
        self.ilanlar, self.giden, self.bozuk = {}, [], set()
        def bildir(baslik, mesaj, link=None, oncelik="high"):
            if link in self.bozuk:
                raise alarm.BildirimHatasi("deneme")
            self.giden.append((baslik, link))
        def oku():
            if isinstance(self.ilanlar, Exception):
                raise self.ilanlar
            return self.ilanlar
        site = {"x": {"ad": "X", "liste": "https://x.be", "oku": oku}}
        for p in (mock.patch.object(alarm, "HAFIZA_DOSYASI", self.dosya),
                  mock.patch.object(alarm, "AYAR_DOSYASI", self.ayar),
                  mock.patch.object(alarm, "bildir", bildir),
                  mock.patch.object(alarm, "konu_adi", lambda: "deneme"),
                  mock.patch.object(siteler, "SITELER", site)):
            p.start()
            self.addCleanup(p.stop)

    def kur(self, *nolar):
        self.ilanlar = {n: ilan(n) for n in nolar}
        alarm.main()
        self.giden.clear()

    def test_ilk_calisma_tek_bildirim(self):
        self.ilanlar = {str(n): ilan(n) for n in range(50)}
        self.assertEqual(alarm.main(), 0)
        self.assertEqual(len(self.giden), 1)

    def test_yeni_ilan_bir_kez_bildirilir(self):
        self.kur("1")
        self.ilanlar["2"] = ilan("2")
        alarm.main(); alarm.main()
        self.assertEqual(self.giden, [("X: € 300.000", "https://x.be/2")])

    def test_uyari_yagmuru_yok(self):
        for bozulma in ({}, OSError("kapali")):
            with self.subTest(bozulma=bozulma):
                self.kur("1")
                self.ilanlar = bozulma
                for _ in range(8):
                    self.assertEqual(alarm.main(), 0)  # 0: workflow hafizayi kaydeder
                self.assertEqual(len(self.giden), 1)

    def test_duzelince_uyari_sifirlanir(self):
        self.kur("1")
        for _ in range(2):
            self.ilanlar = {}
            for _ in range(3):
                alarm.main()
            self.ilanlar = {"1": ilan("1")}
            alarm.main()
        self.assertEqual(len(self.giden), 2)

    def test_gonderilemeyen_tekrar_denenir_digeri_tekrarlanmaz(self):
        self.kur("1")
        self.ilanlar.update({"2": ilan("2"), "3": ilan("3")})
        self.bozuk = {"https://x.be/3"}
        self.assertEqual(alarm.main(), 1)
        self.bozuk = set()
        alarm.main()
        self.assertEqual([l for _, l in self.giden], ["https://x.be/2", "https://x.be/3"])

    def test_cok_fazla_yeni_ilan_ozetlenir(self):
        self.kur("1")
        self.ilanlar.update({str(n): ilan(n) for n in range(2, 40)})
        alarm.main(); alarm.main()
        self.assertEqual(len(self.giden), 1)

    def test_filtre(self):
        self.ayar.write_text(json.dumps({"postcode": "2000-2999", "en_dusuk_fiyat": 200000,
                                         "sadece_konut": True,
                                         "en_yuksek_fiyat": 400000, "en_az_slaapkamer": 2}))
        self.kur("1")
        self.ilanlar.update({"a": ilan("a", postcode=8400), "b": ilan("b", fiyat=500000),
                             "c": ilan("c", slaapkamer=1), "d": ilan("d", postcode=None, fiyat=None),
                             "e": ilan("e", fiyat=199000), "f": ilan("f", baslik="Garage te koop", slaapkamer=None),
                             "g": ilan("g", baslik="Appartement met garage", fiyat=200000)})
        alarm.main()
        self.assertEqual([l for _, l in self.giden], ["https://x.be/d", "https://x.be/g"])

    def test_eski_hafiza_dosyasi(self):
        self.dosya.write_text('{"gorulen": ["1", "2"], "uyari_gonderildi": false}')
        self.assertEqual(alarm.hafiza_oku()["siteler"]["verlimmo"]["gorulen"], ["1", "2"])


class Okuma(unittest.TestCase):
    def kart(self, h):
        return siteler.karttan_ilan("https://x.be/huis-te-koop/12", h)

    def test_kart(self):
        k = self.kart("<h3>Mooi huis</h3><p>Dorp 1, 2900 Schoten</p><b>€ 289.000</b><i>3 slpk</i>")
        self.assertEqual((k["baslik"], k["fiyat"], k["postcode"], k["slaapkamer"]),
                         ("Mooi huis", 289000, 2900, 3))

    def test_ayri_kutular_ve_eurosuz_fiyat(self):
        k = self.kart("<b>2170</b><b>Merksem</b><b>320 000</b>")
        self.assertEqual((k["adres"], k["fiyat"]), ("2170 Merksem", 320000))

    def test_satilmis(self):
        self.assertIsNone(self.kart("<b>Verkocht</b><b>2170 Merksem</b>"))


if __name__ == "__main__":
    unittest.main()
