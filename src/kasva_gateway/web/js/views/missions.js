// Görev listesi ve açık görevin adımları

import { t, translate } from '../core/i18n.js'
import {
  canStart, changeMission, copyMission, createMission, locked, online, openMission, problem,
  renameMission, start, state, toast, update,
} from '../core/store.js'
import { h } from '../ui/dom.js'
import { icon } from '../ui/icons.js'
import { ACTION_ICONS, ACTIONS, button, decimal, field, parse } from '../ui/widgets.js'

function stepCount({ steps, loop }) {
  const count = steps.length === 1 ? t('mission.one_step') : t('mission.steps', { count: steps.length })
  return loop ? t('mission.looping', { steps: count }) : count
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
      icon: 'play_arrow', disabled: !canStart() || !mission.ready, title: t('mission.start'),
      'aria-label': t('mission.start_named', { mission: mission.name }),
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
            field(t('step.duration'), decimal(step.seconds), typed => {
              const seconds = parse(typed)
              if (Number.isFinite(seconds))
                change(list => { list[index].seconds = seconds })
              else
                toast({ code: 'alert.not_a_number' })
            }, { key: 'seconds', class: 'seconds', inputmode: 'decimal', disabled: frozen }),
            t('step.seconds'))
        : h('select', {
            class: known ? 'grow' : 'grow bad', value: step.point, disabled: frozen,
            'aria-label': t('step.point', { step: index + 1 }),
            onchange: event => {
              const point = event.target.value
              change(list => { list[index].point = point })
            },
          },
            !known && h('option', { key: '?', value: step.point, disabled: true }, step.point || t('step.select_point')),
            names.map(name => h('option', { key: name, value: name }, name))),
      button('', () => move(-1), {
        kind: 'flat', icon: 'arrow_upward', disabled: frozen || index === 0, 'aria-label': t('step.move_up'),
      }),
      button('', () => move(1), {
        kind: 'flat', icon: 'arrow_downward', disabled: frozen || index === steps.length - 1,
        'aria-label': t('step.move_down'),
      }),
      button('', () => change(list => list.splice(index, 1)), {
        kind: 'flat', icon: 'close', disabled: frozen, 'aria-label': t('step.delete'),
      })),
    step.issue && h('p', { class: step.blocking ? 'issue bad' : 'issue warn' }, translate(step.issue)))
}

function addStep(action) {
  const point = action === 'wait' ? '' : state.point
  changeMission(mission => mission.steps.push(
    { action, point, seconds: action === 'wait' ? 5 : 0, issue: null, blocking: false }))
  // Eklenen adım görünsün
  setTimeout(() => document.querySelector('.steps')?.lastElementChild?.scrollIntoView({ block: 'nearest' }), 60)
}

function missionEditor(mission) {
  const frozen = locked() || !online()
  return h('section', { key: mission.name, class: 'editor', 'aria-label': t('mission.opened') },
    h('div', { class: 'row' },
      field(t('mission.name'), mission.name, name => renameMission(mission.name, name),
            { class: 'grow title', maxlength: 60, disabled: frozen }),
      button(t('mission.copy'), () => copyMission(mission.name), { icon: 'content_copy', disabled: !online() }),
      button(t('common.delete'), () => { state.dialog = 'delete'; update() }, { icon: 'delete', disabled: frozen })),
    mission.steps.length
      ? h('ol', { class: 'steps' }, mission.steps.map(stepRow))
      : h('p', { class: 'hint' },
          t('mission.add_hint')),
    h('div', { class: 'row add' },
      Object.entries(ACTIONS).map(([action, label]) =>
        button(`+ ${t(label)}`, () => addStep(action), {
          key: action, icon: ACTION_ICONS[action], disabled: frozen,
        }))),
    state.point && h('p', { class: 'hint' }, t('mission.point_hint', { point: state.point })),
    h('label', { class: 'check' },
      h('input', {
        type: 'checkbox', checked: mission.loop, disabled: frozen,
        onchange: event => {
          const loop = event.target.checked
          changeMission(open => { open.loop = loop })
        },
      }),
      t('mission.loop')))
}

export function missionPanel() {
  const missions = state.site?.missions ?? []
  const mission = openMission()
  return h('aside', { class: 'panel' },
    h('div', { class: 'row heading' },
      h('h2', null, t('header.missions')),
      button(t('mission.new'), createMission, { icon: 'add', disabled: !online() || !state.site })),
    h('ul', { class: 'missions' }, missions.map(missionRow)),
    state.site && !missions.length
      && h('p', { class: 'hint' }, t('mission.none')),
    mission && missionEditor(mission))
}
