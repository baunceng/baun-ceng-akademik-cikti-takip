"""APA 7 künyesi (Türkçe ya da İngilizce).

Künyenin dili çalışmanın başlığından anlaşılır: Türkçe başlıklı çalışmaya Türkçe APA kuralları
("ve", "ss.", "içinde", "[Sözlü bildiri]"), diğerlerine İngilizce APA kuralları ("&", "pp.", "In", ...).

Yazar adları APA'da "Soyad, A. B." biçimindedir. YÖKSİS adları "SOYAD AD" olarak verdiği için çok kelimeli
adlarda soyad/ad ayrımı kesin değildir; DOI'si olan çalışmalarda doğru ayrım Crossref'ten alınır
(veritabanında önbelleğe yazılır, bkz. crossref_doldur).
Excel hücresinde italik kullanılamadığı için dergi/kitap adları düz yazılır.
"""
import re
import time
import unicodedata

import db
import orcid_client

TR_ARALIK = str.maketrans({"I": "ı", "İ": "i"})
TR_AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
            "Kasım", "Aralık"]
EN_AYLAR = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
            "November", "December"]
TR_KELIMELER = {"ve", "ile", "için", "bir", "üzerine", "üzerinde", "analizi", "yöntemi", "tespiti", "sistemi",
                "uygulaması", "kullanarak", "dayalı", "tabanlı", "yönelik", "olarak", "değerlendirilmesi"}


_HOCA_SOYAD = {}  # katlanmış soyad -> doğru yazım (apa() her çağrıda tazeler)


# ------------------------------------------------------------------ yardımcılar
def turkce_mi(metin):
    s = str(metin or "")
    if re.search(r"[ğışĞŞİ]", s):
        return True
    kel = set(re.findall(r"[a-zçğıöşü]+", s.lower()))
    return len(kel & TR_KELIMELER) >= 2


def _buyuk_mu(k):
    harf = [c for c in k if c.isalpha()]
    return bool(harf) and all(c.isupper() for c in harf)


def _baslik_harf(k):
    """'KUVAT' -> 'Kuvat', 'İSTANBULLU' -> 'İstanbullu', 'AYDIN' -> 'Aydın' (YÖKSİS adları Türkçe yazılır),
    'poyraz' -> 'Poyraz'."""
    if not _buyuk_mu(k):
        if k[:1].islower():
            return ("İ" if k[0] == "i" else k[0].upper()) + k[1:]
        return k
    parca = [p.translate(TR_ARALIK).lower() for p in re.split(r"([-'’])", k)]
    out = []
    for p in parca:
        if p and p[0].isalpha():
            ilk = "İ" if p[0] == "i" else p[0].upper()
            p = ilk + p[1:]
        out.append(p)
    return "".join(out)


def _bas_harfler(ad):
    """'Mustafa Furkan' -> 'M. F.', 'Jean-Paul' -> 'J.-P.', 'A. B.' -> 'A. B.'"""
    out = []
    for k in str(ad or "").replace(".", " ").split():
        out.append("-".join(p[0].upper() + "." for p in k.split("-") if p))
    return " ".join(out)


def _kisi(soyad, ad):
    return {"family": " ".join(_baslik_harf(k) for k in soyad.split()), "given": ad}


def soyad_ad(s):
    """YÖKSİS/ORCID sırası: 'SOYAD AD', 'KÖSE Gamze', 'Tülek Abdullah'."""
    k = str(s or "").split()
    if not k:
        return None
    if len(k) == 1:
        return {"name": _baslik_harf(k[0])}
    buyuk = [_buyuk_mu(x) for x in k]
    if any(buyuk) and not all(buyuk):  # 'KÖSE Gamze': büyük harfli kelimeler soyad
        son = max(i for i, b in enumerate(buyuk) if b) if buyuk[0] else 0
        return _kisi(" ".join(k[:son + 1]), " ".join(k[son + 1:]))
    return _kisi(k[0], " ".join(k[1:]))


def ad_soyad(s):
    """Patent/proje sırası: 'Erdem UÇAR', 'Ahmet furkan TOPRAK'."""
    k = str(s or "").split()
    if not k:
        return None
    if len(k) == 1:
        return {"name": _baslik_harf(k[0])}
    buyuk = [_buyuk_mu(x) for x in k]
    bas = len(k) - 1
    while bas > 1 and buyuk[bas - 1] and not all(buyuk):  # sondaki büyük harfli kelimeler soyad
        bas -= 1
    return _kisi(" ".join(k[bas:]), " ".join(k[:bas]))


def _ad_yaz(y, bas=False):
    """{'family','given'} -> 'Soyad, A. B.' ya da (bas=True) 'A. B. Soyad'."""
    if y.get("name"):
        return y["name"]
    soy = " ".join(_baslik_harf(k) for k in (y.get("family") or "").split())
    soy = _HOCA_SOYAD.get(_katla(soy), soy)  # bölüm hocalarının adı her zaman doğru yazımıyla
    ilk = _bas_harfler(y.get("given"))
    if not ilk:
        return soy
    return f"{ilk} {soy}" if bas else f"{soy}, {ilk}"


def _liste(adlar, tr, bas=False):
    """APA 7 yazar listesi: 20'ye kadar hepsi; 21+ için ilk 19, '. . .', son yazar."""
    adlar = [_ad_yaz(a, bas) for a in adlar if a]
    if not adlar:
        return ""
    if len(adlar) == 1:
        return adlar[0]
    if len(adlar) > 20:
        return ", ".join(adlar[:19]) + ", . . . " + adlar[-1]
    if tr:
        return ", ".join(adlar[:-1]) + " ve " + adlar[-1]
    return ", ".join(adlar[:-1]) + (", & " if not bas else " & ") + adlar[-1]


def _nokta(s):
    s = str(s or "").strip()
    return s if not s or s[-1] in ".?!" else s + "."


def _sayfa(s, tr):
    s = str(s or "").strip().replace("--", "–").replace("-", "–")
    if not s:
        return ""
    if "–" in s:
        return ("ss. " if tr else "pp. ") + s
    return ("s. " if tr else "p. ") + s


def _yil(r, tr, tarih=None):
    y = r.get("yil")
    if not y:
        return "(t.y.)." if tr else "(n.d.)."
    if tarih:
        return f"({y}, {tarih})."
    return f"({y})."


def _doi_url(r):
    if r.get("doi"):
        return "https://doi.org/" + orcid_client.doi_norm(r["doi"])
    link = str(r.get("link") or "")
    return link if link.startswith("http") and "yok.gov.tr" not in link else ""


def _katla(s):
    s = str(s or "").translate(str.maketrans("ıİşŞğĞçÇöÖüÜ", "iissggccoouu")).lower()
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if c.isalnum())


def _crossref_ile(ad, aileler):
    """YÖKSİS'teki adı (Türkçe karakterleriyle) korur; hangi kelimelerin soyad olduğunu Crossref'ten bulur."""
    k = ad.split()
    kk = [_katla(x) for x in k]
    for fam in aileler:
        n = len(fam)
        for i in range(len(k) - n + 1):
            if kk[i:i + n] == fam and len(k) > n:
                return _kisi(" ".join(k[i:i + n]), " ".join(k[:i] + k[i + n:]))
    return soyad_ad(ad)


def _yazarlar(r, cache, alan="yazarlar", sira=soyad_ad, ayrac=","):
    adlar = [p.strip() for p in str(r.get(alan) or "").split(ayrac) if p.strip()]
    doi = orcid_client.doi_norm(r.get("doi"))
    cr = cache.get(doi) if alan == "yazarlar" and doi else None
    if cr and adlar:
        aileler = sorted({tuple(_katla(x) for x in a["family"].split()) for a in cr if a.get("family")},
                         key=len, reverse=True)
        return [_crossref_ile(a, aileler) for a in adlar]
    if cr and all(a.get("family") and a.get("given") for a in cr):  # kayıtta yazar yoksa Crossref'tekiler
        return cr
    return [x for x in (sira(a) for a in adlar) if x]


def _parcalar(*p):
    return " ".join(x for x in p if x)


# ------------------------------------------------------------------ türler
def _makale(r, tr, cache):
    yer = r.get("dergi") or ""
    cilt, sayi = str(r.get("cilt") or "").strip(), str(r.get("sayi") or "").strip()
    if cilt:
        yer += f", {cilt}" + (f"({sayi})" if sayi else "")
    sayfa = str(r.get("sayfa") or "").strip().replace("-", "–")
    if sayfa:
        yer += f", {sayfa}"
    return _parcalar(_liste(_yazarlar(r, cache), tr), _yil(r, tr), _nokta(r.get("baslik")), _nokta(yer), _doi_url(r))


def _bildiri(r, tr, cache):
    tarih = ""
    m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", str(r.get("tarih") or ""))
    if m and int(m[3]) == r.get("yil"):
        g, a = int(m[1]), int(m[2])
        tarih = f"{g} {TR_AYLAR[a - 1]}" if tr else f"{EN_AYLAR[a - 1]} {g}"
    kat = r.get("kategori") or ""
    if tr:
        tip = "Poster bildiri" if "Poster" in kat else "Özet bildiri" if "Özet" in kat else "Sözlü bildiri"
    else:
        tip = "Poster presentation" if "Poster" in kat else "Abstract" if "Özet" in kat else "Paper presentation"
    sehir = ", ".join(_baslik_harf(x.strip()) for x in str(r.get("sehir") or "").split(",") if x.strip())
    ulke = _baslik_harf(str(r.get("ulke") or "").strip())
    esdeger = {ulke.casefold()} | ({"turkey", "türkiye", "turkiye"} if ulke.casefold() in ("turkey", "türkiye", "turkiye") else set())
    if any(x.strip().casefold() in esdeger for x in sehir.split(",")):
        ulke = ""  # ülke şehir alanında zaten yazıyor
    yer = ", ".join(x for x in (r.get("etkinlik"), sehir, ulke) if x)
    baslik = str(r.get("baslik") or "").strip().rstrip(".")
    return _parcalar(_liste(_yazarlar(r, cache), tr), _yil(r, tr, tarih), f"{baslik} [{tip}].", _nokta(yer),
                     _doi_url(r))


def _kitap(r, tr, cache):
    alt = r.get("alt_tur") or r.get("tur") or ""
    yazar = _liste(_yazarlar(r, cache), tr)
    yayinevi = _nokta(r.get("yayinevi"))
    if alt == "Kitap Bölümü":
        ed = _yazarlar(r, cache, alan="editor")
        ed_s = _liste(ed, tr, bas=True)
        ed_e = "Ed." if tr or len(ed) == 1 else "Eds."
        sayfa = str(r.get("sayfa") or "")
        sayfa = f" ({_sayfa(sayfa, tr)})" if "-" in sayfa else ""  # tek sayı YÖKSİS'te kitabın sayfa sayısıdır
        kitap = r.get("kitap_adi") or ""
        if tr:
            icinde = (f"{ed_s} ({ed_e}), " if ed_s else "") + f"{kitap} içinde{sayfa}."
        else:
            icinde = "In " + (f"{ed_s} ({ed_e}), " if ed_s else "") + f"{kitap}{sayfa}."
        return _parcalar(yazar, _yil(r, tr), _nokta(r.get("baslik")), icinde, yayinevi, _doi_url(r))
    if alt == "Kitap Editörlüğü":
        n = len(_yazarlar(r, cache))
        yazar = _parcalar(yazar, "(Ed.)." if tr or n == 1 else "(Eds.).")
    return _parcalar(yazar, _yil(r, tr), _nokta(r.get("kitap_adi") or r.get("baslik")), yayinevi, _doi_url(r))


def _patent(r, tr, cache):
    kisiler = _yazarlar(r, cache, alan="bulus_sahibi", sira=ad_soyad) or \
        _yazarlar(r, cache, alan="basvuru_sahibi", sira=ad_soyad)
    no = str(r.get("basvuru_no") or "").strip()
    baslik = str(r.get("baslik") or "").strip().rstrip(".")
    if no:
        baslik += f" ({'TR Patent No.' if tr else 'Turkish Patent No.'} {no})" if no.upper().startswith("TR") \
            else f" ({'Patent No.' if tr else 'Patent No.'} {no})"
    kurum = ("Türk Patent ve Marka Kurumu." if tr else "Turkish Patent and Trademark Office.") \
        if no.upper().startswith("TR") else ""
    return _parcalar(_liste(kisiler, tr), _yil(r, tr), baslik + ".", kurum, _doi_url(r))


def _proje(r, tr, cache):
    ekip = [ad_soyad(re.sub(r"\s*\(.*?\)\s*$", "", p).strip()) for p in str(r.get("ekip") or "").split(";")]
    ekip = [e for e in ekip if e]
    bas = r.get("baslangic_yili") or r.get("yil")
    bit = r.get("bitis_yili")
    donem = f"({bas}–{bit})." if bas and bit and bit != bas else f"({bas})." if bas else ("(t.y.)." if tr else "(n.d.).")
    ek = ", ".join(x for x in (r.get("tur"), f"{'Proje No.' if tr else 'Project No.'} {r['proje_no']}"
                                if r.get("proje_no") else "") if x)
    baslik = str(r.get("baslik") or "").strip().rstrip(".") + (f" [{ek}]" if ek else "") + "."
    return _parcalar(_liste(ekip, tr), donem, baslik, _nokta(r.get("kurum")))


TURLER = {"makale": _makale, "bildiri": _bildiri, "kitap": _kitap, "patent": _patent, "proje": _proje}


def apa(r, cache=None):
    """Kaydın APA 7 künyesi. cache: db.crossref_yazarlar() (verilmezse okunur)."""
    f = TURLER.get(r.get("kind") or r.get("tur_kod"))
    if not f:
        return ""
    if cache is None:
        cache = db.crossref_yazarlar()
    _HOCA_SOYAD.clear()
    _HOCA_SOYAD.update({_katla(h["soyad"]): _baslik_harf(h["soyad"]) for h in db.hocalar()})
    tr = turkce_mi(r.get("baslik"))
    return re.sub(r"\s+", " ", f(r, tr, cache)).replace("..", ".").strip()


# ------------------------------------------------------------------ Crossref önbelleği
def crossref_doldur(log=print, sinir=None):
    """DOI'si olup önbellekte olmayan kayıtların yazarlarını Crossref'ten alır. Döndürür: yeni alınan sayısı."""
    var = db.crossref_yazarlar()
    doiler = sorted({orcid_client.doi_norm(r["doi"]) for r in db.kayitlar() if r.get("doi")} - set(var))
    if sinir:
        doiler = doiler[:sinir]
    n = 0
    for d in doiler:
        try:
            cr = orcid_client._crossref(d)
        except orcid_client.OrcidError as e:
            log(f"  ! Crossref {d}: {e}")
            continue
        yazarlar = [{k: a[k] for k in ("family", "given", "name") if a.get(k)} for a in cr.get("author") or []]
        db.crossref_yazar_yaz(d, [y for y in yazarlar if y])
        n += 1
        time.sleep(0.1)
    return n
