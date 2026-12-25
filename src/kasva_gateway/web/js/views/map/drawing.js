// Haritanın çizimi: zemin, noktalar, robot, rota, lidar ve ölçüm

import { t } from '../../core/i18n.js'
import { freshScan, here, online, openMission, state, update } from '../../core/store.js'
import { s } from '../../ui/dom.js'
import { dark } from '../../ui/theme.js'
import { decimal } from '../../ui/widgets.js'
import { gesture } from './gestures.js'
import { degrees, sx, sy, view } from './view.js'

// Gerçek ölçüler (m), haritada ölçekli çizilir
const RACK = { length: 0.60, width: 0.84 }
const ROBOT = { length: 0.74, width: 0.55 }
const APPROACH = 1.5

export function pointShape(point, active) {
  const { zoom } = view
  const length = Math.max(18, RACK.length * zoom), width = Math.max(24, RACK.width * zoom)
  const tip = length * 0.14, wing = length * 0.24
  return s('g', { transform: `rotate(${degrees(point.yaw)})`, class: active ? 'shape active' : 'shape' },
    active && s('line', { class: 'approach', x1: -APPROACH * zoom, x2: -length / 2 }),
    s('rect', { x: -length / 2, y: -width / 2, width: length, height: width, rx: 3 }),
    s('polyline', { points: `${-tip},${-wing} ${tip},0 ${-tip},${wing}` }))
}

export function drawPoint(saved) {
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
    role: 'button', tabindex: 0, 'aria-label': t('point.named', { point: point.name }), 'aria-pressed': String(active),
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

export function drawMeasure() {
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

export function drawRobot() {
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
export const drawScan = () => {
  const points = freshScan()
  return points.length > 0 && s('path', {
    key: 'scan', class: 'scan',
    d: points.map(([x, y]) => `M${sx(x).toFixed(1)} ${sy(y).toFixed(1)}h0`).join(''),
  })
}

// Koyu modda zemin koyu, duvarlar açık olur. Görüntü bir kez çevrilir: her karede
// uygulanan bir süzgeç haritayı kaydırırken cihazı yorardı.
function inverted(image) {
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
  return canvas.toDataURL()
}

// { map, night, href }. Yenisi açılana kadar eskisi kalır: taranan harita büyürken yanıp sönmesin
let shown = null, loading = null
function prepared(map) {
  const night = dark()
  if (![shown, loading].some(made => made?.map === map && made.night === night)) {
    const made = loading = { map, night, href: `data:image/png;base64,${map.png}` }
    const image = new Image()
    image.onload = () => {
      if (made !== loading)
        return      // bu arada daha yenisi geldi
      if (night)
        made.href = inverted(image)
      shown = made
      update()
    }
    image.src = made.href
  }
  return shown?.map.site === map.site ? shown : null
}

export function drawMap(latest) {
  const ready = latest && prepared(latest)
  if (!ready)
    return null
  const { map, href } = ready
  return s('image', {
    key: map.site, href, preserveAspectRatio: 'none',
    x: sx(map.x), y: sy(map.y + map.height * map.resolution),
    width: map.width * map.resolution * view.zoom, height: map.height * map.resolution * view.zoom,
  })
}

export const drawPath = () => here() && state.path.length > 1 && s('polyline', {
  key: 'path', class: 'path', points: state.path.map(([x, y]) => `${sx(x)},${sy(y)}`).join(' '),
})
