# Gateway protokolü (sürüm 2)

Adres `ws://<robot>:8080/ws`. Her ileti bir JSON nesnesidir. Uzunluklar metre, açılar radyandır;
konumlar harita çerçevesindedir.

## Komutlar (cihazdan robota)

```json
{"id": 7, "op": "start", "mission": "Git gel"}
```

`id` cihazın seçtiği bir değerdir, yanıtta aynen döner. Yanıtların sırası komutlarınkinden farklı
olabilir.

```json
{"type": "reply", "id": 7, "ok": true, "result": null}
{"type": "reply", "id": 7, "ok": false, "message": {"code": "error.point_not_found", "values": {"name": "A"}}}
```

Kullanıcıya gösterilecek iletiler (`message`, `issue`) metin olarak değil, kodu ve değerleriyle
gelir; ileti yoksa `null` olur. Metni cihaz kendi dilinde yazar. Kodların Türkçe ve İngilizce
metinleri `web/lang/` içindedir, metindeki `{name}` yerine aynı adlı değer konur. Bir değer de ileti
olabilir:

```json
{"code": "runner.failed", "values": {"reason": {"code": "fault.rack_not_found", "values": {}}}}
```

Yeni bir kod eklenince metni `web/lang/` içindeki her dosyaya yazılmalıdır.

İlk komut `login` olmalıdır; öncesinde başka komut kabul edilmez. PIN'i 60 saniye içinde
girmeyen bağlantı kapatılır. Bir adresten dakikada en çok 5 yanlış PIN denenebilir.

| `op` | Alanlar | `result` |
|---|---|---|
| `login` | `pin` | `{"protocol": 2}` |
| `open_site` | `site`; boş metin robotun bulunduğu yeri açar | |
| `start_scan` | | |
| `explore` | `time` | |
| `save_scan` | `name` | yeni deponun adı |
| `cancel_scan` | | |
| `add_point` | `x`, `y`, `yaw`, `name` (isteğe bağlı) | noktanın adı |
| `set_point` | `name`, `x`, `y`, `yaw` | |
| `rename_point` | `name`, `new_name` | düzeltilmiş ad |
| `delete_point` | `name` | |
| `create_mission` | `name` (isteğe bağlı) | görevin adı |
| `copy_mission` | `name` | yeni görevin adı |
| `save_mission` | `name`, `steps`, `loop` | |
| `rename_mission` | `name`, `new_name` | düzeltilmiş ad |
| `delete_mission` | `name` | |
| `start` | `mission`, `time`, `step` (isteğe bağlı, 0'dan başlar) | |
| `resume` | `time` | |
| `stop` | | |
| `watch` | `sensors`: `scan` ve `camera`'dan istenenler, boş olabilir | |
| `drive` | `speed` (m/s, geri eksi), `turn` (rad/s, sola artı), `time` | |
| `lift` | `up`: kaldırmak için `true`, indirmek için `false`; `time` | |

Nokta ve görev komutları cihazda açık olan depoya uygulanır ve hemen diske yazılır.
Yeni nokta ve görevin adı, `name` ile onu izleyen ilk boş sayıdan oluşur (`Nokta 1`); `name`
verilmezse `Nokta` ve `Görev` kullanılır. `save_mission` görevin bütün adımlarını yazar:

```json
[{"action": "pick", "point": "A"}, {"action": "wait", "seconds": 5}, {"action": "drop", "point": "B"}]
```

`action`: `go`, `pick`, `drop` (`point` ile) ya da `wait` (`seconds` ile).

`time`, son gelen `robot` iletisindeki değerdir, aynen geri yollanır. Üç saniyeden eskiyse komut
uygulanmaz: takılan bağlantı düzelince geç ulaşan bir komut robotu beklenmedik anda hareket
ettirmesin. `stop` her zaman uygulanır.

### Elle kontrol

`drive` ve `lift` görev ya da otomatik tarama çalışırken reddedilir. `drive` sürüş boyunca saniyede 10 kez yinelenmeli,
bırakılınca `speed` ve `turn` 0 gönderilmelidir. Komut yarım saniye kesilirse robot kendisi durur.
Hız, robotun sınırını (`mission_runner.yaml`) aşamaz. `time` burada en çok 1,5 saniye eski olabilir;
durduran `drive` için hiç bakılmaz. Asansör hareket ederken sürüş komutları uygulanmaz.

### Harita tarama

`status` içindeki `scanning` true ise robot yeni bir haritayı taramaktadır: hiçbir depoda değildir
(`site` ve `robot_site` boştur), elle sürülür ya da alanı kendisi gezer, görev başlatmaz (`error.scanning`). Bu değer bağlantı
sürerken de değişebilir. Değişince cihaz `open_site` komutunu boş `site` ile göndererek robotun yeni
yerine geçmelidir; tarama başladıysa taranan harita, bittiyse robotun deposu açılır.

Taranan haritaya bakan cihaza harita `site` alanı boş bir `map` iletisiyle gelir ve büyüdükçe,
en çok saniyede bir yinelenir; değişmedikçe gönderilmez. `x`, `y`, `width` ve `height` de değişebilir,
haritadaki bir yerin koordinatı aynı kalır. SLAM ilk haritayı çıkarana kadar `map` gelmez. Taranan
haritanın noktaları ve görevleri yoktur, `site` iletisi de gelmez. Başka bir depo açan cihaza
taranan harita gönderilmez.

`start_scan` robotu bulunduğu depodan taramaya geçirir; görev çalışırken, asansör hareket ederken ya
da robot yüklüyken reddedilir. `save_scan` haritayı o anki haliyle yeni depo yapar ve robotu ona
geçirir. `cancel_scan` haritayı siler, robot `previous_site` deposuna döner; `previous_site` boşsa
(robot taramayla açılmıştır) reddedilir.

`explore` otomatik taramayı başlatır: robot görülmemiş yerlere kendisi gider. Yalnızca taramada ve
robot boştayken kabul edilir; robot yüklüyken reddedilir. Sürerken `scanning` true, `state` `running`,
`mission` boş, `step` -1 olur ve `path` gelir. `drive`, `lift` ve ikinci `explore` bu sırada
`error.exploring` ile reddedilir; `stop` durdurur, sonra elle sürülebilir ya da yeniden
başlatılabilir. `save_scan` ve `cancel_scan` önce robotu durdurur. Kendiliğinden bitince `state`
`succeeded` olur ve `message` gezilmeyen yer kalıp kalmadığını söyler; harita kaydedilmez, tarama
sürer. Sürdürülemezse `state` `failed`, `message` nedenidir.

`start_scan`, `save_scan` ve `cancel_scan` için olumlu yanıt geçişin başladığını bildirir. Geçiş birkaç saniye sürer, bu sırada robotu
hareket ettiren komutlar uygulanmaz (`error.switching`). Bitince `scanning` değişir. Geçiş
başarısız olursa robot önceki yerine döner, `state` `failed` ve `message` nedeni olur; `save_scan`
ile oluşan depo yine de kalır.

### Yeni depo

Harita büyük olabileceği için ayrı bir HTTP isteğiyle gönderilir, `stop` arkasında beklemez:
`POST /sites`, `multipart/form-data`; alanları `name`, `map` (Nav2'nin `.yaml` dosyası) ve `image`
(`.pgm`, `.png` ya da `.bmp`). PIN, `X-Pin` başlığında URL kodlamasıyla verilir. Yanıt
`{"result": "deponun adı"}`, hatada `{"message": {"code": ..., "values": {...}}}` olur.

## Bildirimler (robottan cihaza)

Girişten sonra hepsi bir kez gönderilir ve robotun bulunduğu depo (taranıyorsa harita) açılır;
sonra değiştikçe yeniden gelir. Her ileti o türün tam halidir, öncekinin yerine geçer.

| `type` | Alanlar |
|---|---|
| `sites` | `sites`: depo adları, `robot_site`: robotun bulunduğu, harita taranırken boş |
| `map` | `site`, `png` (base64), `width`, `height` (piksel), `resolution` (m/piksel), `x`, `y`: sol alt köşenin yeri. Depo açılınca, taranan haritada (`site` boş) değiştikçe gelir |
| `site` | `site`, `points`: `[{name, x, y, yaw}]`, `missions`: aşağıda |
| `status` | `connected`: görev yürütücü çalışıyor mu, `state`: `idle`, `running`, `succeeded`, `failed`, `stopped`; `site`, `mission`, `step`, `resume_step`, `round`, `loaded`, `scanning`, `previous_site`: taramadan vazgeçilince dönülecek depo, `message` |
| `robot` | `pose`: `{x, y, yaw}`, bilinmiyorsa `null`; `time`: robotun saati (s) |
| `path` | `points`: `[[x, y], ...]`, rota yoksa boş |
| `scan` | `points`: `[[x, y], ...]`, lidarın o an gördüğü noktalar. Saniyede 10 kez |
| `camera` | `jpeg` (base64). Saniyede en çok 15 kez |
| `notice` | `message`: kullanıcıya gösterilecek hata |

`scan` ve `camera` yalnızca `watch` ile isteyen cihaza gönderilir; her bağlantıda yeniden istenir.

`missions` içindeki her görev `{name, loop, steps, issue, ready}` biçimindedir. `ready` false ise
görev başlatılamaz. Adımlarda `action`, `point`, `seconds` yanında denetimin bulduğu sorun
(`issue`) ve bunun başlatmayı engelleyip engellemediği (`blocking`) vardır.

`status` alanları [MissionStatus.msg](../kasva_interfaces/msg/MissionStatus.msg) ile aynıdır; ROS'ta
`message` aynı iletinin JSON metnidir.

## Bağlantının kopması

`robot` iletisi hareket varken saniyede 10 kez, robot dursa da en az saniyede bir gelir. Üç
saniye hiçbir ileti gelmezse cihaz bağlantıyı kopmuş saymalı, bunu göstermeli ve yeniden
bağlanmalıdır. Kopma görevi ve otomatik taramayı durdurmaz.
