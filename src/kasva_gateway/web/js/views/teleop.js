// Teleoperasyon sayfası: kamera, köşede küçük harita, sürüş ve asansör düğmeleri

import { t } from '../core/i18n.js'
import {
  canDrive, drive, lift, online, onLost, running, scanning, state, stop, update,
} from '../core/store.js'
import { h } from '../ui/dom.js'
import { icon } from '../ui/icons.js'
import { button, decimal, statusLine } from '../ui/widgets.js'
import { lidarButton, miniMap } from './map/map.js'
import { cancelScanButton, exploreButton, saveScanButton, startScanButton } from './scan.js'

const PERIOD = 100          // ms; komut kesilince robot kendisi durur (manual_timeout)
const CAMERA_SILENCE = 2000

const SPEEDS = [            // m/s ve rad/s
  { label: 'drive.slow', icon: 'stat_1', speed: 0.15, turn: 0.4 },
  { label: 'drive.medium', icon: 'stat_2', speed: 0.3, turn: 0.7 },
  { label: 'drive.fast', icon: 'stat_3', speed: 0.5, turn: 1 },
]
const DIRECTIONS = {
  forward: { arrow: 'arrow_upward', label: 'drive.forward', speed: 1, turn: 0, keys: ['ArrowUp', 'KeyW'] },
  left: { arrow: 'arrow_back', label: 'drive.left', speed: 0, turn: 1, keys: ['ArrowLeft', 'KeyA'] },
  back: { arrow: 'arrow_downward', label: 'drive.back', speed: -1, turn: 0, keys: ['ArrowDown', 'KeyS'] },
  right: { arrow: 'arrow_forward', label: 'drive.right', speed: 0, turn: -1, keys: ['ArrowRight', 'KeyD'] },
}

// Joypad: kolun merkezden en çok uzaklaşması (genişliğinin oranı) ve ortadaki boşluk.
// Boşluk iki eksende ayrıdır; parmak biraz kaysa da robot düz gider.
const REACH = 0.36
const DEAD_ZONE = 0.15

let level = SPEEDS[1]
let joypad = localStorage.getItem('joypad') === 'on'
// basan parmak ya da tuş -> yönün adı ya da joypad kolunun yeri { x, y, speed, turn }
const held = new Map()
let timer = null

const pressed = name => [...held.values()].includes(name)
const stick = () => [...held.values()].find(value => typeof value === 'object')

// Basılı tutuldukça komut yinelenir. İki yön birlikte basılırsa robot kavis çizer.
function command() {
  if (!canDrive()) {
    release()
    return
  }
  // Set: aynı yöne hem tuşla hem düğmeyle basmak hızı ikiye katlamaz
  const sum = key => Math.max(-1, Math.min(1, [...new Set(held.values())]
    .reduce((total, value) => total + (DIRECTIONS[value] ?? value)[key], 0)))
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
  const { arrow } = DIRECTIONS[name], label = t(DIRECTIONS[name].label)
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
  }, icon(arrow), h('small', null, label))
}

const axis = value =>
  Math.sign(value) * Math.max(0, Math.abs(value) - DEAD_ZONE) / (1 - DEAD_ZONE)

function stickAt(event) {
  const box = event.currentTarget.getBoundingClientRect()
  const reach = box.width * REACH
  let x = (event.clientX - box.left - box.width / 2) / reach
  let y = (box.top + box.height / 2 - event.clientY) / reach
  const far = Math.max(1, Math.hypot(x, y))
  x /= far
  y /= far
  return { x, y, speed: axis(y), turn: -axis(x) }
}

function joypadStick() {
  const at = stick()
  const end = event => letGo(event.pointerId)
  return h('div', {
    class: at ? 'joypad held' : 'joypad', role: 'group', 'aria-label': t('drive.joypad'),
    'aria-disabled': String(!canDrive()),
    onpointerdown: event => {
      if (event.button !== 0 || stick())
        return
      event.currentTarget.setPointerCapture(event.pointerId)
      press(event.pointerId, stickAt(event))
    },
    // Sürüş kesildiyse ekranda kalan parmak robotu yeniden yürütmez
    onpointermove: event => {
      if (held.has(event.pointerId)) {
        held.set(event.pointerId, stickAt(event))   // zamanlayıcı gönderir
        update()
      }
    },
    onpointerup: end, onpointercancel: end, onlostpointercapture: end,
    oncontextmenu: event => event.preventDefault(),
  },
    Object.values(DIRECTIONS).map(({ arrow }) => icon(arrow)),
    h('div', {
      class: 'knob',
      style: `left: ${50 + 100 * REACH * (at?.x ?? 0)}%; top: ${50 - 100 * REACH * (at?.y ?? 0)}%`,
    }))
}

function toggleJoypad() {
  release()
  joypad = !joypad
  localStorage.setItem('joypad', joypad ? 'on' : 'off')
  update()
}

const drivingPad = () => h('div', {
  key: joypad ? 'joypad' : 'buttons', class: joypad ? 'pad with-joypad' : 'pad',
  role: 'group', 'aria-label': t('drive.driving'),
},
  button('', toggleJoypad, {
    kind: 'pad-kind', icon: joypad ? 'gamepad' : 'joystick',
    'aria-label': joypad ? t('drive.to_buttons') : t('drive.to_joypad'),
  }),
  joypad ? joypadStick() : Object.keys(DIRECTIONS).map(directionButton))

function camera() {
  const fresh = state.camera && Date.now() - state.cameraTime < CAMERA_SILENCE
  const problem = !online() ? t('header.offline') : !fresh ? t('drive.waiting_for_camera') : ''
  return [
    state.camera && h('img', {
      class: problem ? 'camera stale' : 'camera', alt: t('drive.camera'),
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
      h('div', { class: 'stage-tools' }, lidarButton(),
        // Çalışan görev ya da otomatik tarama önce durdurulur
        running() ? null
          : scanning() ? [exploreButton(), saveScanButton(), cancelScanButton()] : startScanButton())),
    h('section', { class: 'controls', 'aria-label': t('drive.manual') },
      drivingPad(),
      h('div', { class: 'middle' },
        statusLine(),
        running()
          ? button(scanning() ? t('scan.explore_stop') : t('drive.stop_mission'), stop, { key: 'stop', icon: 'stop', kind: 'danger large', disabled: !online() })
          : h('div', { key: 'speeds', class: 'speeds', role: 'group', 'aria-label': t('drive.speed') },
              SPEEDS.map(speed => button(t(speed.label), () => { level = speed; update() }, {
                key: speed.label, icon: speed.icon, 'aria-pressed': String(level === speed),
                title: `${decimal(speed.speed)} m/s`,
              }))),
        h('p', { class: 'hint keys' }, joypad
          ? t('drive.joypad_hint')
          : t('drive.buttons_hint'))),
      h('div', { class: 'lift', role: 'group', 'aria-label': t('lift.lift') },
        button(t('lift.raise'), () => lift(true), { icon: 'upload', disabled: !ready }),
        button(t('lift.lower'), () => lift(false), { icon: 'download', disabled: !ready }),
        h('small', null, !state.status.connected ? '' : state.status.loaded ? t('common.robot_loaded') : t('common.robot_empty')))),
  ]
}
