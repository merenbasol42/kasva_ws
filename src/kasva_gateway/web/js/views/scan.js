// Harita tarama: düğmeleri ve taranırken görevlerin yerine görünenler. Pencereleri dialogs.js içindedir.

import { t } from '../core/i18n.js'
import { online, state, update } from '../core/store.js'
import { h } from '../ui/dom.js'
import { button } from '../ui/widgets.js'

const opener = (dialog, label, props) => button(t(label), () => {
  state.dialog = dialog
  update()
}, { key: dialog, disabled: !online() || !state.status.connected, ...props })

export const startScanButton = () => opener('start-scan', 'scan.start', { icon: 'map' })
export const saveScanButton = (kind = '') =>
  opener('save-scan', 'scan.save', { icon: 'add_home_work', kind })
// Taramayla açılan robotun döneceği depo yoktur
export const cancelScanButton = (kind = '') => state.status.previous_site
  && opener('cancel-scan', 'common.cancel', { icon: 'close', kind })

export const scanPanel = () => h('aside', { key: 'scan', class: 'panel' },
  h('div', { class: 'row heading' }, h('h2', null, t('scan.title'))),
  h('ol', { class: 'guide' },
    ['scan.guide_drive', 'scan.guide_turn', 'scan.guide_racks', 'scan.guide_save']
      .map(code => h('li', { key: code }, t(code)))))
