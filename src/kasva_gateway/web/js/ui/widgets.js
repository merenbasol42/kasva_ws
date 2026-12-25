// Ortak parçalar

import { language, LANGUAGES, setLanguage, t, translate } from '../core/i18n.js'
import { here, online, scanning, state, update } from '../core/store.js'
import { h } from './dom.js'
import { icon } from './icons.js'
import { dark, toggleTheme } from './theme.js'

export const ACTIONS = { pick: 'action.pick', drop: 'action.drop', go: 'action.go', wait: 'action.wait' }
export const ACTION_ICONS = { pick: 'upload', drop: 'download', go: 'near_me', wait: 'schedule' }

// Yazısız düğmenin adı aria-label ile verilir, fareyle üstüne gelince de görünür
export const button = (label, onclick, { kind = '', icon: symbol, ...props } = {}) =>
  h('button', {
    type: 'button', class: `button ${kind}`, onclick, title: label ? null : props['aria-label'], ...props,
  }, symbol && icon(symbol), label && h('span', null, label))

// Dil ve açık/koyu mod; giriş ekranında da vardır
export function preferences() {
  const label = dark() ? t('header.to_light') : t('header.to_dark')
  return h('div', { key: 'preferences', class: 'preferences' },
    h('select', {
      class: 'language', 'aria-label': t('header.language'), title: t('header.language'), value: language(),
      onchange: event => {
        setLanguage(event.target.value)
        event.target.blur()     // klavyeyle sürüş, liste odaktayken çalışmaz
        update()
      },
    }, Object.entries(LANGUAGES).map(([code, name]) =>
      h('option', { key: code, value: code, lang: code }, name))),
    button('', toggleTheme, { icon: dark() ? 'light_mode' : 'dark_mode', 'aria-label': label }))
}

function statusText() {
  const { status } = state
  if (!online())
    return t('play.offline')
  if (!status.connected)
    return state.page === 'drive' ? t('play.not_ready')
      : t('play.not_ready_can_edit')
  if (!here() && state.page !== 'drive')
    return scanning() ? t('play.robot_scanning') : t('play.robot_elsewhere', { site: status.site })
  return translate(status.message)
}

export function statusLine() {
  const { status } = state
  // Boştaki ileti elle yapılan işi anlatır, son görevi değil
  const details = scanning() ? t('scan.active') : status.connected && status.mission && status.state !== 'idle' && [
    status.mission,
    status.step >= 0 && t('play.step', { step: status.step + 1 }),
    status.round > 1 && t('play.round', { round: status.round }),
  ].filter(Boolean).join(', ')
  return h('div', { class: 'now', role: 'status' },
    details && h('small', { class: scanning() ? 'scanning' : null }, details),
    h('b', { class: online() ? status.state : '' }, statusText()))
}

// Yazılan, kutudan çıkınca ya da Enter'a basınca kaydedilir
export const field = (label, value, save, props = {}) =>
  h('input', {
    'aria-label': label, value, autocomplete: 'off', spellcheck: 'false', ...props,
    onchange: event => {
      if (event.target.value !== value)
        save(event.target.value)
    },
    onkeydown: event => {
      if (event.key === 'Enter')
        event.target.blur()
    },
  })

// Ondalık virgülle de noktayla da yazılabilir. Sayı değilse NaN
export function parse(text) {
  const clean = text.trim().replace(',', '.')
  return clean === '' ? NaN : Number(clean)
}
export const decimal = value =>
  language() === 'tr' ? String(value).replace('.', ',') : String(value)
