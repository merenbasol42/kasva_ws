// Haritanın ekrandaki yeri ve yakınlığı. Metre ile ekran arasındaki çeviri sx/sy ve wx/wy'dedir.

import { state, update } from '../../core/store.js'

const newView = () => ({ zoom: 60, x: 0, y: 0, width: 0, height: 0, fitted: true, map: null })
export const main = newView(), mini = newView()
export let view = main  // ekrandaki; büyük ve küçük harita aynı anda görünmez
export function show(shown) { view = shown }
export const sx = x => view.x + x * view.zoom
export const sy = y => view.y - y * view.zoom
export const wx = x => (x - view.x) / view.zoom
export const wy = y => (view.y - y) / view.zoom
export const degrees = yaw => -yaw * 180 / Math.PI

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

export function zoomAt(x, y, factor) {
  const mx = wx(x), my = wy(y)
  view.zoom = Math.max(4, Math.min(400, view.zoom * factor))
  view.x = x - mx * view.zoom
  view.y = y + my * view.zoom
  view.fitted = false
  update()
}
export const zoomCenter = factor => zoomAt(view.width / 2, view.height / 2, factor)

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
