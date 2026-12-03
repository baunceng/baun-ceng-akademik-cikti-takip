"""İndeks doğrulama: öğretim üyesine kendi makalelerinin Excel'i gönderilir, doldurulan dosya geri yüklenir.

Dosyaya, indeksi ORCID'den gelip henüz doğrulanmamış (öneri) ya da hiç girilmemiş makaleler girer.
YÖKSİS'ten gelen indeksler resmî kayıt sayıldığı için dosyada yer almaz.
Geri yüklemede "Doğru indeks" sütunu öneriyle aynıysa öneri onaylanır, farklıysa indeks düzeltilir;
her iki durumda da kayıt "Doğrulandı" olur. Q (JIF) doluysa o da yazılır.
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

# (başlık, alan, genişlik, doldurulacak mı)
SUTUNLAR = [
    ("Kayıt No", "id", 9, False), ("Başlık", "baslik", 50, False), ("Yıl", "yil", 7, False),
    ("Dergi", "dergi", 32, False), ("ISSN", "issn", 13, False), ("DOI / Bağlantı", "link", 30, False),
    ("Önerilen indeks", "_oneri", 15, False), ("Öneri gerekçesi", "tur_kaynagi", 40, False),
    ("Doğru indeks", "_dogru", 20, True), ("Q (JIF)", "_q", 9, True), ("Not", "_not", 24, True),
]
BASLIK_SATIRI = 5

INCE = Side(style="thin", color="999999")
KENAR = Border(left=INCE, right=INCE, top=INCE, bottom=INCE)
BASLIK_DOLGU = PatternFill("solid", fgColor="DDEBF7")
SARI = PatternFill("solid", fgColor="FFF2CC")
SARMA = Alignment(wrap_text=True, vertical="top")


class DogrulamaHatasi(Exception):
    pass


def bekliyor_mu(r):
    return (r["kind"] == "makale" and not r.get("gizli") and not r.get("manuel")
            and r.get("kaynak_ad") == "ORCID" and (not r.get("tur") or indeks_onerisi_mi(r)))


def bekleyenler(hoca_id=None):
    rows = [r for r in db.kayitlar() if bekliyor_mu(r) and (hoca_id is None or r["hoca_id"] == hoca_id)]
    return sorted(rows, key=lambda r: (-(r.get("yil") or 0), r.get("baslik") or ""))


def ozet():
    """[{yok_id, ad, soyad, bekleyen}] — yalnızca aktif öğretim üyeleri."""
    say = {}
    for r in bekleyenler():
        say[r["hoca_id"]] = say.get(r["hoca_id"], 0) + 1
    return [{"yok_id": h["yok_id"], "ad": h["ad"], "soyad": h["soyad"], "bekleyen": say.get(h["yok_id"], 0)}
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


def excel(hoca):
    """Tek öğretim üyesinin doğrulama dosyası (BytesIO)."""
    rows = bekleyenler(hoca["yok_id"])
    wb = Workbook()
    ws = wb.active
    ws.title = "Doğrulama"
    ad = f"{hoca['ad']} {hoca['soyad']}"
    ws["A1"] = f"BALIKESİR ÜNİVERSİTESİ – BİLGİSAYAR MÜHENDİSLİĞİ · İndeks doğrulama · {ad}"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = ("Bu makaleler YÖKSİS'te bulunmadığı için ORCID'den eklendi; indeksleri otomatik önerildi ya da bulunamadı. "
                "Lütfen her satırda SARI “Doğru indeks” hücresini listeden seçin (öneri doğruysa aynısını seçin). "
                "Biliyorsanız Q (JIF) değerini de seçin.")
    ws["A3"] = "“Kayıt No” sütununu ve satırların sırasını değiştirmeyin. Size ait olmayan bir makale varsa “Not” sütununa yazın."
    for c in ("A2", "A3"):
        ws[c].font = Font(italic=True, color="555555")
    for i, (b, _, w, dolgu) in enumerate(SUTUNLAR, start=1):
        c = ws.cell(row=BASLIK_SATIRI, column=i, value=b)
        c.font, c.border, c.alignment = Font(bold=True), KENAR, SARMA
        c.fill = SARI if dolgu else BASLIK_DOLGU
        ws.column_dimensions[get_column_letter(i)].width = w
    for j, r in enumerate(rows, start=BASLIK_SATIRI + 1):
        for i, (_, alan, _, dolgu) in enumerate(SUTUNLAR, start=1):
            c = ws.cell(row=j, column=i, value=_deger(r, alan))
            c.border, c.alignment = KENAR, SARMA
            if dolgu:
                c.fill = SARI
            if alan == "link" and str(c.value).startswith("http"):
                c.hyperlink = c.value
                c.font = Font(color="0563C1", underline="single")
    son = BASLIK_SATIRI + max(len(rows), 1)
    kol = {a: get_column_letter(i) for i, (_, a, _, _) in enumerate(SUTUNLAR, start=1)}
    for alan, liste in (("_dogru", INDEKSLER), ("_q", QLAR)):
        dv = DataValidation(type="list", formula1='"' + ",".join(liste) + '"', allow_blank=True,
                            showErrorMessage=True, errorTitle="Geçersiz değer", error="Lütfen listeden seçin.")
        ws.add_data_validation(dv)
        dv.add(f"{kol[alan]}{BASLIK_SATIRI + 1}:{kol[alan]}{son + 50}")
    ws.freeze_panes = ws.cell(row=BASLIK_SATIRI + 1, column=3)
    # içe aktarmada dosyanın kime ait olduğunu anlamak için
    wb.properties.subject = f"indeks-dogrulama:{hoca['yok_id']}"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf, len(rows)


def _esle(v, liste):
    s = str(v or "").strip()
    if not s:
        return ""
    for x in liste:
        if x.casefold() == s.casefold().replace("ı", "i") or x.casefold() == s.casefold():
            return x
    return None


def ice_aktar(dosya):
    """Doldurulmuş doğrulama dosyasını işler. Döndürür: özet sözlüğü."""
    try:
        wb = load_workbook(dosya, data_only=True)
    except Exception:
        raise DogrulamaHatasi("Dosya açılamadı. Doğrulama için indirilen .xlsx dosyasını yükleyin.")
    ws = wb["Doğrulama"] if "Doğrulama" in wb.sheetnames else wb.worksheets[0]
    basliklar, bas_satir = None, None
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=15, values_only=True), start=1):
        h = [str(c or "").strip() for c in row]
        if "Kayıt No" in h and "Doğru indeks" in h:
            basliklar, bas_satir = h, i
            break
    if not basliklar:
        raise DogrulamaHatasi("Bu bir indeks doğrulama dosyası değil (“Kayıt No” ve “Doğru indeks” sütunları bulunamadı).")
    ix = {b: basliklar.index(b) for b in ("Kayıt No", "Doğru indeks", "Q (JIF)", "Not") if b in basliklar}
    sonuc = {"onaylanan": 0, "duzeltilen": 0, "girilen": 0, "q": 0, "bos": 0, "notlar": [], "hatalar": [], "hoca": ""}
    sahip = (wb.properties.subject or "").removeprefix("indeks-dogrulama:")
    hocalar = {h["yok_id"]: f"{h['ad']} {h['soyad']}" for h in db.hocalar()}
    sonuc["hoca"] = hocalar.get(sahip, "")
    for n, row in enumerate(ws.iter_rows(min_row=bas_satir + 1, values_only=True), start=bas_satir + 1):
        al = lambda b: row[ix[b]] if b in ix and ix[b] < len(row) else None  # noqa: E731
        no = al("Kayıt No")
        if no in (None, ""):
            continue
        try:
            r = db.kayit(int(no))
        except (TypeError, ValueError):
            r = None
        if not r or r["kind"] != "makale":
            sonuc["hatalar"].append(f"Satır {n}: {no} numaralı makale bulunamadı.")
            continue
        if sahip and r["hoca_id"] != sahip:
            sonuc["hatalar"].append(f"Satır {n}: {no} numaralı makale {sonuc['hoca'] or 'bu dosyanın sahibine'} ait değil, atlandı.")
            continue
        yeni, q = _esle(al("Doğru indeks"), INDEKSLER), _esle(al("Q (JIF)"), QLAR)
        notu = str(al("Not") or "").strip()
        if notu:
            sonuc["notlar"].append(f"{(r.get('baslik') or '')[:80]} — {notu}")
        hatali = yeni is None or q is None
        if yeni is None:
            sonuc["hatalar"].append(f"Satır {n}: “{al('Doğru indeks')}” geçerli bir indeks değil.")
            yeni = ""
        if q is None:
            sonuc["hatalar"].append(f"Satır {n}: “{al('Q (JIF)')}” geçerli bir Q değeri değil (Q1–Q4).")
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
    return sonuc
