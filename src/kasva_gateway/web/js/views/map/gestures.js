// Parmak ve fare: kaydırma, yakınlaştırma, nokta koyma, taşıma, döndürme ve ölçme

import { addPoint, online, setPoint, state, update } from '../../core/store.js'
import { sx, sy, view, wx, wy, zoomAt } from './view.js'

const HOLD = 500         // ms, bu kadar kıpırdamadan basılınca ölçüm başlar
const MEASURE_STEP = 0.05   // m, ölçülen mesafe bunun katlarına yuvarlanır

const pointers = new Map()
export let gesture = null   // { kind: 'pan' | 'point' | 'turn' | 'add' | 'measure' | 'pinch', ... }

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

export function onpointerdown(event) {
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

export function onpointermove(event) {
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

export function onpointerup(event) {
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
export const ontouchstart = event => event.preventDefault()

export function onwheel(event) {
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
