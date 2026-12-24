// Ortak parçalar

import { h } from './dom.js'
import { language, LANGUAGES, setLanguage, t, translate } from './i18n.js'
import { icon } from './icons.js'
import { here, online, state, update } from './store.js'
import { dark, toggleTheme } from './theme.js'

export const ACTIONS = { pick: 'Yük al', drop: 'Yük bırak', go: 'Git', wait: 'Bekle' }
export const ACTION_ICONS = { pick: 'upload', drop: 'download', go: 'near_me', wait: 'schedule' }

// Yazısız düğmenin adı aria-label ile verilir, fareyle üstüne gelince de görünür
export const button = (label, onclick, { kind = '', icon: symbol, ...props } = {}) =>
  h('button', {
    type: 'button', class: `button ${kind}`, onclick, title: label ? null : props['aria-label'], ...props,
  }, symbol && icon(symbol), label && h('span', null, label))

// Dil ve açık/koyu mod; giriş ekranında da vardır
export function preferences() {
  const label = dark() ? t('Açık moda geç') : t('Koyu moda geç')
  return h('div', { key: 'preferences', class: 'preferences' },
    h('select', {
      class: 'language', 'aria-label': t('Dil'), title: t('Dil'), value: language(),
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
    return t('Bağlantı koptu, yeniden bağlanılıyor. Çalışan görev robotta sürer.')
  if (!status.connected)
    return state.page === 'drive' ? t('Robot hazır değil.')
      : t('Robot hazır değil. Görevleri yine de düzenleyebilirsiniz.')
  if (!here() && state.page !== 'drive')
    return t('Robot “{site}” deposunda. Oynatmak için o depoyu açın.', { site: status.site })
  return translate(status.message)
}

export function statusLine() {
  const { status } = state
  // Boştaki ileti elle yapılan işi anlatır, son görevi değil
  const details = status.connected && status.mission && status.state !== 'idle' && [
    status.mission,
    status.step >= 0 && t('{step}. adım', { step: status.step + 1 }),
    status.round > 1 && t('{round}. tur', { round: status.round }),
  ].filter(Boolean).join(', ')
  return h('div', { class: 'now', role: 'status' },
    details && h('small', null, details),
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
