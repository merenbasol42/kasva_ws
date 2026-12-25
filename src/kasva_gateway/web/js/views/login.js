// Giriş ekranı ve bağlanılırken görünen ekran

import { t, translate } from '../core/i18n.js'
import { link } from '../core/store.js'
import { h } from '../ui/dom.js'
import { icon } from '../ui/icons.js'
import { preferences } from '../ui/widgets.js'

export function loginView() {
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

export const waitingView = () => h('div', { class: 'login' },
  preferences(),
  h('h1', null, 'Kasva'),
  h('p', { role: 'status' }, t('login.connecting')),
  h('p', { class: 'hint' }, t('login.connecting_hint')))
