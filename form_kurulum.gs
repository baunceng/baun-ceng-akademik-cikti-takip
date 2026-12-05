/**
 * BAÜN Bilgisayar Mühendisliği · Akademik çıktı bildirim formu — KURULUM
 *
 * 1) https://script.google.com adresinde "Yeni proje" açın, içindekini silip bu kodun tamamını yapıştırın.
 * 2) Üstteki işlev listesinden "kur" seçili iken "Çalıştır"a basın, istenen izinleri verin.
 * 3) Alttaki "Yürütme günlüğü"nde yazan adımları izleyin (form bağlantısı + yanıtları yayınlama).
 *
 * Öğretim üyesi listesi değişirse: akademik çıktı uygulamasından kodu yeniden kopyalayıp bu projeye
 * yapıştırın ve yalnızca "hocalariGuncelle" işlevini çalıştırın ("kur"u tekrar çalıştırmayın).
 */

const HOCALAR = /*HOCALAR*/[];
const SECENEK = /*SECENEK*/{};
const ISLEMLER = /*ISLEMLER*/[];
const SAYFA = 'Platform';

function kur() {
  const ozellik = PropertiesService.getScriptProperties();
  if (ozellik.getProperty('FORM_ID')) {
    throw new Error('Form zaten kurulmuş: ' + FormApp.openById(ozellik.getProperty('FORM_ID')).getEditUrl() +
      '\nÖğretim üyesi listesini güncellemek için "hocalariGuncelle" işlevini çalıştırın.');
  }
  const form = FormApp.create('BAÜN Bilgisayar Mühendisliği · Akademik çıktı bildirimi');
  form.setDescription('YÖKSİS\'ten alınamayan ya da ORCID\'de bulunmayan yayın, proje ve patentlerinizi bu formla ' +
    'bildirebilirsiniz. Bildiriminiz bölümde kontrol edildikten sonra akademik çıktı listesine eklenir.');
  form.setCollectEmail(false);
  form.setConfirmationMessage('Teşekkürler. Bildiriminiz kontrol edildikten sonra listeye eklenecek.');
  form.setAllowResponseEdits(false);

  const alanlar = {};
  const ekle = (item, anahtar) => { alanlar[item.getId()] = anahtar; return item; };
  const metin = (baslik, anahtar, zorunlu, aciklama) =>
    ekle(form.addTextItem().setTitle(baslik).setRequired(!!zorunlu).setHelpText(aciklama || ''), anahtar);
  const uzun = (baslik, anahtar, zorunlu, aciklama) =>
    ekle(form.addParagraphTextItem().setTitle(baslik).setRequired(!!zorunlu).setHelpText(aciklama || ''), anahtar);
  const liste = (baslik, anahtar, secenekler, zorunlu, aciklama) =>
    ekle(form.addListItem().setTitle(baslik).setChoiceValues(secenekler).setRequired(!!zorunlu)
      .setHelpText(aciklama || ''), anahtar);
  const yil = (baslik, anahtar) => ekle(form.addTextItem().setTitle(baslik).setRequired(true)
    .setValidation(FormApp.createTextValidation().requireNumberBetween(1950, 2100)
      .setHelpText('Dört haneli yıl yazın, örn. 2026').build()), anahtar);
  const ay = (baslik, anahtar) => ekle(form.addListItem().setTitle(baslik)
    .setChoiceValues(['1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12']).setRequired(false)
    .setHelpText('Biliyorsanız (1 = Ocak)'), anahtar);
  const tarih = (baslik, anahtar, zorunlu) => ekle(form.addDateItem().setTitle(baslik).setRequired(!!zorunlu), anahtar);
  const YAZAR = 'Tüm yazarlar, yayındaki sırayla, virgülle ayırarak: Soyad Ad, Soyad Ad (örn. Yılmaz Ayşe, Demir Ali Can)';

  // --- 1. sayfa
  ekle(form.addListItem().setTitle('Öğretim üyesi').setChoiceValues(HOCALAR).setRequired(true), '_hoca');
  const islem = ekle(form.addMultipleChoiceItem().setTitle('Ne bildirmek istiyorsunuz?').setRequired(true), '_islem');

  const bolumler = {};
  const bolum = (ad, baslik) => { bolumler[ad] = form.addPageBreakItem().setTitle(baslik); return bolumler[ad]; };

  bolum('Yeni makale', 'Makale');
  uzun('Makale başlığı', 'baslik', true);
  uzun('Yazarlar', 'yazarlar', true, YAZAR);
  metin('Dergi', 'dergi', true);
  yil('Yayın yılı', 'yil'); ay('Yayın ayı', 'ay');
  metin('Cilt', 'cilt'); metin('Sayı', 'sayi'); metin('Sayfa', 'sayfa', false, 'örn. 120-135');
  metin('DOI', 'doi', false, 'örn. 10.1016/j.eswa.2022.116650'); metin('ISSN', 'issn');
  liste('Derginin indeksi', 'tur', SECENEK.indeks, true, 'Makalenin yayımlandığı yıl derginin tarandığı indeks');
  liste('Q (JIF)', 'quartile', SECENEK.q, false, 'Biliyorsanız (JCR çeyreği)');

  bolum('Yeni bildiri', 'Bildiri');
  uzun('Bildiri başlığı', 'baslik', true);
  uzun('Yazarlar', 'yazarlar', true, YAZAR);
  uzun('Etkinlik / kongre adı', 'etkinlik', true);
  metin('Şehir', 'sehir'); metin('Ülke', 'ulke');
  tarih('Etkinlik tarihi (başlangıç)', 'tarih', true);
  liste('Ulusal / Uluslararası', 'tur', SECENEK.kapsam, true);
  liste('Kategori', 'kategori', SECENEK.kategori, true);
  metin('Sayfa', 'sayfa', false, 'Bildiri kitabındaki sayfalar, örn. 45-52');
  metin('DOI', 'doi'); metin('Bağlantı', 'link', false, 'DOI yoksa bildirinin ya da kongrenin bağlantısı');

  bolum('Yeni kitap', 'Kitap');
  uzun('Kitap adı', 'baslik', true);
  uzun('Yazarlar', 'yazarlar', true, YAZAR);
  metin('Yayınevi', 'yayinevi', true); yil('Yayın yılı', 'yil');
  metin('ISBN', 'isbn'); metin('Sayfa sayısı', 'sayfa');
  liste('Ulusal / Uluslararası', 'kapsam', SECENEK.kitapKapsam, true);
  metin('DOI', 'doi'); metin('Bağlantı', 'link');

  bolum('Yeni kitap bölümü', 'Kitap bölümü');
  uzun('Bölüm başlığı', 'baslik', true);
  uzun('Bölüm yazarları', 'yazarlar', true, YAZAR);
  uzun('Kitap adı', 'kitap_adi', true);
  metin('Editör(ler)', 'editor', false, 'Soyad Ad, Soyad Ad');
  metin('Yayınevi', 'yayinevi', true); yil('Yayın yılı', 'yil');
  metin('Sayfa aralığı', 'sayfa', false, 'Bölümün sayfaları, örn. 45-62');
  metin('ISBN', 'isbn');
  liste('Ulusal / Uluslararası', 'kapsam', SECENEK.kitapKapsam, true);
  metin('DOI', 'doi'); metin('Bağlantı', 'link');

  bolum('Yeni kitap editörlüğü', 'Kitap editörlüğü');
  uzun('Kitap adı', 'baslik', true);
  uzun('Editörler', 'yazarlar', true, 'Soyad Ad, Soyad Ad');
  metin('Yayınevi', 'yayinevi', true); yil('Yayın yılı', 'yil');
  metin('ISBN', 'isbn');
  liste('Ulusal / Uluslararası', 'kapsam', SECENEK.kitapKapsam, true);
  metin('Bağlantı', 'link');

  bolum('Yeni proje', 'Proje');
  uzun('Proje adı', 'baslik', true);
  liste('Proje türü', 'tur', SECENEK.projeTur, true);
  metin('Proje numarası', 'proje_no');
  liste('Projedeki rolünüz', 'rol', SECENEK.rol, true);
  liste('Durum', 'durum', SECENEK.durum, true);
  tarih('Başlangıç tarihi', 'baslangic', true); tarih('Bitiş tarihi', 'bitis', false);
  metin('Bütçe', 'butce', false, 'örn. 450000 TRY');
  metin('Destekleyen / yürütücü kurum', 'kurum');
  uzun('Proje ekibi', 'ekip', false, 'Ad SOYAD (Rol); Ad SOYAD (Rol)');
  uzun('Çalışan öğrenciler', 'ogrenciler');

  bolum('Yeni patent / faydalı model', 'Patent / faydalı model');
  uzun('Patent adı', 'baslik', true);
  liste('Tür', 'tur', SECENEK.patentTur, true);
  liste('Durum', 'durum', SECENEK.durum, true);
  metin('Başvuru / tescil numarası', 'basvuru_no');
  yil('Yıl', 'yil'); ay('Ay', 'ay');
  metin('Başvuru sahibi', 'basvuru_sahibi');
  uzun('Buluş sahipleri', 'bulus_sahibi', false, 'Ad SOYAD, Ad SOYAD');
  metin('Bağlantı', 'link');

  bolum('Mevcut bir kaydı düzeltme', 'Düzeltme');
  uzun('Hangi kayıt?', 'duzeltme_kayit', true, 'Kaydın başlığı ve yılı');
  uzun('Ne düzeltilmeli?', 'duzeltme', true, 'Doğrusunu yazın (örn. "İndeksi ESCI değil SCI-E", "Bu yayın bana ait değil")');

  // Her bölüm bitince form gönderilsin (bir sonraki bölüme geçmesin)
  const sira = ISLEMLER.map(ad => bolumler[ad]);
  sira.slice(1).forEach(pb => pb.setGoToPage(FormApp.PageNavigationType.SUBMIT));
  islem.setChoices(ISLEMLER.map(ad => islem.createChoice(ad, bolumler[ad])));

  // Yanıt tablosu ve platformun okuyacağı sayfa
  const tablo = SpreadsheetApp.create('BAÜN Bilgisayar Mühendisliği · Akademik çıktı bildirimleri (yanıtlar)');
  form.setDestination(FormApp.DestinationType.SPREADSHEET, tablo.getId());
  const sayfa = tablo.insertSheet(SAYFA);
  sayfa.appendRow(['yanit_no', 'zaman', 'veri']);
  sayfa.getRange('A:C').setNumberFormat('@');

  ozellik.setProperties({FORM_ID: form.getId(), TABLO_ID: tablo.getId(), ALANLAR: JSON.stringify(alanlar)});
  ScriptApp.newTrigger('gonderildi').forForm(form).onFormSubmit().create();

  console.log([
    'KURULUM TAMAM.',
    '',
    '1) FORM BAĞLANTISI (öğretim üyelerine ve uygulamaya):',
    '   ' + form.getPublishedUrl(),
    '',
    '2) YANITLARI UYGULAMAYA AÇMAK İÇİN şu tabloyu açın:',
    '   ' + tablo.getUrl(),
    '   Dosya > Paylaş > Web\'de yayınla > "Tüm doküman" yerine "' + SAYFA + '" seçin >',
    '   "Web sayfası" yerine "Virgülle ayrılmış değerler (.csv)" seçin > Yayınla.',
    '   Çıkan bağlantıyı (…output=csv ile biter) uygulamadaki "Form bildirimleri" penceresine yapıştırın.',
    '',
    '3) Form düzenleme bağlantısı (gerekirse): ' + form.getEditUrl(),
  ].join('\n'));
}

/** Form her gönderildiğinde çalışır: yanıtı platformun okuyacağı tek satıra çevirir. */
function gonderildi(e) {
  const alanlar = JSON.parse(PropertiesService.getScriptProperties().getProperty('ALANLAR'));
  const veri = {};
  e.response.getItemResponses().forEach(ir => {
    const anahtar = alanlar[ir.getItem().getId()];
    if (anahtar) veri[anahtar] = ir.getResponse();
  });
  const tablo = SpreadsheetApp.openById(PropertiesService.getScriptProperties().getProperty('TABLO_ID'));
  tablo.getSheetByName(SAYFA).appendRow([e.response.getId(), new Date().toISOString(), JSON.stringify(veri)]);
}

/** Öğretim üyesi listesi değiştiğinde çalıştırın (yeni kodu yapıştırdıktan sonra). */
function hocalariGuncelle() {
  const form = FormApp.openById(PropertiesService.getScriptProperties().getProperty('FORM_ID'));
  const item = form.getItems(FormApp.ItemType.LIST)[0].asListItem();
  item.setChoiceValues(HOCALAR);
  console.log('Öğretim üyesi listesi güncellendi: ' + HOCALAR.length + ' kişi.');
}
