// Sayfanın iskeleti: hangi ekranın çizileceği ve her değişiklikte yeniden çizim
//
// views/ ekranda görünen bölümler, ui/ onların ortak parçaları, core/ ekrandan bağımsız
// durum ve bağlantıdır. Alttaki klasör üsttekini kullanmaz: views -> ui -> core.

import { link, onUpdate, scanShown, state, update } from './core/store.js'
import { h, render } from './ui/dom.js'
import { dialogs } from './views/dialogs.js'
import { header, tabs } from './views/header.js'
import { loginView, waitingView } from './views/login.js'
import { cancel } from './views/map/gestures.js'
import { mapView } from './views/map/map.js'
import { revealPoint } from './views/map/point-card.js'
import { observeSize } from './views/map/view.js'
import { missionPanel } from './views/missions.js'
import { playBar } from './views/playbar.js'
import { scanPanel } from './views/scan.js'
import { teleopPage } from './views/teleop.js'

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
          header(), mapView(), scanShown() ? scanPanel() : missionPanel(), playBar(), tabs()),
    ...dialogs(),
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
