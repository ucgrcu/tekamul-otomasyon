import os
import io
import json
import datetime
from zoneinfo import ZoneInfo
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaFileUpload

# 1. GOOGLE DRIVE BAĞLANTISI
drive_key_json = os.environ.get("GOOGLE_DRIVE_KEY")
if not drive_key_json:
    raise ValueError("GOOGLE_DRIVE_KEY bulunamadi! Secrets ayarini kontrol edin.")

drive_scope = "".join(["https://", "w" * 3, ".googleapis", ".com/auth/drive"])
creds_info = json.loads(drive_key_json)
drive_creds = service_account.Credentials.from_service_account_info(creds_info, scopes=[drive_scope])
drive_service = build("drive", "v3", credentials=drive_creds)

tr_saati = datetime.datetime.now(ZoneInfo("Europe/Istanbul"))
print(f"[{tr_saati.strftime('%Y-%m-%d %H:%M')}] Tekamul Mahfili 7/24 Otomasyon Motoru Basladi.")

# 2. YOUTUBE BAĞLANTISI
def youtube_servisi_olustur():
    yt_id = os.environ.get("YOUTUBE_CLIENT_ID")
    yt_secret = os.environ.get("YOUTUBE_CLIENT_SECRET")
    yt_refresh = os.environ.get("YOUTUBE_REFRESH_TOKEN")
    if not (yt_id and yt_secret and yt_refresh):
        return None
    
    token_uri = "".join(["https://oauth2.", "googleapis", ".com/token"])
    yt_creds = Credentials(
        token=None,
        refresh_token=yt_refresh.strip(),
        token_uri=token_uri,
        client_id=yt_id.strip(),
        client_secret=yt_secret.strip()
    )
    yt_creds.refresh(Request())
    return build("youtube", "v3", credentials=yt_creds)

youtube_service = youtube_servisi_olustur()
if youtube_service:
    print("✅ YouTube Data API v3 baglantisi aktif!")
else:
    print("⚠️ YouTube Secrets eksik, YouTube islemleri atlanacak.")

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
# ADIM 1: YORUM BOTU SENKRONİZASYONU VE YOUTUBE YORUMLARI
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

if "gemini_yorum_botu.py" in dosya_id_haritasi and os.path.exists("yorum_kuyrugu.json"):
    import gemini_yorum_botu
    
    with open("yorum_kuyrugu.json", "r", encoding="utf-8") as f:
        kuyruk = json.load(f)

    islenen_yorum_idler = {k.get("yorum_id") for k in kuyruk}
    degisiklik_var = False

    if youtube_service:
        try:
            kanal_res = youtube_service.channels().list(part="contentDetails,snippet", mine=True).execute()
            if kanal_res.get("items"):
                kanal_id = kanal_res["items"][0]["id"]
                kanal_adi = kanal_res["items"][0]["snippet"]["title"]
                print(f"📺 Bagli YouTube Kanali: {kanal_adi} ({kanal_id})")

                yorum_res = youtube_service.commentThreads().list(
                    part="snippet",
                    allThreadsRelatedToChannelId=kanal_id,
                    maxResults=20,
                    order="time"
                ).execute()

                for item in yorum_res.get("items", []):
                    top_comment = item["snippet"]["topLevelComment"]
                    yorum_id = top_comment["id"]
                    snippet = top_comment["snippet"]
                    yazar_kanal_id = snippet.get("authorChannelId", {}).get("value", "")

                    if yazar_kanal_id != kanal_id and yorum_id not in islenen_yorum_idler:
                        video_id = snippet.get("videoId", "genel")
                        yazar_adi = snippet.get("authorDisplayName", "izleyici").lstrip("@")
                        yorum_metni = snippet.get("textOriginal", "")

                        print(f"🆕 Yeni YouTube yorumu bulundu -> @{yazar_adi}: {yorum_metni[:50]}...")
                        kayit = gemini_yorum_botu.kuyruga_ekle(
                            platform="youtube",
                            video_id=video_id,
                            yorum_id=yorum_id,
                            video_konusu="Tekamül Mahfili Felsefe & Bilgelik Shorts",
                            kullanici_adi=yazar_adi,
                            yorum_metni=yorum_metni
                        )
                        islenen_yorum_idler.add(yorum_id)
                        if kayit:
                            degisiklik_var = True
        except Exception as e:
            print(f"⚠️ YouTube yorum tarama hatasi: {e}")

    with open("yorum_kuyrugu.json", "r", encoding="utf-8") as f:
        kuyruk = json.load(f)

    simdi_str = tr_saati.strftime("%Y-%m-%d %H:%M:%S")
    for kayit in kuyruk:
        if kayit.get("durum") == "bekliyor" and kayit.get("planlanan_zaman", "") <= simdi_str:
            platform = kayit["platform"]
            if platform == "youtube" and youtube_service:
                try:
                    youtube_service.comments().insert(
                        part="snippet",
                        body={
                            "snippet": {
                                "parentId": kayit["yorum_id"],
                                "textOriginal": kayit["cevap_metni"]
                            }
                        }
                    ).execute()
                    kayit["durum"] = "gonderildi"
                    kayit["gonderim_zamani"] = simdi_str
                    degisiklik_var = True
                    print(f"✅ YouTube yaniti gonderildi -> @{kayit['kullanici_adi']}")
                except Exception as e:
                    print(f"❌ YouTube yanit gonderme hatasi: {e}")

    if degisiklik_var:
        with open("yorum_kuyrugu.json", "w", encoding="utf-8") as f:
            json.dump(kuyruk, f, ensure_ascii=False, indent=2)
        drive_dosya_guncelle(dosya_id_haritasi["yorum_kuyrugu.json"], "yorum_kuyrugu.json")
        print("📤 Güncel yorum_kuyrugu.json Drive'a kaydedildi.")

    if "sohbet_hafizasi.json" in dosya_id_haritasi and os.path.exists("sohbet_hafizasi.json"):
        drive_dosya_guncelle(dosya_id_haritasi["sohbet_hafizasi.json"], "sohbet_hafizasi.json")

# ---------------------------------------------------------
# ADIM 2: ZAMANLANMIŞ VİDEO PAYLAŞIM KUYRUĞU
# ---------------------------------------------------------
print("\n--- [ADIM 2] Yayin Kuyrugu Kontrolu ---")
YAYIN_SAATLERI = [12, 18, 21]
yayin_penceresi_aktif = (tr_saati.hour in YAYIN_SAATLERI) and (tr_saati.minute < 15)

kuyruk_klasoru = drive_dosya_bul("tekamul_yayin_kuyrugu")
if kuyruk_klasoru:
    alt_klasorler = drive_service.files().list(
        q=f"'{kuyruk_klasoru['id']}' in parents and trashed = false",
        fields="files(id, name)"
    ).execute().get("files", [])

    for klasor in alt_klasorler:
        plat_adi = klasor["name"].lower()
        videolar = drive_service.files().list(
            q=f"'{klasor['id']}' in parents and trashed = false and mimeType contains 'video/'",
            fields="files(id, name, description, createdTime)",
            orderBy="createdTime asc"
        ).execute().get("files", [])
        print(f"📁 {plat_adi.upper()} kuyrugunda bekleyen video: {len(videolar)} adet")

        if yayin_penceresi_aktif and videolar and plat_adi == "youtube" and youtube_service:
            hedef_video = videolar[0]
            yerel_video_yolu = "yuklenecek_shorts.mp4"
            meta_dosya_adi = os.path.splitext(hedef_video["name"])[0] + ".json"
            print(f"🚀 Yayin saati geldi! YouTube'a yukleniyor: {hedef_video['name']}")
            try:
                drive_dosya_indir(hedef_video["id"], yerel_video_yolu)
                
                # Videoya ait .json bilgi kartını kontrol et
                baslik = os.path.splitext(hedef_video["name"])[0].replace("_", " ")[:80] + " | @tekamuliyet #Shorts"
                aciklama = "Tekamül Mahfili | @tekamuliyet #shorts #felsefe #tekamuliyet"
                meta_dosya = drive_dosya_bul(meta_dosya_adi, klasor["id"])
                if meta_dosya:
                    drive_dosya_indir(meta_dosya["id"], "video_meta.json")
                    with open("video_meta.json", "r", encoding="utf-8") as mf:
                        meta = json.load(mf)
                    baslik = meta.get("baslik", baslik)[:100]
                    aciklama = meta.get("aciklama", aciklama)

                body = {
                    "snippet": {
                        "title": baslik,
                        "description": aciklama,
                        "tags": ["felsefe", "bilgelik", "stoacılık", "tekamül mahfili", "tekamuliyet", "shorts"],
                        "categoryId": "27"
                    },
                    "status": {
                        "privacyStatus": "public",
                        "selfDeclaredMadeForKids": False
                    }
                }
                media = MediaFileUpload(yerel_video_yolu, mimetype="video/mp4", resumable=True)
                yukleme_res = youtube_service.videos().insert(part="snippet,status", body=body, media_body=media).execute()
                print(f"🎉 YouTube Shorts yayinlandi! Video ID: {yukleme_res.get('id')}")

                drive_service.files().update(fileId=hedef_video["id"], body={"trashed": True}).execute()
                if meta_dosya:
                    drive_service.files().update(fileId=meta_dosya["id"], body={"trashed": True}).execute()
                if os.path.exists(yerel_video_yolu):
                    os.remove(yerel_video_yolu)
            except Exception as e:
                print(f"❌ YouTube video yukleme hatasi: {e}")

print("\n✅ Otomasyon dongusu basariyla tamamlandi.")
