// Arayüzün dili. Kodda metnin kodu yazılır, metinler lang/ klasöründedir.
// Yeni dil: lang/tr.js dosyasını çevirip buradaki iki sözlüğe ekleyin.

import en from '../../lang/en.js'
import tr from '../../lang/tr.js'

export const LANGUAGES = { tr: 'Türkçe', en: 'English' }
const TEXTS = { tr, en }

// Seçilmediyse cihazın dili, o da yoksa İngilizce
const known = code => Object.hasOwn(LANGUAGES, code)
const saved = localStorage.getItem('language') ?? ''
let current = known(saved) ? saved
  : navigator.languages.map(code => code.slice(0, 2).toLowerCase()).find(known) ?? 'en'
document.documentElement.lang = current

export const language = () => current
export function setLanguage(code) {
  current = code
  localStorage.setItem('language', code)
  document.documentElement.lang = code
}

// Kodun metni: t('play.step', { step: 3 }). Metni olmayan kodun kendisi görünür.
export const t = (code, values = {}) =>
  (TEXTS[current][code] ?? tr[code] ?? code).replace(/\{(\w+)\}/g, (whole, name) =>
    name in values ? translate(values[name]) : whole)

// Robotun iletisi: { code, values }. Değerlerden biri de ileti olabilir; adlar ve sayılar
// olduğu gibi kalır. İleti yoksa boştur.
export const translate = message => message?.code ? t(message.code, message.values) : message ?? ''
