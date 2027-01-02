# Emlak ilan alarmı

**Takip edilen siteler (34):** Verlimmo, Livitas, Area, ERA, Heylen, Leximmo, Meeusen, Copandi, Coprimmo, Dewaele, Immo De Laet, Immoscoop, Vastgoed Chase, Jamar, Ikoon, Janssen en Janssen, Van Hoof, Via Sofie, Mondo, Immo C&S, Hans Immo, Van Reeth, Markasa, Arcasa, Walls, Home4You, Sinjoor, City Immo Group, Resa, Provas, Wolf, Verlat, Domus Immobilien, Century 21 (sadece huizen in provincie Antwerpen).

**Eklenmeyenler:** Zimmo, Immopoint, Vastgoed03 ve De Boer & Partners bu tür programlara izin vermiyor. Immogy ilanlarını sadece tarayıcıda yüklüyor. Bu sitelerde sitenin kendi e-posta alarmını kullan.

## Filtre: `ayarlar.json`
| Ayar | Anlamı | Örnek |
|---|---|---|
| `postcode` | Bölge | `"2100, 2900-2999"` |
| `en_dusuk_fiyat` | En düşük fiyat | `200000` |
| `en_yuksek_fiyat` | En yüksek fiyat | `350000` |
| `en_az_slaapkamer` | En az slaapkamer sayısı | `2` |
| `tipler` | Ev tipi: `huis`, `appartement`, `diger` | `["huis"]` |
| `tuin_gerekli` | "Tuin yok" yazan ilanı eler. Tuin yazmıyorsa ilan notla gelir | `true` |

`null` "filtre yok" demektir. Bir ilanda fiyat, tip ya da slaapkamer yazmıyorsa ilan yine bildirilir.

## 1. Telefon (bildirim alacak herkes aynısını yapar)
1. App Store'dan (Android'de Play Store) **ntfy** uygulamasını kur (ücretsiz, hesap gerekmez).
2. Uygulamayı aç ve **+** düğmesine bas. Konu adı olarak `ntfy_konu.txt` dosyasındaki değeri yaz (depoda yer almaz).
3. Bildirim iznini ver.

> Bu konu adını bilen herkes bildirimleri görebilir. Adı sadece bildirim alacak kişilerle paylaş.

## 2a. Bulutta (GitHub Actions, bilgisayar gerekmez)
- `.github/workflows/kontrol.yml` iş akışı betiği 15 dakikada bir çalıştırmayı dener. Görülen ilanlar depoya kaydedilir.
- Konu adı depoda yer almaz. `NTFY_TOPIC` adlı bir GitHub Secret olarak saklanır.
- Depo **public** olmalı: private depolarda aylık ücretsiz dakika bu sıklıkta kontrole yetmez.
- GitHub zamanı garanti etmez. Aralık 2026'da çalışmalar arasında 4–11 saat geçtiği görüldü.
- Bu yüzden cron-job.org'daki "Emlak alarm" kaydı iş akışını 30 dakikada bir başlatır. Kullandığı GitHub token'ı (`emlak-alarm`) 2 Ocak 2028'de biter; o zaman yenisi oluşturulup cron-job.org'daki `Authorization` satırına yazılmalı.
- Depoda 60 gün hiç commit olmazsa GitHub zamanlamayı durdurur. Bu olursa Actions sekmesinden yeniden etkinleştirmek gerekir.
- Elle çalıştırmak için: Actions → "Emlak ilan kontrolu" → Run workflow.

## 2b. Kendi bilgisayarında
Bilgisayarda **Python 3** kurulu olmalı. Ek paket gerekmez. `verlimmo-alarm` klasörünü (`ntfy_konu.txt` dahil) bilgisayara kopyala.

Önce bir kez elle çalıştır. İlk çalışmada mevcut ilanlar kaydedilir ve telefona "alarm kuruldu" bildirimi gelir:
```
python3 alarm.py      (Windows'ta: py alarm.py)
```

### Windows: her 15 dakikada bir çalıştırma
Komut İstemi'ni aç. Yolu kendi klasörüne göre düzelt:
```
schtasks /Create /SC MINUTE /MO 15 /TN "VerlimmoAlarm" /TR "pyw C:\verlimmo-alarm\alarm.py"
```
(`pyw` komutu siyah pencere açmadan çalışır.) Silmek için: `schtasks /Delete /TN "VerlimmoAlarm" /F`

### Linux / Mac: cron
`crontab -e` komutunu çalıştır ve şu satırı ekle:
```
*/15 * * * * cd /YOL/verlimmo-alarm && /usr/bin/python3 alarm.py >> alarm.log 2>&1
```

## Notlar
- Betik her sitenin satılık listesini okur. Yeni bir ilan görünce bildirim gönderir. Bildirime dokununca ilan sayfası açılır.
- Bilinen bir ilanın fiyatı düşer ve yeni fiyat filtreye uyarsa "fiyat düştü" bildirimi gelir. Bu, sadece betiğin okuduğu liste sayfalarında görünen ilanlar için çalışır.
- Görülen ilanlar `gorulen_ilanlar.json` dosyasında tutulur. Bu dosya silinirse betik sıfırdan başlar.
- Bir site art arda 3 kez okunamazsa o site için bir kez uyarı gelir. Diğer siteler çalışmaya devam eder.
- Bir sitede aynı anda 10'dan fazla yeni ilan görünürse tek bir özet bildirimi gelir.
- Site eklemek ya da çıkarmak için `siteler.py` içindeki `SITELER` listesini düzenle. Test: `python3 -m unittest`.
- Kendi bilgisayarında çalıştırıyorsan bilgisayar açık ve internete bağlı olmalı.
