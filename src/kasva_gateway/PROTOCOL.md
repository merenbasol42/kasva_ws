# Gateway protokolü (sürüm 1)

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
{"type": "reply", "id": 7, "ok": false, "message": "Kullanıcıya gösterilecek açıklama"}
```

İlk komut `login` olmalıdır; öncesinde başka komut kabul edilmez. PIN'i 60 saniye içinde
girmeyen bağlantı kapatılır. Bir adresten dakikada en çok 5 yanlış PIN denenebilir.

| `op` | Alanlar | `result` |
|---|---|---|
| `login` | `pin` | `{"protocol": 1}` |
| `open_site` | `site` | |
| `add_point` | `x`, `y`, `yaw` | noktanın adı |
| `set_point` | `name`, `x`, `y`, `yaw` | |
| `rename_point` | `name`, `new_name` | düzeltilmiş ad |
| `delete_point` | `name` | |
| `create_mission` | | görevin adı |
| `copy_mission` | `name` | yeni görevin adı |
| `save_mission` | `name`, `steps`, `loop` | |
| `rename_mission` | `name`, `new_name` | düzeltilmiş ad |
| `delete_mission` | `name` | |
| `start` | `mission`, `time`, `step` (isteğe bağlı, 0'dan başlar) | |
| `resume` | `time` | |
| `stop` | | |

Nokta ve görev komutları cihazda açık olan depoya uygulanır ve hemen diske yazılır.
`save_mission` görevin bütün adımlarını yazar:

```json
[{"action": "pick", "point": "A"}, {"action": "wait", "seconds": 5}, {"action": "drop", "point": "B"}]
```

`action`: `go`, `pick`, `drop` (`point` ile) ya da `wait` (`seconds` ile).

`time`, son gelen `robot` iletisindeki değerdir, aynen geri yollanır. Üç saniyeden eskiyse komut
uygulanmaz: takılan bağlantı düzelince geç ulaşan bir komut robotu beklenmedik anda hareket
ettirmesin. `stop` her zaman uygulanır.

### Yeni depo

Harita büyük olabileceği için ayrı bir HTTP isteğiyle gönderilir, `stop` arkasında beklemez:
`POST /sites`, `multipart/form-data`; alanları `name`, `map` (Nav2'nin `.yaml` dosyası) ve `image`
(`.pgm`, `.png` ya da `.bmp`). PIN, `X-Pin` başlığında URL kodlamasıyla verilir. Yanıt
`{"result": "deponun adı"}`, hatada `{"message": "açıklama"}` olur.

## Bildirimler (robottan cihaza)

Girişten sonra hepsi bir kez gönderilir ve robotun bulunduğu depo açılır; sonra değiştikçe
yeniden gelir. Her ileti o türün tam halidir, öncekinin yerine geçer.

| `type` | Alanlar |
|---|---|
| `sites` | `sites`: depo adları, `robot_site`: robotun bulunduğu |
| `map` | `site`, `png` (base64), `width`, `height` (piksel), `resolution` (m/piksel), `x`, `y`: sol alt köşenin yeri. Depo açılınca gelir |
| `site` | `site`, `points`: `[{name, x, y, yaw}]`, `missions`: aşağıda |
| `status` | `connected`: görev yürütücü çalışıyor mu, `state`: `idle`, `running`, `succeeded`, `failed`, `stopped`; `site`, `mission`, `step`, `resume_step`, `round`, `loaded`, `message` |
| `robot` | `pose`: `{x, y, yaw}`, bilinmiyorsa `null`; `time`: robotun saati (s) |
| `path` | `points`: `[[x, y], ...]`, rota yoksa boş |
| `notice` | `message`: kullanıcıya gösterilecek hata |

`missions` içindeki her görev `{name, loop, steps, issue, ready}` biçimindedir. `ready` false ise
görev başlatılamaz. Adımlarda `action`, `point`, `seconds` yanında denetimin bulduğu sorun
(`issue`) ve bunun başlatmayı engelleyip engellemediği (`blocking`) vardır.

`status` alanları [MissionStatus.msg](../kasva_interfaces/msg/MissionStatus.msg) ile aynıdır.

## Bağlantının kopması

`robot` iletisi hareket varken saniyede 10 kez, robot dursa da en az saniyede bir gelir. Üç
saniye hiçbir ileti gelmezse cihaz bağlantıyı kopmuş saymalı, bunu göstermeli ve yeniden
bağlanmalıdır. Kopma görevi durdurmaz.
