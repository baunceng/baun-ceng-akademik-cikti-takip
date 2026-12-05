"""Komut satırından / zamanlanmış görevden veri güncellemesi (YÖKSİS + ORCID).

  python sync_cli.py            -> bu ay henüz güncellenmemiş kaynaklar için çalışır (zamanlayıcı bunu çağırır)
  python sync_cli.py --zorla    -> her durumda iki kaynak için de çalışır
  python sync_cli.py --orcid    -> yalnızca ORCID (her durumda)
"""
import os
import sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))

import db  # noqa: E402
import senkron  # noqa: E402


def form_kontrol():
    """Google Form bildirimlerini her gün alır; yeni varsa Mac'te bildirim gösterir."""
    import form
    try:
        yeni = form.cek()
    except form.FormHatasi as e:
        print(f"[{db.now()}] Form bildirimleri alınamadı: {e}")
        return
    if yeni:
        print(f"[{db.now()}] {yeni} yeni form bildirimi onay bekliyor.")
        try:
            import subprocess
            subprocess.run(["osascript", "-e", f'display notification "{yeni} yeni bildirim onay bekliyor. '
                            f'Uygulamada “Form bildirimleri”ne bakın." with title "Akademik Çıktı Takibi"'],
                           check=False, timeout=10)
        except Exception:
            pass


def main():
    db.init()
    form_kontrol()
    zorla = "--zorla" in sys.argv
    kaynaklar = ["orcid"] if "--orcid" in sys.argv else senkron.KAYNAKLAR if zorla else senkron.gerekli_kaynaklar()
    if not kaynaklar:
        print(f"[{db.now()}] Bu ay zaten güncellendi ({senkron.son_guncelleme()}) "
              f"veya otomatik güncelleme kapalı. Çıkılıyor.")
        return 0
    adlar = {"yoksis": "YÖKSİS", "orcid": "ORCID"}
    print(f"[{db.now()}] Güncelleme başlıyor: {', '.join(adlar[k] for k in kaynaklar)}")
    senkron.calistir(kaynak="zamanlayici" if len(sys.argv) == 1 else "komut", kaynaklar=kaynaklar)
    hatalar = senkron.JOB["hatalar"]
    print(f"[{db.now()}] Bitti. {senkron.JOB['ozet']}. {len(hatalar)} hata."
          + "".join(f"\n  - {h}" for h in hatalar))
    return 1 if hatalar else 0


if __name__ == "__main__":
    sys.exit(main())
