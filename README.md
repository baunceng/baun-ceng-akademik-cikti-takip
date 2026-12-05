# BAÜN Bilgisayar Mühendisliği · Akademik Çıktı Takip

Bu platform, öğretim üyelerinin YÖK Akademik (YÖKSİS) ID'lerini kullanarak makale, bildiri, kitap, kitap bölümü, proje ve patent bilgilerini otomatik olarak çeker. Çekilen kayıtlar web arayüzünde düzenlenebilir ve filtrelenmiş hâliyle Excel'e aktarılabilir.

## Çalıştırma
```bash
pip install -r requirements.txt
python3 app.py          # ardından http://127.0.0.1:5050 adresini açın
```
macOS'ta `baslat.command`, Windows'ta `baslat.bat` dosyasına çift tıklamanız da yeterli.

## Aylık otomatik güncelleme
Veriler ayda bir kez YÖKSİS'ten otomatik olarak güncellenir: tüm aktif öğretim üyeleri, tüm türler, son 5 yıl. Bu özellik "YÖKSİS'ten Güncelle" penceresinden açılıp kapatılabilir ve varsayılan olarak açıktır. Güncellemeyi iki mekanizma tetikleyebilir:

1. **Platform açıkken:** Sunucu saatte bir kontrol eder. O ay güncelleme yapılmamışsa kendisi başlatır. Windows, macOS ve Linux'ta ek kurulum gerektirmez.
2. **Platform kapalıyken:** Bir kez şu komutu çalıştırmanız gerekir:
   ```bash
   python otomatik_kur.py           # kurar   (Windows: Görev Zamanlayıcı · macOS: launchd · Linux: cron)
   python otomatik_kur.py --kaldir  # kaldırır
   ```
   Kurulan görev her gün 09:00'da `sync_cli.py` dosyasını çalıştırır. Betik, o ay güncelleme zaten yapıldıysa hemen çıkar. Bu sayede ayın 1'inde bilgisayar kapalı olsa bile açıldığı ilk gün güncelleme yapılır. Çıktılar `otomatik_guncelleme.log` dosyasına yazılır.

İstediğiniz an elle güncellemek için: `python sync_cli.py --zorla`

> Bölümde sürekli açık duran bir sunucuya kurulursa 1. madde tek başına yeterlidir. Herkes aynı veriyi tarayıcıdan görür, kimsenin kendi bilgisayarında bir şey çalıştırması gerekmez.

## Özellikler
- **Öğretim üyeleri:** Her öğretim üyesi için ad, soyad ve YÖK ID tutulur (ünvan tutulmaz). Yeni bir üye isimle aranarak ya da profil linki yapıştırılarak eklenebilir. Bir üye pasife alınabilir ya da silinebilir.
- **Verileri güncelle (YÖKSİS):** Seçilen öğretim üyeleri ve türler için `akademik.yok.gov.tr` üzerindeki açık JSON API'sinden veri çekilir. Makalelerin indeks bilgisi (SCI-E, ESCI, Scopus, TR Dizin vb.), Q değeri, yazarlar, DOI/link ve atıf metni de bu sırada alınır.
- **ORCID (YÖKSİS'i tamamlar):** "Öğretim üyeleri" penceresinde ORCID numarası girilen kişilerin YÖKSİS'te bulunmayan makale, bildiri ve kitapları ORCID'den eklenir. YÖKSİS'teki bir kayıtla aynı olup olmadığına DOI'ye ya da başlığa bakılarak karar verilir. Dergi, cilt/sayı/sayfa, yazarlar ve ISSN bilgileri Crossref'ten tamamlanır. ORCID'de indeks bilgisi bulunmaz. Bu yüzden makalenin indeksi ISSN'e bakılarak **öneri** olarak doldurulur. Önce bölümün YÖKSİS kayıtlarında aynı dergiye bakılır, sonra `dergi_listeleri/` klasöründeki Clarivate ve Scopus listelerine (bkz. `dergi_listeleri/BENIOKU.txt`). Öneri, "Doğru, onayla" denene ya da düzeltilene kadar arayüzde ve Excel'de "Doğrulanacak (öneri)" olarak görünür. Daha sonra aynı yayın YÖKSİS'ten gelirse ORCID kaydı kendiliğinden kaldırılır.
- **İndeks doğrulama (öğretim üyeleri):** Üst menüdeki "İndeks doğrulama" penceresinde her öğretim üyesi için bir Excel indirilir. Dosyada yalnızca o kişinin ORCID'den gelen kayıtları bulunur. "Makaleler" sayfasında indeksi doğrulanmamış ya da hiç girilmemiş makaleler vardır: öğretim üyesi sarı "Doğru indeks" sütununu listeden seçer (öneri doğruysa aynısını) ve isterse Q değerini girer. "Bildiriler" sayfasında ulusal/uluslararası ya da tam metin/özet bilgisi eksik bildiriler vardır (ORCID bunları vermez). Her iki sayfada "Not" sütununa açıklama yazılabilir. Gelen dosya aynı pencereden yüklenir. Makaleler "Doğrulandı" olur, notlar ekranda listelenir ve web sayfası arka planda güncellenir. Doğrulanan indeks, sonraki ORCID güncellemelerinde öneri değişse bile korunur. Excel'deki "İndeks Durumu" sütunu her makalenin durumunu gösterir: YÖKSİS kaydı, Doğrulandı, Doğrulanacak (öneri) ya da Girilmedi.
- **Google Form ile bildirim:** Öğretim üyeleri YÖKSİS'ten alınamayan yayın, bildiri, kitap, proje ve patentlerini (ya da bir kayıttaki hatayı) bir Google Form'la bildirir. Form herkese açık sitedeki "Yayın bildir" düğmesinden açılır. Bildirimler her sabah (ve "Form bildirimleri" penceresindeki "Şimdi kontrol et" ile) alınır, Mac'te bildirim gösterilir ve uygulamada **onay bekler**. Onaylanan bildirim, kaynağı "Form" olan bir kayıt olarak eklenir ve web sayfası güncellenir. Kurulum bir kez yapılır: "Form bildirimleri › Kurulum ve bağlantılar" penceresindeki kodu (`form_kurulum.gs`) bölümün ya da hocanın Google hesabıyla script.google.com'da çalıştırmak formu, yanıt tablosunu ve gönderim tetikleyicisini oluşturur. Yanıt tablosunun yalnızca "Platform" sayfası CSV olarak web'de yayınlanır; formda e-posta toplanmaz.
- **Düzenleme:** Her alan değiştirilebilir. Elle yaptığınız düzeltmeler ayrı bir katmanda saklanır, bu yüzden sonraki güncellemelerde kaybolmaz. "Kaynaktaki değere dön" ile özgün veriye dönebilirsiniz. İstemediğiniz kayıtları gizleyebilirsiniz. YÖKSİS'te bulunmayan çıktıları (örneğin TÜBİTAK 2209 danışmanlıkları) elle ekleyebilirsiniz.
- **Filtreler:** Ay/yıl aralığı seçilebilir (varsayılan son 5 yıl, Ocak–Aralık). Bunun yanında öğretim üyesi, tür/indeks, kapsam ve metin araması ile filtreleme yapılabilir.
- **Sıralama:** Kayıtlar yeniden eskiye sıralanır, en eski kayıt en altta yer alır.
- **Excel:** Özet sayfası (yıllara göre sayımlar ve grafik), Makaleler, Bildiriler, Kitaplar, Projeler, Patentler ve Öğretim Üyeleri sayfalarından oluşur. Aynı yayını giren hocalar isteğe bağlı olarak tek satırda birleştirilir. Her sayfanın en sağında çalışmanın **APA 7 künyesi** bulunur: Türkçe başlıklı çalışmalarda Türkçe APA kuralları ("ve", "ss.", "içinde", "[Sözlü bildiri]"), diğerlerinde İngilizce APA kuralları kullanılır. YÖKSİS adları "SOYAD AD" olarak verdiği için, DOI'si olan çalışmalarda hangi kelimenin soyad olduğu Crossref'ten öğrenilir ve veritabanında saklanır (yeni DOI'ler her güncellemede eklenir). Adlar YÖKSİS'teki yazımıyla, bölüm hocalarının soyadları her zaman doğru Türkçe yazımıyla yazılır. Excel hücresinde italik kullanılamadığından dergi ve kitap adları düz yazılır.

## Ay bilgisi hakkında
YÖKSİS, ay bilgisini yalnızca **bildirilerde** (etkinlik tarihi) ve **projelerde** (başlangıç tarihi) veriyor. Makale, kitap ve patentlerde yalnızca yıl bulunuyor. Bu kayıtlar ay filtresinde "Ay bilgisi olmayanları dahil et" seçeneğine göre yıl bazında değerlendirilir. Ayı tablodaki tarih sütunundan seçerek elle girebilirsiniz.

## Dosyalar
`app.py` (sunucu) · `yok_client.py` (YÖK API istemcisi) · `orcid_client.py` (ORCID + Crossref) · `dergi_index.py` (ISSN → indeks önerisi) · `dogrulama.py` (öğretim üyesi doğrulama Excel'i) · `kunye.py` (APA 7 künyesi) · `form.py` + `form_kurulum.gs` (Google Form bildirimleri) · `db.py` (SQLite, `veri.db`) · `schema.py` (alanlar/filtre) · `excel_export.py` · `static/` (arayüz)

## Web sayfası (salt okunur)

https://baunceng.github.io/baun-ceng-akademik-cikti-takip/

Veriler YÖK Akademik'ten yerel platformla çekilir (YÖK, GitHub sunucularından gelen istekleri kabul etmediği için). Her güncellemeden sonra `yayinla.py` verileri `docs/` klasörüne yazar ve GitHub'a gönderir; GitHub Pages bu klasörü yayınlar. Sayfada filtreleme, arama ve Excel indirme vardır, düzenleme yoktur. Gizlenen kayıtlar yayınlanmaz.

- Elle düzeltmeleri hemen yansıtmak için: "YÖKSİS'ten güncelle" penceresindeki "Web sayfasını şimdi güncelle" ya da `python yayinla.py`
