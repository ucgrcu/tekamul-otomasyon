import os
import io
import json
import datetime
from zoneinfo import ZoneInfo
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaFileUpload

# 1. GOOGLE DRIVE BAĞLANTISI
drive_key_json = os.environ.get("GOOGLE_DRIVE_KEY")
if not drive_key_json:
    raise ValueError("GOOGLE_DRIVE_KEY bulunamadi! Secrets ayarini kontrol edin.")

drive_scope = "https://" + "w" * 3 + ".googleapis" + ".com/auth/drive"
creds_info = json.loads(drive_key_json)
creds = service_account.Credentials.from_service_account_info(creds_info, scopes=[drive_scope])
drive_service = build("drive", "v3", credentials=creds)

tr_saati = datetime.datetime.now(ZoneInfo("Europe/Istanbul"))
print(f"[{tr_saati.strftime('%Y-%m-%d %H:%M')}] Tekamul Mahfili 7/24 Otomasyon Motoru Basladi.")

# YARDIMCI DRIVE FONKSİYONLARI
def drive_dosya_bul(dosya_adi: str, ebeveyn_id: str = None):
    sorgu = f"name = '{dosya_adi}' and trashed = false"
    if ebeveyn_id:
        sorgu += f" and '{ebeveyn_id}' in parents"
    res = drive_service.files().list(q=sorgu, fields="files(id, name, mimeType)").execute()
    dosyalar = res.get("files", [])
    return dosyalar[0] if dosyalar else None

def drive_dosya_indir(dosya_id: str, yerel_yol: str):
    request = drive_service.files().get_media(fileId=dosya_id)
    fh = io.FileIO(yerel_yol, "wb")
    downloader = MediaIoBaseDownload(fh, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()

def drive_dosya_guncelle(dosya_id: str, yerel_yol: str, mime_type: str = "application/json"):
    media = MediaFileUpload(yerel_yol, mimetype=mime_type, resumable=True)
    drive_service.files().update(fileId=dosya_id, media_body=media).execute()

# ---------------------------------------------------------
# ADIM 1: YORUM BOTU SENKRONİZASYONU VE KUYRUK İŞLEME
# ---------------------------------------------------------
print("\n--- [ADIM 1] Yorum Botu & Hafiza Senkronizasyonu ---")
senkron_dosyalar = ["gemini_yorum_botu.py", "sohbet_hafizasi.json", "yorum_kuyrugu.json"]
dosya_id_haritasi = {}

for ad in senkron_dosyalar:
    bilgi = drive_dosya_bul(ad)
    if bilgi:
        dosya_id_haritasi[ad] = bilgi["id"]
        drive_dosya_indir(bilgi["id"], ad)
        print(f"📥 Drive'dan indirildi: {ad}")
    else:
        print(f"⚠️ Drive'da bulunamadi (yetki/paylasim kontrol edin): {ad}")

if "gemini_yorum_botu.py" in dosya_id_haritasi and os.path.exists("yorum_kuyrugu.json"):
    import gemini_yorum_botu
    
    with open("yorum_kuyrugu.json", "r", encoding="utf-8") as f:
        kuyruk = json.load(f)

    degisiklik_var = False
    simdi_str = tr_saati.strftime("%Y-%m-%d %H:%M:%S")

    for kayit in kuyruk:
        if kayit.get("durum") == "bekliyor" and kayit.get("planlanan_zaman", "") <= simdi_str:
            platform = kayit["platform"]
            print(f"💬 Yanit zamani geldi -> [{platform}] @{kayit['kullanici_adi']}: {kayit['cevap_metni']}")
            
            # NOT: Sosyal medya API anahtarları eklendiğinde buraya ilgili platformun POST isteği bağlanacak.
            # Şimdilik kuyruk akışını doğrulamak için 'api_bekleniyor' olarak işaretliyoruz:
            kayit["durum"] = "api_bekleniyor"
            kayit["islenme_zamani"] = simdi_str
            degisiklik_var = True

    if degisiklik_var:
        with open("yorum_kuyrugu.json", "w", encoding="utf-8") as f:
            json.dump(kuyruk, f, ensure_ascii=False, indent=2)
        drive_dosya_guncelle(dosya_id_haritasi["yorum_kuyrugu.json"], "yorum_kuyrugu.json")
        print("📤 Güncel yorum_kuyrugu.json Drive'a kaydedildi.")

    if "sohbet_hafizasi.json" in dosya_id_haritasi and os.path.exists("sohbet_hafizasi.json"):
        drive_dosya_guncelle(dosya_id_haritasi["sohbet_hafizasi.json"], "sohbet_hafizasi.json")

# ---------------------------------------------------------
# ADIM 2: ZAMANLANMIŞ VİDEO PAYLAŞIM KUYRUĞU KONTROLÜ
# ---------------------------------------------------------
print("\n--- [ADIM 2] Yayin Kuyrugu Kontrolu ---")
# Günlük yayın saatleri (TR Saati)
YAYIN_SAATLERI = ["12:00", "18:00", "21:00"]
su_anki_saat_dk = tr_saati.strftime("%H:%M")

kuyruk_klasoru = drive_dosya_bul("tekamul_yayin_kuyrugu")
if kuyruk_klasoru:
    alt_klasorler = drive_service.files().list(
        q=f"'{kuyruk_klasoru['id']}' in parents and trashed = false",
        fields="files(id, name)"
    ).execute().get("files", [])

    for klasor in alt_klasorler:
        videolar = drive_service.files().list(
            q=f"'{klasor['id']}' in parents and trashed = false and mimeType contains 'video/'",
            fields="files(id, name, createdTime)",
            orderBy="createdTime asc"
        ).execute().get("files", [])
        print(f"📁 {klasor['name'].upper()} kuyrugunda bekleyen video: {len(videolar)} adet")
        if videolar:
            print(f"   -> Siradaki video: {videolar[0]['name']}")
else:
    print("⚠️ 'tekamul_yayin_kuyrugu' klasoru Drive'da bulunamadi.")

print("\n✅ Otomasyon dongusu basariyla tamamlandi.")
import os
import json
import datetime
from zoneinfo import ZoneInfo
from google.oauth2 import service_account
from googleapiclient.discovery import build

drive_key_json = os.environ.get("GOOGLE_DRIVE_KEY")
if not drive_key_json:
    raise ValueError("GOOGLE_DRIVE_KEY bulunamadi! Secrets ayarini kontrol edin.")

# URL'nin otomatik kisalmamasi icin iki parca birlestiriliyor
drive_scope = "https://" + "w" * 3 + ".googleapis" + ".com/auth/drive"

creds_info = json.loads(drive_key_json)
creds = service_account.Credentials.from_service_account_info(
    creds_info, scopes=[drive_scope]
)
drive_service = build("drive", "v3", credentials=creds)

tr_saati = datetime.datetime.now(ZoneInfo("Europe/Istanbul"))
print(f"[{tr_saati.strftime('%Y-%m-%d %H:%M')}] Tekamul Mahfili otomasyonu uyandi.")

results = drive_service.files().list(
    pageSize=20, fields="files(id, name, mimeType)"
).execute()
dosyalar = results.get("files", [])

print(f"Drive baglantisi basarili! Erisilebilen dosya/klasor sayisi: {len(dosyalar)}")
for d in dosyalar:
    print(f" - {d['name']} (ID: {d['id']})")
