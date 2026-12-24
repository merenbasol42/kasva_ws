// Ortak parçalar

import { h } from './dom.js'
import { here, online, state } from './store.js'

export const ACTIONS = { pick: 'Yük al', drop: 'Yük bırak', go: 'Git', wait: 'Bekle' }

export const button = (label, onclick, { kind = '', ...props } = {}) =>
  h('button', { type: 'button', class: `button ${kind}`, onclick, ...props }, label)

function statusText() {
  const { status } = state
  if (!online())
    return 'Bağlantı koptu, yeniden bağlanılıyor. Çalışan görev robotta sürer.'
  if (!status.connected)
    return state.page === 'drive' ? 'Robot hazır değil.'
      : 'Robot hazır değil. Görevleri yine de düzenleyebilirsiniz.'
  if (!here() && state.page !== 'drive')
    return `Robot “${status.site}” deposunda. Oynatmak için o depoyu açın.`
  return status.message
}

export function statusLine() {
  const { status } = state
  // Boştaki ileti elle yapılan işi anlatır, son görevi değil
  const details = status.connected && status.mission && status.state !== 'idle' && [
    status.mission,
    status.step >= 0 && `${status.step + 1}. adım`,
    status.round > 1 && `${status.round}. tur`,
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

// Türkçe klavyede ondalık virgülle yazılır. Sayı değilse NaN
export function parse(text) {
  const clean = text.trim().replace(',', '.')
  return clean === '' ? NaN : Number(clean)
}
export const decimal = value => String(value).replace('.', ',')
