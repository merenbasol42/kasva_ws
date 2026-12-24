// Ortak parçalar

import { h } from './dom.js'

export const ACTIONS = { pick: 'Yük al', drop: 'Yük bırak', go: 'Git', wait: 'Bekle' }

export const button = (label, onclick, { kind = '', ...props } = {}) =>
  h('button', { type: 'button', class: `button ${kind}`, onclick, ...props }, label)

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
