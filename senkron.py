"""Veri güncellemesi (YÖKSİS + ORCID) — hem web sunucusu hem zamanlanmış görev (sync_cli.py) kullanır.

YÖKSİS  : ana kaynak; tüm türler.
ORCID   : ORCID numarası girilmiş öğretim üyeleri için YALNIZCA YÖKSİS'te bulunmayan makale/bildiri/kitaplar
          eklenir (DOI ya da başlık eşleşmesiyle). Makalelerin indeksi ISSN üzerinden ÖNERİ olarak doldurulur.
"""
import threading
import traceback
from datetime import datetime

import db
import dergi_index
import orcid_client as orcid
import yok_client as yok
from schema import TURLER, _norm

KAYNAKLAR = ("yoksis", "orcid")
JOB = {"calisiyor": False, "mesaj": "", "ilerleme": 0, "toplam": 0, "hatalar": [], "bitis": None, "kaynak": "",
       "ozet": ""}
_lock = threading.Lock()


def varsayilan_min_yil():
    return 0  # tüm yıllar çekilir; "son 5 yıl" yalnızca ekrandaki varsayılan filtredir


# ------------------------------------------------------------------ ORCID yardımcıları
def _baslik_anahtar(s):
    n = _norm(s)
    return n[:150] if len(n) >= 15 else ""


def _yoksis_anahtarlari(hoca_id):
    """Hocanın ORCID dışı kayıtlarının DOI ve başlık anahtarları (gizlenenler dahil)."""
    doi, bas = set(), set()
    for r in db.kayitlar():
        if r["hoca_id"] != hoca_id or (r["source_id"] or "").startswith("orcid:"):
            continue
        if r.get("doi"):
            doi.add(orcid.doi_norm(r["doi"]))
        for k in (r.get("baslik"), r.get("kitap_adi")):
            if _baslik_anahtar(k):
                bas.add(_baslik_anahtar(k))
    return doi, bas


def _tekrar_mi(data, doi, bas):
    return (data.get("doi") and orcid.doi_norm(data["doi"]) in doi) or \
        (_baslik_anahtar(data.get("baslik")) and _baslik_anahtar(data.get("baslik")) in bas)


def orcid_tekrarlarini_temizle(hoca_id):
    """YÖKSİS'ten de gelen ORCID kayıtlarını kaldırır. Döndürür: kaldırılan sayısı."""
    doi, bas = _yoksis_anahtarlari(hoca_id)
    ids = [r["id"] for r in db.kayitlar()
           if r["hoca_id"] == hoca_id and (r["source_id"] or "").startswith("orcid:") and _tekrar_mi(r["kaynak"], doi, bas)]
    if ids:
        db.kayitlari_kaldir(ids)
    return len(ids)


def yerel_dergi_gecmisi():
    """{issn: [(yil, tur, kapsam)]} — YÖKSİS'ten gelmiş makalelerden."""
    out = {}
    for r in db.kayitlar():
        if r["kind"] != "makale" or r["manuel"] or (r["source_id"] or "").startswith("orcid:"):
            continue
        tur = r["kaynak"].get("tur") or ""
        if not tur or "Diğer" in tur:
            continue
        for n in dergi_index.issn_listesi(r.get("issn")):
            out.setdefault(n, []).append((r.get("yil"), tur, r["kaynak"].get("kapsam") or ""))
    return out


def indeks_oner(data, yerel):
    """Makale kaydına indeks önerisi ekler (yerinde)."""
    o = dergi_index.oner(dergi_index.issn_listesi(data.get("issn")), data.get("yil"), yerel)
    data["tur_oneri"] = bool(o)
    data["tur_kaynagi"] = o["neden"] if o else ""
    if o:
        data["tur"] = o["tur"]
        data["kapsam"] = data.get("kapsam") or o["kapsam"]
    data["atif"] = yok.make_citation(data)


def _orcid_hoca(h, kinds, yerel, tick):
    """Döndürür: (eklenen/güncellenen, YÖKSİS'te zaten olan, atlanan türler)"""
    items, atlanan = orcid.fetch(h["orcid"], h["yok_id"], progress=tick)
    doi, bas = _yoksis_anahtarlari(h["yok_id"])
    gorulen_doi, gorulen_bas, yeni, tekrar = set(), set(), [], 0
    for it in items:
        d = it["data"]
        if it["kind"] not in kinds:
            continue
        if _tekrar_mi(d, doi, bas):
            tekrar += 1
            continue
        k_doi, k_bas = orcid.doi_norm(d.get("doi")), _baslik_anahtar(d.get("baslik"))
        if (k_doi and k_doi in gorulen_doi) or (k_bas and k_bas in gorulen_bas):
            continue  # ORCID'de aynı eser iki kez girilmiş
        gorulen_doi.add(k_doi)
        gorulen_bas.add(k_bas)
        if it["kind"] == "makale":
            indeks_oner(d, yerel)
        yeni.append(it)
    db.orcid_yaz(h["yok_id"], yeni)
    orcid_tekrarlarini_temizle(h["yok_id"])
    return len(yeni), tekrar, atlanan


# ------------------------------------------------------------------ çalıştırma
def calistir(hoca_ids=None, kinds=None, min_year=None, detay=True, kaynak="elle", kaynaklar=KAYNAKLAR, log=print):
    """Güncellemeyi çalıştırır (bloklar). Zaten çalışıyorsa False döner."""
    with _lock:
        if JOB["calisiyor"]:
            return False
        JOB.update(calisiyor=True, mesaj="Başlıyor…", kaynak=kaynak, ozet="")
    try:
        kaynaklar = [k for k in (kaynaklar or KAYNAKLAR) if k in KAYNAKLAR]
        hocalar = {h["yok_id"]: h for h in db.hocalar()}
        aktifler = {h["yok_id"] for h in db.hocalar(sadece_aktif=True)}
        hoca_ids = hoca_ids or sorted(aktifler, key=lambda i: db.tr_key(hocalar[i]["soyad"]))
        kinds = kinds or list(TURLER)
        min_year = int(min_year or varsayilan_min_yil()) or None
        tam = set(kinds) == set(TURLER) and set(hoca_ids) >= aktifler
        JOB.update(toplam=len(hoca_ids), ilerleme=0, hatalar=[], bitis=None)
        yok_ok = orcid_ok = orcid_eklenen = 0
        yok_kapali = None
        yerel = yerel_dergi_gecmisi() if "orcid" in kaynaklar else {}
        for i, hid in enumerate(hoca_ids):
            h = hocalar.get(hid, {"ad": "", "soyad": hid, "yok_id": hid})
            ad = f"{h['ad']} {h['soyad']}".strip()
            n = {"c": 0}

            def tick(etiket="yayın"):
                n["c"] += 1
                JOB["mesaj"] = f"{ad}: {n['c']} {etiket} işlendi…"

            if "yoksis" in kaynaklar and not yok_kapali:
                try:
                    JOB["mesaj"] = f"{ad}: YÖKSİS'ten yayınlar çekiliyor…"
                    yk = [k for k in kinds if k in ("makale", "bildiri", "kitap")]
                    if yk:
                        items = [it for it in yok.fetch_yayinlar(hid, min_year, detail=detay, progress=tick)
                                 if it["kind"] in yk]
                        db.senkron_yaz(hid, yk, items, min_year)
                    if "proje" in kinds:
                        JOB["mesaj"] = f"{ad}: projeler çekiliyor…"
                        db.senkron_yaz(hid, ["proje"], yok.fetch_projeler(hid, min_year), min_year)
                    if "patent" in kinds:
                        JOB["mesaj"] = f"{ad}: patentler çekiliyor…"
                        db.senkron_yaz(hid, ["patent"], yok.fetch_patentler(hid, min_year), min_year)
                    db.hoca_senkron_isaretle(hid)
                    orcid_tekrarlarini_temizle(hid)
                    yok_ok += 1
                    log(f"  ✓ YÖKSİS {ad}")
                except yok.YokErisimYok as e:
                    yok_kapali = str(e)
                    JOB["hatalar"].append(f"{e} — YÖKSİS adımı tüm öğretim üyeleri için atlandı.")
                    log(f"  ✗ {e}")
                except Exception as e:
                    traceback.print_exc()
                    JOB["hatalar"].append(f"{ad} (YÖKSİS): {e}")
                    log(f"  ✗ YÖKSİS {ad}: {e}")
            if "orcid" in kaynaklar and h.get("orcid"):
                try:
                    JOB["mesaj"] = f"{ad}: ORCID'den eserler çekiliyor…"
                    e_, t_, _ = _orcid_hoca(h, kinds, yerel, lambda: tick("ORCID eseri"))
                    orcid_ok += 1
                    orcid_eklenen += e_
                    log(f"  ✓ ORCID {ad}: {e_} eser YÖKSİS'te yok, eklendi/güncellendi; {t_} eser zaten YÖKSİS'te")
                except Exception as e:
                    traceback.print_exc()
                    JOB["hatalar"].append(f"{ad} (ORCID): {e}")
                    log(f"  ✗ ORCID {ad}: {e}")
            JOB["ilerleme"] = i + 1
        bitis = db.now()
        ay = datetime.now().strftime("%Y-%m")
        if "yoksis" in kaynaklar and tam and yok_ok:
            db.ayar_yaz("son_tam_senkron", bitis)
            db.ayar_yaz("son_tam_senkron_ay", ay)
        if "orcid" in kaynaklar and set(hoca_ids) >= aktifler and orcid_ok:
            db.ayar_yaz("son_orcid", bitis)
            db.ayar_yaz("son_orcid_ay", ay)
        parca = []
        if "yoksis" in kaynaklar:
            parca.append("YÖKSİS erişime kapalı" if yok_kapali else f"YÖKSİS: {yok_ok} kişi")
        if "orcid" in kaynaklar:
            parca.append(f"ORCID: {orcid_ok} kişi, YÖKSİS'te olmayan {orcid_eklenen} eser")
        JOB["ozet"] = " · ".join(parca)
        JOB.update(bitis=bitis, mesaj="Tamamlandı · " + JOB["ozet"])
        # APA künyesi için yeni DOI'lerin yazar adlarını Crossref'ten al (hata güncellemeyi bozmasın)
        try:
            import kunye
            kunye.crossref_doldur(log=log)
        except Exception as e:
            log(f"  ! Crossref yazar bilgisi alınamadı: {e}")
        # Web sayfasını (GitHub Pages) güncelle; internet/GitHub sorunu güncellemeyi bozmasın
        try:
            import yayinla
            JOB["mesaj"] += " · " + yayinla.yayinla()
        except Exception as e:
            log(f"  ! Web sayfası güncellenemedi: {e}")
            JOB["mesaj"] += " · Web sayfası güncellenemedi"
        return True
    finally:
        JOB["calisiyor"] = False


def baslat_arkaplan(**kw):
    if JOB["calisiyor"]:
        return False
    threading.Thread(target=calistir, kwargs=kw, daemon=True).start()
    return True


# ------------------------------------------------------------------ aylık otomatik
def oto_aktif():
    return db.ayar_oku("oto_aktif", "1") == "1"


def gerekli_kaynaklar():
    """Otomatik güncelleme açıksa bu ay henüz güncellenmemiş kaynaklar."""
    if not oto_aktif():
        return []
    ay = datetime.now().strftime("%Y-%m")
    out = []
    if db.ayar_oku("son_tam_senkron_ay") != ay:
        out.append("yoksis")
    if db.ayar_oku("son_orcid_ay") != ay and any(h.get("orcid") for h in db.hocalar(sadece_aktif=True)):
        out.append("orcid")
    return out


def bu_ay_gerekli():
    return bool(gerekli_kaynaklar())


def son_guncelleme():
    return max(filter(None, [db.ayar_oku("son_tam_senkron"), db.ayar_oku("son_orcid")]), default=None)


def sonraki_tarih():
    n = datetime.now()
    if bu_ay_gerekli():
        return "bugün / ilk fırsatta"
    y, m = (n.year + 1, 1) if n.month == 12 else (n.year, n.month + 1)
    return f"01.{m:02d}.{y}"


def durum():
    return {
        "oto_aktif": oto_aktif(),
        "son_tam_senkron": son_guncelleme(),
        "son_yoksis": db.ayar_oku("son_tam_senkron"),
        "son_orcid": db.ayar_oku("son_orcid"),
        "sonraki": sonraki_tarih() if oto_aktif() else None,
    }
