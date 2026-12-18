// node night-check.cjs — deterministic clock, no real microphone, alarm or waiting.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const box = {window: {}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'night-engine.js'), 'utf8'), box);
const make = () => box.window.EvaNightEngine.create({now: () => time});
const base = +new Date(2026, 11, 31, 22, 56, 13, 250);
const next = (h, m) => +new Date(2027, 0, 1, h, m);
let time = base, checks = 0;
const e = make();
function expect(result, phase, alarm = null, level = 0, handled = true) {
  ++checks;
  assert.equal(result.phase, phase);
  assert.equal(result.alarm, alarm);
  assert.equal(result.level, level);
  assert.equal(result.handled, handled);
  assert.ok(result.progress >= 0 && result.progress <= 1);
  if (phase !== 'dawn') assert.equal(result.progress, level || phase === 'morning' ? 1 : 0);
  return result;
}
const ignored = (text, phase, alarm = null, level = 0) => {
  const before = e.snapshot();
  expect(e.feed(text), phase, alarm, level, false);
  assert.deepEqual(e.snapshot(), before);
};
const save = () => JSON.parse(JSON.stringify(e.snapshot()));

expect(e.tick(), 'idle', null, 0, false);
for (const input of [
  null, {}, 123, '', 'Ева', 'спи', 'Да', 'на семь', 'Внимание, Ева, спи',
  'Ева, не спи!', 'Вчера я сказал Ева спи', 'Ева спи а я пойду', 'Евангелина, спи',
  'Ева, спи. Конец сообщения, Ева', 'Внимание, Ева. Спи. Конец сообщения, Ева. Как погода?'
]) ignored(input, 'idle');
for (const input of [
  'Ева, спи', 'ЕВА! ПОСПИ!', 'Ева, пожалуйста, засыпай.', 'Спокойной ночи, Ева!',
  'Ева, спокойной ночи', 'Внимание, Ева… Спи. Конец сообщения, Ева.',
  'Внимание, Ева, иди спать, конец сообщения Ева', 'Ева, пора спать', 'Ева, ложись спать!',
  'Внимание, Ева: давай поспим! Конец сообщения, Ева'
]) {
  expect(e.feed(input), 'asking');
  expect(e.feed('Отмена, Ева'), 'idle');
}
for (const input of ['нет', 'без', 'без будильника', 'нет, спасибо', 'Ева, не ставь будильник']) {
  expect(e.begin(), 'asking');
  expect(e.feed(input), 'sleep');
  expect(make().restore(save()), 'sleep');
  expect(e.cancel(), 'idle');
}
expect(e.begin(), 'asking');
expect(make().restore(save()), 'asking');
expect(e.feed('Да, поставь будильник'), 'time');
expect(make().restore(save()), 'time');
for (const input of [
  'нет времени', '07:60', '24:00', 'семь шестьдесят', 'через -10 минут', 'через 0 минут',
  'через 30', 'на семь тридцать не ставь', 'так вот я говорил про 7:30', 'сегодня в 07:30',
  '25', 'ровно', 'да я хотел бы узнать погоду', '7:30 и выключи свет'
]) ignored(input, 'time');
expect(e.feed('передумал'), 'idle');

let askTime = false;
for (const [command, epoch] of [
  ['07:30', next(7, 30)], ['в 7:30 утра', next(7, 30)], ['7 30', next(7, 30)],
  ['на семь тридцать', next(7, 30)], ['Ева, да, на семь часов тридцать минут', next(7, 30)],
  ['Внимание Ева, поставь будильник на семь утра. Конец сообщения Ева', next(7, 0)],
  ['на семь ноль пять', next(7, 5)], ['на 7 вечера', next(19, 0)],
  ['в двадцать один тридцать две', next(21, 32)], ['на полночь', next(0, 0)],
  ['разбуди меня завтра в 23:30', next(23, 30)], ['сегодня в 23:30', +new Date(2026, 11, 31, 23, 30)],
  ['через 10 минут', time + 600000], ['через десять минут', time + 600000],
  ['через час', time + 3600000], ['через полчаса', time + 1800000],
  ['через полтора часа', time + 5400000], ['через два часа пятнадцать минут', time + 8100000]
]) {
  e.begin();
  if (askTime) expect(e.feed('да'), 'time');
  askTime = !askTime;
  expect(e.feed(command), 'sleep', epoch);
  expect(make().restore(save()), 'sleep', epoch);
  expect(e.cancel(), 'idle');
}
expect(e.sleep(), 'sleep');
expect(e.feed('Ева, я проснулась'), 'morning');
expect(make().restore(save()), 'morning');
expect(e.feed('Ева, спи'), 'asking');
expect(e.feed('через 10 секунд'), 'dawn', time + 10000);
expect(e.feed('отмени будильник'), 'sleep');

const alarm = time + 600000;
expect(e.setAlarm(alarm), 'sleep', alarm);
const sleeping = save();
for (const invalid of [NaN, Infinity, 123.1, null, '', new Date(), 9e15]) {
  expect(e.setAlarm(invalid), 'sleep', alarm, 0, false);
}
for (const invalid of [
  null, undefined, {}, new Date(), {version: 2, phase: 'idle', alarm: null},
  {version: 1, phase: 'dawn', alarm: null}, {version: 1, phase: 'idle', alarm: 5},
  {version: 1, phase: 'sleep', alarm: '123'}, {version: 1, phase: 'other', alarm: null}
]) expect(e.restore(invalid), 'sleep', alarm, 0, false);
time = alarm - 300001;
expect(e.tick(), 'sleep', alarm, 0, false);
let previous = -1;
for (let seconds = 300; seconds > 0; --seconds) {
  time = alarm - seconds * 1000;
  const result = expect(e.tick(), 'dawn', alarm, 0, false);
  assert.ok(result.progress > previous);
  if (seconds === 300) assert.equal(result.progress, 0);
  if (seconds === 150) assert.equal(result.progress, .5);
  previous = result.progress;
}
const dawning = save();
for (const [delta, level] of [[0, 1], [14999, 1], [15000, 2], [29999, 2],
  [30000, 3], [44999, 3], [45000, 4], [86400000 * 3, 4]]) {
  time = alarm + delta;
  const phase = level === 4 ? 'ring' : 'wake';
  expect(e.tick(), phase, alarm, level, false);
  for (const saved of [sleeping, dawning, save()]) expect(make().restore(saved), phase, alarm, level);
  for (const input of [
    'я НЕ проснулся', 'я ещё не встал', 'я не проснулась', 'если я проснулся, то что?',
    'он встал', 'вчера я проснулся', 'я проснулся слишком рано', 'Ева не говори я проснулся',
    'да', 'отмена', 'выключи будильник', 'Ева, спи'
  ]) ignored(input, phase, alarm, level);
}
for (const input of [
  'я проснулся', 'я проснулась', 'я встал', 'я встала', 'я уже встаю',
  'Ева, я уже проснулся!', 'Внимание, Ева. Я встала. Конец сообщения, Ева.'
]) {
  expect(e.setAlarm(alarm), 'ring', alarm, 4);
  expect(e.feed(input), 'morning');
  expect(e.tick(), 'morning', null, 0, false);
}
expect(e.restore(sleeping), 'ring', alarm, 4);
expect(e.awake(), 'morning');
expect(e.cancel(), 'idle');
expect(make().restore(save()), 'idle');
time = 0;
expect(e.setAlarm(0), 'wake', 0, 1);
console.log('OK:', checks, 'night engine state checks');
