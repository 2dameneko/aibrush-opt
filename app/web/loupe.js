// Лупа: плавающее квадратное окно поверх фото со своим canvas фиксированного РАЗМЕРА
// НА ЭКРАНЕ. Показывает ровно ту же область листа, что фото под ней, но окрашенную
// («окно в масляную версию»). Мир под окном S/z исходных px; запрашиваемый тайл
// R = clamp(round(S/z), 256, 1024) показывается в окне с масштабом S/R.
// Тянуть за любое место — двигать центр по фото (живой кроп на время перетаскивания,
// перекрас по debounce ~400 мс). Колесо ПОВЕРХ лупы — размер окна; вне — зум фото
// (слушатель колеса на канвасе лупы остановлен от всплытия). Готовые тайлы держим в
// клиентском кэше по ключу из ответа сервера; серверный ключ/кэш не трогаем.

const clamp = (в, а, б) => Math.max(а, Math.min(б, в));
const debounce = (ф, мс) => (...а) => { clearTimeout(ф._t); ф._t = setTimeout(() => ф(...а), мс); };

function fmtВремя(с) {
  с = Math.max(0, Math.round(с));
  if (с < 90) return `${с} s`;
  if (с < 5400) return `${(с / 60).toFixed(1)} min`;
  return `${Math.round(с / 60)} min`;
}
async function картинкаИзBlob(ответ) {
  const blob = await ответ.blob();
  const img = new Image();
  await new Promise((р, ж) => { img.onload = р; img.onerror = ж; img.src = URL.createObjectURL(blob); });
  return img;
}

export class Лупа {
  // узлы: {корень, шапка, тело, холст, размер, минус, плюс, бейдж, бейджТекст, спин, скрыть}
  // контекст: {источникИд: () => id|null, парам: () => парам, наСостояние: (текст, cls) => void}
  constructor(узлы, вьювер, контекст) {
    this.у = узлы;
    this.вьювер = вьювер;
    this.контекст = контекст;
    this.видна = false;
    this.S = 512;                       // размер окна на экране, css px
    this.кэш = new КэшТайлов();          // серверный ключ → Image (LRU-порядок вставки)
    this.вПути = new Map();             // ключ → {x,y,R} ждущие SSE
    this.ждёмКлюч = null;
    this.н = 0;                         // счётчик: устаревшие ответы выбрасываем
    this.тащу = null;
    this.кроп = null;                   // последняя видимая область {x,y,R}
    this.отложить = debounce(() => this.обновить(), 400);
    this._привязать();
  }

  // --------------------------------------------------------------- показ/скрытие
  показать() {
    this.видна = true;
    this.у.корень.hidden = false;
    const р = this.у.корень.parentElement.getBoundingClientRect();
    this._позиция((р.width - this.S) / 2, (р.height - this.S) / 2);
    this.размерХолста();
    this.обновить();
  }
  скрыть() {
    this.видна = false;
    this.у.корень.hidden = true;
    this.чистка();
  }
  чистка() { this.кэш.clear(); this.вПути.clear(); this.ждёмКлюч = null; this.н++; }

  // --------------------------------------------------------------- геометрия
  _позиция(лево, верх) {
    const р = this.у.корень.parentElement.getBoundingClientRect();
    this.у.корень.style.left = `${clamp(лево, 0, Math.max(0, р.width - this.S))}px`;
    this.у.корень.style.top = `${clamp(верх, 0, Math.max(0, р.height - this.S - 60))}px`;
  }
  размерХолста() {
    const дпр = window.devicePixelRatio || 1;
    this.у.холст.style.width = `${this.S}px`;
    this.у.холст.style.height = `${this.S}px`;
    this.у.холст.width = Math.round(this.S * дпр);
    this.у.холст.height = Math.round(this.S * дпр);
    this.у.размер.textContent = `${this.S} px`;
  }
  размерНовый(S) {
    const р = this.у.корень.parentElement.getBoundingClientRect();
    const потолок = Math.min(1024, Math.floor(Math.min(р.width, р.height)) - 80);
    this.S = clamp(Math.round(S / 8) * 8, 256, Math.max(256, потолок));
    this._позиция(parseFloat(this.у.корень.style.left) || 0, parseFloat(this.у.корень.style.top) || 0);
    this.размерХолста();
    if (this.кроп) this.живойКроп();
    this.отложить();
  }
  // центр лупы в экранных css px relative канваса → мир (лист)
  центрМира() {
    const дпр = window.devicePixelRatio || 1;
    const лево = parseFloat(this.у.корень.style.left) || 0;
    const верх = parseFloat(this.у.корень.style.top) || 0;
    const cx = (лево + this.S / 2) * дпр, cy = (верх + this.у.шапка.offsetHeight + this.S / 2) * дпр;
    const л = this.вьювер.лист || {w: 1, h: 1};
    return {x: clamp(this.вьювер.мирX(cx), 0, л.w), y: clamp(this.вьювер.мирY(cy), 0, л.h)};
  }
  область() {
    const ц = this.центрМира();
    const л = this.вьювер.лист;
    const R = clamp(Math.round(this.S / this.вьювер.z), 256, 1024);
    const x = clamp(Math.round(ц.x - R / 2), 0, Math.max(0, л.w - R));
    const y = clamp(Math.round(ц.y - R / 2), 0, Math.max(0, л.h - R));
    return {x, y, R};
  }

  // --------------------------------------------------------------- перекрас
  перекрасить() {                        // сменились пресет/слайдеры: старое снимаем
    const ключи = [...this.вПути.keys()];
    if (ключи.length) fetch('/preview/cancel', {method: 'POST',
      headers: {'content-type': 'application/json'}, body: JSON.stringify({ключи})});
    this.вПути.clear();
    this.обновить();
  }
  устарело() {                           // app.js зовёт сразу при смене параметров; без запросов:
    this.н++;                            // уже отправленные HTTP-ответы больше не пишем в канвас
    this.ждёмКлюч = null;                // уже отправленные SSE-события его не перекрашивают
  }   // вПути не трогаем: отмена по ключу — только в перекрасить()
  видИзменился() {                       // пан/зум фото: под лупой другой мир
    if (!this.видна) return;
    this.живойКроп();                    // без дырки, пока не доедет новый тайл
    this.отложить();
  }

  async обновить() {
    if (!this.видна) return;
    if (!this.вьювер.лист) { this.очиститьКанвас(); return; }
    const ид = this.контекст.источникИд();
    if (!ид) return;                       // кадр меняется: оставляем живой кроп до его загрузки
    const н = ++this.н;
    this.ждёмКлюч = null;                // новый актуальный запрос: старый ожидаемый ключ сброшен
    const {x, y, R} = this.область();
    this.кроп = {x, y, R};
    this.живойКроп();
    const парам = Object.assign({}, this.контекст.парам(), {tile: R});
    let ответ;
    try {
      ответ = await fetch('/preview', {method: 'POST',
        headers: {'content-type': 'application/json'},
        body: JSON.stringify({источник: ид, rect: {x, y}, параметры: парам})});
    } catch { return; }
    if (н !== this.н) return;
    const ключ = ответ.headers.get('X-Preview-Key');
    if (ключ && this.кэш.has(ключ)) { this.тайлом(this.кэш.get(ключ)); this.бейдж('1:1 · cached'); return; }
    if ((ответ.headers.get('content-type') || '').includes('image')) {
      const img = await картинкаИзBlob(ответ);
      if (н !== this.н) return;
      if (ключ) this.кэш.положить(ключ, img);
      this.тайлом(img); this.бейдж('1:1 · from cache');
      this.контекст.наСостояние && this.контекст.наСостояние('1:1 preview from cache', 'готово');
      return;
    }
    const ж = await ответ.json();
    if (н !== this.н) return;
    if (ключ) { this.вПути.set(ключ, {x, y, R}); this.ждёмКлюч = ключ; }
    this.бейдж(`painting… ≈${fmtВремя(ж.оценка)}`, true);
    this.контекст.наСостояние && this.контекст.наСостояние(`painting the 1:1 window… ≈${fmtВремя(ж.оценка)}`, 'ждёт');
  }

  // SSE-событие превью: True, если лупа его ждала
  async получил(с) {
    if (!this.вПути.delete(с.ключ)) return false;
    const н = this.н;
    const актуален = () => н === this.н && с.ключ === this.ждёмКлюч && this.видна;
    if (!актуален()) return true;         // не скачиваем тайл, который больше не ждём
    if (!с.ок) {
      this.бейдж('painting failed', false, true);
      this.контекст.наСостояние && this.контекст.наСостояние(
        'preview failed: ' + (с.хвост || '').slice(-80), '');
      return true;
    }
    const ответ = await fetch('/preview?ключ=' + с.ключ);
    if (!ответ.ok || !актуален()) return true;
    const img = await картинкаИзBlob(ответ);
    this.кэш.положить(с.ключ, img);
    if (!актуален()) return true;
    this.тайлом(img); this.бейдж(`painted in ${fmtВремя(с.сек)}`);
    this.контекст.наСостояние && this.контекст.наСостояние(
      `preview ready in ${fmtВремя(с.сек)}`, 'готово');
    return true;
  }

  // --------------------------------------------------------------- рисование
  очиститьКанвас() {
    const c = this.у.холст.getContext('2d');
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = '#7f7f7f'; c.fillRect(0, 0, this.у.холст.width, this.у.холст.height);
  }
  живойКроп() {
    if (!this.вьювер.фото || !this.кроп) { this.очиститьКанвас(); return; }
    const {x, y, R} = this.кроп;
    const c = this.у.холст.getContext('2d');
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = '#7f7f7f'; c.fillRect(0, 0, this.у.холст.width, this.у.холст.height);
    c.drawImage(this.вьювер.фото, x, y, R, R, 0, 0, this.у.холст.width, this.у.холст.height);
  }
  тайлом(img) {
    const c = this.у.холст.getContext('2d');
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = '#7f7f7f'; c.fillRect(0, 0, this.у.холст.width, this.у.холст.height);
    c.drawImage(img, 0, 0, this.у.холст.width, this.у.холст.height);
  }
  бейдж(текст, занято = false, ошибка = false) {
    this.у.бейдж.hidden = false;
    this.у.бейджТекст.textContent = текст;
    this.у.корень.classList.toggle('занято', занято);
    this.у.корень.classList.toggle('ошибка', ошибка);
    clearTimeout(this._бейджТ);
    if (!занято) this._бейджТ = setTimeout(() => { this.у.бейдж.hidden = true;
      this.у.корень.classList.remove('занято'); }, 4000);
  }

  // --------------------------------------------------------------- руки
  _привязать() {
    const корень = this.у.корень;
    корень.addEventListener('wheel', (в) => {
      в.preventDefault(); в.stopPropagation();          // фото под лупой не зумится
      if (!this.видна) return;
      this.размерНовый(this.S * Math.exp(-в.deltaY * 0.0015));
    }, {passive: false});
    корень.addEventListener('pointerdown', (в) => {
      if (в.target.closest('button')) return;
      корень.setPointerCapture(в.pointerId);
      this.тащу = {x: в.clientX, y: в.clientY};
    });
    корень.addEventListener('pointermove', (в) => {
      if (!this.тащу) return;
      const л = (parseFloat(корень.style.left) || 0) + (в.clientX - this.тащу.x);
      const вв = (parseFloat(корень.style.top) || 0) + (в.clientY - this.тащу.y);
      this.тащу.x = в.clientX; this.тащу.y = в.clientY;
      this._позиция(л, вв);
      this.живойКроп();                                  // окно едет — показываем фото под ним
    });
    const конец = () => { if (!this.тащу) return;
      this.тащу = null; this.отложить(); };
    корень.addEventListener('pointerup', конец);
    корень.addEventListener('pointercancel', конец);
    this.у.минус.onclick = () => this.размерНовый(this.S - 96);
    this.у.плюс.onclick = () => this.размерНовый(this.S + 96);
  }
}

class КэшТайлов extends Map {   // маленький LRU: Map помнит порядок вставки
  положить(ключ, значение) {
    this.set(ключ, значение);
    if (this.size > 60) this.delete(this.keys().next().value);
    return значение;
  }
}
