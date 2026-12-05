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
