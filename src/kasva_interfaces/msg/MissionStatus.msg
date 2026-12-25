# Görev yürütücünün durumu. Her değişiklikte yayınlanır, sonradan bağlanan da sonuncuyu alır.
uint8 IDLE=0
uint8 RUNNING=1
uint8 SUCCEEDED=2
uint8 FAILED=3
uint8 STOPPED=4

uint8 state
string site           # robotun bulunduğu depo; harita taranırken boş
string mission        # çalışan ya da son çalışan görev
int32 step            # çalışan adım, 0'dan başlar; yoksa -1
int32 resume_step     # yarıda kalan görevin devam edeceği adım; yoksa -1
int32 round           # döngüde kaçıncı tur, 1'den başlar
bool loaded           # robotun üstünde raf var mı
bool scanning         # yeni bir harita taranıyor, görev başlatılmaz. RUNNING: robot alanı kendisi geziyor
string previous_site  # taramadan vazgeçilince dönülecek depo; yoksa boş
string message        # ileti, JSON: {"code": "runner.going", "values": {"point": "A"}}
