# Kasva

Diferansiyel sürüşlü Kasva robotunun ROS 2 Jazzy ve Gazebo Harmonic simülasyonu.
Robotun üstünde yük asansörü, önündeki yarıkta 180 derece gören bir lidar vardır.
Robot kamerayla çizgi takip eder, lidarla engellerden kaçarak hedefe gider,
SLAM Toolbox ile harita çıkarır ve Nav2 ile o haritada yol planlar. Depoda bir yük
rafının altına girip onu kaldırır ve başka bir yere bırakır.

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

### Depo: yük taşıma

```bash
ros2 launch kasva_bringup warehouse.launch.py
```

Robot yeşil alandaki rafın önüne gider, ayaklarını lidarla bulup altına girer, asansörle
kaldırır, mavi alana götürüp bırakır. `loop:=true` verirseniz rafı iki alan arasında
sürekli taşır. Rafı tutan özel bir Gazebo eklentisi yoktur; raf asansörün üstünde
kendi ağırlığı ve sürtünmeyle durur.

Alma ve bırakma yerleri `src/kasva_bringup/config/warehouse.yaml` içindeki `pickup` ve
`dropoff` değerleridir. Yerdeki boyalı alanlar ise `warehouse.sdf` içindedir.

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
| `rviz:=false` | `true` | RViz'i açmaz |

## Paketler

| Paket | İçerik |
|---|---|
| `kasva_description` | Robotun URDF modeli, sensörleri ve Gazebo eklentileri |
| `kasva_gazebo` | Dünyalar, pistler, ROS-Gazebo köprü ayarı |
| `kasva_control` | `line_follower`, `obstacle_avoider` ve `load_carrier` düğümleri |
| `kasva_bringup` | Launch dosyaları, düğüm ayarları, RViz düzeni |

## Konular

| Konu | Tip | Yön |
|---|---|---|
| `/cmd_vel` | `geometry_msgs/Twist` | robota |
| `/lift/position` | `std_msgs/Float64` | robota, asansörün hedef yüksekliği (m) |
| `/joint_states` | `sensor_msgs/JointState` | robottan, tekerler ve asansör |
| `/odom`, `/tf` | `nav_msgs/Odometry`, `tf2_msgs/TFMessage` | robottan |
| `/scan` | `sensor_msgs/LaserScan` | robottan, 10 Hz, öndeki 180 derece |
| `/camera/image_raw` | `sensor_msgs/Image` | robottan, 30 Hz |
| `/line_follower/debug_image` | `sensor_msgs/Image` | algılanan çizgi |
| `/goal_pose` | `geometry_msgs/PoseStamped` | `obstacle_avoider` (`odom` çerçevesinde) veya Nav2 hedefi |
| `/map` | `nav_msgs/OccupancyGrid` | SLAM Toolbox ya da kayıtlı harita |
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

Deponun haritası (`maps/depo.yaml`) SLAM ile değil, dünya dosyasından üretilir.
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

Yeni pist eklemek için `src/kasva_gazebo/scripts/generate_tracks.py` içindeki `TRACKS`
sözlüğüne kapalı bir eğri ekleyip betiği çalıştırın. Ardından pistin adını
`sim.launch.py` ve `line_follow.launch.py` içindeki `track` seçeneklerine ekleyip
yeniden derleyin.

## Testler

```bash
colcon test --packages-select kasva_control
colcon test-result --verbose
```

## Bilinen sınırlar

- Lidar robotun arkasını görmez. Yanından geçilen engeller kısa süre hatırlanır, ama
  arkadan yaklaşan bir şey fark edilmez.
- `obstacle_avoid.launch.py` yalnızca yakın çevreyi bilir, harita tutmaz. U biçimli
  çıkmazlarda takılabilir; 30 saniye yaklaşamazsa hedefi atlar.
  Böyle yerlerde `navigate.launch.py` kullanın.
- Depoda raf hedefin yaklaşık 10 cm yakınına bırakılır; hata AMCL'nin konum hatasıdır.
  Robot rafın altından geri geri çıkar ve bu sırada arkasını görmez.
- `obstacle_avoid.launch.py` içinde konum teker odometrisinden gelir ve uzun sürüşlerde yavaş yavaş kayar.
  `navigate.launch.py` bu kaymayı lidarla düzeltir.
- Launch dosyaları Gazebo'yu `GZ_IP=127.0.0.1` ile yerel makineye sabitler. Gazebo'ya
  başka bir makineden bağlanacaksanız `GZ_IP` değişkenini kendiniz ayarlayın.

Projenin önceki sürümü (gerçek robot düğümleri dahil) `old` branch'indedir.
