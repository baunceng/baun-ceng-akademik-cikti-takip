"""ORCID açık API (pub.orcid.org) + Crossref istemcisi.

ORCID'den hocanın eserleri alınır; DOI'si olanların dergi, cilt/sayı/sayfa, yazarlar ve ISSN bilgisi
Crossref'ten tamamlanır. İndeks bilgisi bu kaynaklarda yoktur; dergi_index.oner ile ÖNERİ olarak eklenir.
İsteklerde kişisel bilgi gönderilmez (genel bir istemci adı kullanılır).
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from yok_client import clean, make_citation

ORCID_API = "https://pub.orcid.org/v3.0"
CROSSREF = "https://api.crossref.org/works/"
HEADERS = {"User-Agent": "BAUN-CENG-akademik-cikti-takip/1.0", "Accept": "application/json"}

# ORCID eser türü -> (kind, alt tür)
TURLER = {
    "journal-article": ("makale", None),
    "conference-paper": ("bildiri", ""),
    "conference-abstract": ("bildiri", "Özet Bildiri"),
    "conference-poster": ("bildiri", "Poster"),
    "book": ("kitap", "Kitap"),
    "book-chapter": ("kitap", "Kitap Bölümü"),
    "edited-book": ("kitap", "Kitap Editörlüğü"),
}


class OrcidError(Exception):
    pass


def orcid_norm(v):
    """'https://orcid.org/0000-0001-...' gibi girdilerden ORCID'i ayıklar ve sağlama basamağını doğrular."""
    m = re.search(r"(\d{4})-?(\d{4})-?(\d{4})-?(\d{3}[\dX])", str(v or "").upper())
    if not m:
        return ""
    o = "-".join(m.groups())
    rakam = o.replace("-", "")
    t = 0
    for ch in rakam[:-1]:
        t = (t + int(ch)) * 2
    k = (12 - t % 11) % 11
    return o if rakam[-1] == ("X" if k == 10 else str(k)) else ""


def _json(url, retries=3):
    last = None
    for i in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=40) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                break
        except Exception as e:
            last = e
        time.sleep(1.5 * (i + 1))
    raise OrcidError(f"{urllib.parse.urlsplit(url).netloc} isteği başarısız: {last}")


def _v(d, *yol):
    for k in yol:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def _doi(ids):
    for e in (_v(ids, "external-id") or []):
        if (e.get("external-id-type") or "").lower() == "doi" and e.get("external-id-value"):
            return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", e["external-id-value"].strip(), flags=re.I).lower()
    return ""


def doi_norm(d):
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", str(d or "").strip(), flags=re.I).lower()


def _crossref(doi):
    d = _json(CROSSREF + urllib.parse.quote(doi, safe="/:;()"))
    return (d or {}).get("message") or {}


def _yazarlar_cr(cr):
    out = []
    for a in cr.get("author") or []:
        ad = " ".join(x for x in (a.get("family"), a.get("given")) if x) or a.get("name") or ""
        if ad:
            out.append(clean(ad))
    return ",".join(out)


def _yazarlar_orcid(work):
    out = []
    for c in _v(work, "contributors", "contributor") or []:
        ad = _v(c, "credit-name", "value")
        if ad:
            out.append(clean(ad))
    return ",".join(out)


def _tarih_parca(cr, anahtar="issued"):
    p = (_v(cr, anahtar, "date-parts") or [[None]])[0] or [None]
    return (p + [None, None, None])[:3]


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def eserler(orcid):
    """ORCID'deki eser özetleri: [{put, tip, baslik, yil, ay, gun, dergi, doi, url}]"""
    d = _json(f"{ORCID_API}/{orcid}/works")
    if d is None:
        raise OrcidError(f"ORCID bulunamadı: {orcid}")
    out = []
    for g in d.get("group") or []:
        ozet = (g.get("work-summary") or [None])[0]
        if not ozet:
            continue
        tarih = ozet.get("publication-date") or {}
        out.append({
            "put": ozet.get("put-code"),
            "tip": ozet.get("type") or "",
            "baslik": clean(_v(ozet, "title", "title", "value")),
            "yil": _int(_v(tarih, "year", "value")),
            "ay": _int(_v(tarih, "month", "value")),
            "gun": _int(_v(tarih, "day", "value")),
            "dergi": clean(_v(ozet, "journal-title", "value")),
            "doi": _doi(ozet.get("external-ids")) or _doi(g.get("external-ids")),
            "url": _v(ozet, "url", "value") or "",
        })
    return out


def _tam_eserler(orcid, putlar):
    """DOI'si olmayan eserlerin yazarlarını almak için ORCID'in toplu eser uç noktası."""
    out = {}
    for i in range(0, len(putlar), 50):
        d = _json(f"{ORCID_API}/{orcid}/works/" + ",".join(str(p) for p in putlar[i:i + 50])) or {}
        for b in d.get("bulk") or []:
            w = b.get("work") or {}
            if w.get("put-code"):
                out[w["put-code"]] = w
    return out


def normalize(e, cr, tam, hoca_id):
    kind, alt = TURLER[e["tip"]]
    cy, cm, cd = _tarih_parca(cr)
    yil = e["yil"] or _int(cy)
    ay = e["ay"] if e["yil"] else None
    if not ay and yil and _int(cy) == yil:
        ay, gun = _int(cm), _int(cd)
    else:
        gun = e["gun"] if ay else None
    doi = e["doi"]
    kap = clean((cr.get("container-title") or [""])[0]) or e["dergi"]
    issn = ", ".join(dict.fromkeys(cr.get("ISSN") or []))
    rec = {
        "tur_kod": kind,
        "kaynak_ad": "ORCID",
        "baslik": e["baslik"] or clean((cr.get("title") or [""])[0]),
        "yil": yil, "ay": ay, "gun": gun,
        "kapsam": "",
        "yazarlar": _yazarlar_cr(cr) or _yazarlar_orcid(tam),
        "doi": doi,
        "link": f"https://doi.org/{doi}" if doi else e["url"],
        "endeks": "",
    }
    if kind == "makale":
        rec.update({"tur": "", "dergi": kap, "cilt": clean(cr.get("volume")), "sayi": clean(cr.get("issue")),
                    "sayfa": clean(cr.get("page")), "issn": issn, "quartile": ""})
    elif kind == "bildiri":
        ev = cr.get("event") or {}
        yer = [x.strip() for x in str(ev.get("location") or "").split(",") if x.strip()]
        ey, em, ed = _tarih_parca(ev, "start")
        rec.update({
            "tur": "", "kategori": alt,
            "etkinlik": clean(ev.get("name")) or kap,
            "sehir": yer[0] if len(yer) > 1 else "", "ulke": yer[-1] if yer else "",
            "tarih": f"{_int(ed):02d}.{_int(em):02d}.{ey}" if ey and em and ed else "",
            "sayfa": clean(cr.get("page")),
        })
    else:
        bolum = alt == "Kitap Bölümü"
        rec.update({
            "alt_tur": alt, "tur": alt,
            "kitap_adi": kap if bolum else rec["baslik"],
            "yayinevi": clean(cr.get("publisher")),
            "editor": "", "isbn": ", ".join(dict.fromkeys(cr.get("ISBN") or [])),
            "sayfa": clean(cr.get("page")),
        })
    rec["atif"] = make_citation(rec)
    return {"source_id": f"orcid:{e['put']}", "hoca_id": hoca_id, "kind": kind, "data": rec}


def fetch(orcid, hoca_id, progress=None):
    """Döndürür: (kayıtlar, atlanan_tür_sayıları)"""
    ozetler = eserler(orcid)
    atlanan = {}
    secili = []
    for e in ozetler:
        if e["tip"] in TURLER and e["baslik"]:
            secili.append(e)
        else:
            atlanan[e["tip"] or "?"] = atlanan.get(e["tip"] or "?", 0) + 1
    tam = _tam_eserler(orcid, [e["put"] for e in secili if not e["doi"]]) if any(not e["doi"] for e in secili) else {}
    out = []
    for e in secili:
        cr = {}
        if e["doi"]:
            try:
                cr = _crossref(e["doi"])
            except OrcidError:
                cr = {}  # Crossref'e ulaşılamazsa ORCID bilgisiyle devam
        out.append(normalize(e, cr, tam.get(e["put"], {}), hoca_id))
        if progress:
            progress()
    return out, atlanan
