// Brush app: state, settings panel, loupe orchestration, render-now, queue, SSE.
// Данные и код — русские, текст интерфейса — английский (решение заказчика).
// Модель смотреть: фото на канвасе (viewer.js), поверх — лупа-окно (loupe.js),
// готовый полный рендер — режимы 'ab'/'результат' того же вьювера.

import { Вьювер } from './viewer.js';
import { Лупа } from './loupe.js';

const $ = (ид) => document.getElementById(ид);
const ДЕБАУНС = 700;           // мс: слайдеры не должны забивать превью промежуточными состояниями

// ------------------------------------------------------------- английские подписи UI
const EN = {
  side:      {имя: 'Sheet size', hint: 'Longest edge of the painted sheet, px. Defaults to the photo\'s own size — the input is not shrunk unless you drag it down; time grows with area squared.'},
  seed:      {имя: 'Random seed', hint: 'Same seed paints the same sheet; another seed = a new brush layout.'},
  кисть:     {имя: 'Brush size', hint: 'Right = wider, chunkier strokes and more visible brushwork; left = finer detail.'},
  плотность: {имя: 'Stroke density', hint: 'Right = denser stroke grid and more texture; time grows roughly with the square.'},
  кольцо:    {имя: 'Speckle guard (light surround)', hint: 'The detail and accent stages skip a dark stroke when the 19 px around its path is bright — that is dirt on lit skin, not a line on a dark contour. 0.80 (default) removes about a third of the specks on skin and about half around the far eye while keeping fine dark strands; 0 turns it off (the older, speckled sheet); 0.70 is cleaner but also eats those strands. Costs no speed — there are simply fewer strokes.'},
  полосы:    {имя: 'Bands', hint: 'The sheet is painted in N parallel bands. 1 = single process (slow, seam-free).'},
  ось:       {имя: 'Cut axis', hint: 'x = vertical bands (follows the strokes, 11% faster); y = horizontal.'},
  гало:      {имя: 'Seam overlap (halo)', hint: 'Overlap between neighbouring bands. It does not fine-tune the same picture: every value lays out a different (equally valid) stroke pattern. Too small wipes detail near a seam; too big costs time.'},
  stages:    {имя: 'Stages', hint: '1 underpainting · 2 masses · 3 detail · 4 glazes. Reference looks use 1234.'},
  fast:      {имя: 'Fast mode (no stroke replies)', hint: 'Packs the brush faster; the reference look is only defined with it on.'},
  порядок:   {имя: 'Grid order', hint: 'mixed = checker order (needs the Rust kernels); rows = stroke by stroke.'},
  грунт:     {имя: 'Ground colour R,G,B', hint: 'The canvas colour showing through under the paint.'},
  обзор:     {имя: 'Also write overview.png', hint: 'Does not affect copy.png; costs ~3.5 frames of painting time.'},
  tile:      {имя: 'Preview tile size', hint: 'Now chosen by the loupe: it paints exactly the area under the window.'},
  пул:       {имя: 'Brush pool (workers)', hint: '0 = off (classic single process, the finished look goes through band presets). 8 = fast DRAFT/PREVIEW mode: brush copies pooled over 8 spawn workers, ~150 s at 2800 px, looser brushwork than the final bands. The pool keeps up to ~6.8 GB of workers resident — lower it on small machines.'},
  cores:     {имя: 'Engine threads', hint: 'Threads inside the engine (--cores). 8 beats 1, 14 regresses; the painted sheet does not depend on it.'},
  spawn:     {имя: 'Spawn workers (KIST_SPAWN)', hint: 'Worker processes with shared memory, resident across stages. Requires the driver to guard with if __name__ == "__main__" — paint_copy2.py does.'},
  приближение: {имя: 'Approximate kernels', hint: 'float32 math in the heavy stages. Same look (worst pixel 1/255, invisible in 1:1 crops), ~3% on bands and ~7% on single-sheet drafts; the file is no longer the bit-exact one, so the classic presets keep it off.'},
  поставщик:   {имя: 'Stroke supplier', hint: 'batches = the stroke plan is built in batches instead of stroke by stroke: bit-identical sheet AND stroke journal, ~3% faster on thin pooled styles. per stroke = the original path.'},
};
const ГЛАВНЫЕ = ['кисть', 'плотность'];   // первый экран; гало и остальное — под «Fine tuning»
const ВАРИАНТЫ_EN = {черед: 'mixed', лист: 'rows (line by line)', полосы: 'bands (draft)',
                     x: 'x · vertical', y: 'y · horizontal'};
// варианты, зависящие от параметра (значение «лист» значит «rows» для порядка обхода
// и «per stroke» для поставщика)
const ВАРИАНТЫ_ПО_КЛЮЧУ = {
  поставщик: {лист: 'per stroke', вектор: 'in batches'},
  приближение: {нет: 'exact (bit-identical)', f32: 'float32 (faster, not bit-exact)'},
};

const ПРЕСЕТЫ_EN = {
  b085_p20: {имя: 'Classic oil', note: 'Bold base strokes, full coverage — the house look'},
  b057_p28: {имя: 'Fine brush', note: 'Thin strokes, dense grid — painterly oil'},
  b040_p40: {имя: 'Pastel detail', note: 'Finest strokes, maximum clarity, pastel-like texture'},
  fast_draft_2800: {имя: 'Draft look (one sheet)', note: 'DRAFT / PREVIEW ONLY — same brush as Classic oil, painted in one pass by a pool of 8 spawn workers (~140 s): looser brushwork and no band seams; since 04.12 it is NOT faster than the 10-band finish (137 s), so pick it for the look, not for speed'},
};

let схема = null;
let парам = {};
let пресеты = {};
let пресетИмена = [];
let источник = null;
let вьювер = null;
let лупа = null;
let кадр = null, запросКадра = null, открытьЛупу = false;
let таймерПараметров = null;

let шовПуть = new Map();       // ключ превью-джоба шов-полосы → ждём

// ---------------------------------------------------------------------- утилиты
function экр(с) {
  return String(с ?? '').replace(/[&<>"]/g, (с) =>
    ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[с]));
}
function fmtВремя(с) {
  с = Math.max(0, Math.round(с));
  if (с < 90) return `${с} s`;
  if (с < 5400) return `${(с / 60).toFixed(1)} min`;
  return `${Math.round(с / 60)} min`;
}
// 2800 px — верх калибровки модели: выше она систематически занижает (замер 04.12: на 6000
// предсказано 493/473/562 с, измерено 572/536/604 = +7…+16 %), поэтому там показываем «≥».
function меткаОценки(п) {
  return (parseInt(п.side ?? 1400, 10) > 2800 ? '≥' : '≈') + fmtВремя(оценкаЛиста(п));
}
function оценкаЛиста(п) {
  const пс = Object.values(пресеты);
  if (!пс.length) return 0;
  const б = parseFloat(п.кисть ?? 0.85), плот = parseFloat(п.плотность ?? 2.0);
  const прибл = п.приближение ?? 'нет', поставщик = п.поставщик ?? 'лист';
  const полосный = (parseInt(п.полосы ?? 14, 10) > 1);
  // база — карточка своего режима и (в идеале) своих рычагов: она измерялась с ними
  const карточки = пс.filter(q => (parseInt(q.полосы ?? 1, 10) > 1) === полосный);
  const расстояние = (q) => ((q.кисть - б) ** 2 + ((q.плотность - плот) / 2) ** 2
    + (((q.приближение ?? 'нет') !== прибл || (q.поставщик ?? 'лист') !== поставщик) ? 0.05 : 0));
  let ближ = (карточки.length ? карточки : пс)[0], дмин = Infinity;
  for (const q of (карточки.length ? карточки : пс)) {
    const д = расстояние(q);
    if (д < дмин) { дмин = д; ближ = q; }
  }
  let т = Number(ближ.время_с || 220);
  т *= (parseFloat(п.side) / 2800) ** 2;
  const этапы = [...String(п.stages || '1234')].filter(ч => '1234'.includes(ч)).length / 4;
  т *= Math.max(0.15, этапы) ** 1.15;
  const н = parseInt(п.полосы ?? 14, 10);
  // одинокий процесс без пула медленнее полос; пул+spawn (fast draft) рисит лист-со-слайдерами сам
  т *= н <= 1 ? (parseInt(п.пул ?? 0, 10) > 0 ? 1 : 2.4)
              : Math.min(1.3, Math.max(0.85, 1 + 0.02 * (14 - н)));
  т += Math.max(0, parseInt(п.гало ?? 160, 10) - parseInt(ближ.гало ?? 160, 10))
       * (parseFloat(п.side) / 2800) ** 2;
  // рычаги скорости (те же числа, что схема.оценка_листа), только если база без них
  if (прибл === 'f32' && (ближ.приближение ?? 'нет') !== 'f32')
    т *= полосный ? (Number(ближ.кисть ?? 0.85) >= 0.7 ? 0.92 : 0.96) : 0.93;
  if (поставщик !== 'лист' && (ближ.поставщик ?? 'лист') !== поставщик) т *= 0.97;
  return Math.round(т);
}

function состояние(текст, cls = '') {
  const с = $('состояние'); с.textContent = текст; с.className = cls; с.title = текст;
  document.querySelectorAll('#список-источников .мини').forEach(м =>
    м.classList.toggle('красится', cls === 'ждёт' && м.classList.contains('выбран')));
}

// ---------------------------------------------------------------------- параметры
async function загрузитьПараметры() {
  схема = await (await fetch('/params')).json();
  парам = Object.assign({}, схема.по_умолчанию);
  пресеты = схема.пресеты || {};
  пресетИмена = Object.keys(пресеты);
  построитьСлайдеры(); построитьПресеты();
  const о = схема.окружение || {};
  $('среда').title = `render: ${о.рендер || '?'}\nnumpy ${о.numpy || '?'} · engine ${о.движок_git || '?'}`;
}

function построитьСлайдеры() {
  const главный = $('слайдеры'), тонко = $('слайдеры-тонкие');
  главный.innerHTML = ''; тонко.innerHTML = '';
  for (const гр of схема.группы) for (const п of гр.поля) {
    if (п.ключ === 'tile') continue;         // размер тайла теперь выбирает лупа (S/z)
    (ГЛАВНЫЕ.includes(п.ключ) ? главный : тонко).appendChild(поле(п));
  }
}

function поле(п) {
  const эл = document.createElement('поле');
  const ид = 'п-' + п.ключ;
  const подп = EN[п.ключ] || {имя: п.имя, hint: п.подсказка || ''};
  let ввод = '';
  if (п.тип === 'range' || п.тип === 'int') {
    ввод = `<div class="заголовок"><label for="${ид}">${экр(подп.имя)}</label>
      <span class="значение" id="з-${п.ключ}"></span></div>
      <input id="${ид}" type="range" min="${п.мин}" max="${п.макс}" step="${п.шаг || 1}"
             aria-label="${экр(подп.имя)}">`;
  } else if (п.тип === 'choice') {
    ввод = `<div class="заголовок"><label for="${ид}">${экр(подп.имя)}</label>
      <span class="значение" id="з-${п.ключ}"></span></div><select id="${ид}"
      aria-label="${экр(подп.имя)}">${п.варианты.map(в => `<option value="${в}">${экр((ВАРИАНТЫ_ПО_КЛЮЧУ[п.ключ] || {})[в] || ВАРИАНТЫ_EN[в] || в)}</option>`).join('')}</select>`;
  } else if (п.тип === 'bool') {
    ввод = `<div class="заголовок"><label><input id="${ид}" type="checkbox"> ${экр(подп.имя)}</label></div>`;
  } else if (п.тип === 'этапы') {
    ввод = `<div class="заголовок"><span>${экр(подп.имя)}</span></div><div class="этапы"
      role="group" aria-label="${экр(подп.имя)}">${
      [1, 2, 3, 4].map(н => `<label><input type="checkbox" data-этап="${н}"> ${н}</label>`).join('')}</div>`;
  } else {
    ввод = `<div class="заголовок"><label for="${ид}">${экр(подп.имя)}</label></div>
      <input id="${ид}" size="14" aria-label="${экр(подп.имя)}">`;
  }
  эл.innerHTML = `<div>${ввод}</div><div class="подсказка">${экр(подп.hint)}</div>`;
  const прочесть = () => {
    if (п.тип === 'range') return parseFloat(эл.querySelector('#' + ид).value);
    if (п.тип === 'int') return parseInt(эл.querySelector('#' + ид).value, 10);
    if (п.тип === 'bool') return эл.querySelector('#' + ид).checked;
    if (п.тип === 'этапы') return [...эл.querySelectorAll('[data-этап]')]
      .filter(ч => ч.checked).map(ч => ч.dataset.этап).join('');
    return эл.querySelector('#' + ид).value;
  };
  const написать = (з) => {
    if (п.тип === 'range' || п.тип === 'int') эл.querySelector('#' + ид).value = з;
    else if (п.тип === 'bool') эл.querySelector('#' + ид).checked = !!з;
    else if (п.тип === 'этапы') эл.querySelectorAll('[data-этап]')
      .forEach(ч => ч.checked = String(з).includes(ч.dataset.этап));
    else эл.querySelector('#' + ид).value = з;
    показатьЗначение();
  };
  const показатьЗначение = () => {
    const зн = $('з-' + п.ключ); if (!зн) return;
    if (п.ключ === 'side') зн.textContent = `${парам.side} px · ${меткаОценки(парам)}`;
    else зн.textContent = (ВАРИАНТЫ_ПО_КЛЮЧУ[п.ключ] || {})[парам[п.ключ]] ?? ВАРИАНТЫ_EN[парам[п.ключ]] ?? парам[п.ключ];
  };
  const обновить = () => {
    let з = прочесть();
    if (п.тип === 'этапы' && !з) з = '1';                  // без этапов рисовать нечего
    if (з === парам[п.ключ]) return;                      // change после input ничего не поменял
    парам[п.ключ] = з;
    if (п.ключ === 'side') запросКадра = null;
    показатьЗначенияСоседей();
    вьювер.setПарам(парам);
    лупа?.устарело();
    снятьТаймерПараметров();
    таймерПараметров = setTimeout(() => {
      таймерПараметров = null;
      if (кадрГотов()) лупа.обновить();
      else подготовитьКадр();
    }, ДЕБАУНС);
  };
  эл.addEventListener('input', обновить);
  эл.addEventListener('change', обновить);
  эл.написать = написать; эл.показатьЗначение = показатьЗначение;
  поляUI[п.ключ] = эл;
  return эл;
}
const поляUI = {};

function показатьЗначенияСоседей() {
  for (const эл of Object.values(поляUI)) эл.показатьЗначение();
  обновитьВременаПресетов();
}
function синхронизироватьПоля() {
  for (const [к, эл] of Object.entries(поляUI)) эл.написать(парам[к]);
}

function построитьПресеты() {
  const дом = $('пресеты'); дом.innerHTML = '';
  пресетИмена.forEach((имя, н) => {
    const п = пресеты[имя];
    const англ = ПРЕСЕТЫ_EN[имя] || {имя: имя, note: п.смысл || ''};
    const кн = document.createElement('button');
    кн.id = 'пресет-' + н;
    кн.title = `${имя} · brush ${п.кисть} · density ${п.плотность}` +
      (п.полосы ? ` · ${п.полосы} bands` : '') + (п.гало ? ` · halo ${п.гало} px` : '') +
      (п.пул ? ` · brush pool ${п.пул} × ${п.cores || 1} threads${п.spawn ? ' + spawn' : ''}` : '') +
      (п.память_гб ? ` · up to ${п.память_гб} GB RAM while painting` : '') +
      (п.время_с ? ` · measured ${п.время_с} s at 2800 px` : '');
    кн.innerHTML = `<b>${н + 1} · ${экр(англ.имя)}</b>
      <div class="нотка">${экр(англ.note)}</div>
      <div class="время" id="пресет-время-${н}"></div>`;
    кн.onclick = () => применитьПресет(имя);
    дом.appendChild(кн);
  });
  обновитьВременаПресетов();
}
function обновитьВременаПресетов() {
  пресетИмена.forEach((имя, н) => {
    const эл = $('пресет-время-' + н);
    if (эл) эл.textContent = меткаОценки(Object.assign({}, парам, пресеты[имя]));
  });
}

function применитьПресет(имя) {
  const п = пресеты[имя];
  const КЛЮЧИ = ['кисть', 'плотность', 'полосы', 'ось', 'гало',
                 'порядок', 'пул', 'cores', 'spawn', 'приближение', 'поставщик'];
  for (const к of КЛЮЧИ) if (к in п) парам[к] = п[к];
  // выбор классического пресета гасит черновой режим, если пресет его не задаёт
  const GАСИТЕЛЬНОЕ = {пул: 0, cores: 1, spawn: false, приближение: 'нет', поставщик: 'лист'};
  for (const к in GАСИТЕЛЬНОЕ) if (!(к in п)) парам[к] = GАСИТЕЛЬНОЕ[к];
  синхронизироватьПоля();
  document.querySelectorAll('#пресеты button').forEach((б, н) =>
    б.classList.toggle('выбран', пресетИмена[н] === имя));
  вьювер.setПарам(парам);
  перекраситьЛупу();
}

// ---------------------------------------------------------------------- источники
async function загрузитьСписокИсточников() {
  const список = await (await fetch('/sources')).json();
  const дом = $('список-источников'); дом.innerHTML = '';
  for (const и of список) дом.appendChild(миниатюраЭл(и));
  $('пусто').hidden = !!источник;
  $('виды').hidden = !источник;
  return список;
}

function имяФайла(и) { return (и.путь || '').split(/[\\/]/).pop(); }

function миниатюраЭл(и) {
  const имя = имяФайла(и);
  const об = document.createElement('div');
  об.className = 'мини' + (источник && источник.id === и.id ? ' выбран' : '');
  об.tabIndex = 0;
  об.setAttribute('role', 'option');
  об.setAttribute('aria-selected', об.classList.contains('выбран') ? 'true' : 'false');
  об.setAttribute('aria-label', имя);
  об.innerHTML = `<img src="${и.thumb}" alt="" draggable="false">
    <div class="имя">${экр(имя)}</div>
    <button class="удалить" title="Remove from the list" aria-label="Remove ${экр(имя)}">×</button>`;
  const выбрать = () => выбратьИсточник(и);
  об.addEventListener('click', выбрать);
  об.addEventListener('keydown', (в) => {
    if (в.key === 'Enter' || в.key === ' ') { в.preventDefault(); выбрать(); }
  });
  об.querySelector('.удалить').addEventListener('click', async (в) => {
    в.stopPropagation();
    await fetch('/sources/' + и.id, {method: 'DELETE'});
    if (источник && источник.id === и.id) {
      источник = кадр = запросКадра = null;
      снятьТаймерПараметров();
      скрытьЛупу(); вьювер.очистить(); сброситьРезультат();
      $('картина').textContent = '';
    }
    const список = await загрузитьСписокИсточников();
    if (!источник && список.length) выбратьИсточник(список[0]);
    else состояние('', '');
  });
  return об;
}

async function выбратьИсточник(и) {
  источник = и;
  кадр = запросКадра = null;
  открытьЛупу = true;
  снятьТаймерПараметров();
  лупа.устарело();
  // Лист по умолчанию = СВОЁ разрешение фото: вход не ужимается без спроса. Значение всё
  // равно остаётся слайдером «Sheet size», его можно опустить вручную — но не молча.
  const свой = Math.max(и.w || 0, и.h || 0);
  if (свой) {
    const поле = (схема.группы || []).flatMap((г) => г.поля).find((п) => п.ключ === 'side');
    const мин = поле ? поле.мин : 400, макс = поле ? поле.макс : 6000;
    парам.side = Math.max(мин, Math.min(макс, свой));
    синхронизироватьПоля();
    вьювер.setПарам(парам);
  }
  $('картина').textContent = имяФайла(и);
  $('пусто').hidden = true;
  сброситьРезультат();                       // картина другая — прошлый лист больше не «наш»
  загрузитьСписокИсточников();
  await подготовитьКадр();
}

function кадрГотов() {
  return источник && кадр?.ид === источник.id && кадр.side === парам.side;
}

function снятьТаймерПараметров() {
  clearTimeout(таймерПараметров);
  таймерПараметров = null;
}

function скрытьЛупу() {
  открытьЛупу = false;
  лупа.скрыть();
}

function перекраситьЛупу() {
  снятьТаймерПараметров();
  лупа.устарело();
  if (кадрГотов()) лупа.перекрасить();
  else подготовитьКадр();
}

async function подготовитьКадр() {
  if (!источник || кадрГотов()) return;
  const ид = источник.id, side = парам.side;
  if (запросКадра?.ид === ид && запросКадра.side === side) return;
  const запрос = {ид, side};
  запросКадра = запрос;
  const актуален = () => запросКадра === запрос && источник?.id === ид && парам.side === side;
  состояние('preparing the photo…', 'ждёт');
  try {
    const ответ = await fetch(`/scaled/${ид}?side=${side}`);
    if (!актуален()) return;
    if (!ответ.ok) throw new Error(`scaled: ${ответ.status}`);
    const img = await картинкаИзBlob(ответ);
    if (!актуален()) return;
    вьювер.setЛист(img, img.naturalWidth, img.naturalHeight);
    кадр = запрос;
    состояние('', '');
    if (открытьЛупу) { открытьЛупу = false; лупа.показать(); }
    else if (таймерПараметров === null) лупа.обновить();
  } catch {
    if (актуален()) состояние('could not prepare the photo', '');
  } finally {
    if (запросКадра === запрос) запросКадра = null;
  }
}

async function картинкаИзBlob(ответ) {
  const url = URL.createObjectURL(await ответ.blob());
  const img = new Image();
  try {
    await new Promise((р, ж) => { img.onload = р; img.onerror = ж; img.src = url; });
    return img;
  } finally {
    URL.revokeObjectURL(url);
  }
}

// ---------------------------------------------------------------------- результат «Render now»
let рендерИд = null, рендерИсточник = null, рендерТаймер = null;

function сброситьРезультат() {
  вьювер.setРезультат(null);
  $('карточка').hidden = true;
  синхронизироватьВиды();
}

async function рендерСейчас() {
  if (!источник) { состояние('open a photo first', ''); return; }
  const о = await fetch('/jobs', {method: 'POST', headers: {'content-type': 'application/json'},
    body: JSON.stringify({источник: источник.id, параметры: парам})});
  if (!о.ok) { состояние('could not start the render', ''); return; }
  const дж = await о.json();
  рендерИд = дж.ид; рендерИсточник = источник.id;
  await fetch('/jobs/run', {method: 'POST'});
  обновитьРендер(); обновитьОчередь();
}

async function обновитьРендер() {
  if (!рендерИд) return;
  const джобы = await (await fetch('/jobs')).json();
  const дж = джобы.find(д => д.ид === рендерИд);
  const кн = $('рендер');
  clearTimeout(рендерТаймер);
  if (!дж) { кн.disabled = false; кн.textContent = '⚡ Render now'; рендерИд = null; return; }
  if (дж.статус === 'queued') {
    кн.disabled = true;
    const перед = джобы.filter(д => д.ид !== рендерИд && д.ид < рендерИд
      && ['queued', 'running'].includes(д.статус)).length;
    кн.textContent = перед ? `⚡ queued behind ${перед}…` : '⚡ starting…';
    fetch('/jobs/run', {method: 'POST'});   // активный гонец берёт срез очереди на старте — напомни
    рендерТаймер = setTimeout(обновитьРендер, 2000);
  } else if (дж.статус === 'running') {
    кн.disabled = true;
    const пр = дж.прогресс || {};
    const всего = пр.полос_всего || дж.параметры.полосы || 1;
    const слева = Math.max(0, Math.round((дж.оценка || 0) - (пр.сек || 0)));
    кн.textContent = `⚡ rendering… band ${пр.полос_готово || 0}/${всего} · ≈${fmtВремя(слева)} left`;
    рендерТаймер = setTimeout(обновитьРендер, 3000);   // страховка от тишины в SSE
  } else {
    кн.disabled = false; кн.textContent = '⚡ Render now';
    if (дж.статус === 'done' && рендерИсточник === (источник && источник.id))
      await показатьРезультат(дж);
    else if (дж.статус === 'done') состояние('sheet ready in the queue', 'готово');
    else if (дж.статус === 'failed') состояние('render failed — details in the queue card', '');
    else состояние('render canceled', '');
    рендерИд = null;
  }
}

async function показатьРезультат(дж) {
  const url = `/out/${дж.ид}/copy.png`;
  const img = new Image();
  try {
    await new Promise((р, ж) => { img.onload = р; img.onerror = ж; img.src = url; });
  } catch { состояние('could not load the finished sheet', ''); return; }
  вьювер.setРезультат(img);                  // режим 'ab' включается сам
  синхронизироватьВиды();
  состояние(`sheet ready in ${fmtВремя(дж.длился)} — drag the dashed line to compare`, 'готово');
  const база = (имяФайла({путь: дж.источник || ''}).replace(/\.[^.]+$/, '')) || 'sheet';
  $('карточка').hidden = false;
  $('карточка-мини').src = url;
  $('карточка-имя').textContent = дж.источник || 'sheet';
  $('карточка-детали').textContent =
    `copy.png · md5 ${(дж.md5 || '').slice(0, 12)}… · done in ${fmtВремя(дж.длился)} · job ${дж.ид}`;
  const ск = $('карточка-скачать'), фл = $('карточка-флэт'), пк = $('карточка-папка');
  ск.href = url; ск.download = `${база}_oil.png`;
  фл.href = `/out/${дж.ид}/copy_flat.png`; фл.download = `${база}_flat.png`;
  пк.href = 'file:///' + (дж.каталог || '').replace(/\\/g, '/');
}

function синхронизироватьВиды() {
  const есть = !!вьювер.рез;
  $('вид-ab').disabled = $('вид-рез').disabled = !есть;
  for (const [ид, режим] of [['вид-фото', 'фото'], ['вид-ab', 'ab'], ['вид-рез', 'результат']])
    $(ид).classList.toggle('выбран', вьювер.режим === режим);
}

// ---------------------------------------------------------------------- очередь
function краткоеОписание(п) {
  return `brush ${п.кисть} · density ${п.плотность} · ${п.полосы} bands ${п.ось} · ` +
    `halo ${п.гало} · ${п.side} px · seed ${п.seed} · stages ${п.stages}` +
    (п.пул ? ` · FAST DRAFT: pool ${п.пул} · ${п.cores || 1} threads` +
            `${п.spawn ? ' · spawn' : ''} · ${п.порядок || 'черед'} order` : '');
}

async function обновитьОчередь() {
  const джобы = await (await fetch('/jobs')).json();
  const ждут = джобы.filter(д => д.статус === 'queued');
  const всегоС = ждут.reduce((с, д) => с + (д.оценка || 0), 0);
  $('очередь-шапка').textContent = джобы.length
    ? `Queue · ${ждут.length} waiting · ≈${fmtВремя(всегоС)}` : '';
  $('работать').disabled = !ждут.length;
  $('работать').textContent = ждут.length
    ? `▶ Run queue (≈${fmtВремя(всегоС)})` : '▶ Run queue';
  const дом = $('очередь');
  дом.innerHTML = джобы.map(дж => {
    const пр = дж.прогресс || {};
    const всего = пр.полос_всего || дж.параметры.полосы || 1;
    const сделано = пр.полос_готово || 0;
    const прогресс = дж.статус === 'running' ? `
      <div class="полоса"><i style="width:${Math.round(100 * сделано / всего)}%"></i></div>
      <div class="мелкий">band ${сделано}/${всего} · ${пр.сек || 0} s elapsed · est. ${fmtВремя(дж.оценка)}</div>` : '';
    const мет = дж.метрики || {};
    const результат = дж.статус === 'done' ? `
      <div class="метрики">
        <span title="md5 of copy.png">md5 ${экр((дж.md5 || '').slice(0, 10))}…</span>
        ${мет.ssim !== undefined ? `<span>SSIM ${мет.ssim}</span>` : ''}
        <a href="/out/${дж.ид}/copy.png" target="_blank">copy.png</a>
        <a href="/out/${дж.ид}/copy_flat.png" target="_blank">flat</a>
        ${мет.лист_метрики ? `<a href="/out/${дж.ид}/метрики.txt" target="_blank">metrics</a>` : ''}
      </div>
      <div class="результат">${экр(дж.каталог || '')}</div>` : '';
    const действия = (дж.статус === 'queued' || дж.статус === 'running')
      ? `<button data-отмена="${дж.ид}">cancel</button>` : '';
    return `<div class="карточка">
      <div class="шапка">
        ${дж.миниатюра ? `<img src="${дж.миниатюра}" alt="">` : ''}
        <div class="описание" title="${экр(краткоеОписание(дж.параметры))}">${экр(дж.источник)}</div>
        <div>
          <div class="статус ${дж.статус}">${статусТекст(дж)}</div>
          ${действия}
        </div>
      </div>
      ${прогресс}${результат}
      ${дж.ошибка ? `<div class="результат">${экр(дж.ошибка)}</div>` : ''}
      <div class="команда" title="click to copy" data-команда="${экр(дж.команда)}">${экр(дж.команда)}</div>
    </div>`;
  }).join('');
  дом.querySelectorAll('[data-отмена]').forEach(кн =>
    кн.onclick = () => fetch(`/jobs/${кн.dataset.отмена}/cancel`, {method: 'POST'}));
  дом.querySelectorAll('[data-команда]').forEach(эл =>
    эл.onclick = () => navigator.clipboard.writeText(эл.dataset.команда));
}

function статусТекст(дж) {
  if (дж.статус === 'queued') return `queued · ≈${fmtВремя(дж.оценка)}`;
  if (дж.статус === 'running') return 'painting…';
  if (дж.статус === 'done') return `done in ${fmtВремя(дж.длился)}`;
  return дж.статус;
}

async function вОчередь() {
  if (!источник) { состояние('open a photo first', ''); return; }
  const о = await fetch('/jobs', {method: 'POST', headers: {'content-type': 'application/json'},
    body: JSON.stringify({источник: источник.id, параметры: парам})});
  if (!о.ok) { состояние('could not queue this job', ''); return; }
  const дж = await о.json();
  состояние(`added to queue · ≈${fmtВремя(дж.оценка)}`, 'готово');
  обновитьОчередь();
}

// ---------------------------------------------------------------------- шов-превью
async function шовПревью() {
  if (!источник) { состояние('open a photo first', ''); return; }
  состояние('painting the seam…', 'ждёт');
  const ответ = await fetch('/strip', {method: 'POST', headers: {'content-type': 'application/json'},
    body: JSON.stringify({источник: источник.id, параметры: парам})});
  if ((ответ.headers.get('content-type') || '').includes('image')) {
    показатьШов(URL.createObjectURL(await ответ.blob())); return;
  }
  const ж = await ответ.json();
  шовПуть.set(ж.ключ, true);
  состояние(`painting the seam… ≈${fmtВремя(ж.оценка)}`, 'ждёт');
}

async function поСобытиюШва(с) {
  if (!шовПуть.delete(с.ключ)) return;
  if (!с.ок) { состояние('seam preview failed', ''); return; }
  const ответ = await fetch('/preview?ключ=' + с.ключ);
  if (!ответ.ok) return;
  показатьШов(URL.createObjectURL(await ответ.blob()));
}

function показатьШов(url) { $('шов-картинка').src = url; $('шов-оверлей').hidden = false;
  состояние('seam preview ready', 'готово'); }

// ---------------------------------------------------------------------- перетаскивание и вставка
const ГОДНЫЕ = ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'tif', 'tiff'];
let глубина_броса = 0;

function годный_файл(ф) {
  const расш = (ф.name || '').split('.').pop().toLowerCase();
  return ГОДНЫЕ.includes(расш) || (ф.type || '').startsWith('image/');
}

async function добавить_файлы(файлы) {
  if (!файлы.length) {
    состояние('that is not an image — drop png/jpg/webp files, not text or links', '');
    return;
  }
  const годные = файлы.filter(годный_файл);
  const лишние = файлы.length - годные.length;
  let последний = null, упавшие = 0;
  for (const ф of годные) {
    const тело = new FormData();
    тело.append('файл', ф, ф.name || 'clipboard.png');
    const о = await fetch('/sources', {method: 'POST', body: тело});
    if (о.ok) последний = await о.json();
    else упавшие++;
  }
  await загрузитьСписокИсточников();
  if (последний) выбратьИсточник(последний);
  if (лишние || упавшие)
    состояние(`added ${годные.length - упавшие}, skipped ${лишние + упавшие} (not an image)`, '');
  else if (!последний) состояние('the files could not be read', '');
}

function привязать_бросок() {
  const показать = (в) => { в.preventDefault(); глубина_броса++; $('бросок').hidden = false; };
  window.addEventListener('dragenter', показать);
  window.addEventListener('dragover', (в) => в.preventDefault());
  window.addEventListener('dragleave', (в) => {
    в.preventDefault();
    if (--глубина_броса <= 0) { глубина_броса = 0; $('бросок').hidden = true; }
  });
  window.addEventListener('drop', (в) => {
    в.preventDefault();
    глубина_броса = 0; $('бросок').hidden = true;
    добавить_файлы([...(в.dataTransfer ? в.dataTransfer.files : [])]);
  });
  window.addEventListener('paste', (в) => {
    const файлы = в.clipboardData ? [...в.clipboardData.files] : [];
    if (файлы.length) { в.preventDefault(); добавить_файлы(файлы); }
  });
}

// ---------------------------------------------------------------------- старт
async function главный() {
  вьювер = new Вьювер($('холст'), {
    двинули: () => лупа && лупа.видИзменился(),
    сели: () => лупа && лупа.видИзменился(),
  });
  await загрузитьПараметры();
  синхронизироватьПоля();
  вьювер.setПарам(парам);
  лупа = new Лупа({
    корень: $('лупа'), шапка: $('лупа-шапка'), тело: $('лупа-тело'), холст: $('лупа-холст'),
    размер: $('лупа-размер'), минус: $('лупа-минус'), плюс: $('лупа-плюс'),
    бейдж: $('лупа-бейдж'), бейджТекст: $('лупа-бейдж-текст'), скрыть: $('лупа-скрыть'),
  }, вьювер, {
    источникИд: () => кадрГотов() && таймерПараметров === null ? источник.id : null,
    парам: () => парам,
    наСостояние: состояние,
  });
  $('лупа-скрыть').onclick = скрытьЛупу;
  привязать_бросок();
  const список = await загрузитьСписокИсточников();
  обновитьОчередь();

  $('открыть-путь').onclick = async () => {
    const путь = $('путь').value.trim(); if (!путь) return;
    const о = await fetch('/sources', {method: 'POST', headers: {'content-type': 'application/json'},
      body: JSON.stringify({путь})});
    if (!о.ok) { состояние('could not open that path — no such file on this disk?', ''); return; }
    await загрузитьСписокИсточников(); выбратьИсточник(await о.json());
  };
  $('обзор-файл').onclick = () => $('файл').click();
  $('файл').onchange = (в) => { добавить_файлы([...в.target.files]); в.target.value = ''; };
  $('в-очередь').onclick = вОчередь;
  $('рендер').onclick = рендерСейчас;
  $('работать').onclick = async () => { await fetch('/jobs/run', {method: 'POST'});
    состояние('queue started', 'ждёт'); обновитьОчередь(); };
  $('шов').onclick = шовПревью;
  $('шов-закрыть').onclick = () => $('шов-оверлей').hidden = true;
  $('сетка-чек').onchange = (в) => { вьювер.показывать.сетка = в.target.checked; вьювер.перерисовать(); };
  $('вид-фото').onclick = () => { вьювер.setРежим('фото'); синхронизироватьВиды(); };
  $('вид-ab').onclick = () => { вьювер.setРежим('ab'); синхронизироватьВиды(); };
  $('вид-рез').onclick = () => { вьювер.setРежим('результат'); синхронизироватьВиды(); };

  document.addEventListener('keydown', (в) => {
    if (в.target.matches && в.target.matches('input, textarea, select')) return;
    if (в.key >= '1' && в.key <= '9' && пресетИмена[+в.key - 1]) применитьПресет(пресетИмена[+в.key - 1]);
    else if (в.key === 'Enter') вОчередь();
    else if (в.key === ' ') { в.preventDefault(); вьювер.вписать(); }
    else if (в.key.toLowerCase() === 'r' || в.key.toLowerCase() === 'к') перекраситьЛупу();
    else if (в.key.toLowerCase() === 'l' || в.key.toLowerCase() === 'д') {
      if (!источник) return;
      if (лупа.видна) скрытьЛупу();
      else { открытьЛупу = false; лупа.показать(); }
    }
    else if (в.key.startsWith('Arrow')) {
      в.preventDefault();
      const ш = в.shiftKey ? 1 : 32;
      вьювер.сдвинуть((в.key === 'ArrowLeft' ? -ш : в.key === 'ArrowRight' ? ш : 0),
                      (в.key === 'ArrowUp' ? -ш : в.key === 'ArrowDown' ? ш : 0));
    }
  });

  const поток = new EventSource('/events');
  let очередьТаймер = null;
  поток.onmessage = async (м) => {
    const с = JSON.parse(м.data);
    if (с.тип === 'превью') { if (!await лупа.получил(с)) поСобытиюШва(с); }
    else if (с.тип === 'джоб') {
      clearTimeout(очередьТаймер); очередьТаймер = setTimeout(обновитьОчередь, 200);
      if (с.id === рендерИд) обновитьРендер();
      else if (рендерИд) обновитьРендер();     // чужой done — возможно, наша очередь сдвинулась
    }
  };

  if (!источник && список.length) выбратьИсточник(список[0]);
}

главный();
