"""Dergi indeks listeleri (ISSN -> indeks) ve makaleler için indeks ÖNERİSİ.

Listeler `dergi_listeleri/` klasörüne elle indirilir (lisanslı olabilecekleri için GitHub'a gönderilmez):
  Clarivate Master Journal List (SCIE, SSCI, AHCI, ESCI)  -> .csv / .xlsx
  Scopus kaynak listesi                                   -> .xlsx
  TR Dizin dergi listesi                                  -> .csv / .xlsx
Hangi listenin hangi indekse ait olduğu dosya adından (SCIE, SSCI, AHCI, ESCI, Scopus, TR Dizin)
ya da Scopus listesinin sütun başlıklarından anlaşılır.

Önerilen indeks KESİN DEĞİLDİR: listeler güncel tarihlidir, dergi yayın yılında başka bir indekste
olabilir. Arayüzde "öneri" olarak gösterilir ve kullanıcı onaylayana kadar öyle kalır.
"""
import csv
import glob
import io
import os
import re
from datetime import datetime

KLASOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dergi_listeleri")
ONCELIK = ["SCI-E", "SSCI", "AHCI", "ESCI", "Scopus", "TR Dizin"]
ULUSLARARASI = {"SCI", "SCI-E", "SSCI", "AHCI", "ESCI", "Scopus"}

_cache = {"anahtar": None, "harita": {}, "dosyalar": []}


def issn_norm(v):
    s = re.sub(r"[^0-9X]", "", str(v or "").upper())
    if s.isdigit() and 4 <= len(s) < 8:  # Excel'de baştaki sıfırlar düşmüş olabilir
        s = s.zfill(8)
    return s if len(s) == 8 else ""


def issn_listesi(*degerler):
    out = []
    for v in degerler:
        for p in re.split(r"[,;\s]+", str(v or "")):
            n = issn_norm(p)
            if n and n not in out:
                out.append(n)
    return out


def _tur_dosya_adindan(yol):
    a = os.path.basename(yol).upper().replace("İ", "I").replace("SCI-E", "SCIE")
    t = set(re.split(r"[^A-Z0-9]+", a))
    for kod, tur in (("SSCI", "SSCI"), ("AHCI", "AHCI"), ("ESCI", "ESCI"), ("SCIE", "SCI-E"), ("SCOPUS", "Scopus")):
        if kod in t:
            return tur
    if "TRDIZIN" in t or ("TR" in t and "DIZIN" in t):
        return "TR Dizin"
    return None


def _satirlar(yol):
    """Dosyadaki satırları (liste) döndürür; başlık satırı ilk 15 satırda 'ISSN' geçen satırdır."""
    if yol.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        wb = load_workbook(yol, read_only=True, data_only=True)
        for ws in wb.worksheets:
            rows = ws.iter_rows(values_only=True)
            for i, r in enumerate(rows):
                hucre = ["" if c is None else str(c).strip() for c in r]
                if any("ISSN" in h.upper() for h in hucre):
                    yield hucre
                    for r2 in rows:
                        yield ["" if c is None else str(c).strip() for c in r2]
                    wb.close()
                    return
                if i > 15:
                    break
        wb.close()
        return
    with open(yol, "rb") as f:
        ham = f.read()
    for kod in ("utf-8-sig", "cp1254", "latin-1"):
        try:
            metin = ham.decode(kod)
            break
        except UnicodeDecodeError:
            continue
    ornek = metin[:5000]
    try:
        ayrac = csv.Sniffer().sniff(ornek, delimiters=",;\t").delimiter
    except csv.Error:
        ayrac = ","
    basladi = False
    for i, r in enumerate(csv.reader(io.StringIO(metin), delimiter=ayrac)):
        r = [c.strip() for c in r]
        if not basladi:
            if any("ISSN" in h.upper() for h in r):
                basladi = True
                yield r
            elif i > 15:
                return
            continue
        yield r


def _yillar(kapsam):
    """Scopus 'Coverage' sütunu: '1996-2010, 2012-ongoing' -> [(1996, 2010), (2012, 9999)]"""
    out = []
    for a, b in re.findall(r"(\d{4})\s*(?:-\s*(\d{4}|ongoing|present|current))?", str(kapsam or ""), re.I):
        out.append((int(a), int(b) if b and b.isdigit() else (9999 if b else int(a))))
    return out


def _oku(yol):
    tur = _tur_dosya_adindan(yol)
    it = _satirlar(yol)
    basliklar = next(it, None)
    if not basliklar:
        return tur, {}, "ISSN sütunu bulunamadı"
    up = [h.upper() for h in basliklar]
    if tur is None and any("SOURCERECORD" in h.replace(" ", "") for h in up):
        tur = "Scopus"
    if tur is None:
        return None, {}, "hangi indekse ait olduğu anlaşılamadı (dosya adına SCIE, SSCI, AHCI, ESCI, Scopus ya da TR Dizin yazın)"
    issn_sut = [i for i, h in enumerate(up) if "ISSN" in h]
    kapsam_sut = next((i for i, h in enumerate(up) if h.startswith("COVERAGE")), None)
    aktif_sut = next((i for i, h in enumerate(up) if "ACTIVE OR INACTIVE" in h), None)
    harita = {}
    for r in it:
        issnler = issn_listesi(*[r[i] for i in issn_sut if i < len(r)])
        if not issnler:
            continue
        bilgi = {}
        if kapsam_sut is not None and kapsam_sut < len(r):
            bilgi["yillar"] = _yillar(r[kapsam_sut])
        if aktif_sut is not None and aktif_sut < len(r):
            bilgi["aktif"] = r[aktif_sut].lower().startswith("active")
        for n in issnler:
            harita[n] = bilgi
    return tur, harita, None


def yukle():
    dosyalar = sorted(p for p in glob.glob(os.path.join(KLASOR, "*"))
                      if p.lower().endswith((".csv", ".xlsx", ".xlsm")) and not os.path.basename(p).startswith(("~$", ".")))
    anahtar = tuple((p, os.path.getmtime(p)) for p in dosyalar)
    if anahtar == _cache["anahtar"]:
        return _cache
    harita, ozet = {}, []
    for p in dosyalar:
        ad = os.path.basename(p)
        try:
            tur, h, hata = _oku(p)
        except Exception as e:  # bozuk / beklenmeyen dosya diğerlerini engellemesin
            tur, h, hata = None, {}, f"okunamadı: {e}"
        ozet.append({"dosya": ad, "tur": tur, "dergi": len(h), "hata": hata,
                     "tarih": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%d.%m.%Y")})
        for n, bilgi in h.items():
            harita.setdefault(n, {}).setdefault(tur, {**bilgi, "dosya": ad})
    _cache.update(anahtar=anahtar, harita=harita, dosyalar=ozet)
    return _cache


def durum():
    return yukle()["dosyalar"]


def _liste_onerisi(issnler, yil):
    harita = yukle()["harita"]
    for tur in ONCELIK:
        for n in issnler:
            b = (harita.get(n) or {}).get(tur)
            if b is None:
                continue
            if yil and b.get("yillar") and not any(a <= yil <= z for a, z in b["yillar"]):
                continue  # Scopus kapsam yılları yayın yılını içermiyor
            neden = f"{b['dosya']} listesinde var"
            neden += f"; kapsam yılları {yil} yılını içeriyor." if b.get("yillar") and yil else \
                f". Liste güncel tarihlidir, derginin {yil or 'yayın'} yılındaki durumunu kontrol edin."
            return tur, neden
    return None


def oner(issnler, yil, yerel):
    """issnler: normalize ISSN listesi; yerel: {issn: [(yil, tur, kapsam), ...]} bölümün YÖKSİS kayıtlarından.
    Döndürür: {"tur", "kapsam", "neden"} ya da None."""
    gecmis = [g for n in issnler for g in yerel.get(n, [])]
    ayni_yil = [g for g in gecmis if yil and g[0] == yil]
    if ayni_yil:  # YÖKSİS'te aynı yıl aynı dergi: o yılın resmî kaydı
        y, tur, kapsam = ayni_yil[0]
        return {"tur": tur, "kapsam": kapsam,
                "neden": f"Bölümün YÖKSİS kayıtlarında bu dergi {y} yılında “{tur}” olarak geçiyor."}
    lo = _liste_onerisi(issnler, yil)
    if lo:
        kapsam = "Uluslararası" if lo[0] in ULUSLARARASI else next((g[2] for g in gecmis if g[2]), "")
        return {"tur": lo[0], "kapsam": kapsam, "neden": lo[1]}
    if gecmis:
        y, tur, kapsam = min(gecmis, key=lambda g: abs((g[0] or 0) - (yil or 0)))
        return {"tur": tur, "kapsam": kapsam,
                "neden": f"Bölümün YÖKSİS kayıtlarında bu dergi {y} yılında “{tur}” olarak geçiyor; "
                         f"yayın {yil or '?'} yılına ait, kontrol edin."}
    return None
