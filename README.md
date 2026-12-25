# Kasva

Diferansiyel sürüşlü Kasva robotunun ROS 2 Jazzy ve Gazebo Harmonic simülasyonu.
Robotun üstünde yük asansörü, önündeki yarıkta 180 derece gören bir lidar vardır.
Robot kamerayla çizgi takip eder, lidarla engellerden kaçarak hedefe gider,
SLAM Toolbox ile harita çıkarır ve Nav2 ile o haritada yol planlar. Depoda yük
raflarını taşır; görevler bir arayüzde hazırlanıp kaydedilir ve oynatılır.

## Kurulum

Ubuntu 24.04 ve ROS 2 Jazzy gerekir.

```bash
cd ~/Projects/kasva_ws
source /opt/ros/jazzy/setup.bash
sudo apt update
rosdep install --from-paths src --ignore-src -r -y
colcon build --symlink-install
```

Her yeni terminalde:

```bash
source ~/Projects/kasva_ws/install/setup.bash
```

## Çalıştırma

Simülasyon kendiliğinden başlar, Play'e basmak gerekmez. Kapatmak için `Ctrl+C`.

### Çizgi takibi

```bash
ros2 launch kasva_bringup line_follow.launch.py track:=curvy
```

Pistler: `oval` (kolay, varsayılan), `curvy` (sağlı sollu viraj), `eight` (kendini kesen sekiz).

### Depo: görev hazırlama ve oynatma

```bash
ros2 launch kasva_bringup warehouse.launch.py
```

Görev arayüzü bir web sayfasıdır. Depo açılınca `gateway` düğümü adresini çıktıya yazar:

```
Arayüz: http://192.168.1.20:8080  PIN: 123456
```

Adresi tarayıcıda açıp PIN'i girin (aynı bilgisayarda `http://localhost:8080` de olur):

1. **Nokta ekle**'ye basın, haritada yere basıp robotun gireceği yöne sürükleyin.
   Noktalar sonradan sürüklenebilir, döndürülebilir, adları değiştirilebilir.
   Mesafe ölçerek koymak için **Nokta ekle**'ye basmadan haritada yarım saniye basılı tutun, sonra
   sürükleyip bırakın. Bir noktanın üstünden başlarsanız mesafe onun merkezinden ölçülür ve yönü
   yeni noktaya geçer. Mesafe 5 cm'lik adımlarla değişir. Yanındaki açı, başlangıçtan yeni noktaya
   giden çizginindir: +x ekseni 0°, saat yönünün tersi artıdır. Başlangıca dönmek ya da Esc vazgeçirir.
2. **Yeni görev**'e basıp adımları ekleyin: *Yük al*, *Yük bırak*, *Git*, *Bekle*.
   Yük al ve Yük bırak noktaya kendisi gider.
3. **Başlat**'a basın. **Durdur** robotu olduğu yerde durdurur; görev sonra kaldığı
   adımdan sürdürülebilir.

Her değişiklik hemen kaydedilir. Görevi arayüz değil `mission_runner` düğümü yürütür;
sayfa kapansa da görev sürer.

Dil (Türkçe, İngilizce) ve açık/koyu mod sağ üstten, giriş ekranında da seçilir; seçim o cihazda
hatırlanır. Seçilene kadar cihazın ayarları kullanılır, dili bu ikisinden biri değilse İngilizce açılır.

Arayüzsüz kullanım:

```bash
ros2 launch kasva_bringup warehouse.launch.py mission:="Git gel"
ros2 service call /mission/start kasva_interfaces/srv/StartMission "{mission: Git gel}"
ros2 service call /mission/stop std_srvs/srv/Trigger
```

Haritadaki pembe noktalar lidarın o an gördükleridir; **Lidar** düğmesi gizler ya da gösterir.

#### Teleoperasyon

Üstteki (telefonda alttaki) **Teleoperasyon** robotu elle sürme sayfasıdır. Ortada kamera, sağ üst
köşede harita vardır.

- Yön düğmeleri basılı tutuldukça robot gider, bırakılınca durur. İki yön birlikte
  basılırsa kavis çizer. Klavyede ok tuşları ya da W A S D kullanılır.
- Yön düğmelerinin köşesindeki düğme onları joypad'e çevirir, yeniden basınca geri döner. Kol ne
  kadar itilirse robot o kadar hızlı gider; **Yavaş**, **Orta**, **Hızlı** en yüksek hızı belirler.
- **Yükü kaldır** ve **Yükü indir** asansörü sonuna kadar götürür. Asansör hareket ederken
  robot sürülmez.
- Görev çalışırken elle kontrol kapalıdır; aynı sayfadan görevi durdurabilirsiniz.

Elle sürüşte robot engel görünce kendisi durmaz. Bağlantı koparsa yarım saniye içinde durur.

#### Yeni harita tarama

Yeni bir alanın haritasını robot kendisi gezerek ya da siz sürerek çıkarır, harita yeni depo olarak
kaydedilir. Depo açıkken yapılır, launch yeniden başlatılmaz:

1. **Teleoperasyon** sayfasında ya da **Yeni depo** penceresinde **Yeni harita tara**'ya basın. Görev
   çalışıyorsa, asansör hareket ediyorsa ya da robot yüklüyse robot nedenini söyleyip başlatmaz.
2. **Otomatik tara**'ya basın. Robot olduğu yerde bir tur döner, sonra haritadaki görülmemiş yerlere
   sırayla gider; gidecek yer kalmayınca durur ve bildirir. Sayfa kapansa da sürer, **Durdur** her an
   durdurur.
3. İsterseniz **Teleoperasyon** sayfasında elle sürün; otomatik taramadan önce, sonra ya da onu
   durdurup. Köşedeki haritada gri yerler henüz görülmemiştir. Lidar yalnızca önü görür: her odada ve
   koridor sonunda olduğunuz yerde bir tur dönün, duvar diplerini ve rafların arkasını da gezin.
4. Bitince **Haritayı kaydet**'e basıp ad verin. Tarama biter, robot birkaç saniye içinde yeni depoya
   geçer; noktaları ve görevleri ekleyip çalıştırabilirsiniz. **Vazgeç** taranan haritayı siler ve
   önceki depoya döner.

Sonra doğrudan yeni depoyla açmak için `site:="Yeni depo"`, kayıtlı depo açmadan taramayla başlamak
için `scan:=true` verin (bu durumda dönülecek depo olmadığından **Vazgeç** yoktur):

```bash
ros2 launch kasva_bringup warehouse.launch.py scan:=true                    # depo dünyası
ros2 launch kasva_bringup warehouse.launch.py scan:=true world:=obstacles   # engelli alan
```

- Otomatik taramada robotun başında durun. Lidar 13 cm yüksekliği tarar: ondan alçak ya da havada
  asılı engelleri, camı ve merdiven boşluğunu görmez.
- Otomatik tarama, taramanın başladığı yerden 15 metreden uzağa gitmez; böylece açık kapıdan çıkıp
  uzaklaşmaz. Daha ötesi kaldıysa bitince söyler. Sınır `warehouse.yaml` içindeki `explore_range`
  ayarıdır.
- Robot 95 santimetreden dar geçitlere ve taşınabilir rafların altına kendiliğinden girmez, oraları
  dışarıdan görebildiği kadar tarar. Gidemediği yeri atlar; art arda üç yere gidemezse durup
  nedenini söyler.
- Otomatik tarama sürerken elle sürüş ve asansör kapalıdır. Robot yüklüyken başlamaz.
- Robot elle sürüşte engel görünce kendisi durmaz. Çarparsa harita kayabilir.
- Alanda taşınabilir raf bulunmamalıdır, haritaya duvar gibi işlenir. Simülasyonda açık depodan
  taramaya geçince raflar sahnede kalır ve yeni deponun `simulation` bölümüne de yazılır; rafsız
  taramak için `scan:=true` ile açın.
- Tarama sırasında görev başlatılamaz, asansör çalışır.
- Taranan haritanın başlangıcı (0, 0) önceki deponunkiyle aynıdır, `scan:=true` ile robotun açıldığı
  yerdir. Kayıtlı depo açılırken robot orada ve aynı yöne bakıyor olmalıdır; simülasyonda hep öyledir.
- Elle sürerken harita, yavaş gidince ve başlanan yere dönünce daha düzgün çıkar.

Arayüzsüz kullanım (robot taramadayken):

```bash
ros2 service call /mission/explore std_srvs/srv/Trigger    # otomatik taramayı başlatır
ros2 service call /mission/stop std_srvs/srv/Trigger
```

#### Telefon, tablet ya da başka bilgisayardan kullanma

Aynı ağdaki cihazın tarayıcısında çıktıdaki adresi açıp PIN'i girin. Cihaza bir şey kurmak
gerekmez, internet de gerekmez. Görevler yukarıdaki gibi hazırlanıp oynatılır. Dokunmatik ekranda
noktayı taşımak için önce üstüne dokunup seçin. **Yeni depo** için `map_saver`'ın yazdığı
`.yaml` ve görüntü dosyasını birlikte seçin.

PIN ilk açılışta üretilir ve `~/.ros/kasva_gateway_pin` dosyasında saklanır. Kendiniz seçmek
için `pin:=` (telefonda sayı klavyesi açılır, rakam kullanın), portu değiştirmek için `port:=`,
düğümü hiç açmamak için `gateway:=false` verin. Bağlantı şifreli değildir; yalnızca
güvendiğiniz, parolalı bir ağda kullanın.

Sayfa açılmıyorsa robotun güvenlik duvarını denetleyin (`sudo ufw allow 8080/tcp`). Başka bir
istemci yazmak için iletiler [PROTOCOL.md](src/kasva_gateway/PROTOCOL.md) içinde anlatılır.

Bağlantı koparsa görev sürer. Ağdan gelen durdurma komutu acil stop yerine geçmez.

#### Loglar

Terminalde yalnızca `mission_runner` ve `gateway` logları ile bütün programların hataları
görünür. Başka logları görmek için adlarını virgülle verin:

```bash
ros2 launch kasva_bringup warehouse.launch.py logs:=mission_runner,gateway,amcl
ros2 launch kasva_bringup warehouse.launch.py logs:=all    # hepsi
```

Adlar: `gazebo`, `parameter_bridge`, `image_bridge`, `robot_state_publisher`, `create`,
`map_server`, `amcl`, `planner_server`, `controller_server`, `behavior_server`, `bt_navigator`,
`lifecycle_manager`, `async_slam_toolbox_node`, `mission_runner`, `gateway`, `rviz2`.

Depo çalışırken düğümlerin loglarını süzmek için ikinci terminalde `ros2 run rqt_console
rqt_console` açın. Gazebo'nun kendi çıktısı orada görünmez.

#### Raf

Rafı tutan özel bir Gazebo eklentisi yoktur; raf asansörün üstünde kendi ağırlığı ve
sürtünmeyle durur.

#### Depo dosyaları

Her depo `src/kasva_bringup/sites/` altında bir klasördür: haritası, `site.yaml` içinde
noktaları ve `missions/` içinde görevleri. Arayüzdeki **Yeni depo**, `map_saver` ile
kaydedilmiş bir haritadan, **Haritayı kaydet** ise taranan haritadan yeni klasör açar. Robotu o depoda
başlatmak için `site:=ad` verin;
Gazebo dünyası `site.yaml` içindeki `simulation` bölümünden ya da `world:=` ile seçilir:

```yaml
simulation:
  world: warehouse          # kasva_gazebo/worlds içindeki dünya
  racks:
  - [9.3, 2.6, 0.0]         # başlangıçta konacak raflar: x, y, yaw
```

### Engelden kaçma

```bash
ros2 launch kasva_bringup obstacle_avoid.launch.py
```

Robot engelli alanın iki ucu arasında gidip gelir. RViz'de **2D Goal Pose** ile bir
yere tıklarsanız devriyeyi bırakıp oraya gider.

### Haritalama ve navigasyon (SLAM Toolbox + Nav2)

```bash
ros2 launch kasva_bringup navigate.launch.py
```

RViz'de **2D Goal Pose** ile hedef verin. Robot rotayı planlayıp giderken haritayı da
çıkarır. Haritayı kaydetmek için, simülasyon açıkken ikinci terminalde (proje kökünde):

```bash
ros2 run nav2_map_server map_saver_cli -f src/kasva_bringup/maps/harita
```

Bu komut repodaki hazır haritanın üzerine yazar; saklamak isterseniz başka ad verin.

Kayıtlı haritayla açınca SLAM yerine AMCL çalışır, harita değişmez:

```bash
ros2 launch kasva_bringup navigate.launch.py map:=src/kasva_bringup/maps/harita.yaml
```

Robot haritanın başlangıç noktasında değilse yerini **2D Pose Estimate** ile gösterin.

### Klavyeyle sürme

```bash
ros2 launch kasva_bringup sim.launch.py world:=obstacles
ros2 run teleop_twist_keyboard teleop_twist_keyboard   # ikinci terminalde
```

### Yük asansörü

Herhangi bir simülasyon açıkken hedef yüksekliği metre olarak gönderin
(`0.0` aşağıda, `0.12` en yukarıda):

```bash
ros2 topic pub --once /lift/position std_msgs/msg/Float64 "{data: 0.12}"
```

Asansörün o anki yüksekliği `/joint_states` içindeki `lift_joint` değeridir.

### Sadece robot modeli

```bash
ros2 launch kasva_description display.launch.py
```

### Ortak seçenekler

| Seçenek | Varsayılan | Anlamı |
|---|---|---|
| `headless:=true` | `false` | Gazebo penceresini açmaz |
| `rviz:=false` | `true` (depoda `false`) | RViz'i açmaz |
| `nvidia:=true` | `false` | Gazebo ve RViz'i NVIDIA ekran kartında çalıştırır (iki ekran kartlı bilgisayarlar için) |

## Paketler

| Paket | İçerik |
|---|---|
| `kasva_description` | Robotun URDF modeli, sensörleri ve Gazebo eklentileri |
| `kasva_gazebo` | Dünyalar, pistler, ROS-Gazebo köprü ayarı |
| `kasva_control` | `line_follower`, `obstacle_avoider` ve `mission_runner` düğümleri |
| `kasva_gateway` | Görev arayüzü (web) ve onu ağa sunan `gateway` düğümü |
| `kasva_interfaces` | Görev mesajı, görev ve tarama servisleri |
| `kasva_bringup` | Launch dosyaları, düğüm ayarları, RViz düzeni |

## Konular

| Konu | Tip | Yön |
|---|---|---|
| `/cmd_vel` | `geometry_msgs/Twist` | robota |
| `/lift/position` | `std_msgs/Float64` | robota, asansörün hedef yüksekliği (m) |
| `/manual/cmd_vel` | `geometry_msgs/Twist` | `mission_runner`'a, elle sürüş; görev ya da otomatik tarama çalışırken uygulanmaz |
| `/joint_states` | `sensor_msgs/JointState` | robottan, tekerler ve asansör |
| `/odom`, `/tf` | `nav_msgs/Odometry`, `tf2_msgs/TFMessage` | robottan |
| `/scan` | `sensor_msgs/LaserScan` | robottan, 10 Hz, öndeki 180 derece |
| `/camera/image_raw/compressed` | `sensor_msgs/CompressedImage` | robottan, 1280x720 JPEG, 30 Hz. Ham hali `/camera/image_raw` |
| `/line_follower/debug_image` | `sensor_msgs/Image` | algılanan çizgi |
| `/goal_pose` | `geometry_msgs/PoseStamped` | `obstacle_avoider` (`odom` çerçevesinde) veya Nav2 hedefi |
| `/map` | `nav_msgs/OccupancyGrid` | SLAM Toolbox ya da kayıtlı harita; taranırken arayüze gider |
| `/mission/status` | `kasva_interfaces/MissionStatus` | görevin durumu ve çalışan adım |
| `/plan` | `nav_msgs/Path` | Nav2'nin rotası |

## Ayarlar

Hız, denetleyici kazançları ve hedef noktalar `src/kasva_bringup/config/` altındadır.
Nav2 ve AMCL ayarları `nav2.yaml`, haritalama ayarları `slam.yaml` dosyasındadır.
`--symlink-install` ile derlediyseniz dosyayı kaydedip launch'ı yeniden başlatmak yeterlidir.

Robotun görünümü `src/kasva_description/meshes/` altındaki `.glb` dosyalarıdır ve Blender
betiğiyle üretilir. Değiştirmek için betiği düzenleyip çalıştırın, sonra yeniden derleyin:

```bash
blender -b -P src/kasva_description/scripts/build_meshes.py
```

Hazır deponun haritası (`sites/depo/harita.yaml`) SLAM ile değil, dünya dosyasından üretilir.
`warehouse.sdf` içindeki duvar, raf ya da engelleri değiştirirseniz yeniden üretin:

```bash
python3 src/kasva_bringup/scripts/generate_map.py
```

Yük rafının ölçüleri robota göre seçilmiştir; nedenleri `load_rack/model.sdf` başında
yazar. Ayakların yerini değiştirirseniz `kasva_control/rack.py` içindeki `LEGS` ile
`warehouse.yaml` içindeki `loaded_footprint` da değişmelidir.

Çarpışma kutuları, sensör yerleri ve kameranın eğimi (`camera_pitch`)
`kasva.urdf.xacro` içindedir. Gövde ölçüsü değişirse `nav2.yaml` içindeki `footprint` ile
`warehouse.yaml` içindeki sınırlar ve `obstacle_avoider.yaml` içindeki koridor genişlikleri de değişmelidir.
Kameranın eğimi ya da görüş açısı değişirse `line_follower.yaml` içindeki `roi_top` ve
`roi_bottom` da değişmelidir.

Yeni pist eklemek için `src/kasva_gazebo/scripts/generate_tracks.py` içindeki `TRACKS`
sözlüğüne kapalı bir eğri ekleyip betiği çalıştırın. Ardından pistin adını
`sim.launch.py` ve `line_follow.launch.py` içindeki `track` seçeneklerine ekleyip
yeniden derleyin.

## Testler

```bash
colcon test --packages-select kasva_control kasva_gateway
colcon test-result --verbose
```

Web arayüzünün tarayıcı testleri Playwright ister, kurulu değilse atlanır. Playwright'ı
sistem Python'u yerine proje kökünde bir venv'e kurun; `--system-site-packages` ROS
paketlerinin görünmesi, `COLCON_IGNORE` da `colcon`'un klasöre girmemesi içindir:

```bash
python3 -m venv --system-site-packages .venv
touch .venv/COLCON_IGNORE
.venv/bin/pip install playwright
.venv/bin/python -m playwright install chromium
```

Tarayıcı testlerini venv'in Python'uyla çalıştırın (venv'i etkinleştirmek gerekmez):

```bash
.venv/bin/python -m pytest src/kasva_gateway/test/test_web.py
```

## Bilinen sınırlar

- Lidar robotun arkasını görmez. Yanından geçilen engeller kısa süre hatırlanır, ama
  arkadan yaklaşan bir şey fark edilmez.
- `obstacle_avoid.launch.py` yalnızca yakın çevreyi bilir, harita tutmaz. U biçimli
  çıkmazlarda takılabilir; 30 saniye yaklaşamazsa hedefi atlar.
  Böyle yerlerde `navigate.launch.py` kullanın.
- Arayüz tek robot ve tek raf tipi içindir. Rafların yerini takip etmez: "Yük al" adımı
  noktada raf bulamazsa görev durur.
- Robotta yük algılayıcısı yoktur: asansör yukarıdaysa yüklü sayılır. Elle indirilen yükten sonra
  başlatılan görev, robot oradan 1 metre uzaklaşmadıysa önce rafın altından geri çıkar.
- Depoda raf hedefin yaklaşık 10 cm yakınına bırakılır; hata AMCL'nin konum hatasıdır.
  Robot rafın altından geri geri çıkar ve bu sırada arkasını görmez.
- Taranan harita gerçeğine göre bir dereceye kadar yatık çıkabilir ve duvarlar birkaç santimetre
  kayabilir. Robot aynı haritada konumlandığı için görevler bundan etkilenmez.
- `obstacle_avoid.launch.py` içinde konum teker odometrisinden gelir ve uzun sürüşlerde yavaş yavaş kayar.
  `navigate.launch.py` bu kaymayı lidarla düzeltir.
- Launch dosyaları Gazebo'yu `GZ_IP=127.0.0.1` ile yerel makineye sabitler. Gazebo'ya
  başka bir makineden bağlanacaksanız `GZ_IP` değişkenini kendiniz ayarlayın.

Projenin önceki sürümü (gerçek robot düğümleri dahil) `old` branch'indedir.
