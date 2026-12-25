// Sayfanın iskeleti: giriş, üst çubuk, oynatma çubuğu, pencereler

import { h, render } from './dom.js'
import { t, translate } from './i18n.js'
import { icon } from './icons.js'
import { cancel, mapView, observeSize, revealPoint } from './map.js'
import { missionPanel } from './panel.js'
import {
  canStart, createSite, deleteMission, link, online, onUpdate, openMission, openSite,
  resume, running, showPage, start, state, stop, toast, update,
} from './store.js'
import { teleopPage } from './teleop.js'
import { button, preferences, statusLine } from './widgets.js'

function loginView() {
  return h('form', {
    class: 'login',
    onsubmit: event => {
      event.preventDefault()
      link.login(event.target.elements.pin.value.trim())
    },
  },
    preferences(),
    h('h1', null, 'Kasva'),
    h('label', { for: 'pin' }, t('login.pin')),
    h('input', { id: 'pin', name: 'pin', inputmode: 'numeric', autocomplete: 'off', required: true, autofocus: true }),
    h('p', { class: 'hint' }, t('login.pin_hint')),
    link.error && h('p', { class: 'bad', role: 'alert' }, translate(link.error)),
    h('button', { class: 'button primary large' }, icon('login'), h('span', null, t('login.connect'))))
}

const waitingView = () => h('div', { class: 'login' },
  preferences(),
  h('h1', null, 'Kasva'),
  h('p', { role: 'status' }, t('login.connecting')),
  h('p', { class: 'hint' }, t('login.connecting_hint')))

const pageButton = (page, label, symbol) => button(label, () => showPage(page), {
  key: page, icon: symbol, 'aria-pressed': String(state.page === page),
})

function header() {
  const { status } = state
  const [kind, text] = !online() ? ['bad', t('header.offline')]
    : !status.connected ? ['warn', t('header.robot_not_ready')] : ['good', t('header.connected')]
  return h('header', null,
    h('select', {
      'aria-label': t('site.site'), value: state.site?.site ?? '', disabled: !online() || !state.sites.length,
      onchange: event => openSite(event.target.value),
    },
      !state.site && h('option', { key: '?', value: '' }, state.sites.length ? t('site.select') : t('site.none')),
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

function playBar() {
  const { status } = state
  const mission = openMission()
  const paused = status.resume_step >= 0
  return h('footer', { class: 'play' },
    statusLine(),
    // Çalışırken durdur düğmesi her zaman ekrandadır
    h('div', { class: 'row' }, running()
      ? button(t('play.stop'), stop, { key: 'stop', icon: 'stop', kind: 'danger large', disabled: !online() })
      : [
          button(mission ? t('play.start_mission', { mission: mission.name }) : t('play.start'), () => start(mission.name), {
            key: 'start', icon: 'play_arrow', kind: paused ? 'large' : 'primary large',
            disabled: !canStart() || !mission?.ready,
          }),
          paused && button(t('play.resume', { step: status.resume_step + 1 }), resume, {
            key: 'resume', icon: 'play_arrow', kind: 'primary large whole', disabled: !canStart(),
            title: t('play.unfinished', { mission: status.mission }),
          }),
        ]))
}

// Dar ekranda alttaki sekmeler; teleoperasyon ayrı bir sayfadır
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
const tabs = () => h('nav', { role: 'tablist' },
  tab('map', t('header.map'), 'map'), tab('missions', t('header.missions'), 'checklist'),
  tab('drive', t('header.teleop'), 'sports_esports'))

function closeDialog() {
  state.dialog = ''
  update()
}

function deleteDialog() {
  const { mission } = state
  return h('dialog', { key: 'delete', onclose: closeDialog },
    h('p', null, t('mission.confirm_delete', { mission })),
    h('div', { class: 'row end' },
      button(t('common.cancel'), closeDialog),
      button(t('mission.delete'), () => { deleteMission(mission); closeDialog() }, { icon: 'delete', kind: 'danger' })),
    toastView())
}

let sending = false
function siteDialog() {
  return h('dialog', { key: 'site', onclose: closeDialog },
    h('form', {
      onsubmit: async event => {
        event.preventDefault()
        const form = event.target
        const data = new FormData()
        data.set('name', form.elements.name.value)
        const files = [...form.elements.files.files]
        const map = files.find(file => /\.ya?ml$/i.test(file.name))
        const image = files.find(file => file !== map)
        if (files.length !== 2 || !map) {
          toast({ code: 'alert.two_map_files' })
          return
        }
        data.set('map', map)
        data.set('image', image)
        sending = true
        update()
        try {
          await createSite(data)
          closeDialog()
        } catch (error) {
          toast(error.notice)
        }
        sending = false
        update()
      },
    },
      h('h2', null, t('site.new')),
      h('label', { for: 'site-name' }, t('site.name')),
      h('input', { id: 'site-name', name: 'name', required: true, maxlength: 60, autocomplete: 'off' }),
      h('label', { for: 'site-files' }, t('site.files')),
      h('input', { id: 'site-files', name: 'files', type: 'file', multiple: true, required: true }),
      h('p', { class: 'hint' }, 
        t('site.files_hint')),
      h('div', { class: 'row end' },
        button(t('common.cancel'), closeDialog),
        h('button', { class: 'button primary', disabled: sending }, sending ? t('site.sending') : t('site.create')))),
    toastView())
}

// Açık pencere her şeyin üstündedir; uyarı onun içinde çizilmezse görünmez
const toastView = () => state.toast
  && h('div', { key: 'toast', class: 'toast', role: 'alert', onclick: () => toast(null) }, translate(state.toast))

function page() {
  if (link.state === 'login')
    return [loginView()]
  if (!state.status)
    return [waitingView()]
  return [
    // key: sayfa değişince her şey baştan çizilir, haritalar birbirinin öğelerini kullanmaz
    state.page === 'drive'
      ? h('div', { key: 'drive', class: 'app drive' }, header(), teleopPage(), tabs())
      : h('div', { key: 'missions', class: `app show-${state.tab}` },
          header(), mapView(), missionPanel(), playBar(), tabs()),
    state.dialog === 'delete' && deleteDialog(),
    state.dialog === 'site' && siteDialog(),
    !state.dialog && toastView(),
  ].filter(Boolean)
}

onUpdate(() => {
  document.title = state.site ? `${state.site.site} - Kasva` : 'Kasva'
  render(document.getElementById('app'), page())
  document.querySelector('dialog:not([open])')?.showModal()
  observeSize()
  revealPoint()
})
// Kutudan çıkılınca, yazılırken gelmiş değişiklik görünsün
document.addEventListener('focusout', update)
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !state.dialog)
    cancel()
})
update()
