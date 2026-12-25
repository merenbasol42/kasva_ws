// Oynatma çubuğu: robotun durumu, başlat, durdur, devam et

import { t } from '../core/i18n.js'
import {
  canStart, online, openMission, resume, running, scanShown, start, state, stop,
} from '../core/store.js'
import { h } from '../ui/dom.js'
import { button, statusLine } from '../ui/widgets.js'
import { cancelScanButton, exploreButton, saveScanButton } from './scan.js'

export function playBar() {
  const { status } = state
  const mission = openMission()
  const paused = status.resume_step >= 0
  // Sıradaki iş vurgulanır: önce taramak, bitince kaydetmek
  const scanned = status.state === 'succeeded'
  return h('footer', { class: 'play' },
    statusLine(),
    scanShown() && !running() && h('div', { key: 'explore', class: 'row' },
      exploreButton(scanned ? 'large' : 'primary large')),
    // Çalışırken durdur düğmesi her zaman ekrandadır
    h('div', { key: 'play', class: 'row' }, running()
      ? button(t('play.stop'), stop, { key: 'stop', icon: 'stop', kind: 'danger large', disabled: !online() })
      : scanShown() ? [cancelScanButton('large'), saveScanButton(scanned ? 'primary large' : 'large')] : [
          button(mission ? t('play.start_mission', { mission: mission.name }) : t('play.start'), () => start(mission.name), {
            key: 'start', icon: 'play_arrow', kind: paused ? 'large' : 'primary large',
            disabled: !canStart() || !mission?.ready,
          }),
          paused && button(t('play.resume', { step: status.resume_step + 1 }), resume, {
            key: 'resume', icon: 'play_arrow', kind: 'primary large whole', disabled: !canStart(),
            title: t('play.unfinished', { mission: status.mission }),
          }),
        ]))
}
