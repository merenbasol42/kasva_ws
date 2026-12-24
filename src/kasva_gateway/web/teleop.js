// Teleoperasyon sayfası: kamera, köşede küçük harita, sürüş ve asansör düğmeleri

import { h } from './dom.js'
import { lidarButton, miniMap } from './map.js'
import {
  canDrive, drive, lift, online, onLost, running, state, stop, update,
} from './store.js'
import { button, statusLine } from './widgets.js'

const PERIOD = 100          // ms; komut kesilince robot kendisi durur (manual_timeout)
const CAMERA_SILENCE = 2000

const SPEEDS = [            // m/s ve rad/s
  { label: 'Yavaş', speed: 0.15, turn: 0.4 },
  { label: 'Orta', speed: 0.3, turn: 0.7 },
  { label: 'Hızlı', speed: 0.5, turn: 1 },
]
const DIRECTIONS = {
  forward: { arrow: '↑', label: 'İleri', speed: 1, turn: 0, keys: ['ArrowUp', 'KeyW'] },
  left: { arrow: '←', label: 'Sola dön', speed: 0, turn: 1, keys: ['ArrowLeft', 'KeyA'] },
  back: { arrow: '↓', label: 'Geri', speed: -1, turn: 0, keys: ['ArrowDown', 'KeyS'] },
  right: { arrow: '→', label: 'Sağa dön', speed: 0, turn: -1, keys: ['ArrowRight', 'KeyD'] },
}

let level = SPEEDS[1]
const held = new Map()      // basan parmak ya da tuş -> yön
let timer = null

const pressed = name => [...held.values()].includes(name)

// Basılı tutuldukça komut yinelenir. İki yön birlikte basılırsa robot kavis çizer.
function command() {
  if (!canDrive()) {
    release()
    return
  }
  const sum = key => Object.keys(DIRECTIONS)
    .reduce((total, name) => total + (pressed(name) ? DIRECTIONS[name][key] : 0), 0)
  drive(sum('speed') * level.speed, sum('turn') * level.turn).then(ok => ok || release())
}

function press(source, name) {
  if (!canDrive() || held.get(source) === name)
    return
  held.set(source, name)
  timer ??= setInterval(command, PERIOD)
  command()
  update()
}

function letGo(source) {
  if (!held.delete(source))
    return
  if (held.size)
    command()
  else
    halt()
  update()
}

function halt() {
  clearInterval(timer)
  timer = null
  drive(0, 0)
}

export function release() {
  if (!held.size)
    return
  held.clear()
  halt()
  update()
}

function keyName(event) {
  if (state.page !== 'drive' || state.dialog || event.ctrlKey || event.altKey || event.metaKey
      || event.target.closest?.('input, select'))
    return undefined
  return Object.keys(DIRECTIONS).find(name => DIRECTIONS[name].keys.includes(event.code))
}
document.addEventListener('keydown', event => {
  const name = keyName(event)
  if (name) {
    event.preventDefault()
    press(event.code, name)
  }
})
// Bırakma her koşulda işlenir; yoksa odak değişince robot gitmeyi sürdürürdü
document.addEventListener('keyup', event => letGo(event.code))
window.addEventListener('blur', release)
document.addEventListener('visibilitychange', release)
onLost(release)

function directionButton(name) {
  const { arrow, label } = DIRECTIONS[name]
  const end = event => letGo(event.pointerId)
  return h('button', {
    key: name, type: 'button', class: `button direction ${name}`,
    'aria-label': label, 'aria-pressed': String(pressed(name)), disabled: !canDrive(),
    onpointerdown: event => {
      if (event.button !== 0)
        return
      event.currentTarget.setPointerCapture(event.pointerId)
      press(event.pointerId, name)
    },
    onpointerup: end, onpointercancel: end, onlostpointercapture: end,
    oncontextmenu: event => event.preventDefault(),     // uzun basınca menü açılmasın
  }, h('span', { class: 'arrow' }, arrow), h('small', null, label))
}

function camera() {
  const fresh = state.camera && Date.now() - state.cameraTime < CAMERA_SILENCE
  const problem = !online() ? 'Bağlantı yok' : !fresh ? 'Kamera görüntüsü bekleniyor' : ''
  return [
    state.camera && h('img', {
      class: problem ? 'camera stale' : 'camera', alt: 'Robotun kamerası',
      src: `data:image/jpeg;base64,${state.camera}`,
    }),
    problem && h('p', { class: 'no-camera', role: 'status' }, problem),
  ]
}

export function teleopPage() {
  const ready = online() && state.status.connected && !running()
  return [
    h('main', { class: 'stage' },
      camera(),
      miniMap(),
      h('div', { class: 'stage-tools' }, lidarButton())),
    h('section', { class: 'controls', 'aria-label': 'Elle kontrol' },
      h('div', { class: 'pad', role: 'group', 'aria-label': 'Sürüş' },
        Object.keys(DIRECTIONS).map(directionButton)),
      h('div', { class: 'middle' },
        statusLine(),
        running()
          ? button('Görevi durdur', stop, { key: 'stop', kind: 'danger large', disabled: !online() })
          : h('div', { key: 'speeds', class: 'speeds', role: 'group', 'aria-label': 'Hız' },
              SPEEDS.map(speed => button(speed.label, () => { level = speed; update() }, {
                key: speed.label, 'aria-pressed': String(level === speed),
                title: `${String(speed.speed).replace('.', ',')} m/s`,
              }))),
        h('p', { class: 'hint keys' }, 'Basılı tuttukça gider. Klavyede ok tuşları ya da W A S D.')),
      h('div', { class: 'lift', role: 'group', 'aria-label': 'Asansör' },
        button('Yükü kaldır', () => lift(true), { disabled: !ready }),
        button('Yükü indir', () => lift(false), { disabled: !ready }),
        h('small', null, !state.status.connected ? '' : state.status.loaded ? 'Robot yüklü' : 'Robot boş'))),
  ]
}
