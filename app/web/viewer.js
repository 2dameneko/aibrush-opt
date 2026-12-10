// вьювер: Canvas 2D, 1 экранный (устройствоный) пиксель = 1 пиксель листа.
// Зум = сколько пикселей листа попадает на экран, а не растяжение кадра (PLAN_APP.md §8).
// Новая модель (заказчик, декабрь 2026): на канвасе ТОЛЬКО фото; окрашенное окно-лупа
// живёт в loupe.js поверх. Готовый полный рендер показывается тем же кадром в режимах
// 'результат' (лист целиком) и 'ab' (фото ↔ результат за пунктирной линией).
// Сетка швов — только по переключателю (красные линии пугают новичков).

export class Вьювер {
  constructor(canvas, события = {}) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.события = события;          // {двинули(), сели()}
    this.z = 1; this.ox = 0; this.oy = 0;   // мир → устройство: x*z + ox
    this.лист = null;                 // {w,h} размеры отмасштабированного листа
    this.фото = null;                 // Image исходника в масштабе листа
    this.рез = null;                  // Image готового рендера (лист в масштабе side)
    this.режим = 'фото';              // 'фото' | 'результат' | 'ab'
    this.парам = {полосы: 1, ось: 'x'};
    this.показывать = {сетка: false}; // красные линии раскроя — под переключателем
    this.ab = 0.5;                    // позиция линии A/B, доля ширины окна
    this.тащу = null;
    this._привязать();
    new ResizeObserver(() => this.размер()).observe(canvas.parentElement);
    this.размер();
  }

  размер() {
    const dpr = window.devicePixelRatio || 1;
    const р = this.canvas.parentElement.getBoundingClientRect();
    this.canvas.width = Math.max(1, Math.round(р.width * dpr));
    this.canvas.height = Math.max(1, Math.round(р.height * dpr));
    if (!this.размерил) { this.размерил = true; this.вписать(); }
    else this.перерисовать();
  }

  setЛист(img, w, h) { this.лист = {w, h}; this.фото = img; this.вписать(); }
  setРезультат(img) {
    this.рез = img;
    this.режим = img ? 'ab' : 'фото';
    this.перерисовать();
  }
  setРежим(р) { if (р !== 'фото' && !this.рез) р = 'фото'; this.режим = р; this.перерисовать(); }
  setПарам(п) { this.парам = {полосы: п.полосы || 1, ось: п.ось || 'x'}; this.перерисовать(); }
  очистить() {
    this.лист = null; this.фото = null; this.рез = null; this.режим = 'фото';
    this.перерисовать();
  }

  вписать() {
    if (!this.лист) return;
    const w = this.canvas.width, h = this.canvas.height;
    this.z = Math.min(w / this.лист.w, h / this.лист.h);
    this.ox = (w - this.лист.w * this.z) / 2;
    this.oy = (h - this.лист.h * this.z) / 2;
    this.перерисовать();
  }

  // мир ⇄ устройство
  мирX(дх) { return (дх - this.ox) / this.z; }
  мирY(дх) { return (дх - this.oy) / this.z; }

  сдвинуть(мирdx, мирdy) { this.ox += мирdx * this.z; this.oy += мирdy * this.z;
    this.перерисовать(); this.события.двинули && this.события.двинули(); }

  перерисовать() {
    const c = this.ctx, w = this.canvas.width, h = this.canvas.height;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.fillStyle = '#7f7f7f'; c.fillRect(0, 0, w, h);   // средний серый: честная оценка цвета
    if (!this.лист) return;                             // пустое состояние рисует HTML-оверлей
    const з = this.z, окс = this.ox, ой = this.oy;
    const x0 = Math.max(0, this.мирX(0)), y0 = Math.max(0, this.мирY(0));
    const x1 = Math.min(this.лист.w, this.мирX(w)), y1 = Math.min(this.лист.h, this.мирY(h));
    c.setTransform(з, 0, 0, з, окс, ой);
    // фото: рисуем только видимую область большого кадра
    if (this.фото && x1 > x0 && y1 > y0)
      c.drawImage(this.фото, x0, y0, x1 - x0, y1 - y0, x0, y0, x1 - x0, y1 - y0);
    // готовый результат: поверх того же кадра, целиком или правее линии A/B
    if (this.рез && this.режим !== 'фото') {
      if (this.режим === 'ab') { c.save(); c.beginPath();
        c.rect(this.мирX(this.ab * w), y0 - 1, w / з + 2, h / з + 2); c.clip(); }
      c.drawImage(this.рез, 0, 0, this.лист.w, this.лист.h);
      if (this.режим === 'ab') c.restore();
    }
    // сетка швов: где лист режется на полосы — только по переключателю
    if (this.показывать.сетка && this.парам.полосы > 1) {
      const длина = this.парам.ось === 'x' ? this.лист.w : this.лист.h;
      const шаг = Math.ceil(длина / this.парам.полосы);
      c.strokeStyle = 'rgba(255,90,90,0.65)'; c.lineWidth = 1 / з;
      c.beginPath();
      for (let i = 1; i < this.парам.полосы; i++) {
        const p = i * шаг + 0.5;
        if (this.парам.ось === 'x') { c.moveTo(p, 0); c.lineTo(p, this.лист.h); }
        else { c.moveTo(0, p); c.lineTo(this.лист.w, p); }
      }
      c.stroke();
    }
    // линия A/B поверх всего — есть только когда есть с чем сравнивать
    c.setTransform(1, 0, 0, 1, 0, 0);
    if (this.рез && this.режим === 'ab') {
      const ax = Math.round(this.ab * w) + 0.5;
      c.strokeStyle = '#fff'; c.lineWidth = 1; c.setLineDash([6, 4]);
      c.beginPath(); c.moveTo(ax, 0); c.lineTo(ax, h); c.stroke(); c.setLineDash([]);
      c.fillStyle = '#fff8'; c.font = '11px sans-serif';
      c.fillText('photo', 8, 14); c.fillText('painted', w - 62, 14);
    }
  }

  _привязать() {
    const cv = this.canvas;
    cv.addEventListener('pointerdown', (в) => {
      const dpr = window.devicePixelRatio || 1;
      const x = в.clientX * dpr, y = в.clientY * dpr;
      cv.setPointerCapture(в.pointerId);
      if (this.рез && this.режим === 'ab' && Math.abs(x - this.ab * this.canvas.width) < 10 * dpr)
        this.тащу = {режим: 'ab'};
      else { this.тащу = {режим: 'окно', x: в.clientX, y: в.clientY}; cv.classList.add('тащу'); }
    });
    cv.addEventListener('pointermove', (в) => {
      if (!this.тащу) return;
      const dpr = window.devicePixelRatio || 1;
      if (this.тащу.режим === 'ab') {
        this.ab = Math.max(0.02, Math.min(0.98, (в.clientX * dpr) / this.canvas.width));
      } else {
        this.ox += (в.clientX - this.тащу.x) * dpr; this.oy += (в.clientY - this.тащу.y) * dpr;
        this.тащу.x = в.clientX; this.тащу.y = в.clientY;
        this.события.двинули && this.события.двинули();
      }
      this.перерисовать();
    });
    const конец = () => { this.тащу = null; cv.classList.remove('тащу');
      this.события.сели && this.события.сели(); };
    cv.addEventListener('pointerup', конец);
    cv.addEventListener('pointercancel', конец);
    cv.addEventListener('wheel', (в) => {
      в.preventDefault();
      const dpr = window.devicePixelRatio || 1;
      const mx = в.clientX * dpr, my = в.clientY * dpr;
      const множ = Math.exp(-в.deltaY * 0.0015);
      const з = Math.max(0.08, Math.min(8, this.z * множ));
      this.ox = mx - (mx - this.ox) * (з / this.z);
      this.oy = my - (my - this.oy) * (з / this.z);
      this.z = з;
      this.перерисовать();
      this.события.двинули && this.события.двинули();
    }, {passive: false});
  }
}
