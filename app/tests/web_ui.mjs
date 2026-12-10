import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const source = name => fs.readFileSync(new URL(`../web/${name}`, import.meta.url), 'utf8');
const endpoint = /\nглавный\(\);\s*$/u;
const app = source('app.js');
assert.match(app, endpoint);

const requests = [];
const timers = new Map();
const input = {};
const listeners = new Map();
const status = {};
const sheets = [], previews = [];
let timerId = 0;
const context = vm.createContext({
  document: {
    getElementById: id => id === 'состояние' ? status : null,
    querySelectorAll: () => [],
    createElement: () => ({
      querySelector: () => input,
      addEventListener: (event, callback) => listeners.set(event, callback),
    }),
  },
  setTimeout: callback => { timers.set(++timerId, callback); return timerId; },
  clearTimeout: id => timers.delete(id),
  fetch: url => new Promise(resolve => requests.push({url, resolve})),
  URL: {createObjectURL: blob => blob, revokeObjectURL() {}},
  Image: class {
    set src({w, h}) { this.naturalWidth = w; this.naturalHeight = h; this.onload(); }
  },
  sheets, previews,
});
vm.runInContext(app.replace(/^import .*$/gm, '').replace(endpoint, ''), context, {filename: 'app.js'});
const run = script => vm.runInContext(script, context);
run(`
  пресеты = {b085_p20: {кисть: 0.85, плотность: 2, полосы: 10, гало: 96, время_с: 134}};
  вьювер = {setЛист(img, w, h) { sheets.push(w); }, setПарам() {}};
  лупа = {обновить() { previews.push(парам.кисть); }, устарело() {}};
  источник = {id: 1};
  парам = {side: 800, полосы: 10, кисть: 0.85};
`);
assert.match(run('меткаОценки(парам)'), /^≈\d/);

const old = run('подготовитьКадр()');
const fresh = run('источник = {id: 2}; парам.side = 1100; подготовитьКадр()');
assert.deepEqual(requests.map(r => r.url), ['/scaled/1?side=800', '/scaled/2?side=1100']);
assert.equal(run('!!кадрГотов()'), false);
assert.equal(previews.length, 0);
requests[1].resolve({ok: true, blob: async () => ({w: 1000, h: 750})});
await fresh;
requests[0].resolve({ok: true, blob: async () => ({w: 800, h: 600})});
await old;
assert.deepEqual(sheets, [1000]);  // requested side может быть больше реального размера кадра
assert.equal(run('!!кадрГотов()'), true);
assert.equal(previews.length, 1);

run("поле({ключ: 'кисть', тип: 'range', мин: 0.2, макс: 2, шаг: 0.01});");
for (let i = 0; i < 10; i++) {
  input.value = (0.86 + i / 100).toFixed(2);
  listeners.get('input')();
}
listeners.get('change')();
assert.equal(previews.length, 1);
assert.equal(timers.size, 1);
[...timers.values()][0]();
assert.deepEqual(previews, [0.85, 0.95]);
assert.equal(requests.length, 2);

const proto = vm.runInNewContext(source('loupe.js').replace(/^export class /m, 'class ') +
  '\nЛупа.prototype', {fetch: () => assert.fail('неактуальный тайл скачивается')});
const loupe = Object.assign(Object.create(proto), {
  н: 0, видна: true, ждёмКлюч: 'старый', вПути: new Map([['старый', {}]]),
});
loupe.устарело();
assert.equal(await loupe.получил({ключ: 'старый', ок: true}), true);
assert.equal(loupe.вПути.size, 0);
