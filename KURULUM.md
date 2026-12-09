# Verlimmo yeni ilan alarmı

## 1. iPhone
1. App Store'dan **ntfy** uygulamasını kur (ücretsiz, hesap gerekmez).
2. Uygulamayı aç ve **+** düğmesine bas. Konu adı olarak `ntfy_konu.txt` dosyasındaki değeri yaz (depoda yer almaz).
3. Bildirim iznini ver.

> Bu konu adını bilen herkes bildirimleri görebilir. Adı başkasıyla paylaşma.

## 2a. Bulutta (GitHub Actions, bilgisayar gerekmez)
- `.github/workflows/kontrol.yml` iş akışı her 5 dakikada bir betiği çalıştırır. Görülen ilanlar depoya kaydedilir.
- Konu adı depoda yer almaz. `NTFY_TOPIC` adlı bir GitHub Secret olarak saklanır.
- Depo **public** olmalı: private depolarda aylık ücretsiz dakika 5 dakikalık kontrole yetmez.
- GitHub zamanlanmış işleri bazen 5–15 dakika geciktirir.
- Depoda 60 gün hiç commit olmazsa GitHub zamanlamayı durdurur. Bu olursa Actions sekmesinden yeniden etkinleştirmek gerekir.
- Elle çalıştırmak için: Actions → "Verlimmo ilan kontrolu" → Run workflow.

## 2b. Kendi bilgisayarında
Bilgisayarda **Python 3** kurulu olmalı. Ek paket gerekmez. `verlimmo-alarm` klasörünü (`ntfy_konu.txt` dahil) bilgisayara kopyala.

Önce bir kez elle çalıştır. İlk çalışmada mevcut ilanlar kaydedilir ve telefona "alarm kuruldu" bildirimi gelir:
```
python3 verlimmo_alarm.py      (Windows'ta: py verlimmo_alarm.py)
```

### Windows: her 5 dakikada bir çalıştırma
Komut İstemi'ni aç. Yolu kendi klasörüne göre düzelt:
```
schtasks /Create /SC MINUTE /MO 5 /TN "VerlimmoAlarm" /TR "pyw C:\verlimmo-alarm\verlimmo_alarm.py"
```
(`pyw` komutu siyah pencere açmadan çalışır.) Silmek için: `schtasks /Delete /TN "VerlimmoAlarm" /F`

### Linux / Mac: cron
`crontab -e` komutunu çalıştır ve şu satırı ekle:
```
*/5 * * * * cd /YOL/verlimmo-alarm && /usr/bin/python3 verlimmo_alarm.py >> alarm.log 2>&1
```

## Notlar
- Betik ana sayfadaki "Recent aanbod" bölümünü (son 15 satılık ilan) okur. Yeni bir ilan numarası görünce bildirim gönderir. Bildirime dokununca ilan sayfası açılır.
- Görülen ilanlar `gorulen_ilanlar.json` dosyasında tutulur. Bu dosya silinirse betik sıfırdan başlar.
- Site tasarımı değişir ve ilanlar okunamaz hale gelirse bir kez uyarı bildirimi gelir.
- Bilgisayar açık ve internete bağlı olmalı. Uyku modunu kapatmak iyi olur.
