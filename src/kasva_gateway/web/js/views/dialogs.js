// Pencereler ve uyarı

import { t, translate } from '../core/i18n.js'
import {
  cancelScan, createSite, deleteMission, saveScan, scanning, startScan, state, toast, update,
} from '../core/store.js'
import { h } from '../ui/dom.js'
import { button } from '../ui/widgets.js'
import { startScanButton } from './scan.js'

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
      !scanning() && h('div', { class: 'choice' },
        h('p', null, t('scan.offer')), startScanButton()),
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

// Robot kabul etmezse pencere açık kalır, nedeni içinde görünür
async function submit(command) {
  sending = true
  update()
  try {
    await command()
    toast(null)
    closeDialog()
  } catch (error) {
    toast(error.notice)
  }
  sending = false
  update()
}

const startScanDialog = () => h('dialog', { key: 'start-scan', class: 'text', onclose: closeDialog },
  h('h2', null, t('scan.start')),
  h('p', null, t('scan.start_text')),
  h('p', null, t('scan.start_racks')),
  h('div', { class: 'row end' },
    button(t('common.cancel'), closeDialog),
    button(t('scan.start_confirm'), () => submit(startScan), { kind: 'primary', disabled: sending })),
  toastView())

const cancelScanDialog = () => h('dialog', { key: 'cancel-scan', class: 'text', onclose: closeDialog },
  h('h2', null, t('scan.cancel')),
  h('p', null, t('scan.cancel_text', { site: state.status.previous_site })),
  h('div', { class: 'row end' },
    button(t('scan.continue'), closeDialog),
    button(t('scan.cancel_confirm'), () => submit(cancelScan), { kind: 'danger', disabled: sending })),
  toastView())

const saveScanDialog = () => h('dialog', { key: 'save-scan', onclose: closeDialog },
  h('form', {
    onsubmit: event => {
      event.preventDefault()
      const name = event.target.elements.name.value
      submit(() => saveScan(name))
    },
  },
    h('h2', null, t('scan.save')),
    h('label', { for: 'scan-name' }, t('site.name')),
    h('input', { id: 'scan-name', name: 'name', required: true, maxlength: 60, autocomplete: 'off' }),
    h('p', { class: 'hint' }, t('scan.save_hint')),
    h('div', { class: 'row end' },
      button(t('common.cancel'), closeDialog),
      h('button', { class: 'button primary', disabled: sending }, t('site.create')))),
  toastView())

// Açık pencere her şeyin üstündedir; uyarı onun içinde çizilmezse görünmez
const toastView = () => state.toast
  && h('div', { key: 'toast', class: 'toast', role: 'alert', onclick: () => toast(null) }, translate(state.toast))

export const dialogs = () => [
  state.dialog === 'delete' && deleteDialog(),
  state.dialog === 'site' && siteDialog(),
  state.dialog === 'start-scan' && startScanDialog(),
  state.dialog === 'cancel-scan' && cancelScanDialog(),
  state.dialog === 'save-scan' && saveScanDialog(),
  !state.dialog && toastView(),
]
