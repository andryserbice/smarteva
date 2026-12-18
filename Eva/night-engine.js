// One-shot alarms. No timers, speech, storage or UI here. All times are Unix milliseconds.
(() => {
  'use strict';
  const MINUTE = 60000, DAWN = 5 * MINUTE, STEP = 15000;
  const phases = ['idle', 'asking', 'time', 'sleep', 'dawn', 'wake', 'ring', 'morning'];
  const timed = ['sleep', 'dawn', 'wake', 'ring'];
  const timestamp = n => Number.isSafeInteger(n) && Math.abs(n) <= 8640000000000000;

  const numbers = new Map([
    ...('ноль один два три четыре пять шесть семь восемь девять десять одиннадцать ' +
      'двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать')
      .split(' ').map((word, i) => [word, i]),
    ...'двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто'
      .split(' ').map((word, i) => [word, 20 + i * 10]),
    ['нуль', 0], ['одна', 1], ['одну', 1], ['две', 2]
  ]);
  function number(s) {
    if (/^\d{1,4}$/.test(s)) return Number(s);
    if (numbers.has(s)) return numbers.get(s);
    const [a, b, more] = s.split(' ').map(word => numbers.get(word) ?? NaN);
    return more === undefined && (a === 0 || a >= 20) && b >= 1 && b <= 9 ? a + b : NaN;
  }

  function relative(s) {
    if (s === 'полчаса') return 30 * MINUTE;
    if (s === 'полтора часа') return 90 * MINUTE;
    // Units must appear in order, at most once each. Bare «час» means one hour.
    let ms = 0;
    for (const [pattern, unit] of [
      [/^(?:(.+?) )?(?:час|часа|часов)(?: |$)/, 60 * MINUTE],
      [/^(?:(.+?) )?(?:минуту|минуты|минут|мин)(?: |$)/, MINUTE],
      [/^(?:(.+?) )?(?:секунду|секунды|секунд|сек)(?: |$)/, 1000]
    ]) {
      const m = s.match(pattern);
      if (m) {
        ms += (m[1] ? number(m[1]) : 1) * unit;
        s = s.slice(m[0].length);
      }
    }
    return !s && ms > 0 ? ms : NaN;
  }

  function clock(s) {
    const digital = /^(\d{1,2}):(\d{2})$/.exec(s);
    if (digital) return [+digital[1], +digital[2]];
    if (s === 'полночь') return [0, 0];
    if (s === 'полдень') return [12, 0];
    s = s.replace(/^час(?= |$)/, 'один час');
    const units = s.match(/^(.+?) (?:час|часа|часов)(?: (.+))?$/);
    const minutes = value => number(value.replace(/ (?:минуту|минуты|минут)$/, ''));
    if (units) return [number(units[1]), units[2] ? minutes(units[2]) : 0];
    const whole = number(s);
    if (Number.isFinite(whole)) return [whole, 0];
    const parts = s.split(' ');
    for (const count of [2, 1]) {
      const h = number(parts.slice(0, count).join(' '));
      const m = minutes(parts.slice(count).join(' '));
      if (h < 24 && m < 60) return [h, m];
    }
    return [NaN, NaN];
  }

  function alarmTime(command, now) {
    let s = command.replace(/^(?:да |давай )/, '')
      .replace(/^(?:(?:поставь|установи|включи|заведи)(?: будильник)?|будильник|разбуди(?: меня)?) /, '');
    if (s.startsWith('через ')) return now + relative(s.slice(6));
    const day = /^(?:на )?(завтра|сегодня) /.exec(s);
    if (day) s = s.slice(day[0].length);
    s = s.replace(/^(?:к|на|в) /, '');
    const period = / (утра|дня|вечера|ночи)$/.exec(s);
    if (period) s = s.slice(0, period.index);
    let [h, m] = clock(s);
    if (!(h >= 0 && h < 24 && m >= 0 && m < 60)) return NaN;
    if (period) {
      if (h > 12) return NaN;
      if (period[1] === 'вечера' || period[1] === 'дня') {
        if (h === 0) return NaN;
        if (h < 12) h += 12;
      } else if (h === 12) h = 0;
    }
    // Calendar arithmetic keeps local wall-clock time when the UTC offset changes.
    const target = new Date(now);
    if (day?.[1] === 'завтра') target.setDate(target.getDate() + 1);
    target.setHours(h, m, 0, 0);
    if (!day && +target <= now) target.setDate(target.getDate() + 1);
    return +target > now && target.getHours() === h && target.getMinutes() === m ? +target : NaN;
  }

  function utterance(input) {
    if (typeof input !== 'string' || input.length > 256) return {};
    let text = input.toLowerCase().replace(/ё/g, 'е').replace(/\u0301/g, '')
      .replace(/(\d)\.(\d{2})(?!\d)/g, '$1:$2').replace(/(\d)\s*:\s*(\d)/g, '$1:$2')
      .replace(/(?<!\d):/g, ' ')
      .replace(/[,.!?…;«»"—–]/g, ' ').trim().replace(/\s+/g, ' ');
    const frame = /^внимание ева (.+) конец сообщения ева$/.exec(text);
    if (frame) text = frame[1];
    const polite = s => s.replace(/^пожалуйста | пожалуйста$/g, '');
    text = polite(text);
    const addressed = !!frame || /^ева | ева$/.test(text);
    text = polite(text.replace(/^ева | ева$/g, ''));
    return {text, addressed};
  }

  const bedtime = /^(?:спи|поспи|засни|усни|засыпай|иди спать|ложись спать|давай спать|давай поспим|пора спать|спокойной ночи|доброй ночи|сладких снов|я (?:иду|ложусь) спать|(?:включи )?ночной режим)$/;
  const awake = /^(?:(?:да|все|хорошо) )?(?:я )?(?:уже )?(?:проснулся|проснулась|встал|встала|встаю|на ногах)(?: спасибо)?$/;
  const yes = /^(?:да |давай )?(?:да|давай|хорошо|будильник|(?:хочу|нужен)(?: будильник)?|(?:поставь|заведи|включи|установи)(?: будильник)?|разбуди(?: меня)?)$/;
  const no = /^(?:нет |давай )?(?:нет|не надо(?: будильника)?|не нужно|не нужен(?: будильник)?|без(?: будильника)?|не ставь(?: будильник)?|будильник не нужен|не буди(?: меня)?)(?: спасибо)?$/;

  function create({now = Date.now} = {}) {
    let mode = 'idle', alarm = null;
    function state(time, handled = false) {
      let phase = mode, progress = mode === 'morning' ? 1 : 0, level = 0;
      if (alarm !== null) {
        const elapsed = time - alarm;
        if (elapsed >= 0) {
          level = Math.min(4, 1 + Math.floor(elapsed / STEP));
          phase = level === 4 ? 'ring' : 'wake';
          progress = 1;
        } else if (elapsed >= -DAWN) {
          phase = 'dawn';
          const x = 1 + elapsed / DAWN;
          progress = x * x * (3 - 2 * x);
        }
      }
      return {phase, alarm, progress, level, handled};
    }
    function set(time, phase, at = null) {
      mode = phase;
      alarm = at;
      return state(time, true);
    }
    function feed(input) {
      const time = now(), current = state(time);
      const {text, addressed} = utterance(input);
      if (!text) return current;
      if (timed.includes(current.phase)) {
        if (awake.test(text)) return set(time, 'morning');
        // During wake-up only an explicit acknowledgement dismisses the alarm.
        if (!current.level && /^(?:отмена|отмени ночной режим|выйди из ночного режима)$/.test(text))
          return set(time, 'idle');
        if (!current.level && /^(?:отмени|отключи|выключи) будильник$/.test(text))
          return set(time, 'sleep');
        return current;
      }
      if (addressed && bedtime.test(text)) return set(time, 'asking');
      if (mode !== 'asking' && mode !== 'time') return current;
      if (/^(?:отмена|отмени|передумал|передумала|отмени ночной режим)$/.test(text))
        return set(time, 'idle');
      if (no.test(text)) return set(time, 'sleep');
      if (yes.test(text)) return set(time, 'time');
      const at = alarmTime(text, time);
      return timestamp(at) ? set(time, 'sleep', at) : current;
    }
    function snapshot() {
      return {version: 1, phase: state(now()).phase, alarm};
    }
    function restore(saved) {
      const time = now();
      if (!saved || saved.version !== 1 || !phases.includes(saved.phase)) return state(time);
      if (saved.alarm === null && !['dawn', 'wake', 'ring'].includes(saved.phase))
        return set(time, saved.phase);
      if (timed.includes(saved.phase) && timestamp(saved.alarm))
        return set(time, 'sleep', saved.alarm);
      return state(time);
    }
    return Object.freeze({
      begin: () => set(now(), 'asking'),
      setAlarm: at => timestamp(at) ? set(now(), 'sleep', at) : state(now()),
      sleep: () => set(now(), 'sleep'),
      cancel: () => set(now(), 'idle'),
      awake: () => set(now(), 'morning'),
      feed, tick: () => state(now()), snapshot, restore
    });
  }

  window.EvaNightEngine = Object.freeze({create,relative,utterance});
})();
