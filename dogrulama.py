"""Doğrulama: öğretim üyesine kendi ORCID kayıtlarının Excel'i gönderilir, doldurulan dosya geri yüklenir.

Makaleler sayfası: indeksi önerilmiş (doğrulanmamış) ya da hiç girilmemiş makaleler. "Doğru indeks" öneriyle
aynıysa öneri onaylanır, farklıysa düzeltilir; her iki durumda kayıt "Doğrulandı" olur. Q (JIF) doluysa yazılır.
Bildiriler sayfası: ulusal/uluslararası ya da kategorisi (tam metin/özet) eksik bildiriler.
YÖKSİS'ten gelen kayıtlar resmî kayıt sayıldığı için dosyada yer almaz.
"""
import io

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import db
from schema import indeks_onerisi_mi

INDEKSLER = ["SCI-E", "SCI", "SSCI", "AHCI", "ESCI", "Scopus", "TR Dizin", "Alan Endeksi",
             "Uluslararası Diğer", "Ulusal Diğer", "Endekste Taranmıyor"]
QLAR = ["Q1", "Q2", "Q3", "Q4"]
KAPSAM = {**{k: "Uluslararası" for k in ("SCI-E", "SCI", "SSCI", "AHCI", "ESCI", "Scopus", "Uluslararası Diğer")},
          "TR Dizin": "Ulusal", "Ulusal Diğer": "Ulusal"}

KAPSAMLAR = ["Uluslararası", "Ulusal"]
KATEGORILER = ["Tam Metin Bildiri", "Özet Bildiri", "Poster", "Diğer"]

# (başlık, alan, genişlik, doldurulacak mı)
SUTUNLAR = [
    ("Kayıt No", "id", 9, False), ("Başlık", "baslik", 50, False), ("Yıl", "yil", 7, False),
    ("Dergi", "dergi", 32, False), ("ISSN", "issn", 13, False), ("DOI / Bağlantı", "link", 30, False),
    ("Önerilen indeks", "_oneri", 15, False), ("Öneri gerekçesi", "tur_kaynagi", 40, False),
    ("Doğru indeks", "_dogru", 20, True), ("Q (JIF)", "_q", 9, True), ("Not", "_not", 24, True),
]
B_SUTUNLAR = [
    ("Kayıt No", "id", 9, False), ("Başlık", "baslik", 50, False), ("Yıl", "yil", 7, False),
    ("Etkinlik", "etkinlik", 40, False), ("Şehir", "sehir", 12, False), ("Ülke", "ulke", 12, False),
    ("DOI / Bağlantı", "link", 30, False),
    ("Ulusal / Uluslararası", "tur", 18, True), ("Kategori", "kategori", 18, True), ("Not", "_not", 24, True),
]
BASLIK_SATIRI = 5

INCE = Side(style="thin", color="999999")
KENAR = Border(left=INCE, right=INCE, top=INCE, bottom=INCE)
BASLIK_DOLGU = PatternFill("solid", fgColor="DDEBF7")
SARI = PatternFill("solid", fgColor="FFF2CC")
SARMA = Alignment(wrap_text=True, vertical="top")


class DogrulamaHatasi(Exception):
    pass


def _orcid_kaydi(r):
    return not r.get("gizli") and not r.get("manuel") and r.get("kaynak_ad") == "ORCID"


def bekliyor_mu(r):
    if not _orcid_kaydi(r):
        return False
    if r["kind"] == "makale":
        return not r.get("tur") or indeks_onerisi_mi(r)
    if r["kind"] == "bildiri":
        return not r.get("tur") or not r.get("kategori")
    return False


def bekleyenler(hoca_id=None, kind=None):
    rows = [r for r in db.kayitlar() if bekliyor_mu(r) and (hoca_id is None or r["hoca_id"] == hoca_id)
            and (kind is None or r["kind"] == kind)]
    return sorted(rows, key=lambda r: (-(r.get("yil") or 0), r.get("baslik") or ""))


def ozet():
    """[{yok_id, ad, soyad, makale, bildiri}] — yalnızca aktif öğretim üyeleri."""
    say = {}
    for r in bekleyenler():
        say.setdefault(r["hoca_id"], {"makale": 0, "bildiri": 0})[r["kind"]] += 1
    return [{"yok_id": h["yok_id"], "ad": h["ad"], "soyad": h["soyad"],
             **say.get(h["yok_id"], {"makale": 0, "bildiri": 0})}
            for h in db.hocalar(sadece_aktif=True)]


def _deger(r, alan):
    if alan == "_oneri":
        return r.get("tur") or "—"
    if alan.startswith("_"):
        return None
    if alan == "tur_kaynagi" and not r.get("tur"):
        return "Dergi, dergi listelerinde ve bölümün YÖKSİS kayıtlarında bulunamadı."
    v = r.get(alan)
    return "" if v is None else v


def _sayfa(wb, baslik, ad, aciklama, sutunlar, rows, listeler):
    ws = wb.create_sheet(baslik)
    ws["A1"] = f"BALIKESİR ÜNİVERSİTESİ – BİLGİSAYAR MÜHENDİSLİĞİ · {baslik} doğrulama · {ad}"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = aciklama
    ws["A3"] = "“Kayıt No” sütununu değiştirmeyin. Size ait olmayan bir kayıt varsa “Not” sütununa yazın."
    for c in ("A2", "A3"):
        ws[c].font = Font(italic=True, color="555555")
    for i, (b, _, w, dolgu) in enumerate(sutunlar, start=1):
        c = ws.cell(row=BASLIK_SATIRI, column=i, value=b)
        c.font, c.border, c.alignment = Font(bold=True), KENAR, SARMA
        c.fill = SARI if dolgu else BASLIK_DOLGU
        ws.column_dimensions[get_column_letter(i)].width = w
    if not rows:
        ws.cell(row=BASLIK_SATIRI + 1, column=2, value="Doğrulanacak kayıt yok.").font = Font(italic=True, color="555555")
    for j, r in enumerate(rows, start=BASLIK_SATIRI + 1):
        for i, (_, alan, _, dolgu) in enumerate(sutunlar, start=1):
            c = ws.cell(row=j, column=i, value=_deger(r, alan))
            c.border, c.alignment = KENAR, SARMA
            if dolgu:
                c.fill = SARI
            if alan == "link" and str(c.value).startswith("http"):
                c.hyperlink = c.value
                c.font = Font(color="0563C1", underline="single")
    son = BASLIK_SATIRI + max(len(rows), 1)
    kol = {a: get_column_letter(i) for i, (_, a, _, _) in enumerate(sutunlar, start=1)}
    for alan, liste in listeler:
        dv = DataValidation(type="list", formula1='"' + ",".join(liste) + '"', allow_blank=True,
                            showErrorMessage=True, errorTitle="Geçersiz değer", error="Lütfen listeden seçin.")
        ws.add_data_validation(dv)
        dv.add(f"{kol[alan]}{BASLIK_SATIRI + 1}:{kol[alan]}{son + 50}")
    ws.freeze_panes = ws.cell(row=BASLIK_SATIRI + 1, column=3)


def excel(hoca):
    """Tek öğretim üyesinin doğrulama dosyası. Döndürür: (BytesIO, kayıt sayısı)."""
    makaleler = bekleyenler(hoca["yok_id"], "makale")
    bildiriler = bekleyenler(hoca["yok_id"], "bildiri")
    ad = f"{hoca['ad']} {hoca['soyad']}"
    wb = Workbook()
    wb.remove(wb.active)
    _sayfa(wb, "Makaleler", ad,
           "Bu makaleler YÖKSİS'te bulunmadığı için ORCID'den eklendi; indeksleri otomatik önerildi ya da bulunamadı. "
           "Her satırda SARI “Doğru indeks” hücresini listeden seçin (öneri doğruysa aynısını seçin). "
           "Biliyorsanız Q (JIF) değerini de seçin.",
           SUTUNLAR, makaleler, (("_dogru", INDEKSLER), ("_q", QLAR)))
    _sayfa(wb, "Bildiriler", ad,
           "Bu bildiriler YÖKSİS'te bulunmadığı için ORCID'den eklendi. ORCID, bildirinin ulusal/uluslararası "
           "ve tam metin/özet olduğunu bildirmez. SARI hücreleri listeden seçin (dolu olanları kontrol edin).",
           B_SUTUNLAR, bildiriler, (("tur", KAPSAMLAR), ("kategori", KATEGORILER)))
    # içe aktarmada dosyanın kime ait olduğunu anlamak için
    wb.properties.subject = f"indeks-dogrulama:{hoca['yok_id']}"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf, len(makaleler) + len(bildiriler)


def _esle(v, liste):
    s = str(v or "").strip()
    if not s:
        return ""
    for x in liste:
        if x.casefold() == s.casefold().replace("ı", "i") or x.casefold() == s.casefold():
            return x
    return None


def _basliklar(ws, gerekli):
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=15, values_only=True), start=1):
        h = [str(c or "").strip() for c in row]
        if "Kayıt No" in h and gerekli in h:
            return {b: k for k, b in enumerate(h) if b}, i
    return None, None


def _kayit_al(ws, n, no, kind, sahip, sonuc):
    try:
        r = db.kayit(int(no))
    except (TypeError, ValueError):
        r = None
    etiket = "makale" if kind == "makale" else "bildiri"
    if not r or r["kind"] != kind:
        sonuc["hatalar"].append(f"{ws.title}, satır {n}: {no} numaralı {etiket} bulunamadı.")
        return None
    if sahip and r["hoca_id"] != sahip:
        sonuc["hatalar"].append(f"{ws.title}, satır {n}: {no} numaralı {etiket} "
                                f"{sonuc['hoca'] or 'bu dosyanın sahibine'} ait değil, atlandı.")
        return None
    return r


def _makaleler(ws, ix, bas, sahip, sonuc):
    for n, row in enumerate(ws.iter_rows(min_row=bas + 1, values_only=True), start=bas + 1):
        al = lambda b: row[ix[b]] if b in ix and ix[b] < len(row) else None  # noqa: E731
        no = al("Kayıt No")
        if no in (None, ""):
            continue
        r = _kayit_al(ws, n, no, "makale", sahip, sonuc)
        if not r:
            continue
        yeni, q = _esle(al("Doğru indeks"), INDEKSLER), _esle(al("Q (JIF)"), QLAR)
        notu = str(al("Not") or "").strip()
        if notu:
            sonuc["notlar"].append(f"{(r.get('baslik') or '')[:80]} — {notu}")
        hatali = yeni is None or q is None
        if yeni is None:
            sonuc["hatalar"].append(f"{ws.title}, satır {n}: “{al('Doğru indeks')}” geçerli bir indeks değil.")
            yeni = ""
        if q is None:
            sonuc["hatalar"].append(f"{ws.title}, satır {n}: “{al('Q (JIF)')}” geçerli bir Q değeri değil (Q1–Q4).")
            q = ""
        if not yeni and not q:
            sonuc["bos"] += not hatali
            continue
        alanlar = {}
        if yeni:
            eski = r.get("tur") or ""
            sonuc["girilen" if not eski else "onaylanan" if eski == yeni else "duzeltilen"] += 1
            alanlar.update(tur=yeni, indeks_onay=yeni)
            if KAPSAM.get(yeni):
                alanlar["kapsam"] = KAPSAM[yeni]
        if q:
            alanlar["quartile"] = q
            sonuc["q"] += 1
        db.kayit_guncelle(r["id"], alanlar, sabit=("tur",))


def _bildiriler(ws, ix, bas, sahip, sonuc):
    for n, row in enumerate(ws.iter_rows(min_row=bas + 1, values_only=True), start=bas + 1):
        al = lambda b: row[ix[b]] if b in ix and ix[b] < len(row) else None  # noqa: E731
        no = al("Kayıt No")
        if no in (None, ""):
            continue
        r = _kayit_al(ws, n, no, "bildiri", sahip, sonuc)
        if not r:
            continue
        kapsam, kat = _esle(al("Ulusal / Uluslararası"), KAPSAMLAR), _esle(al("Kategori"), KATEGORILER)
        notu = str(al("Not") or "").strip()
        if notu:
            sonuc["notlar"].append(f"{(r.get('baslik') or '')[:80]} — {notu}")
        hatali = kapsam is None or kat is None
        if kapsam is None:
            sonuc["hatalar"].append(f"{ws.title}, satır {n}: “{al('Ulusal / Uluslararası')}” geçerli değil "
                                    "(Ulusal ya da Uluslararası).")
            kapsam = ""
        if kat is None:
            sonuc["hatalar"].append(f"{ws.title}, satır {n}: “{al('Kategori')}” geçerli bir kategori değil.")
            kat = ""
        alanlar = {}
        if kapsam:
            alanlar.update(tur=kapsam, kapsam=kapsam)
        if kat:
            alanlar["kategori"] = kat
        if not alanlar:
            sonuc["bos"] += not hatali
            continue
        db.kayit_guncelle(r["id"], alanlar, sabit=tuple(alanlar))
        if kapsam and kat:
            sonuc["bildiri"] += 1
        else:
            sonuc["bildiri_yarim"] += 1


def ice_aktar(dosya):
    """Doldurulmuş doğrulama dosyasını işler. Döndürür: özet sözlüğü."""
    try:
        wb = load_workbook(dosya, data_only=True)
    except Exception:
        raise DogrulamaHatasi("Dosya açılamadı. Doğrulama için indirilen .xlsx dosyasını yükleyin.")
    sonuc = {"onaylanan": 0, "duzeltilen": 0, "girilen": 0, "q": 0, "bildiri": 0, "bildiri_yarim": 0,
             "bos": 0, "notlar": [], "hatalar": [], "hoca": ""}
    sahip = (wb.properties.subject or "").removeprefix("indeks-dogrulama:")
    sonuc["hoca"] = next((f"{h['ad']} {h['soyad']}" for h in db.hocalar() if h["yok_id"] == sahip), "")
    bulundu = False
    for ws in wb.worksheets:
        ix, bas = _basliklar(ws, "Doğru indeks")
        if ix:
            bulundu = True
            _makaleler(ws, ix, bas, sahip, sonuc)
            continue
        ix, bas = _basliklar(ws, "Ulusal / Uluslararası")
        if ix:
            bulundu = True
            _bildiriler(ws, ix, bas, sahip, sonuc)
    if not bulundu:
        raise DogrulamaHatasi("Bu bir doğrulama dosyası değil (“Kayıt No” ve “Doğru indeks” ya da "
                              "“Ulusal / Uluslararası” sütunları bulunamadı).")
    return sonuc
