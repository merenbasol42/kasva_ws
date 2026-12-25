// Açık ve koyu mod. İlk değeri, sayfa beyaz parlamasın diye index.html içindeki betik koyar.
// Kullanıcı seçene kadar cihazın ayarı izlenir.

import { update } from '../core/store.js'

const root = document.documentElement
const system = matchMedia('(prefers-color-scheme: dark)')

export const dark = () => root.dataset.theme === 'dark'

function show(theme) {
  root.dataset.theme = theme
  // Telefonda tarayıcının çubuğu da sayfanın renginde olsun
  document.querySelector('meta[name=theme-color]').content =
    getComputedStyle(root).getPropertyValue('--surface').trim()
  update()
}

export function toggleTheme() {
  const theme = dark() ? 'light' : 'dark'
  localStorage.setItem('theme', theme)
  show(theme)
}

system.addEventListener('change', () => {
  if (!localStorage.getItem('theme'))
    show(system.matches ? 'dark' : 'light')
})
show(root.dataset.theme)
