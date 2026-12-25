// Harita taranırken görevlerin yerine görünenler. Kaydetme penceresi dialogs.js içindedir.

import { t } from '../core/i18n.js'
import { online, state, update } from '../core/store.js'
import { h } from '../ui/dom.js'
import { button } from '../ui/widgets.js'

export const saveScanButton = (kind = '') => button(t('scan.save'), () => {
  state.dialog = 'scan'
  update()
}, { key: 'save-scan', icon: 'add_home_work', kind, disabled: !online() || !state.status.connected })

export const scanPanel = () => h('aside', { key: 'scan', class: 'panel' },
  h('div', { class: 'row heading' }, h('h2', null, t('scan.title'))),
  h('ol', { class: 'guide' },
    ['scan.guide_drive', 'scan.guide_turn', 'scan.guide_racks', 'scan.guide_save']
      .map(code => h('li', { key: code }, t(code)))))
