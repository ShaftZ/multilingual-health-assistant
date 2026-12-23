# Sağlık Asistanı

Çok dilli (TR / DE / EN) sesli sağlık asistanı. Aşama 1: altyapı, veri modeli, alan şifrelemesi. Aşama 2: kimlik doğrulama ve sağlık verisi API'leri.

## Çalıştırma

İlk seferde anahtarları üret (var olanların üzerine yazmaz):

```powershell
python scripts/init_secrets.py
```

```powershell
docker compose up --build
```

Arayüz: http://localhost:3000, API sağlık kontrolü: http://localhost:8000/health/ready

`secrets/` klasörü git'e girmez. `secrets/kek_keyring` kaybolursa şifreli veriler geri getirilemez.

## Sesli asistan

Konuşma tanıma kendi sunucumuzda çalışır (faster-whisper). Ses kaydı diske yazılmaz. Model (yaklaşık 485 MB, huggingface.co `Systran/faster-whisper-small`) bir kez indirilir; yoksa ses ucu 503 döner.

```powershell
python -m pip install huggingface_hub
```

```powershell
python scripts/download_model.py
```

Hiçbir ölçüm onay alınmadan kaydedilmez. Acil durum ifadesi algılanınca 112 gösterilir ve yakınlara haber verilip verilmeyeceği sorulur. Mikrofon `localhost` dışında HTTPS ister.

## Acil bildirim

Gerçek bir SMS sağlayıcısı **bağlı değil**. `NOTIFIER=disabled` (varsayılan) her gönderimi başarısız, `NOTIFIER=simulated` deneme olarak işaretler. `worker` servisi bekleyen bildirimleri gönderir; Redis yalnızca uyandırma sinyalidir, asıl kuyruk veritabanındadır.

## İlaç hatırlatıcıları

`reminders` servisi 30 saniyede bir zamanı gelen dozları planlar ve Web Push gönderir. Bildirimde ilaç adı yoktur. Push, tarayıcı üreticisinin sunucusundan geçer (içerik şifreli) ve `localhost` dışında HTTPS ister. Sağlık verisi rızası geri çekilirse hatırlatmalar durur. Gerçek kullanımdan önce `VAPID_SUBJECT` ortam değişkeni kendi iletişim adresiniz olmalı. Daha önce anahtar ürettiyseniz `python scripts/init_secrets.py` komutunu tekrar çalıştırın; mevcut anahtarlar korunur, yalnızca eksik olan eklenir.

## API

Etkileşimli belge: http://localhost:8000/docs

| Uç | İş |
|---|---|
| `POST /auth/register`, `/auth/login`, `/auth/logout` | hesap ve oturum (HttpOnly çerez) |
| `GET /me`, `GET /me/export` | profil, veri dışa aktarma |
| `POST`, `DELETE /me/consent` | rıza verme, geri çekme |
| `POST /me/erase` | hesabı ve verileri silme (parola ister) |
| `POST /voice/interpret` | sesi metne ve öneriye çevirir, kayıt yapmaz |
| `/reports` | doktor raporu oluşturma, listeleme, okuma, silme |
| `/alerts` | yakınlara acil bildirim ve gönderim durumu |
| `/reminders/today`, `/reminders/{id}`, `/push/*` | günlük dozlar, onay, bildirim aboneliği |
| `/health-logs`, `/medications`, `/emergency-contacts` | ekleme, listeleme, silme |

## Testler

Veritabanı testleri `TEST_DATABASE_URL` ile verilen **boş ve atılabilir** bir PostgreSQL veritabanı ister; tanımlı değilse atlanır.

```powershell
cd backend; python -m pip install -r requirements-dev.txt; python -m pytest
```

## Henüz yok

e-posta doğrulama, parola sıfırlama, kayıt hız sınırı, rapor için FHIR dışa aktarma, uyandırma sözcüğü, gerçek SMS sağlayıcısı, acil kişi onayı, ilaç uyum raporu. Gerçek hasta verisi girilmemeli.
