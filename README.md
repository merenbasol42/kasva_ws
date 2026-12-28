<p align="center">
  <a href="https://emyax.onrender.com">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="media/logo-beyaz.png">
      <img src="media/logo.png" alt="EMYAX Otonom Sistemler" width="320">
    </picture>
  </a>
</p>

# Kasva

**EMYAX Otonom Sistemler**, fabrika ve depo içinde yük taşıyan, yolunu kendi bulan araçlar geliştiren
bir girişimdir. Kasva bu araçların yazılımıdır: robot alanı gezip haritasını çıkarır, görevler
tarayıcıdan hazırlanır, robot rafı alıp hedefe bırakır. Zemine çizgi, bant ya da QR kod döşenmez.

[Web sitesi](https://emyax.onrender.com) · [İletişim](https://emyax.onrender.com/#iletisim) ·
[Kurulum](#kurulum) · [Çalıştırma](#çalıştırma)

![Görev arayüzü: robot simülasyonda rafı mavi alana götürüyor](media/arayuz.png)

## Nasıl çalışır

1. **Haritala.** Robot yeni alanda kendisi dolaşır ya da siz sürersiniz; harita kaydedilir.
2. **Görevi hazırla.** Haritaya nokta koyup *Yük al*, *Git*, *Yük bırak* adımlarını seçersiniz. Kod
   yazılmaz; telefon, tablet ya da bilgisayarın tarayıcısı yeter, internet gerekmez.
3. **Başlat.** Robot rotasını kendisi çizer, önüne çıkan engelin çevresinden dolaşır ve yükü bırakır.

## Bugünkü durum

| | Durum |
|---|---|
| **Araç** | Üretildi. TEKNOFEST 2024 finallerinde çizgi ve QR kod izleyerek görev yaptı |
| **Kasva (bu depo)** | Simülasyonda çalışıyor: haritalama, navigasyon, raf taşıma, web arayüzü |
| **Sıradaki iş** | Kasva'yı gerçek araca taşımak |

Simülasyondaki robot gerçek araçtan küçüktür; araca geçerken ölçüler eşitlenecektir.

![EMYAX ekibinin ürettiği araç, TEKNOFEST 2024 yarışma alanında](media/arac.jpg)

Araç, TEKNOFEST 2024 Sanayide Dijital Teknolojileri Yarışması için İpek Yolu Otonom Robot Takımı
tarafından sıfırdan üretildi ve İleri Kategori'de mansiyon ikinciliği aldı.

## Ekip

| Kurucu | Alan |
|---|---|
| [Hüseyin Yasir Altay](https://github.com/Yaltay) | Yapay zekâ ve bilgisayarlı görü |
| [Eren Güzel](https://github.com/ernguzel) | Robotik ve otonom sistemler |
| [Mustafa Eren Başol](https://github.com/merenbasol42) | Gömülü sistemler ve robot yazılımı |

Tesisinizi anlatmak ya da birlikte çalışmak için [siteden yazın](https://emyax.onrender.com/#iletisim).

## Teknik özet

ROS 2 Jazzy ve Gazebo Harmonic üzerinde çalışır. Robot diferansiyel sürüşlüdür; üstünde yük
asansörü, önündeki yarıkta 230 derece gören bir lidar vardır. Haritayı SLAM Toolbox ile çıkarır,
o haritada Nav2 ile yol planlar. Belgenin kalanı kurulumu, kullanımı ve ayarları anlatır.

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

### Depo: görev hazırlama ve oynatma

```bash
ros2 launch kasva_bringup simulate.launch.py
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
ros2 launch kasva_bringup simulate.launch.py mission:="Git gel"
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
   durdurup. Köşedeki haritada gri yerler henüz görülmemiştir. Lidar arkayı görmez: her odada ve
   koridor sonunda olduğunuz yerde bir tur dönün, duvar diplerini ve rafların arkasını da gezin.
4. Bitince **Haritayı kaydet**'e basıp ad verin. Tarama biter, robot birkaç saniye içinde yeni depoya
   geçer; noktaları ve görevleri ekleyip çalıştırabilirsiniz. **Vazgeç** taranan haritayı siler ve
   önceki depoya döner.

Sonra doğrudan yeni depoyla açmak için `site:="Yeni depo"`, kayıtlı depo açmadan taramayla başlamak
için `scan:=true` verin (bu durumda dönülecek depo olmadığından **Vazgeç** yoktur):

```bash
ros2 launch kasva_bringup simulate.launch.py scan:=true
```

- Otomatik taramada robotun başında durun. Lidar 13 cm yüksekliği tarar: ondan alçak ya da havada
  asılı engelleri, camı ve merdiven boşluğunu görmez.
- Otomatik tarama, taramanın başladığı yerden 15 metreden uzağa gitmez; böylece açık kapıdan çıkıp
  uzaklaşmaz. Daha ötesi kaldıysa bitince söyler. Sınır `mission_runner.yaml` içindeki
  `explore_range` ayarıdır.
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
ros2 launch kasva_bringup simulate.launch.py logs:=mission_runner,gateway,amcl
ros2 launch kasva_bringup simulate.launch.py logs:=all    # hepsi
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
  world: warehouse          # kasva_simulate/worlds içindeki dünya
  racks:
  - [9.3, 2.6, 0.0]         # başlangıçta konacak raflar: x, y, yaw
```

### Haritalama ve navigasyon (SLAM Toolbox + Nav2)

```bash
ros2 launch kasva_bringup navigate.launch.py
```

RViz'de **2D Goal Pose** ile hedef verin. Robot rotayı planlayıp giderken haritayı da
çıkarır. Haritayı bulunduğunuz klasöre kaydetmek için, simülasyon açıkken ikinci terminalde:

```bash
ros2 run nav2_map_server map_saver_cli -f harita
```

Kayıtlı haritayla açınca SLAM yerine AMCL çalışır, harita değişmez:

```bash
ros2 launch kasva_bringup navigate.launch.py map:=harita.yaml
```

Robot haritanın başlangıç noktasında değilse yerini **2D Pose Estimate** ile gösterin.

### Yalnızca simülasyon

Gazebo'yu, robotu ve ROS köprüsünü açar; robotu süren bir şey başlatmaz:

```bash
ros2 launch kasva_simulate gazebo.launch.py world:=warehouse
ros2 run teleop_twist_keyboard teleop_twist_keyboard   # ikinci terminalde, klavyeyle sürmek için
```

`world`, `src/kasva_simulate/worlds/` içindeki dosyanın uzantısız adıdır; olmayan bir ad verilirse
hata mesajı eldeki dünyaları sayar. Her dünyanın noktaları ve görevleri hazır bir deposu vardır;
onu açmak için `ros2 launch kasva_bringup simulate.launch.py site:=fabrika`:

| `world:=` | `site:=` | Alan |
|---|---|---|
| `warehouse` | `depo` | Küçük depo: iki raf, geniş çevre yolu |
| `factory` | `fabrika` | İki üretim hattı: ortada geniş yol, hatların arkasında dar cepler |
| `highbay` | `yuksek_raf` | Yüksek raflı depo: birbirine benzeyen 1.4 metrelik koridorlar |
| `shipping` | `sevkiyat` | Sevkiyat tesisi: 1.3 metrelik kapılarla ayrılmış odalar ve rampalar |

Yük rafları dünyada değil deponun `site.yaml` dosyasındadır, yalnız `simulate.launch.py` koyar.
İkinci raf fizik hesabını ağırlaştırır: dizüstü bilgisayarda simülasyon gerçek zamanın gerisine
düşebilir (ölçülen hız 0.93).

Yeni dünya eklemek için dosyayı `worlds/` içine koyup paketi yeniden derleyin. Robot her dünyada
(0, 0) noktasında, +x yönüne bakarak başlar; orası boş olmalıdır. Raf taşıyan robot 0.86 m geniştir:
geçitleri 1.2 metreden dar yapmayın. Görevdeki noktalar x ve y'de birbirinden 12 metreden uzak
olmasın; daha büyük alan için `nav2.yaml` içindeki `global_costmap` boyutunu artırın.

#### Hareketli engel

Nav2'yi ve görevleri trafikte denemek için, herhangi bir simülasyon açıkken ikinci terminalde
sahneye bir çekici ekleyin. Konduğu yerden 5 m düz ileri gidip gelir; önüne robot ya da yük rafı
çıkınca durur, duvarları ve sabit rafları görmez. Yolu yük rafına ve onun önündeki 1.5 metreye
girmesin: çekici rafı görüp orada kalır, robot rafa ulaşamaz. Aşağıdaki, `warehouse` dünyasında
raflar arasındaki orta koridordur (`-Y`: baktığı yön, radyan):

```bash
ros2 run ros_gz_sim create -name tow_tractor -x 2.4 -y 0 -Y 0 \
  -file $(ros2 pkg prefix --share kasva_simulate)/models/tow_tractor/model.sdf
```

Yolu, hızı ve durma mesafesi `models/tow_tractor/model.sdf` içindedir. Bir dünyada hep bulunması
için dünyanın dosyasına yazın:

```xml
<include><uri>model://tow_tractor</uri><pose>2.4 0 0 0 0 0</pose></include>
```

### Plugin ekleme

Kendi Gazebo eklentilerimiz (C++) `src/kasva_simulate/plugins/` altındadır, her klasör bir
eklentidir. `patrol` hem çekiciyi sürer hem örnektir: Gazebo'ya bağlı kısım `src/patrol.cpp`,
Gazebo'suz denenebilen mantık `include/route.hpp`, testi `test/test_route.cpp`.

1. `patrol` klasörünü yeni adla kopyalayın (ör. `beacon`) ve içini değiştirin. Sınıfın adı da
   değişmeli (ör. `Beacon`), dosyanın sonundaki `GZ_ADD_PLUGIN` içinde de. `include/` ve `test/`
   gerekmiyorsa silin.
2. `plugins/CMakeLists.txt` sonuna `add_gazebo_plugin(beacon)` satırını ekleyin.
3. Derleyin: `colcon build --symlink-install --packages-select kasva_simulate`
4. SDF'te bir `<model>` ya da `<world>` içine, robot için `gazebo.xacro` içindeki `<gazebo>`
   bölümüne yazın:

   ```xml
   <plugin filename="kasva_beacon" name="kasva::Beacon"/>
   ```

`gazebo.launch.py` eklentileri kendisi bulur, ortam değişkeni ayarlamak gerekmez. Terminalde yalnız
`gzerr` ve `gzwarn` iletileri görünür; `simulate.launch.py` bunlardan yalnız hataları gösterir,
hepsi için `logs:=mission_runner,gateway,gazebo` verin.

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
| `world:=ad` | `warehouse` (depoda `site.yaml` içindeki) | Gazebo dünyası |
| `headless:=true` | `false` | Gazebo penceresini açmaz |
| `rviz:=false` | `true` (depoda `false`) | RViz'i açmaz |
| `nvidia:=true` | `false` | Gazebo ve RViz'i NVIDIA ekran kartında çalıştırır (iki ekran kartlı bilgisayarlar için) |

## Paketler

| Paket | İçerik |
|---|---|
| `kasva_description` | Robotun URDF modeli, sensörleri ve Gazebo eklentileri |
| `kasva_simulate` | Gazebo simülasyonu: `gazebo.launch.py`, dünyalar, modeller, kendi eklentilerimiz, ROS köprüsünün ayarı |
| `kasva_control` | `mission_runner` düğümü: görev yürütme, raf taşıma, otomatik tarama. `scan_filter` düğümü: lidar verisini kırpar |
| `kasva_gateway` | Görev arayüzü (web) ve onu ağa sunan `gateway` düğümü |
| `kasva_interfaces` | Görev mesajı, görev ve tarama servisleri |
| `kasva_bringup` | Nav2'yi ve depoyu açan launch dosyaları, düğüm ayarları, kayıtlı depolar |

## Konular

| Konu | Tip | Yön |
|---|---|---|
| `/cmd_vel` | `geometry_msgs/Twist` | robota |
| `/lift/position` | `std_msgs/Float64` | robota, asansörün hedef yüksekliği (m) |
| `/manual/cmd_vel` | `geometry_msgs/Twist` | `mission_runner`'a, elle sürüş; görev ya da otomatik tarama çalışırken uygulanmaz |
| `/joint_states` | `sensor_msgs/JointState` | robottan, tekerler ve asansör |
| `/odom`, `/tf` | `nav_msgs/Odometry`, `tf2_msgs/TFMessage` | robottan |
| `/scan` | `sensor_msgs/LaserScan` | robottan, 10 Hz, öndeki 230 derece, 0.2 derece arayla; taşınan rafın ayakları silinmiştir |
| `/scan_raw` | `sensor_msgs/LaserScan` | lidarın ham verisi, 360 derece; `scan_filter` bundan `/scan`'i üretir |
| `/camera/image_raw/compressed` | `sensor_msgs/CompressedImage` | robottan, 1280x720 JPEG, 30 Hz. Ham hali `/camera/image_raw` |
| `/goal_pose` | `geometry_msgs/PoseStamped` | Nav2 hedefi |
| `/map` | `nav_msgs/OccupancyGrid` | SLAM Toolbox ya da kayıtlı harita; taranırken arayüze gider |
| `/mission/status` | `kasva_interfaces/MissionStatus` | görevin durumu ve çalışan adım |
| `/plan` | `nav_msgs/Path` | Nav2'nin rotası |

## Ayarlar

Hız ve denetleyici ayarları `src/kasva_bringup/config/` altındadır.
Nav2 ve AMCL ayarları `nav2.yaml`, haritalama ayarları `slam.yaml` dosyasındadır.
`--symlink-install` ile derlediyseniz dosyayı kaydedip launch'ı yeniden başlatmak yeterlidir.

Robotun görünümü `src/kasva_description/meshes/` altındaki `.glb` dosyalarıdır ve Blender
betiğiyle üretilir. Değiştirmek için betiği düzenleyip çalıştırın, sonra yeniden derleyin:

```bash
blender -b -P src/kasva_description/scripts/build_meshes.py
```

Hazır depoların haritaları SLAM ile değil, dünya dosyasından üretilir. Bir dünyadaki duvar, raf ya da
engelleri değiştirirseniz dünyanın ve deposunun adını verip haritayı yeniden üretin; eskisinin
üzerine yazar:

```bash
python3 src/kasva_bringup/scripts/generate_map.py factory fabrika
```

Yük rafının ölçüleri robota göre seçilmiştir; nedenleri `load_rack/model.sdf` başında
yazar. Ayakların yerini değiştirirseniz `kasva_control/rack.py` içindeki `LEGS` ile
`mission_runner.yaml` içindeki `loaded_footprint` da değişmelidir.

Lidar tam tur döner ama arkaya bakan ışınları gövdeye çarpar. `/scan`'e giren açı, `scan_filter`
düğümünün `field_of_view` parametresidir (230 derece); yarık `build_meshes.py` içindeki `SLOT_BACK`
ile bundan biraz geniş açılmıştır. Gerçek robotta lidar sürücüsünün konusunu `/scan_raw`'a bağlayıp
aynı düğümü çalıştırın.

Çarpışma kutuları, sensör yerleri ve kameranın eğimi (`camera_pitch`)
`kasva.urdf.xacro` içindedir. Gövde ölçüsü değişirse `nav2.yaml` içindeki `footprint` ile
`mission_runner.yaml` içindeki sınırlar da değişmelidir.

## Testler

```bash
colcon test --packages-select kasva_control kasva_gateway kasva_simulate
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
- Arayüz tek robot ve tek raf tipi içindir. Rafların yerini takip etmez: "Yük al" adımı
  noktada raf bulamazsa görev durur.
- Robotta yük algılayıcısı yoktur: asansör yukarıdaysa yüklü sayılır. Elle indirilen yükten sonra
  başlatılan görev, robot oradan 1 metre uzaklaşmadıysa önce rafın altından geri çıkar.
- Depoda raf hedefin yaklaşık 10 cm yakınına bırakılır; hata AMCL'nin konum hatasıdır.
  Robot rafın altından geri geri çıkar ve bu sırada arkasını görmez.
- Taranan harita gerçeğine göre bir dereceye kadar yatık çıkabilir ve duvarlar birkaç santimetre
  kayabilir. Robot aynı haritada konumlandığı için görevler bundan etkilenmez.
- Launch dosyaları Gazebo'yu `GZ_IP=127.0.0.1` ile yerel makineye sabitler. Gazebo'ya
  başka bir makineden bağlanacaksanız `GZ_IP` değişkenini kendiniz ayarlayın.

Projenin önceki sürümü (gerçek robot düğümleri dahil) `old` branch'indedir.

## Lisans

[MIT](LICENSE)
