// Görev listesi ve açık görevin adımları

import { h } from './dom.js'
import { t, translate } from './i18n.js'
import { icon } from './icons.js'
import {
  canStart, changeMission, copyMission, createMission, locked, online, openMission, problem,
  renameMission, start, state, toast, update,
} from './store.js'
import { ACTION_ICONS, ACTIONS, button, decimal, field, parse } from './widgets.js'

function stepCount({ steps, loop }) {
  const count = steps.length === 1 ? t('1 adım') : t('{count} adım', { count: steps.length })
  return loop ? t('{steps}, döngüde', { steps: count }) : count
}

function missionRow(mission) {
  const open = mission.name === state.mission, issue = problem(mission)
  return h('li', { key: mission.name, class: open ? 'mission open' : 'mission' },
    h('button', {
      type: 'button', class: 'name', 'aria-current': open ? 'true' : null,
      onclick: () => { state.mission = mission.name; update() },
    },
      h('b', null, mission.name),
      h('small', { class: issue ? 'bad' : '' },
        translate(issue) || stepCount(mission))),
    button('', () => start(mission.name), {
      icon: 'play_arrow', disabled: !canStart() || !mission.ready, title: t('Bu görevi başlat'),
      'aria-label': t('{mission} görevini başlat', { mission: mission.name }),
    }))
}

function stepRow(step, index, steps) {
  const frozen = locked() || !online()
  const current = locked() && state.status.step === index
  const change = action => changeMission(mission => action(mission.steps))
  const move = offset => change(list => list.splice(index + offset, 0, ...list.splice(index, 1)))
  const names = state.site.points.map(p => p.name)
  const known = names.includes(step.point)
  return h('li', { class: current ? 'step current' : 'step', 'aria-current': current ? 'step' : null },
    h('div', { class: 'row' },
      h('span', { class: 'number' }, index + 1),
      h('b', { class: `action ${step.action}` },
        ACTION_ICONS[step.action] && icon(ACTION_ICONS[step.action]), t(ACTIONS[step.action] ?? step.action)),
      step.action === 'wait'
        ? h('label', { class: 'grow' },
            field(t('Süre, saniye'), decimal(step.seconds), typed => {
              const seconds = parse(typed)
              if (Number.isFinite(seconds))
                change(list => { list[index].seconds = seconds })
              else
                toast('Sayı yazın')
            }, { key: 'seconds', class: 'seconds', inputmode: 'decimal', disabled: frozen }),
            t('saniye'))
        : h('select', {
            class: known ? 'grow' : 'grow bad', value: step.point, disabled: frozen,
            'aria-label': t('{step}. adımın noktası', { step: index + 1 }),
            onchange: event => {
              const point = event.target.value
              change(list => { list[index].point = point })
            },
          },
            !known && h('option', { key: '?', value: step.point, disabled: true }, step.point || t('Nokta seçin')),
            names.map(name => h('option', { key: name, value: name }, name))),
      button('', () => move(-1), {
        kind: 'flat', icon: 'arrow_upward', disabled: frozen || index === 0, 'aria-label': t('Yukarı taşı'),
      }),
      button('', () => move(1), {
        kind: 'flat', icon: 'arrow_downward', disabled: frozen || index === steps.length - 1,
        'aria-label': t('Aşağı taşı'),
      }),
      button('', () => change(list => list.splice(index, 1)), {
        kind: 'flat', icon: 'close', disabled: frozen, 'aria-label': t('Adımı sil'),
      })),
    step.issue && h('p', { class: step.blocking ? 'issue bad' : 'issue warn' }, translate(step.issue)))
}

function addStep(action) {
  const point = action === 'wait' ? '' : state.point
  changeMission(mission => mission.steps.push(
    { action, point, seconds: action === 'wait' ? 5 : 0, issue: '', blocking: false }))
  // Eklenen adım görünsün
  setTimeout(() => document.querySelector('.steps')?.lastElementChild?.scrollIntoView({ block: 'nearest' }), 60)
}

function missionEditor(mission) {
  const frozen = locked() || !online()
  return h('section', { key: mission.name, class: 'editor', 'aria-label': t('Açık görev') },
    h('div', { class: 'row' },
      field(t('Görevin adı'), mission.name, name => renameMission(mission.name, name),
            { class: 'grow title', maxlength: 60, disabled: frozen }),
      button(t('Kopyala'), () => copyMission(mission.name), { icon: 'content_copy', disabled: !online() }),
      button(t('Sil'), () => { state.dialog = 'delete'; update() }, { icon: 'delete', disabled: frozen })),
    mission.steps.length
      ? h('ol', { class: 'steps' }, mission.steps.map(stepRow))
      : h('p', { class: 'hint' }, 
          t('Aşağıdan adım ekleyin. “Yük al” ve “Yük bırak” noktaya kendisi gider; önlerine “Git” koymak gerekmez.')),
    h('div', { class: 'row add' },
      Object.entries(ACTIONS).map(([action, label]) =>
        button(`+ ${t(label)}`, () => addStep(action), {
          key: action, icon: ACTION_ICONS[action], disabled: frozen,
        }))),
    state.point && h('p', { class: 'hint' }, t('Yeni adımlar seçili noktayı kullanır: {point}', { point: state.point })),
    h('label', { class: 'check' },
      h('input', {
        type: 'checkbox', checked: mission.loop, disabled: frozen,
        onchange: event => {
          const loop = event.target.checked
          changeMission(open => { open.loop = loop })
        },
      }),
      t('Bitince baştan başla')))
}

export function missionPanel() {
  const missions = state.site?.missions ?? []
  const mission = openMission()
  return h('aside', { class: 'panel' },
    h('div', { class: 'row heading' },
      h('h2', null, t('Görevler')),
      button(t('Yeni görev'), createMission, { icon: 'add', disabled: !online() || !state.site })),
    h('ul', { class: 'missions' }, missions.map(missionRow)),
    state.site && !missions.length
      && h('p', { class: 'hint' }, t('Bu depoda görev yok. “Yeni görev” ile başlayın.')),
    mission && missionEditor(mission))
}
