// Pencereler ve uyarı

import { t, translate } from '../core/i18n.js'
import { createSite, deleteMission, state, toast, update } from '../core/store.js'
import { h } from '../ui/dom.js'
import { button } from '../ui/widgets.js'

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

export const dialogs = () => [
  state.dialog === 'delete' && deleteDialog(),
  state.dialog === 'site' && siteDialog(),
  !state.dialog && toastView(),
]
