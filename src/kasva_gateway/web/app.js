// Sayfanın iskeleti: giriş, üst çubuk, oynatma çubuğu, pencereler

import { h, render } from './dom.js'
import { cancel, mapView, observeSize, revealPoint } from './map.js'
import { missionPanel } from './panel.js'
import {
  canStart, createSite, deleteMission, link, online, onUpdate, openMission, openSite,
  resume, running, showPage, start, state, stop, toast, update,
} from './store.js'
import { teleopPage } from './teleop.js'
import { button, statusLine } from './widgets.js'

function loginView() {
  return h('form', {
    class: 'login',
    onsubmit: event => {
      event.preventDefault()
      link.login(event.target.elements.pin.value.trim())
    },
  },
    h('h1', null, 'Kasva'),
    h('label', { for: 'pin' }, 'Robotun PIN’i'),
    h('input', { id: 'pin', name: 'pin', inputmode: 'numeric', autocomplete: 'off', required: true, autofocus: true }),
    h('p', { class: 'hint' }, 'PIN, robot açılırken ekrana yazılır.'),
    link.error && h('p', { class: 'bad', role: 'alert' }, link.error),
    h('button', { class: 'button primary large' }, 'Bağlan'))
}

const waitingView = () => h('div', { class: 'login' },
  h('h1', null, 'Kasva'),
  h('p', { role: 'status' }, 'Robota bağlanılıyor…'),
  h('p', { class: 'hint' }, 'Uzun sürerse robotun açık olduğunu ve bu cihazın aynı ağda bulunduğunu denetleyin.'))

const pageButton = (page, label) => button(label, () => showPage(page), {
  key: page, 'aria-pressed': String(state.page === page),
})

function header() {
  const { status } = state
  const [kind, text] = !online() ? ['bad', 'Bağlantı yok']
    : !status.connected ? ['warn', 'Robot hazır değil'] : ['good', 'Bağlı']
  return h('header', null,
    h('select', {
      'aria-label': 'Depo', value: state.site?.site ?? '', disabled: !online() || !state.sites.length,
      onchange: event => openSite(event.target.value),
    },
      !state.site && h('option', { key: '?', value: '' }, state.sites.length ? 'Depo seçin' : 'Depo yok'),
      state.sites.map(name => h('option', { key: name, value: name }, name))),
    button('Yeni depo', () => { state.dialog = 'site'; update() }, { disabled: !online() }),
    h('div', { class: 'pages', role: 'group', 'aria-label': 'Sayfa' },
      pageButton('missions', 'Görevler'), pageButton('drive', 'Teleoperasyon')),
    h('div', { class: 'grow' }),
    status.connected && state.page === 'missions' && h('span', { class: 'load-text' }, status.loaded ? 'Robot yüklü' : 'Robot boş'),
    h('span', { class: `connection ${kind}`, role: 'status' }, text))
}

function playBar() {
  const { status } = state
  const mission = openMission()
  const paused = status.resume_step >= 0
  return h('footer', { class: 'play' },
    statusLine(),
    // Çalışırken durdur düğmesi her zaman ekrandadır
    h('div', { class: 'row' }, running()
      ? button('Durdur', stop, { key: 'stop', kind: 'danger large', disabled: !online() })
      : [
          button(mission ? `Başlat: ${mission.name}` : 'Başlat', () => start(mission.name), {
            key: 'start', kind: paused ? 'large' : 'primary large',
            disabled: !canStart() || !mission?.ready,
          }),
          paused && button(`Devam et: ${status.resume_step + 1}. adım`, resume, {
            key: 'resume', kind: 'primary large', disabled: !canStart(),
            title: `Yarıda kalan görev: ${status.mission}`,
          }),
        ]))
}

// Dar ekranda alttaki sekmeler; teleoperasyon ayrı bir sayfadır
const shownTab = () => state.page === 'drive' ? 'drive' : state.tab
const tab = (name, label) => h('button', {
  type: 'button', role: 'tab', 'aria-selected': String(shownTab() === name),
  onclick: () => {
    if (name !== 'drive')
      state.tab = name
    showPage(name === 'drive' ? 'drive' : 'missions')
    update()
  },
}, label)
const tabs = () => h('nav', { role: 'tablist' },
  tab('map', 'Harita'), tab('missions', 'Görevler'), tab('drive', 'Teleoperasyon'))

function closeDialog() {
  state.dialog = ''
  update()
}

function deleteDialog() {
  const { mission } = state
  return h('dialog', { key: 'delete', onclose: closeDialog },
    h('p', null, `“${mission}” görevi silinsin mi? Bu geri alınamaz.`),
    h('div', { class: 'row end' },
      button('Vazgeç', closeDialog),
      button('Görevi sil', () => { deleteMission(mission); closeDialog() }, { kind: 'danger' })),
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
          toast('Haritanın iki dosyasını birlikte seçin: .yaml ve görüntüsü')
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
          toast(error.message)
        }
        sending = false
        update()
      },
    },
      h('h2', null, 'Yeni depo'),
      h('label', { for: 'site-name' }, 'Deponun adı'),
      h('input', { id: 'site-name', name: 'name', required: true, maxlength: 60, autocomplete: 'off' }),
      h('label', { for: 'site-files' }, 'Harita dosyaları'),
      h('input', { id: 'site-files', name: 'files', type: 'file', multiple: true, required: true }),
      h('p', { class: 'hint' }, 'map_saver’ın yazdığı .yaml ve .pgm dosyalarını birlikte seçin. '
        + 'Harita robota kopyalanır.'),
      h('div', { class: 'row end' },
        button('Vazgeç', closeDialog),
        h('button', { class: 'button primary', disabled: sending }, sending ? 'Gönderiliyor…' : 'Depoyu oluştur'))),
    toastView())
}

// Açık pencere her şeyin üstündedir; uyarı onun içinde çizilmezse görünmez
const toastView = () => state.toast
  && h('div', { key: 'toast', class: 'toast', role: 'alert', onclick: () => toast('') }, state.toast)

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
