// Harita bölümü ve teleoperasyon sayfasının köşesindeki küçük harita

import { t } from '../../core/i18n.js'
import { addPoint, here, online, scanShown, state, toggleLidar, update } from '../../core/store.js'
import { h, s } from '../../ui/dom.js'
import { button } from '../../ui/widgets.js'
import {
  drawMap, drawMeasure, drawPath, drawPoint, drawRobot, drawScan, pointShape,
} from './drawing.js'
import {
  gesture, onpointerdown, onpointermove, onpointerup, ontouchstart, onwheel,
} from './gestures.js'
import { pointCard } from './point-card.js'
import { fit, main, mini, show, sx, sy, view, zoomCenter } from './view.js'

const MINI_ZOOM = 20     // piksel/m, küçük haritada bundan uzaklaşılmaz

export const lidarButton = () => button(t('map.lidar'), toggleLidar, {
  key: 'lidar', icon: 'radar', kind: 'toggle', 'aria-pressed': String(state.lidar),
  title: state.lidar ? t('map.hide_lidar') : t('map.show_lidar'),
})

// Teleoperasyon sayfasının köşesindeki harita. Bütün depo sığmıyorsa robotu izler.
export function miniMap() {
  show(mini)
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
    s('svg', { role: 'img', 'aria-label': t('header.map') },
      drawMap(map),
      state.site?.points.map(point => s('g', {
        key: point.name, class: 'point', transform: `translate(${sx(point.x)} ${sy(point.y)})`,
      }, pointShape(point, false))),
      drawPath(), drawRobot(), drawScan()))
}

export function mapView() {
  show(main)
  const { map } = state
  if (map && map !== view.map) {
    const same = view.map?.site === map.site
    view.map = map
    if (!same || view.fitted)
      fit()     // yeniden bağlanınca ya da taranan harita büyüyünce kullanıcının bakışı bozulmasın
  }
  const placed = (gesture?.kind === 'add' || gesture?.kind === 'measure') && gesture.point
  const measuring = gesture?.kind === 'measure'
  return h('main', { class: 'map' },
    s('svg', {
      class: state.adding || measuring ? 'adding' : gesture?.kind === 'pan' && gesture.moved ? 'panning' : '',
      role: 'group', 'aria-label': t('header.map'),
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
      !scanShown() && button(state.adding ? t('common.cancel') : t('point.add'),
             () => { state.adding = !state.adding; state.point = ''; update() },
             {
               icon: state.adding ? 'close' : 'add_location_alt',
               disabled: !online() || !state.site, 'aria-pressed': String(state.adding),
             }),
      !scanShown() && button(t('point.add_robot'), () => addPoint(state.pose), {
        icon: 'my_location', disabled: !online() || !state.pose || !here(),
        title: t('point.add_robot_hint'),
      }),
      h('div', { class: 'grow' }),
      h('div', { class: 'view' },
        lidarButton(),
        button('', () => zoomCenter(0.8), { kind: 'zoom', icon: 'remove', 'aria-label': t('map.zoom_out') }),
        button('', () => zoomCenter(1.25), { kind: 'zoom', icon: 'add', 'aria-label': t('map.zoom_in') }),
        button(t('map.fit'), fit, { icon: 'fit_screen' }))),
    scanShown() && !map && h('p', { class: 'tip' }, t('scan.waiting')),
    state.adding && h('p', { class: 'tip' }, t('point.press_hint')),
    measuring && !placed && h('p', { class: 'tip' }, t('point.measure_hint')),
    pointCard())
}
