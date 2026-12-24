// Harita, noktalar, robot ve rota. Metre ile ekran arasındaki çeviri sx/sy ve wx/wy'dedir.

import { h, s } from './dom.js'
import { t } from './i18n.js'
import {
  addPoint, deletePoint, freshScan, here, online, openMission, renamePoint, selectedPoint, setPoint,
  state, toast, toggleLidar, update,
} from './store.js'
import { dark } from './theme.js'
import { button, decimal, field, parse } from './widgets.js'

// Gerçek ölçüler (m), haritada ölçekli çizilir
const RACK = { length: 0.60, width: 0.84 }
const ROBOT = { length: 0.74, width: 0.55 }
const APPROACH = 1.5

const HOLD = 500         // ms, bu kadar kıpırdamadan basılınca ölçüm başlar
const MEASURE_STEP = 0.05   // m, ölçülen mesafe bunun katlarına yuvarlanır

const MINI_ZOOM = 20     // piksel/m, küçük haritada bundan uzaklaşılmaz

const newView = () => ({ zoom: 60, x: 0, y: 0, width: 0, height: 0, fitted: true, map: null })
const main = newView(), mini = newView()
let view = main         // ekrandaki; büyük ve küçük harita aynı anda görünmez
const sx = x => view.x + x * view.zoom
const sy = y => view.y - y * view.zoom
const wx = x => (x - view.x) / view.zoom
const wy = y => (view.y - y) / view.zoom
const degrees = yaw => -yaw * 180 / Math.PI

export function fit() {
  const { map } = state
  if (!map || !view.width || !view.height)
    return
  const w = map.width * map.resolution, h = map.height * map.resolution
  view.zoom = Math.max(1, Math.min((view.width - 32) / w, (view.height - 120) / h))
  view.x = view.width / 2 - (map.x + w / 2) * view.zoom
  view.y = view.height / 2 + (map.y + h / 2) * view.zoom
  view.fitted = true
  update()
}

// Yeni seçilen nokta kartın altında kaldıysa haritayı kaydırır
let revealed = ''
export function revealPoint() {
  if (gesture || state.point === revealed)
    return
  const card = document.querySelector('.card'), point = selectedPoint()
  if (state.point && !(card && point && view.width))
    return      // dar ekranda harita sekmesi kapalı ya da kart daha çizilmedi
  revealed = state.point
  if (!point || sx(point.x) > card.offsetLeft + card.offsetWidth + 40)
    return
  const hidden = sy(point.y) + 70 - card.offsetTop
  if (hidden > 0) {
    view.y -= hidden
    view.fitted = false
    update()
  }
}

function zoomAt(x, y, factor) {
  const mx = wx(x), my = wy(y)
  view.zoom = Math.max(4, Math.min(400, view.zoom * factor))
  view.x = x - mx * view.zoom
  view.y = y + my * view.zoom
  view.fitted = false
  update()
}
const zoomCenter = factor => zoomAt(view.width / 2, view.height / 2, factor)

// Kullanıcı kaydırana kadar harita pencereyle birlikte sığdırılır
const resized = new ResizeObserver(([entry]) => {
  const { width, height } = entry.contentRect
  if (!width || !height)
    return      // dar ekranda öteki sekme açık
  Object.assign(view, { width, height })
  if (view === mini)
    update()
  else if (view.fitted)
    fit()
})
let observed = null
export function observeSize() {
  const element = document.querySelector('.map')
  if (element === observed)
    return
  resized.disconnect()
  observed = element
  if (element)
    resized.observe(element)
}

// Parmak ve fare

const pointers = new Map()
let gesture = null      // { kind: 'pan' | 'point' | 'turn' | 'add' | 'measure' | 'pinch', ... }

function place(event) {
  const box = event.currentTarget.getBoundingClientRect()
  return { x: event.clientX - box.left, y: event.clientY - box.top }
}

// Basılı tutulan yerden, orada nokta varsa onun merkezinden ölçmeye başlar
function startMeasuring(held, from) {
  if (gesture !== held || held.moved || !online())
    return
  const press = { x: wx(held.start.x), y: wy(held.start.y) }
  Object.assign(held, { kind: 'measure', press, from: from ?? { ...press, yaw: 0 }, length: 0, point: null })
  update()
}

// Başlangıca dönülünce point boş kalır, bırakılırsa nokta konmaz
function measure(held, at) {
  const { press, from } = held
  const x = wx(at.x) - press.x, y = wy(at.y) - press.y
  const distance = Math.hypot(x, y)
  const near = distance * view.zoom < held.slack
  held.moved ||= !near
  held.length = near ? 0 : Math.round(distance / MEASURE_STEP) * MEASURE_STEP
  held.point = held.length > 0 ? {
    x: from.x + x * held.length / distance, y: from.y + y * held.length / distance, yaw: from.yaw,
  } : null
}

function onpointerdown(event) {
  if (event.button !== 0)
    return
  state.fresh = ''
  document.activeElement?.blur()
  event.currentTarget.setPointerCapture(event.pointerId)
  const at = place(event)
  pointers.set(event.pointerId, at)
  if (pointers.size > 1) {
    gesture = { kind: 'pinch' }     // başlamış sürükleme bırakılır
    update()
    return
  }
  const target = event.target.closest('[data-grab]')
  const point = target && state.site.points.find(p => p.name === target.dataset.point)
  const slack = event.pointerType === 'mouse' ? 5 : 10
  gesture = { kind: 'pan', start: at, last: at, moved: false, slack }
  if (state.adding) {
    Object.assign(gesture, { kind: 'add', point: { x: wx(at.x), y: wy(at.y), yaw: 0 } })
  } else if (point && target.dataset.grab === 'turn') {
    Object.assign(gesture, { kind: 'turn', point: { ...point } })
  } else if (point) {
    gesture.tapped = point.name
    // Dokunmatikte haritayı kaydıran parmak noktayı taşımasın: önce seçmek gerekir
    if (online() && (event.pointerType === 'mouse' || state.point === point.name)) {
      state.point = point.name
      Object.assign(gesture, { kind: 'point', point: { ...point } })
    }
  }
  if (state.site && (gesture.kind === 'pan' || gesture.kind === 'point'))
    setTimeout(startMeasuring, HOLD, gesture, point && { ...point })
  update()
}

function onpointermove(event) {
  if (!pointers.has(event.pointerId))
    return
  const at = place(event)
  if (gesture?.kind === 'pinch') {
    const [a, b] = [...pointers.values()]
    pointers.set(event.pointerId, at)
    const [c, d] = [...pointers.values()]
    if (d) {
      const middle = { x: (c.x + d.x) / 2, y: (c.y + d.y) / 2 }
      view.x += middle.x - (a.x + b.x) / 2
      view.y += middle.y - (a.y + b.y) / 2
      zoomAt(middle.x, middle.y,
             Math.hypot(c.x - d.x, c.y - d.y) / Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)))
    }
    return
  }
  pointers.set(event.pointerId, at)
  if (!gesture)
    return
  const { kind, point, start, last } = gesture
  if (kind === 'measure') {
    measure(gesture, at)
    update()
    return
  }
  // Dokunurken eli titreyenin noktası kaymasın
  if (!gesture.moved && Math.hypot(at.x - start.x, at.y - start.y) < gesture.slack)
    return
  gesture.moved = true
  if (kind === 'pan') {
    view.x += at.x - last.x
    view.y += at.y - last.y
    view.fitted = false
  } else if (kind === 'point') {
    point.x += (at.x - last.x) / view.zoom
    point.y -= (at.y - last.y) / view.zoom
  } else {
    point.yaw = Math.atan2(sy(point.y) - at.y, at.x - sx(point.x))
  }
  gesture.last = at
  update()
}

function onpointerup(event) {
  if (!pointers.delete(event.pointerId))
    return
  const done = gesture
  if (done?.kind === 'pinch' && pointers.size)
    return      // kalan parmak haritayı sıçratmasın
  gesture = null
  if (done && event.type === 'pointerup') {
    if (done.kind === 'add') {
      state.adding = false
      addPoint(done.point)
    } else if (done.kind === 'measure' && done.point) {
      addPoint(done.point)
    } else if (done.moved && (done.kind === 'point' || done.kind === 'turn')) {
      setPoint(done.point)
    } else if (!done.moved && (done.kind === 'pan' || done.kind === 'measure')) {
      state.point = done.tapped ?? ''
    }
  }
  update()
}

// Basılı tutmak tarayıcının menüsünü açmasın. Engellenmezse Chrome, uzun basmanın
// ardından düğmelere yapılan ilk dokunuşu da yutuyor.
const ontouchstart = event => event.preventDefault()

function onwheel(event) {
  event.preventDefault()
  const { x, y } = place(event)
  zoomAt(x, y, 1.0015 ** (-event.deltaY * (event.deltaMode ? 33 : 1)))
}

export function cancel() {
  state.adding = false
  state.point = ''
  gesture = null
  update()
}

// Çizim

function pointShape(point, active) {
  const { zoom } = view
  const length = Math.max(18, RACK.length * zoom), width = Math.max(24, RACK.width * zoom)
  const tip = length * 0.14, wing = length * 0.24
  return s('g', { transform: `rotate(${degrees(point.yaw)})`, class: active ? 'shape active' : 'shape' },
    active && s('line', { class: 'approach', x1: -APPROACH * zoom, x2: -length / 2 }),
    s('rect', { x: -length / 2, y: -width / 2, width: length, height: width, rx: 3 }),
    s('polyline', { points: `${-tip},${-wing} ${tip},0 ${-tip},${wing}` }))
}

function drawPoint(saved) {
  const dragged = gesture?.point?.name === saved.name
  const point = dragged ? gesture.point : saved
  const active = state.point === point.name
  const size = Math.max(44, RACK.length * view.zoom)
  const reach = Math.max(56, 0.75 * view.zoom)
  const steps = (openMission()?.steps ?? [])
    .flatMap((step, i) => step.point === point.name && step.action !== 'wait' ? [i + 1] : [])
  return s('g', {
    key: point.name, class: active ? 'point active' : 'point',
    transform: `translate(${sx(point.x)} ${sy(point.y)})`,
    role: 'button', tabindex: 0, 'aria-label': t('Nokta: {point}', { point: point.name }), 'aria-pressed': String(active),
    'data-grab': 'point', 'data-point': point.name,
    onkeydown: event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault()
        state.point = point.name
        update()
      }
    },
  },
    pointShape(point, active),
    s('rect', { class: 'touch', x: -size / 2, y: -size / 2, width: size, height: size }),
    s('text', { y: Math.max(RACK.width * view.zoom / 2, 14) + 18 }, point.name,
      steps.length > 0 && s('tspan', { dx: 6 }, steps.join(' · '))),
    active && online() && s('g', {
      class: state.fresh === point.name ? 'turn fresh' : 'turn', 'data-grab': 'turn', 'data-point': point.name,
      transform: `translate(${Math.cos(point.yaw) * reach} ${-Math.sin(point.yaw) * reach})`,
    }, s('circle', { class: 'touch', r: 22 }), s('circle', { r: 8 })))
}

function drawMeasure() {
  if (gesture?.kind !== 'measure')
    return null
  const { from, length } = gesture
  const end = gesture.point ?? from
  const x = sx(end.x), y = sy(end.y)
  // Etiket parmağın üstünde durur; araç çubuğunun altında kalacaksa aşağı iner
  const gap = Math.max(48, RACK.width * view.zoom / 2 + 16)
  // Çizginin açısı, noktanın yönü değil: +x 0°, saat yönünün tersi artı
  const angle = Math.round(Math.atan2(end.y - from.y, end.x - from.x) * 180 / Math.PI)
  return s('g', { key: 'measure', class: 'measure' },
    s('line', { x1: sx(from.x), y1: sy(from.y), x2: x, y2: y }),
    s('circle', { cx: sx(from.x), cy: sy(from.y), r: 5 }),
    s('text', {
      x: Math.max(80, Math.min(view.width - 80, x)), y: y - gap < 130 ? y + gap + 12 : y - gap,
    }, `${decimal(length.toFixed(2))} m`, length > 0 && ` ∠ ${angle === -180 ? 180 : angle}°`))
}

function drawRobot() {
  if (!state.pose || !here())
    return null
  const { zoom } = view
  const length = Math.max(16, ROBOT.length * zoom), width = Math.max(12, ROBOT.width * zoom)
  const { x, y, yaw } = state.pose
  return s('g', {
    class: online() ? 'robot' : 'robot stale',
    transform: `translate(${sx(x)} ${sy(y)}) rotate(${degrees(yaw)})`,
  },
    state.status.loaded && s('rect', {
      class: 'load', x: -RACK.length * zoom / 2, y: -RACK.width * zoom / 2,
      width: RACK.length * zoom, height: RACK.width * zoom,
    }),
    s('rect', { class: 'body', x: -length / 2, y: -width / 2, width: length, height: width, rx: length * 0.14 }),
    s('rect', { class: 'front', x: length * 0.29, y: -width * 0.3, width: length * 0.09, height: width * 0.6, rx: 1 }))
}

// Her ölçüm bir nokta: sıfır uzunlukta, ucu yuvarlak çizgi
const drawScan = () => {
  const points = freshScan()
  return points.length > 0 && s('path', {
    key: 'scan', class: 'scan',
    d: points.map(([x, y]) => `M${sx(x).toFixed(1)} ${sy(y).toFixed(1)}h0`).join(''),
  })
}

// Koyu modda zemin koyu, duvarlar açık olur. Görüntü bir kez çevrilir: her karede
// uygulanan bir süzgeç haritayı kaydırırken cihazı yorardı.
let night = { png: '', href: '' }
function mapImage(png) {
  const original = `data:image/png;base64,${png}`
  if (!dark())
    return original
  if (night.png !== png) {
    const made = night = { png, href: '' }
    const image = new Image()
    image.onload = () => {
      const canvas = document.createElement('canvas')
      canvas.width = image.width
      canvas.height = image.height
      const paint = canvas.getContext('2d')
      paint.drawImage(image, 0, 0)
      for (const [mode, color] of [['difference', '#fff'], ['lighter', '#222c37']]) {
        paint.globalCompositeOperation = mode
        paint.fillStyle = color
        paint.fillRect(0, 0, canvas.width, canvas.height)
      }
      made.href = canvas.toDataURL()
      update()
    }
    image.src = original
  }
  return night.href
}

function drawMap(map) {
  const href = map && mapImage(map.png)
  return href && s('image', {
    key: map.site, href, preserveAspectRatio: 'none',
    x: sx(map.x), y: sy(map.y + map.height * map.resolution),
    width: map.width * map.resolution * view.zoom, height: map.height * map.resolution * view.zoom,
  })
}

const drawPath = () => here() && state.path.length > 1 && s('polyline', {
  key: 'path', class: 'path', points: state.path.map(([x, y]) => `${sx(x)},${sy(y)}`).join(' '),
})

export const lidarButton = () => button(t('Lidar'), toggleLidar, {
  key: 'lidar', icon: 'radar', kind: 'toggle', 'aria-pressed': String(state.lidar),
  title: state.lidar ? t('Lidar noktalarını gizle') : t('Lidar noktalarını göster'),
})

function pointCard() {
  const point = selectedPoint()
  if (!point || ['point', 'turn', 'measure'].includes(gesture?.kind))
    return null
  const angle = Math.round(point.yaw * 180 / Math.PI)
  const coordinate = (label, key, text, unit = 1) =>
    field(label, text, typed => {
      const value = parse(typed) * unit
      if (Number.isFinite(value))
        setPoint({ ...point, [key]: value })
      else
        toast('Sayı yazın')
    }, { disabled: !online() })
  // key: yazılan ad, seçim değişse de doğru noktaya gider
  return h('section', { key: point.name, class: 'card', 'aria-label': t('Seçili nokta') },
    h('div', { class: 'row' },
      field(t('Noktanın adı'), point.name, name => renamePoint(point.name, name),
            { class: 'grow', maxlength: 60, disabled: !online() }),
      button(t('Sil'), () => deletePoint(point.name), { icon: 'delete', disabled: !online() }),
      button('', () => { state.point = ''; update() }, { kind: 'flat', icon: 'close', 'aria-label': t('Kapat') })),
    h('div', { class: 'row numbers' },
      h('span', null, 'x'), coordinate(t('x, metre'), 'x', decimal(point.x.toFixed(2))),
      h('span', null, 'y'), coordinate(t('y, metre'), 'y', decimal(point.y.toFixed(2))),
      h('span', null, t('yön')), coordinate(t('yön, derece'), 'yaw', String(angle), Math.PI / 180),
      h('span', null, '°')),
    h('p', { class: 'hint' },
      t('Ok, robotun rafın altına giriş yönüdür. Kesik çizgi boyunca yol boş olmalı.')))
}

// Teleoperasyon sayfasının köşesindeki harita. Bütün depo sığmıyorsa robotu izler.
export function miniMap() {
  view = mini
  const { map } = state
  if (map && view.width) {
    const w = map.width * map.resolution, h = map.height * map.resolution
    const whole = Math.min(view.width / w, view.height / h)
    view.zoom = Math.max(whole, MINI_ZOOM)
    const pose = here() && state.pose
    // Robot ortada; harita kenarı kutunun içine girmesin, sığan yönde ortalansın
    const place = (size, low, length, at) => {
      const half = size / 2 / view.zoom
      return length <= 2 * half ? low + length / 2
        : Math.max(low + half, Math.min(low + length - half, at ?? low + length / 2))
    }
    view.x = view.width / 2 - place(view.width, map.x, w, pose?.x) * view.zoom
    view.y = view.height / 2 + place(view.height, map.y, h, pose?.y) * view.zoom
  }
  return h('div', { class: 'map mini' },
    s('svg', { role: 'img', 'aria-label': t('Harita') },
      drawMap(map),
      state.site?.points.map(point => s('g', {
        key: point.name, class: 'point', transform: `translate(${sx(point.x)} ${sy(point.y)})`,
      }, pointShape(point, false))),
      drawPath(), drawRobot(), drawScan()))
}

export function mapView() {
  view = main
  const { map } = state
  if (map && map !== view.map) {
    const same = view.map && ['site', 'width', 'height', 'resolution', 'x', 'y']
      .every(key => view.map[key] === map[key])
    view.map = map
    if (!same)
      fit()     // yeniden bağlanınca kullanıcının bakışı bozulmasın
  }
  const placed = (gesture?.kind === 'add' || gesture?.kind === 'measure') && gesture.point
  const measuring = gesture?.kind === 'measure'
  return h('main', { class: 'map' },
    s('svg', {
      class: state.adding || measuring ? 'adding' : gesture?.kind === 'pan' && gesture.moved ? 'panning' : '',
      role: 'group', 'aria-label': t('Harita'),
      onpointerdown, onpointermove, onpointerup, onpointercancel: onpointerup, onwheel, ontouchstart,
    },
      drawMap(map),
      drawPath(),
      state.site?.points.map(drawPoint),
      placed && s('g', {
        key: 'new', class: 'point active',
        transform: `translate(${sx(placed.x)} ${sy(placed.y)})`,
      }, pointShape(placed, true)),
      drawRobot(), drawScan(), drawMeasure()),
    h('div', { class: 'tools' },
      button(state.adding ? t('Vazgeç') : t('Nokta ekle'),
             () => { state.adding = !state.adding; state.point = ''; update() },
             {
               icon: state.adding ? 'close' : 'add_location_alt',
               disabled: !online() || !state.site, 'aria-pressed': String(state.adding),
             }),
      button(t('Robotun yerini ekle'), () => addPoint(state.pose), {
        icon: 'my_location', disabled: !online() || !state.pose || !here(),
        title: t('Robotun şu an durduğu yeri ve yönü nokta yapar'),
      }),
      h('div', { class: 'grow' }),
      h('div', { class: 'view' },
        lidarButton(),
        button('', () => zoomCenter(0.8), { kind: 'zoom', icon: 'remove', 'aria-label': t('Uzaklaştır') }),
        button('', () => zoomCenter(1.25), { kind: 'zoom', icon: 'add', 'aria-label': t('Yakınlaştır') }),
        button(t('Sığdır'), fit, { icon: 'fit_screen' }))),
    state.adding && h('p', { class: 'tip' }, t('Yere basın, robotun gireceği yöne sürükleyip bırakın')),
    measuring && !placed && h('p', { class: 'tip' }, t('Sürükleyip bırakınca nokta konur, başlangıca dönerseniz konmaz')),
    pointCard())
}
