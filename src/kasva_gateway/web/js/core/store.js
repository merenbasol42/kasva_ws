// Ekranın gösterdiği her şey ve onu değiştiren komutlar.

import { t } from './i18n.js'
import { Link } from './link.js'

export const state = {
  sites: [], robotSite: '',
  map: null,          // açık deponun haritası ya da taranan harita
  site: null,         // açık deponun noktaları ve görevleri; taranan haritaya bakılırken boş
  status: null,
  pose: null,
  path: [],
  scan: [],           // lidarın gördüğü noktalar, haritada
  scanTime: 0,
  camera: '',         // son görüntü, base64 JPEG
  cameraTime: 0,
  lidar: localStorage.getItem('lidar') !== 'off',
  page: 'missions',   // 'missions' ya da 'drive'
  mission: '',        // açık görev
  point: '',          // seçili nokta
  adding: false,      // haritaya nokta eklenmek üzere
  fresh: '',          // yeni konan nokta; haritaya basılana kadar yön tutamacı vurgulanır
  tab: 'map',         // dar ekranda görünen bölüm
  dialog: '',
  toast: null,        // gösterilen uyarı: { code, values }
}

let draw = () => {}
let scheduled = false
export function onUpdate(callback) { draw = callback }
export function update() {
  if (!scheduled) {
    scheduled = true
    requestAnimationFrame(() => { scheduled = false; draw() })
  }
}

let toastTimer
export function toast(message) {
  state.toast = message
  clearTimeout(toastTimer)
  if (message)
    toastTimer = setTimeout(() => toast(null), 6000)
  update()
}

// Robottan gelenler

let wanted = ''         // kullanıcının açtığı depo; yeniden bağlanınca da o kalsın. Boş: robotun yeri
let saved = null        // deponun robottaki hali
let pending = 0         // yanıtı beklenen düzenlemeler
let robotTime = 0

// Yolda kalmış eski bir ileti, bakılan haritanın yerine geçmesin. Taranan haritanın adı yoktur
const expected = name => name === wanted || !wanted && !scanning()

const receive = {
  sites({ sites, robot_site }) {
    state.sites = sites
    state.robotSite = robot_site
  },
  map(message) {
    if (expected(message.site))
      state.map = message
  },
  site(message) {
    if (!expected(message.site))
      return
    saved = message
    if (!pending)
      showSaved()
  },
  status(message) {
    // Görevi başka bir cihaz başlattıysa da adımları görünsün
    if (message.state === 'running' && state.status?.state !== 'running' && message.mission)
      state.mission = message.mission
    const before = state.status
    state.status = message
    if (before && !before.scanning === scanning()) {
      if (state.dialog.endsWith('-scan'))
        state.dialog = ''   // başka bir cihaz başlatmış ya da bitirmiş
      openSite('')      // tarama başladı ya da bitti, robotla birlikte geç
    }
  },
  robot({ pose, time }) {
    state.pose = pose
    robotTime = time
  },
  path({ points }) { state.path = points },
  scan({ points }) { Object.assign(state, { scan: points, scanTime: Date.now() }) },
  camera({ jpeg }) { Object.assign(state, { camera: jpeg, cameraTime: Date.now() }) },
  notice({ message }) { toast(message) },
}

function showSaved() {
  if (!saved)
    return
  if (state.site?.site !== saved.site) {
    state.point = ''
    state.adding = false
  }
  state.site = structuredClone(saved)
  if (!openMission())
    state.mission = state.site.missions[0]?.name ?? ''
  if (!selectedPoint())
    state.point = ''
}

let lost = () => {}
export function onLost(callback) { lost = callback }

export const link = new Link(
  message => { receive[message.type]?.(message); update() },
  () => {
    if (link.state === 'online') {
      if (wanted)
        openSite(wanted)
      watch()
    } else {
      state.adding = false
      lost()
    }
    update()
  })

// Lidar ve kamera yalnızca bakılırken gönderilir
function watch() {
  const sensors = document.hidden ? []
    : [state.lidar && 'scan', state.page === 'drive' && 'camera'].filter(Boolean)
  if (online())
    attempt(link.send('watch', { sensors }))
}
document.addEventListener('visibilitychange', watch)

export function showPage(page) {
  if (state.page === page)
    return
  Object.assign(state, { page, camera: '', adding: false })
  lost()      // sayfadan çıkılırken robot sürülüyorsa dursun
  watch()
  update()
}

export function toggleLidar() {
  state.lidar = !state.lidar
  localStorage.setItem('lidar', state.lidar ? 'on' : 'off')
  watch()
  update()
}

// Ekranda hesaplananlar

export const openMission = () => state.site?.missions.find(m => m.name === state.mission)
export const selectedPoint = () => state.site?.points.find(p => p.name === state.point)
export const online = () => link.state === 'online'
export const running = () => state.status?.state === 'running'
export const scanning = () => !!state.status?.scanning
// Taranan yeri robot kendisi mi geziyor
export const exploring = () => scanning() && running()
// Ekranda depo değil, taranan harita mı var
export const scanShown = () => scanning() && !state.site
// Robot, ekranda açık olan yerde mi
export const here = () =>
  scanShown() || !!state.site && !scanning() && state.status?.site === state.site.site
export const canStart = () =>
  online() && state.status?.connected && here() && !running() && !scanning()
export const canDrive = () =>
  state.page === 'drive' && online() && state.status?.connected && !running()
// Tarama kesildiyse eski noktalar engel sanılmasın
export const freshScan = () =>
  state.lidar && here() && Date.now() - state.scanTime < 1500 ? state.scan : []
// Çalışan görevin adımları değişirse gösterilen adım kayar
export const locked = () => running() && here() && state.status.mission === state.mission
export const problem = mission =>
  mission.issue ?? mission.steps.find(step => step.blocking)?.issue

// Komutlar

async function attempt(promise) {
  try {
    return await promise
  } catch (error) {
    toast(error.notice)
  }
}

// Ad boşsa robotun bulunduğu yer açılır: taranan harita ya da depo
export async function openSite(name) {
  const before = wanted
  wanted = name
  if (!name) {
    saved = null
    Object.assign(state, { site: null, map: null, point: '', adding: false })
    update()
  }
  try {
    await link.send('open_site', { site: name })
  } catch (error) {
    if (!error.refused)
      return              // kopmuş; yeniden bağlanınca açılır
    toast(error.notice)
    wanted = before === name ? '' : before
    if (!wanted && state.robotSite && state.robotSite !== name)
      openSite(state.robotSite)
    update()
  }
}

export async function createSite(form) {
  const name = await link.upload(form)
  await openSite(name)
}

// Harita tarama. Geçiş birkaç saniye sürer; bitince status değişir ve robotun yeni yeri açılır
export const startScan = () => link.send('start_scan')
export const saveScan = name => link.send('save_scan', { name })
export const cancelScan = () => link.send('cancel_scan')
export const explore = () => attempt(link.send('explore', { time: robotTime }))

// Düzenlemeyi robota yazar. now: yanıtı beklemeden ekranda yapılacak değişiklik,
// done: robotun verdiği adla yapılacaklar. Bekleyen düzenleme varken robottan gelen ara
// haller gösterilmez; yoksa hızlı yapılan ikinci düzenleme birincinin eskisine dayanırdı.
async function edit(op, fields, { now, done } = {}) {
  pending++
  now?.()
  update()
  const result = await attempt(link.send(op, fields))
  if (result)
    done?.(result)
  if (!--pending)
    showSaved()
  update()
}

const showMission = name => { state.mission = name }
const showPoint = name => { state.point = name }

export const createMission = () => edit('create_mission', { name: t('mission.default_name') }, { done: showMission })
export const copyMission = name => edit('copy_mission', { name }, { done: showMission })
export const deleteMission = name => edit('delete_mission', { name })
export const renameMission = (name, new_name) =>
  edit('rename_mission', { name, new_name }, { done: showMission })

// Açık görevi değiştirip bütününü yazar
export function changeMission(change) {
  const mission = openMission()
  change(mission)
  const steps = mission.steps.map(({ action, point, seconds }) =>
    action === 'wait' ? { action, seconds } : { action, point })
  edit('save_mission', { name: mission.name, loop: mission.loop, steps })
}

export const addPoint = ({ x, y, yaw }) => edit('add_point', { x, y, yaw, name: t('point.default_name') }, {
  done: name => { showPoint(name); state.fresh = name },
})
export const deletePoint = name => edit('delete_point', { name })
export const renamePoint = (name, new_name) =>
  edit('rename_point', { name, new_name }, { done: showPoint })
export const setPoint = ({ name, x, y, yaw }) => edit('set_point', { name, x, y, yaw }, {
  now: () => Object.assign(state.site?.points.find(p => p.name === name) ?? {}, { x, y, yaw }),
})

export function start(mission) {
  state.mission = mission
  return attempt(link.send('start', { mission, time: robotTime }))
}
export const resume = () => attempt(link.send('resume', { time: robotTime }))
export const stop = () => attempt(link.send('stop'))

// Elle kontrol. Hız m/s, dönüş rad/s, sola artı. Robot kabul etmezse false verir.
export async function drive(speed, turn) {
  // Ağ tıkalıysa komut biriktirme; dur komutu yine de gider
  if ((speed || turn) && link.busy())
    return true
  try {
    await link.send('drive', { speed, turn, time: robotTime })
    return true
  } catch (error) {
    if (error.refused)
      toast(error.notice)
    return false
  }
}
export const lift = up => attempt(link.send('lift', { up, time: robotTime }))
