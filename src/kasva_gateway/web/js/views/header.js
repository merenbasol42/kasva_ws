// Üst çubuk ve dar ekranda alttaki sekmeler

import { t } from '../core/i18n.js'
import { online, openSite, scanning, showPage, state, update } from '../core/store.js'
import { h } from '../ui/dom.js'
import { icon } from '../ui/icons.js'
import { button, preferences } from '../ui/widgets.js'

const pageButton = (page, label, symbol) => button(label, () => showPage(page), {
  key: page, icon: symbol, 'aria-pressed': String(state.page === page),
})

export function header() {
  const { status } = state
  const [kind, text] = !online() ? ['bad', t('header.offline')]
    : !status.connected ? ['warn', t('header.robot_not_ready')] : ['good', t('header.connected')]
  return h('header', null,
    h('select', {
      'aria-label': t('site.site'), value: state.site?.site ?? '', disabled: !online() || !state.sites.length,
      onchange: event => openSite(event.target.value),
    },
      scanning() && h('option', { key: 'scan', value: '' }, t('scan.active')),
      !state.site && !scanning() && h('option', { key: '?', value: '' }, state.sites.length ? t('site.select') : t('site.none')),
      state.sites.map(name => h('option', { key: name, value: name }, name))),
    button(t('site.new'), () => { state.dialog = 'site'; update() }, {
      kind: 'new-site', icon: 'add_home_work', disabled: !online(), title: t('site.new'),
    }),
    h('div', { class: 'pages', role: 'group', 'aria-label': t('header.page') },
      pageButton('missions', t('header.missions'), 'checklist'),
      pageButton('drive', t('header.teleop'), 'sports_esports')),
    h('div', { class: 'grow' }),
    status.connected && state.page === 'missions' && h('span', { class: 'load-text' }, status.loaded ? t('common.robot_loaded') : t('common.robot_empty')),
    h('span', { class: `connection ${kind}`, role: 'status' }, text),
    preferences())
}

// Teleoperasyon ayrı bir sayfadır
const shownTab = () => state.page === 'drive' ? 'drive' : state.tab
const tab = (name, label, symbol) => h('button', {
  type: 'button', role: 'tab', 'aria-selected': String(shownTab() === name),
  onclick: () => {
    if (name !== 'drive')
      state.tab = name
    showPage(name === 'drive' ? 'drive' : 'missions')
    update()
  },
}, icon(symbol), h('span', null, label))
export const tabs = () => h('nav', { role: 'tablist' },
  tab('map', t('header.map'), 'map'), tab('missions', t('header.missions'), 'checklist'),
  tab('drive', t('header.teleop'), 'sports_esports'))
