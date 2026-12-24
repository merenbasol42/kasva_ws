// Görev listesi ve açık görevin adımları

import { h } from './dom.js'
import {
  canStart, changeMission, copyMission, createMission, locked, online, openMission, problem,
  renameMission, start, state, toast, update,
} from './store.js'
import { ACTIONS, button, decimal, field, parse } from './widgets.js'

function missionRow(mission) {
  const open = mission.name === state.mission, issue = problem(mission)
  return h('li', { key: mission.name, class: open ? 'mission open' : 'mission' },
    h('button', {
      type: 'button', class: 'name', 'aria-current': open ? 'true' : null,
      onclick: () => { state.mission = mission.name; update() },
    },
      h('b', null, mission.name),
      h('small', { class: issue ? 'bad' : '' },
        issue || `${mission.steps.length} adım${mission.loop ? ', döngüde' : ''}`)),
    button('▶', () => start(mission.name), {
      disabled: !canStart() || !mission.ready, title: 'Bu görevi başlat',
      'aria-label': `${mission.name} görevini başlat`,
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
      h('b', { class: `action ${step.action}` }, ACTIONS[step.action] ?? step.action),
      step.action === 'wait'
        ? h('label', { class: 'grow' },
            field('Süre, saniye', decimal(step.seconds), typed => {
              const seconds = parse(typed)
              if (Number.isFinite(seconds))
                change(list => { list[index].seconds = seconds })
              else
                toast('Sayı yazın')
            }, { key: 'seconds', class: 'seconds', inputmode: 'decimal', disabled: frozen }),
            'saniye')
        : h('select', {
            class: known ? 'grow' : 'grow bad', value: step.point, disabled: frozen,
            'aria-label': `${index + 1}. adımın noktası`,
            onchange: event => {
              const point = event.target.value
              change(list => { list[index].point = point })
            },
          },
            !known && h('option', { key: '?', value: step.point, disabled: true }, step.point || 'Nokta seçin'),
            names.map(name => h('option', { key: name, value: name }, name))),
      button('↑', () => move(-1), { kind: 'flat', disabled: frozen || index === 0, 'aria-label': 'Yukarı taşı' }),
      button('↓', () => move(1), { kind: 'flat', disabled: frozen || index === steps.length - 1, 'aria-label': 'Aşağı taşı' }),
      button('✕', () => change(list => list.splice(index, 1)), { kind: 'flat', disabled: frozen, 'aria-label': 'Adımı sil' })),
    step.issue && h('p', { class: step.blocking ? 'issue bad' : 'issue warn' }, step.issue))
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
  return h('section', { key: mission.name, class: 'editor', 'aria-label': 'Açık görev' },
    h('div', { class: 'row' },
      field('Görevin adı', mission.name, name => renameMission(mission.name, name),
            { class: 'grow title', maxlength: 60, disabled: frozen }),
      button('Kopyala', () => copyMission(mission.name), { disabled: !online() }),
      button('Sil', () => { state.dialog = 'delete'; update() }, { disabled: frozen })),
    mission.steps.length
      ? h('ol', { class: 'steps' }, mission.steps.map(stepRow))
      : h('p', { class: 'hint' }, 'Aşağıdan adım ekleyin. “Yük al” ve “Yük bırak” noktaya kendisi '
          + 'gider; önlerine “Git” koymak gerekmez.'),
    h('div', { class: 'row add' },
      Object.entries(ACTIONS).map(([action, label]) =>
        button(`+ ${label}`, () => addStep(action), { key: action, disabled: frozen }))),
    state.point && h('p', { class: 'hint' }, `Yeni adımlar seçili noktayı kullanır: ${state.point}`),
    h('label', { class: 'check' },
      h('input', {
        type: 'checkbox', checked: mission.loop, disabled: frozen,
        onchange: event => {
          const loop = event.target.checked
          changeMission(open => { open.loop = loop })
        },
      }),
      'Bitince baştan başla'))
}

export function missionPanel() {
  const missions = state.site?.missions ?? []
  const mission = openMission()
  return h('aside', { class: 'panel' },
    h('div', { class: 'row heading' },
      h('h2', null, 'Görevler'),
      button('Yeni görev', createMission, { disabled: !online() || !state.site })),
    h('ul', { class: 'missions' }, missions.map(missionRow)),
    state.site && !missions.length
      && h('p', { class: 'hint' }, 'Bu depoda görev yok. “Yeni görev” ile başlayın.'),
    mission && missionEditor(mission))
}
