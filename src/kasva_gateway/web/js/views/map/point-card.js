// Seçili noktanın kartı: adı, yeri ve yönü

import { t } from '../../core/i18n.js'
import {
  deletePoint, online, renamePoint, selectedPoint, setPoint, state, toast, update,
} from '../../core/store.js'
import { h } from '../../ui/dom.js'
import { button, decimal, field, parse } from '../../ui/widgets.js'
import { gesture } from './gestures.js'
import { sx, sy, view } from './view.js'

export function pointCard() {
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
        toast({ code: 'alert.not_a_number' })
    }, { disabled: !online() })
  // key: yazılan ad, seçim değişse de doğru noktaya gider
  return h('section', { key: point.name, class: 'card', 'aria-label': t('point.selected') },
    h('div', { class: 'row' },
      field(t('point.name'), point.name, name => renamePoint(point.name, name),
            { class: 'grow', maxlength: 60, disabled: !online() }),
      button(t('common.delete'), () => deletePoint(point.name), { icon: 'delete', disabled: !online() }),
      button('', () => { state.point = ''; update() }, { kind: 'flat', icon: 'close', 'aria-label': t('common.close') })),
    h('div', { class: 'row numbers' },
      h('span', null, 'x'), coordinate(t('point.x'), 'x', decimal(point.x.toFixed(2))),
      h('span', null, 'y'), coordinate(t('point.y'), 'y', decimal(point.y.toFixed(2))),
      h('span', null, t('point.angle')), coordinate(t('point.angle_degrees'), 'yaw', String(angle), Math.PI / 180),
      h('span', null, '°')),
    h('p', { class: 'hint' },
      t('point.arrow_hint')))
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
