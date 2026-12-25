# Kasva

## "github gönderme işi"

Kullanıcı bunu dediğinde aşağıdakilerin hepsini sırayla yap. Bu söz hepsinin onayıdır, ara
adımlarda yeniden sorma.

1. **Commit:** `main`'deysen önce yeni bir dal aç. Değişiklikleri Türkçe bir mesajla commit'le:
   kısa başlık, boş satır, gerekiyorsa maddeler.
2. **Push:** Dalı `origin`'e gönder.
3. **Merge:** Dalı `main`'e birleştir ve `main`'i gönder. PR açma.
4. **Dalı sil:** Birleşen dalı hem yerelde (`git branch -d`) hem `origin`'de sil. Sonunda `main`'de kal.

`main` ve `old` dalları hiçbir zaman silinmez. Çakışma çıkarsa ya da push reddedilirse dur ve
durumu anlat; zorla gönderme (`--force`).
