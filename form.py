"""Google Form ile öğretim üyelerinden yayın/proje/patent bildirimi.

Akış:  Google Form  ->  (Apps Script, gönderimde)  "Platform" sayfası: [yanıt no, zaman, JSON]
       -> sayfa "Web'de yayınla" ile CSV olarak açılır -> cek() her gün okur -> "onay bekliyor"
       -> uygulamada onaylanınca elle eklenmiş kayıt olarak yazılır -> web sayfası güncellenir.
Formu kurmak için kurulum_kodu() çıktısı script.google.com'da bir kez çalıştırılır (Google hesabıyla).
Formda e-posta toplanmaz; yayınlanan CSV'de yalnızca yayın bilgileri bulunur.
"""
import csv
import io
import json
import re
import urllib.request

import db
import yok_client
from schema import SECENEK

HEADERS = {"User-Agent": "BAUN-CENG-akademik-cikti-takip/1.0"}

# formdaki "Ne bildirmek istiyorsunuz?" seçenekleri -> (kind, alt tür)
ISLEMLER = {
    "Yeni makale": ("makale", None),
    "Yeni bildiri": ("bildiri", None),
    "Yeni kitap": ("kitap", "Kitap"),
    "Yeni kitap bölümü": ("kitap", "Kitap Bölümü"),
    "Yeni kitap editörlüğü": ("kitap", "Kitap Editörlüğü"),
    "Yeni proje": ("proje", None),
    "Yeni patent / faydalı model": ("patent", None),
    "Mevcut bir kaydı düzeltme": ("duzeltme", None),
}
KAPSAM = {**{k: "Uluslararası" for k in ("SCI-E", "SCI", "SSCI", "AHCI", "ESCI", "Scopus", "Uluslararası Diğer")},
          "TR Dizin": "Ulusal", "Ulusal Diğer": "Ulusal"}


class FormHatasi(Exception):
    pass


# ------------------------------------------------------------------ ayarlar
def ayarlar():
    return {"form_url": db.ayar_oku("form_url", ""), "csv_url": db.ayar_oku("form_csv_url", ""),
            "son_kontrol": db.ayar_oku("form_son_kontrol", "")}


def ayar_kaydet(form_url=None, csv_url=None):
    if form_url is not None:
        form_url = form_url.strip()
        if form_url and not re.match(r"https://(docs\.google\.com/forms/|forms\.gle/)", form_url):
            raise FormHatasi("Form bağlantısı https://docs.google.com/forms/… ya da https://forms.gle/… olmalı.")
        db.ayar_yaz("form_url", form_url)
    if csv_url is not None:
        csv_url = csv_url.strip()
        if csv_url and not (csv_url.startswith("https://docs.google.com/spreadsheets/") and "output=csv" in csv_url):
            raise FormHatasi("Yanıt bağlantısı, “Web'de yayınla” penceresinde CSV seçilerek alınan "
                             "https://docs.google.com/spreadsheets/…output=csv bağlantısı olmalı.")
        db.ayar_yaz("form_csv_url", csv_url)


# ------------------------------------------------------------------ yanıtları çekme
def cek():
    """Yayınlanmış CSV'den yeni bildirimleri alır. Döndürür: yeni bildirim sayısı."""
    url = db.ayar_oku("form_csv_url", "")
    if not url:
        return 0
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=40) as r:
            metin = r.read().decode("utf-8-sig")
    except Exception as e:
        raise FormHatasi(f"Form yanıtları okunamadı: {e}")
    if metin.lstrip().startswith("<"):
        raise FormHatasi("Yanıt bağlantısı CSV döndürmedi. “Web'de yayınla”da biçim olarak CSV seçildiğinden emin olun.")
    yeni = 0
    var = set(db.form_idler())
    for satir in csv.reader(io.StringIO(metin)):
        if len(satir) < 3 or satir[0] in ("", "yanit_no") or satir[0] in var:
            continue
        try:
            veri = json.loads(satir[2])
        except json.JSONDecodeError:
            continue
        db.form_ekle(satir[0], satir[1], veri)
        yeni += 1
    db.ayar_yaz("form_son_kontrol", db.now())
    return yeni


# ------------------------------------------------------------------ onay
def _hoca_id(ad):
    k = db.tr_key(re.sub(r"\s+", " ", str(ad or "")).strip())
    for h in db.hocalar():
        if db.tr_key(f"{h['ad']} {h['soyad']}") == k:
            return h["yok_id"]
    return None


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _tarih(v):
    """Google Form tarih yanıtı '2026-05-13' -> ('13.05.2026', 2026, 5)."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(v or ""))
    if not m:
        return "", None, None
    return f"{m[3]}.{m[2]}.{m[1]}", int(m[1]), int(m[2])


def kayit_verisi(b):
    """Form bildirimini platform kaydına çevirir. Döndürür: (kind, data)."""
    v = {k: (str(x).strip() if not isinstance(x, list) else ", ".join(x)) for k, x in (b["veri"] or {}).items()}
    kind, alt = ISLEMLER.get(v.get("_islem"), (None, None))
    if not kind or kind == "duzeltme":
        raise FormHatasi("Bu bildirim yeni bir kayıt değil.")
    d = {"tur_kod": kind, "kaynak_ad": "Form", "baslik": v.get("baslik", ""), "yil": _int(v.get("yil")),
         "ay": None, "yazarlar": v.get("yazarlar", ""), "doi": v.get("doi", ""), "link": v.get("link", "")}
    if d["doi"]:
        d["doi"] = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", d["doi"], flags=re.I)
        d["link"] = d["link"] or f"https://doi.org/{d['doi']}"
    if kind == "makale":
        d.update({k: v.get(k, "") for k in ("dergi", "cilt", "sayi", "sayfa", "issn", "quartile")})
        d["tur"] = v.get("tur", "")
        d["kapsam"] = KAPSAM.get(d["tur"], "")
        d["ay"] = _int(v.get("ay"))
        if d["tur"]:
            d["indeks_onay"] = d["tur"]  # öğretim üyesinin kendi bildirdiği indeks
    elif kind == "bildiri":
        tarih, y, a = _tarih(v.get("tarih"))
        d.update({k: v.get(k, "") for k in ("etkinlik", "sehir", "ulke", "kategori", "sayfa")})
        d.update(tur=v.get("tur", ""), kapsam=v.get("tur", ""), tarih=tarih, ay=a)
        d["yil"] = d["yil"] or y
    elif kind == "kitap":
        d.update({k: v.get(k, "") for k in ("kitap_adi", "yayinevi", "editor", "isbn", "sayfa", "kapsam")})
        d.update(tur=alt, alt_tur=alt)
        if alt != "Kitap Bölümü":
            d["kitap_adi"] = d["baslik"]
    elif kind == "proje":
        bas, by, ba = _tarih(v.get("baslangic"))
        bit, bty, _ = _tarih(v.get("bitis"))
        d.update({k: v.get(k, "") for k in ("proje_no", "tur", "rol", "durum", "butce", "kurum", "ekip", "ogrenciler")})
        d.update(baslangic=bas, bitis=bit, yil=by or d["yil"], ay=ba, baslangic_yili=by, bitis_yili=bty)
    elif kind == "patent":
        d.update({k: v.get(k, "") for k in ("tur", "durum", "basvuru_no", "basvuru_sahibi", "bulus_sahibi")})
        d["ay"] = _int(v.get("ay"))
    d["atif"] = yok_client.make_citation(d)
    return kind, d


def onayla(form_id):
    """Yeni kayıt bildirimini platforma ekler; düzeltme bildirimini 'yapıldı' olarak kapatır."""
    b = db.form_al(form_id)
    if not b or b["durum"] != "bekliyor":
        raise FormHatasi("Bildirim bulunamadı ya da zaten işlenmiş.")
    if b["veri"].get("_islem") == "Mevcut bir kaydı düzeltme":
        db.form_durum(form_id, "yapildi")
        return None
    hid = _hoca_id(b["veri"].get("_hoca"))
    if not hid:
        raise FormHatasi(f"“{b['veri'].get('_hoca')}” adlı öğretim üyesi listede yok. Önce öğretim üyesini ekleyin.")
    kind, data = kayit_verisi(b)
    r = db.kayit_ekle(hid, kind, data)
    db.form_durum(form_id, "onaylandi", r["id"])
    return r


def reddet(form_id):
    b = db.form_al(form_id)
    if not b or b["durum"] != "bekliyor":
        raise FormHatasi("Bildirim bulunamadı ya da zaten işlenmiş.")
    db.form_durum(form_id, "reddedildi")


def bekleyenler():
    out = []
    for b in db.form_listesi("bekliyor"):
        v = b["veri"]
        kind = ISLEMLER.get(v.get("_islem"), (None,))[0]
        out.append({**b, "kind": kind, "hoca_var": bool(_hoca_id(v.get("_hoca")))})
    return out


# ------------------------------------------------------------------ Apps Script kurulum kodu
def kurulum_kodu():
    from kunye import _baslik_harf
    hocalar = sorted((f"{h['ad']} {_baslik_harf(h['soyad'])}" for h in db.hocalar(sadece_aktif=True)),
                     key=db.tr_key)
    sec = {"indeks": [x for x in SECENEK["makale_tur"] if x != "Diğer"], "kapsam": SECENEK["kapsam"],
           "kategori": SECENEK["bildiri_kategori"], "kitapKapsam": SECENEK["kapsam"],
           "projeTur": SECENEK["proje_tur"], "rol": SECENEK["proje_rol"], "durum": SECENEK["durum"],
           "patentTur": SECENEK["patent_tur"], "q": ["Q1", "Q2", "Q3", "Q4"]}
    with open(__file__.replace("form.py", "form_kurulum.gs"), encoding="utf-8") as f:
        sablon = f.read()
    return (sablon.replace("/*HOCALAR*/[]", json.dumps(hocalar, ensure_ascii=False))
            .replace("/*SECENEK*/{}", json.dumps(sec, ensure_ascii=False, indent=2))
            .replace("/*ISLEMLER*/[]", json.dumps(list(ISLEMLER), ensure_ascii=False)))
