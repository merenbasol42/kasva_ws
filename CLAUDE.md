# Kasva

ROS 2 Jazzy + Gazebo Harmonic simülasyonu. Kod yorumları, arayüz metinleri ve belgeler Türkçedir.
Kullanım, launch seçenekleri, konular ve ayarlar `README.md` içindedir; yalnızca ilgili başlığı oku.

## Nerede ne var (`src/`)

- `kasva_control/kasva_control/`: `mission_runner.py` (görev yürütme), `missions.py` (depo ve görev
  dosyaları), `localization.py` (AMCL ile SLAM arasında geçiş), `exploration.py` (otomatik taramada
  gidilecek yer), `rack.py` (rafı bulma), `scan_filter.py` (lidarı 230 dereceye kırpma, taşınan rafı
  silme), `geometry.py` (ortak hesaplar)
- `kasva_gateway/kasva_gateway/`: `server.py` (WebSocket), `ros_link.py` (ROS tarafı),
  `library.py` (depo düzenleme), `site_map.py` (harita, taranan harita)
- `kasva_gateway/web/`: `style.css`, `lang/` (metinler), `js/app.js` (iskelet). `js/` altında üstteki
  alttakini kullanır, tersi olmaz:
  - `views/`: `missions.js`, `teleop.js`, `scan.js` (harita tarama), `header.js`, `playbar.js`, `dialogs.js`, `login.js`;
    `map/`: `map.js` (bölüm), `view.js` (yer ve yakınlık), `gestures.js`, `drawing.js`, `point-card.js`
  - `ui/`: `widgets.js` (ortak parçalar), `dom.js`, `icons.js`, `theme.js`
  - `core/`: `store.js` (durum ve komutlar), `link.js` (bağlantı), `i18n.js` (dil seçimi)
- `kasva_simulate/`: `launch/gazebo.launch.py` (Gazebo, robot, köprü), `worlds/`, `models/`, `config/bridge.yaml`,
  `plugins/<ad>/` (kendi Gazebo eklentilerimiz, C++; `patrol` örnektir, ekleme adımları README'de)
- `kasva_bringup/`: `launch/` (`simulate` → `navigate` → `gazebo.launch.py`), `config/`, `sites/` (depolar:
  harita, noktalar, görevler; kullanıcının verisidir)
- `kasva_description/urdf/`: robot modeli

`build/`, `install/`, `log/`, `.venv/` ile `.glb`, `.stl`, `.pgm` dosyalarını okuma, aramalara katma.

## Komutlar (proje kökünde)

```bash
source install/setup.bash
colcon build --symlink-install --packages-select <paket>
python3 -m pytest -q src/kasva_control/test                    # 1 dk
.venv/bin/python -m pytest -q src/kasva_gateway/test           # 1 dk, tarayıcı testleri dahil
ros2 launch kasva_bringup simulate.launch.py headless:=true   # depo ve web arayüzü
colcon test --packages-select kasva_simulate && colcon test-result --verbose    # eklenti testleri
ros2 launch kasva_simulate gazebo.launch.py world:=warehouse headless:=true rviz:=false   # yalnız simülasyon
```

Değişikliğe uyan test dosyasını çalıştır. Gateway testleri aynı `ROS_DOMAIN_ID`'yi kullanır;
`test_gateway.py` ile `test_web.py`'yi aynı anda çalıştırma.

## Birlikte değişmesi gerekenler

- Arayüz metni ya da robotun iletisi: kodda metnin kodu (`point.add`) yazılır, metni `web/lang/`
  içindeki her dile eklenir. Robotta `kasva_control/messages.py` kullanılır
- Gateway iletileri: `kasva_gateway/PROTOCOL.md`
- Dünyadaki ya da `models/` içindeki sabit engel: `kasva_bringup/scripts/generate_map.py <dünya> <depo>`
  çalıştırılır (eşleri README'deki dünya tablosunda)
- Yeni dünya, model dosyası ya da eklenti değişikliği: `kasva_simulate` yeniden derlenir
- Robot, raf ya da kamera ölçüsü: README'deki "Ayarlar" başlığına bak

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
