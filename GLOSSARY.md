# Satış Odaklı E-posta Takip Asistanı

Rebul çalışanlarının (satış, ÜR-GE, planlama, satın alma ve yönetim) yoğun Outlook e-posta trafiğinde kritik müşteri taleplerini, iç birim takiplerini ve yaklaşan terminleri kaçırmadan yönetmesini sağlayan kişisel yapay zekâ asistanı bağlamı.

## Çekirdek Takip Kavramları

**İş Vakası (`Case`)**:
Farklı konu başlıklarına ve e-posta zincirlerine dağılmış müşteri ve iç birim yazışmalarını tek bir somut ticari iş (müşteri + sipariş/ürün/konu) altında birleştiren ana takip birimi.
_Avoid_: Konu, teklif, ticket, mail zinciri, dosya

**Aksiyon Maddesi (`Action Item`)**:
Bir İş Vakası altında sorumlusu (`top kimde`), hedef tarihi ve yaşam döngüsü durumu bulunan tekil talep, takip adımı veya kullanıcının verdiği taahhüt.
_Avoid_: Alt görev, görev, commitment, to-do, hatırlatma kaydı

**İş Takibi (`Work Tracking`)**:
Bir İş Vakası ve bağlı Aksiyon Maddelerinin açılışından ara yanıta, sessizlik uyarısına ve kapanışına kadar geçen yapısal yaşam döngüsünün yönetilmesi.
_Avoid_: Mail takibi, inbox yönetimi, görev listesi

**Top Kimde (`Ball in Court`)**:
Bir Aksiyon Maddesinde sıradaki somut adımın hangi tarafta (`Ben`, `İç Birim` veya `Dış Muhatap`) beklendiğini gösteren sahiplik durumu.
_Avoid_: Atanan kişi, sorumlu departman

**Ara Yanıt (`Interim Reply`)**:
"Mailinizi aldım, bakıyoruz" gibi somut sonuç üretmeyen ancak işin karşı tarafça görüldüğünü kanıtlayan, Aksiyon Maddesini kapatmadan "Görüldü / İşlemde" durumuna taşıyan yanıt.
_Avoid_: Kısmi kapanış, cevaplandı

## Zamanlanmış İşler ve Uyarılar

**Zamanlanmış İş (`Scheduled Job`)**:
Kullanıcının manuel tetiklemesine ihtiyaç duymadan belirlenen periyotlarda çalışan otomatik sistem akışı (periyodik brifing üretimi, sessizlik/SLA kontrolü ve posta kutusu taraması).
_Avoid_: Cron, arka plan görevi, Copilot görevi

**Uyarı (`Alert`)**:
Kırmızı çizgi ihlali (VIP müşteri, memnuniyetsizlik, aynı gün veri talebi) veya yanıt sessizliği / yaklaşan termin nedeniyle kullanıcının dikkatine sunulan, kaynak e-posta bağlantılı öncelikli bildirim.
_Avoid_: Alarm, bildirim, hatırlatma, uyarı mesajı

**Sessizlik (`Silence`)**:
Yanıt veya somut adım beklenen bir Aksiyon Maddesinde belirlenen süre ya da eşik aşamasına rağmen karşı taraftan geri dönüş gelmemesi durumu.
_Avoid_: Gecikme, cevapsız mail

**Üç Aşamalı SLA (`Three-Stage SLA`)**:
Bir Aksiyon Maddesinin başlangıç tarihi ile hedef teslim tarihi (veya varsayılan yanıt süresi) arasındaki çalışma süresinin üç eşit dilime bölünerek son güne kalmadan kademeli Uyarı üretilmesi kuralı.
_Avoid_: Sabit alarm, zaman aşımı

**Brifing (`Briefing`)**:
Kullanıcının belirlediği zaman dilimlerinde (Sabah, Öğle, Akşam) üretilen; acil riskleri, beklenen aksiyonları, sessiz işleri ve ertesi gün önceliklerini kaynak e-posta bağlantılarıyla özetleyen periyodik görünüm.
_Avoid_: Günlük rapor, özet maili, bildirim özeti

## Muhatap Hafızası ve İnsan Onaylı Taslak

**Muhatap Notu (`Counterparty Note`)**:
Kullanıcının yalnızca kendi geçmiş yazışmalarından çıkarılan veya bizzat düzelttiği; bir dış kurum ya da kişinin iletişim hassasiyetlerini, olumlu karşıladığı yaklaşımları ve kritik geçmiş kararlarını kaynak e-postasıyla birlikte tutan kişisel kayıt.
_Avoid_: Paylaşılan müşteri hafızası, CRM kartı, profil özeti

**İnsan Onaylı Taslak (`HITL Draft`)**:
İş Vakası bağlamı, Muhatap Notları ve kullanıcının kendi gönderilmiş e-posta üslubundan beslenerek üretilen; ancak kullanıcının açık onayı olmadan asla gönderilmeyen yanıt, hızlı teyit veya takip hatırlatma metni.
_Avoid_: Otomatik yanıt, bot cevabı

**E-posta Dışı Kapanış (`Off-Email Closure`)**:
Telefon, Teams veya yüz yüze görüşme sonucu çözülen ya da iptal edilen bir Aksiyon Maddesinin veya İş Vakasının kullanıcının beyanıyla (sohbet veya tek tık aksiyonla) kapatılıp gelecekteki Brifing ve Uyarılardan çıkarılması.
_Avoid_: Manuel silme, geçersiz sayma

**Kontrol Noktalı Tekrar Oynatma (`Checkpoint Replay`)**:
Geçmiş 6 aylık e-posta verisi içinden seçilen belirli gün ve saat dilimlerinin, o andan sonraki e-postalardan hiçbir bilgi sızdırılmadan kronolojik olarak canlandırılması.
_Avoid_: Zaman makinesi, simülasyon, demo modu
