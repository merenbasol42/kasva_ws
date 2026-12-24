// Arayüzün dili. Metinler kodda Türkçe yazılır, öteki dillerdeki karşılıkları buradadır.
// Yeni dil: LANGUAGES'a adını, CATALOGS'a iki sözlüğünü ekleyin.

export const LANGUAGES = { tr: 'Türkçe', en: 'English' }

// Arayüzün metinleri
const EN = {
  // Giriş ve üst çubuk
  'Robotun PIN’i': 'Robot PIN',
  'PIN, robot açılırken ekrana yazılır.': 'The PIN is printed on the terminal when the robot starts.',
  'Bağlan': 'Connect',
  'Robota bağlanılıyor…': 'Connecting to the robot…',
  'Uzun sürerse robotun açık olduğunu ve bu cihazın aynı ağda bulunduğunu denetleyin.':
    'If this takes long, check that the robot is on and this device is on the same network.',
  'Bağlantı yok': 'No connection',
  'Robot hazır değil': 'Robot not ready',
  'Bağlı': 'Connected',
  'Dil': 'Language',
  'Koyu moda geç': 'Switch to dark mode',
  'Açık moda geç': 'Switch to light mode',
  'Depo': 'Warehouse',
  'Depo seçin': 'Select a warehouse',
  'Depo yok': 'No warehouses',
  'Yeni depo': 'New warehouse',
  'Sayfa': 'Page',
  'Harita': 'Map',
  'Görevler': 'Missions',
  'Teleoperasyon': 'Teleoperation',
  'Robot yüklü': 'Robot loaded',
  'Robot boş': 'Robot empty',

  // Oynatma
  'Başlat': 'Start',
  'Başlat: {mission}': 'Start: {mission}',
  'Durdur': 'Stop',
  'Devam et: {step}. adım': 'Resume: step {step}',
  'Yarıda kalan görev: {mission}': 'Unfinished mission: {mission}',
  '{step}. adım': 'step {step}',
  '{round}. tur': 'round {round}',
  'Bağlantı koptu, yeniden bağlanılıyor. Çalışan görev robotta sürer.':
    'Connection lost, reconnecting. A running mission continues on the robot.',
  'Robot hazır değil.': 'The robot is not ready.',
  'Robot hazır değil. Görevleri yine de düzenleyebilirsiniz.':
    'The robot is not ready. You can still edit missions.',
  'Robot “{site}” deposunda. Oynatmak için o depoyu açın.':
    'The robot is in warehouse “{site}”. Open it to run missions.',

  // Pencereler
  'Vazgeç': 'Cancel',
  '“{mission}” görevi silinsin mi? Bu geri alınamaz.': 'Delete mission “{mission}”? This cannot be undone.',
  'Görevi sil': 'Delete mission',
  'Deponun adı': 'Warehouse name',
  'Harita dosyaları': 'Map files',
  'map_saver’ın yazdığı .yaml ve .pgm dosyalarını birlikte seçin. Harita robota kopyalanır.':
    'Select the .yaml and .pgm files written by map_saver together. The map is copied to the robot.',
  'Gönderiliyor…': 'Sending…',
  'Depoyu oluştur': 'Create warehouse',

  // Görevler
  'Yük al': 'Pick up',
  'Yük bırak': 'Drop off',
  'Git': 'Go',
  'Bekle': 'Wait',
  'Yeni görev': 'New mission',
  '1 adım': '1 step',
  '{count} adım': '{count} steps',
  '{steps}, döngüde': '{steps}, looping',
  'Bu görevi başlat': 'Start this mission',
  '{mission} görevini başlat': 'Start mission {mission}',
  'Süre, saniye': 'Duration, seconds',
  'saniye': 'seconds',
  '{step}. adımın noktası': 'Point of step {step}',
  'Nokta seçin': 'Select a point',
  'Yukarı taşı': 'Move up',
  'Aşağı taşı': 'Move down',
  'Adımı sil': 'Delete step',
  'Açık görev': 'Open mission',
  'Görevin adı': 'Mission name',
  'Kopyala': 'Copy',
  'Sil': 'Delete',
  'Aşağıdan adım ekleyin. “Yük al” ve “Yük bırak” noktaya kendisi gider; önlerine “Git” koymak gerekmez.':
    'Add steps below. “Pick up” and “Drop off” drive to the point themselves; no “Go” is needed before them.',
  'Yeni adımlar seçili noktayı kullanır: {point}': 'New steps use the selected point: {point}',
  'Bitince baştan başla': 'Repeat when finished',
  'Bu depoda görev yok. “Yeni görev” ile başlayın.':
    'This warehouse has no missions. Begin with “New mission”.',
  'Görev': 'Mission',       // yeni görevin adı: Görev 1, Görev 2...

  // Harita
  'Nokta': 'Point',         // yeni noktanın adı
  'Nokta: {point}': 'Point: {point}',
  'Nokta ekle': 'Add point',
  'Robotun yerini ekle': 'Add robot position',
  'Robotun şu an durduğu yeri ve yönü nokta yapar': 'Makes a point from the robot’s current position and heading',
  'Lidar': 'Lidar',
  'Lidar noktalarını gizle': 'Hide lidar points',
  'Lidar noktalarını göster': 'Show lidar points',
  'Uzaklaştır': 'Zoom out',
  'Yakınlaştır': 'Zoom in',
  'Sığdır': 'Fit',
  'Yere basın, robotun gireceği yöne sürükleyip bırakın':
    'Press on the floor, drag in the direction the robot will enter, then release',
  'Sürükleyip bırakınca nokta konur, başlangıca dönerseniz konmaz':
    'Drag and release to place a point, or return to the start to cancel',
  'Seçili nokta': 'Selected point',
  'Noktanın adı': 'Point name',
  'Kapat': 'Close',
  'yön': 'angle',
  'x, metre': 'x, metres',
  'y, metre': 'y, metres',
  'yön, derece': 'angle, degrees',
  'Ok, robotun rafın altına giriş yönüdür. Kesik çizgi boyunca yol boş olmalı.':
    'The arrow is the direction the robot enters under the rack. The dashed line must be clear.',

  // Teleoperasyon
  'Yavaş': 'Slow',
  'Orta': 'Medium',
  'Hızlı': 'Fast',
  'İleri': 'Forward',
  'Geri': 'Back',
  'Sola dön': 'Left',
  'Sağa dön': 'Right',
  'Joypad': 'Joypad',
  'Joypad’e geç': 'Switch to joypad',
  'Düğmelere geç': 'Switch to buttons',
  'İttikçe hızlanır. Klavyede ok tuşları ya da W A S D.':
    'Push further to go faster. Keyboard: arrow keys or W A S D.',
  'Kamera görüntüsü bekleniyor': 'Waiting for the camera',
  'Robotun kamerası': 'Robot camera',
  'Elle kontrol': 'Manual control',
  'Sürüş': 'Driving',
  'Hız': 'Speed',
  'Görevi durdur': 'Stop mission',
  'Basılı tuttukça gider. Klavyede ok tuşları ya da W A S D.':
    'Moves while held. Keyboard: arrow keys or W A S D.',
  'Asansör': 'Lift',
  'Yükü kaldır': 'Raise load',
  'Yükü indir': 'Lower load',
}

// Uyarılar ve robottan gelen iletiler
const EN_MESSAGES = {
  // Sayfanın kendi uyarıları
  'Haritanın iki dosyasını birlikte seçin: .yaml ve görüntüsü':
    'Select both map files together: the .yaml and its image',
  'Sayı yazın': 'Enter a number',
  'Bağlantı koptu, komutun ulaşıp ulaşmadığı bilinmiyor':
    'Connection lost; it is unknown whether the command arrived',
  'Robota bağlı değil': 'Not connected to the robot',
  'Harita gönderilemedi, bağlantıyı denetleyin': 'The map could not be sent, check the connection',
  'Harita gönderilemedi': 'The map could not be sent',

  // Robottan gelenler: gateway
  'PIN yanlış': 'Wrong PIN',
  'Çok fazla yanlış PIN girildi. Bir dakika sonra yeniden deneyin': 'Too many wrong PINs. Try again in a minute',
  'Önce PIN girin': 'Enter the PIN first',
  'Komut robota geç ulaştı, uygulanmadı. Yeniden deneyin':
    'The command reached the robot too late and was not applied. Try again',
  'Görev yürütücü çalışmıyor': 'The mission runner is not running',
  'Robot yanıt vermedi': 'The robot did not respond',
  'Görev çalışırken elle sürülemez, önce durdurun': 'Manual driving is off while a mission runs, stop it first',
  'Yarıda kalan görev yok': 'There is no unfinished mission',
  'Önce bir depo açın': 'Open a warehouse first',
  'Bilinmeyen komut: {op}': 'Unknown command: {op}',
  'İleti JSON nesnesi olmalı': 'The message must be a JSON object',
  '\'sensors\' yalnızca scan ve camera içerebilir': '\'sensors\' may only contain scan and camera',
  '\'up\' true ya da false olmalı': '\'up\' must be true or false',
  '\'step\' sıfır ya da pozitif tam sayı olmalı': '\'step\' must be zero or a positive integer',
  'Ad ve harita dosyaları gerekli': 'A name and the map files are required',

  // Depo ve görev dosyaları
  '\'{key}\' metin olmalı': '\'{key}\' must be text',
  '\'{key}\' sayı olmalı': '\'{key}\' must be a number',
  'Adım beklenen biçimde değil': 'The step is not in the expected format',
  'Görev beklenen biçimde değil': 'The mission is not in the expected format',
  'Bilinmeyen adım: {action}': 'Unknown step: {action}',
  '\'{name}\' adında bir nokta yok': 'There is no point named \'{name}\'',
  '\'{name}\' adında bir görev yok': 'There is no mission named \'{name}\'',
  '\'{name}\' adında bir nokta zaten var': 'A point named \'{name}\' already exists',
  '\'{name}\' adında bir görev zaten var': 'A mission named \'{name}\' already exists',
  '\'{name}\' adında bir depo zaten var': 'A warehouse named \'{name}\' already exists',
  '\'{name}\' şu görevlerde kullanılıyor: {missions}': '\'{name}\' is used in these missions: {missions}',
  '\'{name}\' görevinin adımları bozuk': 'The steps of mission \'{name}\' are corrupt',
  'Ad boş olamaz': 'The name cannot be empty',
  'Ad en çok 60 karakter olabilir': 'The name can be at most 60 characters',
  'Ad nokta ile başlayamaz, / ve \\ içeremez': 'The name cannot start with a dot or contain / or \\',
  'Harita görüntüsü şunlardan biri olmalı: {types}': 'The map image must be one of: {types}',
  'Harita görüntüsü açılamadı: {file}': 'The map image could not be opened: {file}',
  '{site} haritası okunamadı': 'The map of {site} could not be read',
  '{file} bir harita dosyası değil': '{file} is not a map file',
  '{file} okunamadı: {error}': '{file} could not be read: {error}',
  '{file} kaydedilemedi: {error}': '{file} could not be saved: {error}',
  '{file} beklenen biçimde değil': '{file} is not in the expected format',
  '{site}/site.yaml içindeki noktalar bozuk': 'The points in {site}/site.yaml are corrupt',
  'Depo oluşturulamadı: {error}': 'The warehouse could not be created: {error}',

  // Görev denetimi
  'Görevde adım yok': 'The mission has no steps',
  'Görevde {step}. adım yok': 'The mission has no step {step}',
  'Bekleme süresi sıfırdan büyük olmalı': 'The waiting time must be greater than zero',
  'Nokta seçilmedi': 'No point selected',
  '\'{point}\' noktası bu depoda yok': 'Point \'{point}\' is not in this warehouse',
  'Robotun üstünde zaten yük var, önce bırakmalı': 'The robot is already loaded, it must drop off first',
  'Buradaki raf görevde zaten alınıyor. Yerine yenisi konmazsa görev burada durur':
    'The mission already picks up the rack here. Unless it is replaced, the mission stops at this step',
  'Robotun üstünde yük yok, önce almalı': 'The robot has no load, it must pick one up first',
  'Buraya görevde zaten raf bırakılıyor. Yer boşalana kadar robot bekler':
    'The mission already drops a rack here. The robot waits until the spot is clear',
  'Bu noktada görevde bırakılan raf duruyor, robot oraya gidemeyebilir':
    'A rack dropped by the mission is at this point, the robot may not be able to get there',
  'Harita burada yanaşmaya yer göstermiyor. Noktanın okunu ya da yerini değiştirin':
    'The map shows no room to dock here. Change the point’s arrow or position',

  // Görev yürütücü
  'Görev bekleniyor': 'Waiting for a mission',
  'Robot \'{site}\' deposunda değil, \'{other}\' deposunda':
    'The robot is not in warehouse \'{site}\' but in \'{other}\'',
  'Görev başladı': 'Mission started',
  'Görev durduruldu': 'Mission stopped',
  'Çalışan görev yok': 'No mission is running',
  '\'{mission}\' görevi çalışıyor, önce durdurun': 'Mission \'{mission}\' is running, stop it first',
  'Asansör hareket ediyor, durunca yeniden deneyin': 'The lift is moving, try again when it stops',
  'Asansörden veri gelmiyor': 'No data from the lift',
  'Başlıyor': 'Starting',
  'Görev tamamlandı': 'Mission completed',
  'Görev durdu: {message}': 'Mission stopped: {message}',
  'Asansör durdu: {message}': 'Lift stopped: {message}',
  '{step}. adım: {message}': 'Step {step}: {message}',
  'Yük kaldırılıyor': 'Raising the load',
  'Yük indiriliyor': 'Lowering the load',
  'Yük kaldırıldı': 'Load raised',
  'Yük indirildi': 'Load lowered',
  'Konum ve sensör verisi bekleniyor': 'Waiting for position and sensor data',
  '{seconds} saniye bekleniyor': 'Waiting {seconds} seconds',
  'Önce rafın altından çıkılıyor': 'Leaving from under the rack first',
  'Yanaşma yolunda engel var, bekleniyor': 'Obstacle in the docking path, waiting',
  '{point}: gidiliyor': '{point}: driving there',
  '{point}: rafın önüne gidiliyor': '{point}: driving to the rack',
  '{point}: rafın altına giriliyor': '{point}: moving under the rack',
  '{point}: raf kaldırılıyor': '{point}: lifting the rack',
  '{point}: raf götürülüyor': '{point}: carrying the rack',
  '{point}: raf yerine konuyor': '{point}: placing the rack',
  'Nav2 hedefe ulaşamadı': 'Nav2 could not reach the goal',
  'raf yerinde görünmüyor': 'the rack is not in its place',
  'asansör {height} m yüksekliğe gelmedi': 'the lift did not reach {height} m',
}
const CATALOGS = { en: { texts: EN, messages: EN_MESSAGES } }

// Seçilmediyse cihazın dili, o da yoksa İngilizce
const known = code => Object.hasOwn(LANGUAGES, code)
const saved = localStorage.getItem('language') ?? ''
let current = known(saved) ? saved
  : navigator.languages.map(code => code.slice(0, 2).toLowerCase()).find(known) ?? 'en'
document.documentElement.lang = current

export const language = () => current
export function setLanguage(code) {
  current = code
  localStorage.setItem('language', code)
  document.documentElement.lang = code
}

const fill = (text, values) =>
  text.replace(/\{(\w+)\}/g, (whole, name) => name in values ? values[name] : whole)

// Arayüzün kendi metni: t('{step}. adım', { step: 3 })
export const t = (text, values = {}) => fill(CATALOGS[current]?.texts[text] ?? text, values)

// Doldurulmuş ileti: robot hepsini Türkçe gönderir. Kalıbı bulunup değerleri çevirisine
// yerleştirilir; sözlükte yoksa olduğu gibi gösterilir.
const patterns = Object.keys(EN_MESSAGES).filter(text => text.includes('{')).map(text => ({
  text,
  names: [...text.matchAll(/\{(\w+)\}/g)].map(match => match[1]),
  shape: new RegExp(`^${text.split(/\{\w+\}/)
    .map(part => part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('(.+)')}$`, 's'),
}))
export function translate(message) {
  const catalog = CATALOGS[current]?.messages
  if (!catalog || !message)
    return message
  if (Object.hasOwn(catalog, message))
    return catalog[message]
  for (const { text, names, shape } of patterns) {
    const match = shape.exec(message)
    if (match)
      return fill(catalog[text] ?? text, Object.fromEntries(names.map((name, i) =>
        // İletinin içindeki ileti de çevrilir, adlar çevrilmez
        [name, name === 'message' ? translate(match[i + 1]) : match[i + 1]])))
  }
  return message
}
