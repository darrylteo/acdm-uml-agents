/* Per-slide animations, keyed by slide id. Controller: { steps, enter(slide, instant), step(slide, n, instant), leave(slide) }.
   step() is idempotent: it draws the state for step n, animating only the newest build unless instant.
   Every number comes from window.PN (paper/numbers.tex and data/facts.json); every model name from window.MODEL. */
(function () {
  const css = n => getComputedStyle(document.documentElement).getPropertyValue('--' + n).trim();
  const C = {
    acc: css('l-sys'), new: css('l-new'), ok: css('cached'), bad: css('bad'), ink: css('ink'), mute: css('mute'),
    dim: css('dim'), line: css('line'), surf: css('surface'), surf2: css('surface-2'), bg: css('bg'), proj: css('l-proj'), sess: css('l-sess')
  };
  const MONO = '"JetBrains Mono", Consolas, monospace', SANS = 'Inter, "Segoe UI", sans-serif';
  const reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const D = (ms, instant) => (instant || reduce) ? 0 : ms;
  const PN = k => { const v = window.PN[k]; if (v === undefined) throw new Error('number key missing: ' + k); return v; };
  const N = k => parseFloat(PN(k));
  const CI = k => JSON.parse(PN(k + ':ci'));
  const M = window.MODEL;
  const timers = {};
  const later = (k, fn, ms) => (timers[k] = timers[k] || []).push(d3.timeout(fn, ms));
  const stop = k => { (timers[k] || []).forEach(t => t.stop()); timers[k] = []; };
  const loops = {};
  const loop = (k, fn) => { if (loops[k]) loops[k].stop(); loops[k] = d3.timer(fn); };
  const unloop = k => { if (loops[k]) { loops[k].stop(); loops[k] = null; } };
  const bare = () => !!document.body.dataset.bare || document.body.classList.contains('print');
  const sv = id => d3.select('#' + id);
  const clear = id => { const s = sv(id); s.interrupt(); s.selectAll('*').interrupt().remove(); return s; };
  const T = (g, x, y, t, cls, anchor) => g.append('text').attr('x', x).attr('y', y).attr('class', cls || '').attr('text-anchor', anchor || 'start').text(t);
  // text wrapped to maxW, one line every lh; returns the number of lines
  function wrapT(g, x, y, text, cls, maxW, lh) {
    const words = text.split(' '); let line = [], n = 0;
    const el = T(g, x, y, '', cls);
    words.forEach(w => {
      el.text(line.concat(w).join(' '));
      if (line.length && el.node().getComputedTextLength() > maxW) { T(g, x, y + n * lh, line.join(' '), cls); n++; line = [w]; }
      else line.push(w);
    });
    el.attr('y', y + n * lh).text(line.join(' '));
    return n + 1;
  }
  // slide coordinates (1920 x 1080) of a DOM element
  function box(el) {
    const st = document.getElementById('stage').getBoundingClientRect(), k = st.width / 1920, r = el.getBoundingClientRect();
    return { x: (r.left - st.left) / k, y: (r.top - st.top) / k, w: r.width / k, h: r.height / k };
  }
  const defs = svg => {
    const d = svg.append('defs');
    d.append('marker').attr('id', svg.attr('id') + '-tri').attr('viewBox', '0 0 20 20').attr('refX', 19).attr('refY', 10)
      .attr('markerWidth', 22).attr('markerHeight', 22).attr('markerUnits', 'userSpaceOnUse').attr('orient', 'auto')
      .append('path').attr('d', 'M1,1 L19,10 L1,19 Z').attr('fill', C.bg).attr('stroke', C.ink).attr('stroke-width', 2);
    d.append('marker').attr('id', svg.attr('id') + '-arr').attr('viewBox', '0 0 20 20').attr('refX', 16).attr('refY', 10)
      .attr('markerWidth', 18).attr('markerHeight', 18).attr('markerUnits', 'userSpaceOnUse').attr('orient', 'auto')
      .append('path').attr('d', 'M2,3 L17,10 L2,17').attr('fill', 'none').attr('stroke', 'context-stroke').attr('stroke-width', 2.5);
    return d;
  };

  /* A UML class box. rows: [{key, text}] for attributes and operations. Returns {g, h, row(key) -> {x,y,w,h}}. */
  function uml(g, x, y, w, o) {
    const lh = 31, head = 66, gA = 10;
    const hA = Math.max(1, o.attrs.length) * lh + gA * 2, hO = Math.max(1, o.ops.length) * lh + gA * 2, h = head + hA + hO;
    const b = g.append('g').attr('class', 'uml').attr('transform', `translate(${x},${y})`);
    b.append('rect').attr('width', w).attr('height', h).attr('rx', 6).attr('fill', C.surf).attr('stroke', o.stroke || C.acc).attr('stroke-width', 2);
    T(b, w / 2, 24, '«' + o.stereo + '»', 'uml-st', 'middle');
    T(b, w / 2, 52, o.name, 'uml-name', 'middle');
    [head, head + hA].forEach(yy => b.append('line').attr('x1', 0).attr('x2', w).attr('y1', yy).attr('y2', yy).attr('stroke', o.stroke || C.acc).attr('stroke-width', 1.5));
    const rows = {};
    const put = (list, y0) => list.forEach((r, i) => {
      const yy = y0 + gA + i * lh;
      const rg = b.append('g').attr('class', 'row').attr('data-key', r.key);
      rg.append('rect').attr('class', 'row-hl').attr('x', 4).attr('y', yy + 1).attr('width', w - 8).attr('height', lh - 2).attr('rx', 4).attr('fill', C.new).attr('opacity', 0);
      T(rg, 14, yy + 22, r.text, 'uml-row');
      rows[r.key] = { x: x, y: y + yy, w: w, h: lh };
    });
    put(o.attrs, head); put(o.ops, head + hA);
    return { g: b, h, w, x, y, row: k => rows[k] };
  }
  const attrRows = (cls) => M.single.detail[cls].a.map(([n, t]) => ({ key: cls + '.' + n, text: n + ': ' + t }));
  const opRows = (cls) => M.single.detail[cls].o.map(([n, ps]) => ({ key: cls + '.' + n, text: n + '(' + ps.map(p => p[0]).join(', ') + ')' }));

  /* ---------- hand-drawn helpers (s-hook, s-engineer) ---------- */
  function rnd(seed) { let s = seed % 2147483647; if (s <= 0) s += 2147483646; return () => (s = s * 16807 % 2147483647) / 2147483647; }
  function wob(x1, y1, x2, y2, r, amp) {           // one pencil stroke with a little overshoot and wander
    const L = Math.hypot(x2 - x1, y2 - y1), nx = -(y2 - y1) / L, ny = (x2 - x1) / L, ux = (x2 - x1) / L, uy = (y2 - y1) / L;
    const o1 = -6 * r(), o2 = 6 + 6 * r(), n = Math.max(3, Math.round(L / 70)), pts = [];
    for (let i = 0; i <= n; i++) {
      const t = i / n, w = (r() - .5) * amp * Math.sin(Math.PI * t);
      pts.push([x1 + (x2 - x1) * t + ux * (i === 0 ? o1 : i === n ? o2 - 6 : 0) + nx * w, y1 + (y2 - y1) * t + uy * (i === 0 ? o1 : i === n ? o2 - 6 : 0) + ny * w]);
    }
    return d3.line().curve(d3.curveCatmullRom)(pts);
  }
  const sketchRect = (x, y, w, h, seed) => {
    const r = rnd(seed);
    return [wob(x, y, x + w, y, r, 4), wob(x + w, y, x + w, y + h, r, 4), wob(x + w, y + h, x, y + h, r, 4), wob(x, y + h, x, y, r, 4)];
  };
  function pencil(g) {
    const p = g.append('g').attr('class', 'pencil').attr('opacity', 0);
    const q = p.append('g').attr('transform', 'rotate(-38)');
    q.append('path').attr('d', 'M0,0 L14,-6 L14,6 Z').attr('fill', '#e8c9a0');
    q.append('path').attr('d', 'M0,0 L5,-2.2 L5,2.2 Z').attr('fill', '#2b2b2b');
    q.append('rect').attr('x', 14).attr('y', -7).attr('width', 120).attr('height', 14).attr('fill', '#f2b632');
    q.append('rect').attr('x', 14).attr('y', -7).attr('width', 120).attr('height', 4.6).attr('fill', '#f7cf63');
    q.append('rect').attr('x', 134).attr('y', -7).attr('width', 12).attr('height', 14).attr('fill', '#b9bcc2');
    q.append('rect').attr('x', 146).attr('y', -7).attr('width', 16).attr('height', 14).attr('rx', 3).attr('fill', '#e78ca0');
    return p;
  }

  /* ===================== s-title ===================== */
  const titleBoxes = [
    { x: 1250, y: 240, n: 'TimeQuantity', m: ['value: DateTime', 'accuracy: String'] },
    { x: 1490, y: 520, n: 'LandedMilestone', m: ['calculateEIBT(aldt, exit)'] },
    { x: 1200, y: 760, n: 'Flight', m: ['aldt: ALDT', 'eibt: EIBT'] },
  ];
  function drawTitle(ctx, t) {
    ctx.clearRect(0, 0, 1920, 1080);
    // prose lines on the left of the art, read top to bottom on a 9 s cycle
    const cyc = (t / 9000) % 1, x0 = 1080, y0 = 240;
    ctx.font = `400 18px ${MONO}`; ctx.fillStyle = C.dim; ctx.fillText('A-CDM Manual, Milestone 6', x0, y0 - 22);
    for (let i = 0; i < 18; i++) {
      const w = 120 + ((i * 53) % 70), read = cyc * 18 > i;
      ctx.fillStyle = read ? '#4a4a50' : '#26262a'; ctx.fillRect(x0, y0 + i * 32, w, 10);
    }
    titleBoxes.forEach((b, k) => {
      const p = Math.min(1, Math.max(0, (cyc - .12 - k * .22) / .14)), w = 360, h = 58 + b.m.length * 32;
      if (p <= 0) return;
      ctx.globalAlpha = p;
      // link from the prose line that grounds it
      ctx.strokeStyle = C.new; ctx.globalAlpha = p * .7; ctx.lineWidth = 2; ctx.setLineDash([6, 8]); ctx.lineDashOffset = -t / 40;
      ctx.beginPath(); const ly = y0 + (4 + k * 5) * 32 + 5; ctx.moveTo(x0 + 200, ly); ctx.bezierCurveTo(x0 + 280, ly, b.x - 60, b.y + 30, b.x, b.y + 30); ctx.stroke(); ctx.setLineDash([]);
      ctx.globalAlpha = p;
      ctx.fillStyle = C.surf; ctx.strokeStyle = C.acc; ctx.lineWidth = 2;
      ctx.fillRect(b.x, b.y, w * p, h); ctx.strokeRect(b.x, b.y, w * p, h);
      ctx.beginPath(); ctx.moveTo(b.x, b.y + 50); ctx.lineTo(b.x + w * p, b.y + 50); ctx.stroke();
      ctx.fillStyle = C.ink; ctx.font = `700 24px ${MONO}`; ctx.textAlign = 'center'; ctx.fillText(b.n, b.x + w / 2, b.y + 34);
      ctx.textAlign = 'left'; ctx.font = `400 20px ${MONO}`; ctx.fillStyle = '#b9b9be';
      b.m.forEach((s, j) => ctx.fillText(s, b.x + 16, b.y + 80 + j * 32));
      ctx.globalAlpha = 1;
    });
    Chibi.draw(ctx, 'marine', 1760, 1010, 1.7, { face: -1, bob: Math.abs(Math.sin(t / 320)) * 4, armR: 2.4 + Math.sin(t / 260) * .35, eyes: 'happy' });
  }
  const SLIDES = window.SLIDES = {};
  SLIDES['s-title'] = {
    enter(s) {
      const ctx = document.getElementById('cv-title').getContext('2d');
      if (bare()) { drawTitle(ctx, 9000 * .95); return; }
      loop('title', e => drawTitle(ctx, e));
    },
    leave() { unloop('title'); }
  };

  /* ===================== s-hook: an engineer sketches the model by hand ===================== */
  // Each action reads one highlighted phrase (k) and draws on the sketch sheet. Sheet origin (0,0), size 1000 x 600.
  const HOOK = [
    { k: 1, draw: [['rect', 60, 70, 340, 230, 7], ['text', 150, 120, 'ALDT'], ['line', 60, 140, 400, 140, 3]] },
    { k: 2, draw: [['text', 84, 186, 'from ATC or ACARS']] },
    { k: 3, draw: [['text', 84, 236, 'accuracy ± 1 min']] },
    { k: 4, draw: [['rect', 560, 300, 390, 230, 11], ['text', 660, 350, 'Landed'], ['line', 560, 370, 950, 370, 5],
                   ['text', 584, 418, 'eibt = aldt + exit'], ['strike', 578, 408, 830, 404], ['text', 584, 466, 'calcEIBT(aldt, exit)'],
                   ['arrow', 560, 340, 402, 250]] },
    { k: 5, draw: [['text', 584, 512, 'tell NM if TTOT moves?']] },
    { k: 0, draw: [['note', 70, 420, 'every time has an accuracy??'], ['circle', 452, 412, 30]] },
  ];
  function hookBuild(svg) {
    const g = svg.append('g').attr('id', 'hook-sheet').attr('transform', 'translate(800,330)');
    const paper = g.append('g').attr('transform', 'rotate(-0.8 500 300)');
    paper.append('rect').attr('width', 1000).attr('height', 600).attr('rx', 6).attr('fill', '#f4f0e6');
    for (let y = 60; y < 600; y += 40) paper.append('line').attr('x1', 0).attr('x2', 1000).attr('y1', y).attr('y2', y).attr('stroke', '#dcd6c8').attr('stroke-width', 1);
    const ink = paper.append('g');
    const acts = HOOK.map((a, ai) => a.draw.map((d, di) => {
      const id = `hk${ai}_${di}`;
      if (d[0] === 'rect') return sketchRect(d[1], d[2], d[3], d[4], d[5]).map(p => ({ kind: 'path', el: ink.append('path').attr('d', p).attr('fill', 'none').attr('stroke', '#2e2e30').attr('stroke-width', 2.6).attr('stroke-linecap', 'round') }));
      if (d[0] === 'line' || d[0] === 'strike') return [{ kind: 'path', el: ink.append('path').attr('d', wob(d[1], d[2], d[3], d[4], rnd(d[5] || 17), 3)).attr('fill', 'none').attr('stroke', d[0] === 'strike' ? '#b8322a' : '#2e2e30').attr('stroke-width', 2.4).attr('stroke-linecap', 'round') }];
      if (d[0] === 'arrow') {
        const r = rnd(29), p1 = wob(d[1], d[2], d[3], d[4], r, 8);
        const ang = Math.atan2(d[4] - d[2], d[3] - d[1]), hx = d[3], hy = d[4];
        const head = `M${hx - 22 * Math.cos(ang - .45)},${hy - 22 * Math.sin(ang - .45)} L${hx},${hy} L${hx - 22 * Math.cos(ang + .45)},${hy - 22 * Math.sin(ang + .45)}`;
        return [p1, head].map(p => ({ kind: 'path', el: ink.append('path').attr('d', p).attr('fill', 'none').attr('stroke', '#2e2e30').attr('stroke-width', 2.4).attr('stroke-linecap', 'round') }));
      }
      if (d[0] === 'circle') {
        const r = rnd(41), pts = d3.range(0, 7.2, .3).map(a => [d[1] + Math.cos(a) * (d[3] + (r() - .5) * 6), d[2] + Math.sin(a) * (d[3] * .8 + (r() - .5) * 6)]);
        return [{ kind: 'path', el: ink.append('path').attr('d', d3.line().curve(d3.curveCatmullRom)(pts)).attr('fill', 'none').attr('stroke', '#b8322a').attr('stroke-width', 2.4) }];
      }
      // text and note: revealed left to right under a clip, as if written
      const clip = g.append('clipPath').attr('id', id).append('rect').attr('x', d[1] - 4).attr('y', d[2] - 40).attr('height', 56).attr('width', 0);
      const t = ink.append('text').attr('x', d[1]).attr('y', d[2]).attr('class', 'hand').attr('clip-path', `url(#${id})`).text(d[3]);
      if (d[0] === 'note') t.style('fill', '#b8322a').style('font-size', '28px');
      return [{ kind: 'text', el: t, clip, x: d[1], y: d[2] }];
    }).flat());
    return { g, paper, acts, pen: pencil(paper) };
  }
  function hookShow(st, upTo, animate) {
    const prose = d3.selectAll('#hook-prose span');
    const timeOf = a => a.kind === 'path' ? Math.max(260, a.el.node().getTotalLength() * 2.2) : Math.max(500, a.el.node().getComputedTextLength() * 7);
    const finish = a => { if (a.kind === 'path') a.el.attr('stroke-dasharray', null).attr('stroke-dashoffset', null); else a.clip.attr('width', a.el.node().getComputedTextLength() + 12); };
    const hide = a => { if (a.kind === 'path') { const L = a.el.node().getTotalLength(); a.el.attr('stroke-dasharray', L + ' ' + L).attr('stroke-dashoffset', L); } else a.clip.attr('width', 0); };
    st.acts.forEach(list => list.forEach(hide));
    prose.classed('on', false).classed('done', false);
    if (!animate) { st.acts.forEach(list => list.forEach(finish)); prose.classed('done', true); return; }
    let t = 400;
    st.acts.forEach((list, ai) => {
      const k = HOOK[ai].k;
      later('hook', () => { prose.classed('on', false); if (k) prose.filter(function () { return +this.dataset.k === k; }).classed('on', true).classed('done', true); }, t);
      t += 700;
      list.forEach(a => {
        const dur = timeOf(a), t0 = t;
        later('hook', () => {
          st.pen.attr('opacity', 1);
          if (a.kind === 'path') {
            const node = a.el.node(), L = node.getTotalLength();
            a.el.transition().duration(dur).ease(d3.easeSinInOut).attr('stroke-dashoffset', 0)
              .tween('pen', () => u => { const p = node.getPointAtLength(L * u); st.pen.attr('transform', `translate(${p.x},${p.y})`); });
          } else {
            const w = a.el.node().getComputedTextLength() + 12;
            a.clip.transition().duration(dur).ease(d3.easeLinear).attr('width', w)
              .tween('pen', () => u => st.pen.attr('transform', `translate(${a.x + w * u},${a.y - 8 + Math.sin(u * 60) * 7})`));
          }
        }, t0);
        t += dur + 120;
      });
      t += 300;
    });
    later('hook', () => { prose.classed('on', false); st.pen.transition().duration(500).attr('opacity', 0); }, t);
  }
  // build 1: the sketch shrinks into the first of three sheets; the other two are other teams' drawings (illustrative)
  const ALT = [
    { who: 'Airport IT', items: [['rect', 80, 80, 520, 380, 3], ['text', 230, 140, 'FLIGHT'], ['line', 80, 170, 600, 170, 9], ['text', 110, 230, 'aldt: datetime'], ['text', 110, 290, 'eibt: datetime'], ['text', 110, 350, 'status: string']] },
    { who: 'Research group', items: [['rect', 70, 70, 380, 200, 23], ['text', 130, 125, 'Milestone'], ['rect', 540, 300, 400, 200, 31], ['text', 600, 355, 'Landed (M6)'], ['text', 590, 430, 'update EIBT'], ['line', 300, 270, 600, 300, 5]] },
  ];
  function hookSpread(svg, st, instant) {
    const dur = D(900, instant);
    d3.select('#hook-prose').classed('gone', true);
    st.g.transition().duration(dur).attr('transform', 'translate(120,380) scale(.53)');
    ALT.forEach((a, i) => {
      const g = svg.append('g').attr('class', 'alt').attr('transform', `translate(${710 + i * 590},380) scale(.53)`).attr('opacity', 0);
      g.append('rect').attr('width', 1000).attr('height', 600).attr('rx', 6).attr('fill', '#f4f0e6').attr('transform', `rotate(${i ? 1.1 : -.4} 500 300)`);
      a.items.forEach(d => {
        if (d[0] === 'rect') sketchRect(d[1], d[2], d[3], d[4], d[5]).forEach(p => g.append('path').attr('d', p).attr('fill', 'none').attr('stroke', '#2e2e30').attr('stroke-width', 2.6));
        else if (d[0] === 'line') g.append('path').attr('d', wob(d[1], d[2], d[3], d[4], rnd(d[5]), 3)).attr('fill', 'none').attr('stroke', '#2e2e30').attr('stroke-width', 2.4);
        else g.append('text').attr('x', d[1]).attr('y', d[2]).attr('class', 'hand').text(d[3]);
      });
      g.transition().delay(D(500 + i * 250, instant)).duration(D(600, instant)).attr('opacity', 1);
    });
    ['Implementer A', 'Implementer B', 'Implementer C'].forEach((w, i) =>
      T(svg, 120 + i * 590 + 265, 750, w, 'm22', 'middle').attr('class', 'm22 alt').attr('opacity', 0)
        .transition().delay(D(700 + i * 250, instant)).duration(D(400, instant)).attr('opacity', 1));
  }
  let hookState = null;
  SLIDES['s-hook'] = {
    steps: 1,
    enter() { stop('hook'); const svg = clear('hook-svg'); hookState = hookBuild(svg); },
    step(s, n, instant) {
      stop('hook');
      const svg = sv('hook-svg');
      svg.selectAll('.alt').remove();
      d3.select('#hook-prose').classed('gone', false);
      hookState.g.interrupt().attr('transform', 'translate(800,330)');
      if (n === 0) hookShow(hookState, 99, !instant && !bare());
      else { hookShow(hookState, 99, false); hookSpread(svg, hookState, instant || bare()); }
    },
    leave() { stop('hook'); }
  };

  /* ===================== s-build: the agent's model, element by element ===================== */
  const BUILD = [
    null,
    { k: 1, show: ['TimeQuantity', 'ALDT'], hl: ['ALDT'] },
    { k: 2, hl: ['TimeQuantity.originator'] },
    { k: 3, hl: ['TimeQuantity.accuracy'] },
    { k: 4, show: ['Milestone', 'LandedMilestone'], hl: ['LandedMilestone.calculateEIBT'] },
    { k: 5, hl: ['LandedMilestone.informNetworkOperationsIfTolerated'] },
  ];
  function buildDraw(n, instant) {
    const svg = clear('build-svg'); defs(svg);
    const prose = d3.selectAll('#build-prose span');
    prose.classed('on', false).classed('done', false);
    d3.select('#build-prose').classed('gone', n >= 6);
    const src = document.getElementById('build-src');
    if (n >= 6) return buildWhole(svg, instant, src);
    src.textContent = `Model as generated in ${M.single.run} (the paper's Fig. 2); parameter types omitted. Every element records the milestones that ground it.`;
    if (n === 0) {
      T(svg, 1260, 560, 'model.json', 'm22', 'middle');
      return;
    }
    const shown = new Set(BUILD.slice(1, n + 1).flatMap(b => b.show || []));
    const G = svg.append('g'), boxes = {};
    if (shown.has('TimeQuantity')) boxes.TimeQuantity = uml(G, 1330, 330, 470, { stereo: 'entity', name: 'TimeQuantity', attrs: attrRows('TimeQuantity'), ops: opRows('TimeQuantity') });
    if (shown.has('ALDT')) {
      boxes.ALDT = uml(G, 1440, 720, 250, { stereo: 'entity', name: 'ALDT', attrs: [], ops: [] });
      G.append('line').attr('class', 'gen').attr('data-of', 'ALDT').attr('x1', 1565).attr('y1', 720).attr('x2', 1565).attr('y2', 330 + boxes.TimeQuantity.h).attr('stroke', C.ink).attr('stroke-width', 2).attr('marker-end', 'url(#build-svg-tri)');
    }
    if (shown.has('Milestone')) {
      boxes.Milestone = uml(G, 720, 330, 560, { stereo: 'control', name: 'Milestone', attrs: attrRows('Milestone'), ops: opRows('Milestone') });
      boxes.LandedMilestone = uml(G, 720, 690, 560, { stereo: 'control', name: 'LandedMilestone', attrs: [], ops: opRows('LandedMilestone') });
      G.append('line').attr('class', 'gen').attr('data-of', 'LandedMilestone').attr('x1', 1000).attr('y1', 690).attr('x2', 1000).attr('y2', 330 + boxes.Milestone.h).attr('stroke', C.ink).attr('stroke-width', 2).attr('marker-end', 'url(#build-svg-tri)');
    }
    // fade in what this build adds
    const added = new Set(BUILD[n].show || []);
    G.selectAll('.uml').each(function () {
      const name = d3.select(this).select('.uml-name').text();
      if (added.has(name) && !instant) d3.select(this).attr('opacity', 0).transition().duration(600).attr('opacity', 1);
    });
    // an inheritance arrow joins two boxes, so it appears once both are in
    G.selectAll('.gen').filter(function () { return added.has(this.dataset.of) && !instant; })
      .attr('opacity', 0).transition().delay(500).duration(400).attr('opacity', 1);
    // phrases read so far, and the link for this build
    prose.filter(function () { return +this.dataset.k < BUILD[n].k; }).classed('done', true);
    const cur = prose.filter(function () { return +this.dataset.k === BUILD[n].k; }).classed('on', true).classed('done', true);
    const key = BUILD[n].hl[0], [cls] = key.split('.');
    const wait = instant ? 0 : added.size ? 650 : 150;  // the link waits for the boxes this build fades in
    let target;
    if (key.includes('.')) {
      G.selectAll('.row').filter(function () { return this.dataset.key === key; }).select('.row-hl').transition().delay(wait).duration(D(500, instant)).attr('opacity', .28);
      target = boxes[cls].row(key);
    } else target = { x: boxes[cls].x, y: boxes[cls].y + 20, w: boxes[cls].w, h: 30 };
    const sp = box(cur.node()), pnl = box(document.getElementById('build-prose')), x1 = pnl.x + pnl.w + 4, y1 = sp.y + sp.h / 2, x2 = target.x - 4, y2 = target.y + target.h / 2;
    const path = svg.append('path').attr('d', `M${x1},${y1} C${x1 + 60},${y1} ${x2 - 80},${y2} ${x2},${y2}`)
      .attr('fill', 'none').attr('stroke', C.new).attr('stroke-width', 3).attr('marker-end', 'url(#build-svg-arr)');
    if (!instant) {  // the arrowhead is a marker, which the dash does not hide, so it is added when the line arrives
      const L = path.node().getTotalLength();
      path.attr('marker-end', null).attr('stroke-dasharray', L + ' ' + L).attr('stroke-dashoffset', L)
        .transition().delay(wait).duration(700).attr('stroke-dashoffset', 0).on('end', () => path.attr('marker-end', 'url(#build-svg-arr)'));
    }
  }
  // build 6: the whole model of the same run, one tile per class, by package
  function buildWhole(svg, instant, src) {
    const cls = M.single.classes, pk = d3.groups(cls, c => c.p).sort((a, b) => b[1].length - a[1].length);
    const colW = 1680 / pk.length, focus = new Set(['TimeQuantity', 'ALDT', 'Milestone', 'LandedMilestone']);
    T(svg, 120, 352, `${cls.length} classes in ${pk.length} packages, ${M.single.relationships} relationships`, 't30b');
    pk.forEach(([p, list], i) => {
      const x = 120 + i * colW;
      T(svg, x, 410, p, 'm22');
      list.forEach((c, j) => {
        const y = 426 + j * 29, g = svg.append('g').attr('opacity', instant ? 1 : 0);
        g.append('rect').attr('x', x).attr('y', y).attr('width', colW - 18).attr('height', 25).attr('rx', 4)
          .attr('fill', focus.has(c.n) ? 'rgba(255,159,10,.22)' : C.surf).attr('stroke', focus.has(c.n) ? C.new : C.line);
        g.append('text').attr('x', x + 8).attr('y', y + 18).attr('class', 'm15').style('font-size', '13px').style('fill', focus.has(c.n) ? C.ink : null).text(c.n);
        if (!instant) g.transition().delay(i * 90 + j * 22).duration(300).attr('opacity', 1);
      });
    });
    src.textContent = `All classes of ${M.single.run}, as generated. Highlighted: the four drawn on the previous builds.`;
  }
  SLIDES['s-build'] = { steps: 6, step(s, n, instant) { buildDraw(n, instant || bare()); } };

  /* ===================== s-setup: the four configurations ===================== */
  SLIDES['s-setup'] = {
    steps: 3,
    step(s, n, instant) {
      instant = instant || bare();
      const svg = clear('setup-svg'); defs(svg);
      // scaffold card
      const g = svg.append('g');
      g.append('rect').attr('x', 120).attr('y', 330).attr('width', 600).attr('height', 640).attr('rx', 18).attr('fill', C.surf).attr('stroke', C.line);
      T(g, 150, 380, 'SCAFFOLD', 'm22').style('letter-spacing', '.12em');
      T(g, 150, 440, 'Independent of A-CDM', 'm22').style('fill', C.acc);
      ['Software purpose', "Jacobson's stereotypes", "Larman's and Fowler's", 'conventions'].forEach((t, i) => T(g, 150, 488 + i * 44, t, 't30'));
      T(g, 150, 690, 'From a domain expert', 'm22').style('fill', C.new);
      ['Six packages', 'Four placement rules', 'Two facts on the layout'].forEach((t, i) => T(g, 150, 738 + i * 44, t, 't30'));
      T(g, 150, 900, '100% human-authored', 'm22').style('fill', C.ok);
      T(g, 150, 940, 'each line cites a source or the expert', 't26');
      // configurations
      const row = (y, label, k, draw) => {
        const r = svg.append('g').attr('opacity', instant || n !== k ? 1 : 0);
        T(r, 800, y, label, 't30b');
        draw(r, y);
        if (!instant && n === k) r.transition().duration(600).attr('opacity', 1);
      };
      const roles = ['Analyst', 'Class', 'Attribute', 'Operation', 'Relation', 'Reviewer'];
      row(380, 'Six agents in sequence', 1, (r, y) => roles.forEach((t, i) => {
        const x = 800 + i * 168;
        r.append('rect').attr('x', x).attr('y', y + 24).attr('width', 140).attr('height', 56).attr('rx', 10).attr('fill', C.surf2).attr('stroke', C.acc);
        T(r, x + 70, y + 60, t, 'm20', 'middle').style('fill', C.ink);
        if (i) r.append('line').attr('x1', x - 26).attr('x2', x - 4).attr('y1', y + 52).attr('y2', y + 52).attr('stroke', C.mute).attr('stroke-width', 2).attr('marker-end', 'url(#setup-svg-arr)');
      }));
      row(540, 'One agent, the same six roles as steps', 1, (r, y) => {
        r.append('rect').attr('x', 800).attr('y', y + 24).attr('width', 980).attr('height', 56).attr('rx', 10).attr('fill', C.surf2).attr('stroke', C.ok);
        T(r, 1290, y + 60, roles.map((t, i) => (i + 1) + ' ' + t).join('   '), 'm20', 'middle').style('fill', C.ink);
      });
      if (n >= 2) row(700, 'One agent, high effort', 2, (r, y) => T(r, 800, y + 50, `matches the pipeline's ${PN('outtok:multi:median')}k output tokens`, 't26'));
      if (n >= 3) row(840, 'Probe: no scaffold, no steps', 3, (r, y) => T(r, 800, y + 50, 'the document and the output schema only', 't26'));
      if (n >= 3) T(svg, 1800, 960, `${PN('runs:per')} per scaffolded condition, ${PN('runs:probe')} for the probe`, 'm22', 'end');
      if (n < 1) svg.selectAll('g').filter((d, i) => i > 0).remove();
    }
  };

  /* ===================== s-grade: recall and precision against the document ===================== */
  SLIDES['s-grade'] = {
    steps: 4,
    step(s, n, instant) {
      instant = instant || bare();
      const svg = clear('grade-svg'); defs(svg);
      const fade = (sel, k) => { if (!instant && n === k) sel.attr('opacity', 0).transition().duration(600).attr('opacity', 1); return sel; };
      // the two objects
      const doc = svg.append('g');
      doc.append('rect').attr('x', 120).attr('y', 330).attr('width', 260).attr('height', 200).attr('rx', 10).attr('fill', C.surf).attr('stroke', C.line);
      d3.range(6).forEach(i => doc.append('rect').attr('x', 146).attr('y', 380 + i * 22).attr('width', 150 + (i * 37) % 60).attr('height', 8).attr('fill', '#3a3a40'));
      T(doc, 250, 368, 'Manual', 'm22', 'middle').style('fill', C.ink);
      const mod = svg.append('g');
      mod.append('rect').attr('x', 1540).attr('y', 330).attr('width', 260).attr('height', 200).attr('rx', 10).attr('fill', C.surf).attr('stroke', C.acc);
      [[1566, 384], [1690, 384], [1566, 460], [1690, 460]].forEach(([x, y]) => mod.append('rect').attr('x', x).attr('y', y).attr('width', 86).attr('height', 50).attr('rx', 4).attr('fill', 'none').attr('stroke', C.acc));
      T(mod, 1670, 368, 'Model', 'm22', 'middle').style('fill', C.ink);
      if (n >= 1) {
        const g = fade(svg.append('g'), 1);
        g.append('line').attr('x1', 400).attr('x2', 1520).attr('y1', 395).attr('y2', 395).attr('stroke', C.new).attr('stroke-width', 3).attr('marker-end', 'url(#grade-svg-arr)');
        T(g, 960, 380, 'Recall: how much of the manual does the model hold?', 't30b', 'middle');
        T(g, 960, 440, `${PN('inv:active')} claims from every sentence, fixed before grading`, 't26', 'middle');
      }
      if (n >= 3) {
        const g = fade(svg.append('g'), 3);
        g.append('line').attr('x1', 1520).attr('x2', 400).attr('y1', 500).attr('y2', 500).attr('stroke', C.acc).attr('stroke-width', 3).attr('marker-end', 'url(#grade-svg-arr)');
        T(g, 960, 548, 'Precision: does the manual support each element?', 't30b', 'middle');
      }
      if (n >= 2) {
        // two claims of the recall sample, each held differently by two generated models; both researchers gave each item the same grade
        const g = fade(svg.append('g'), 2), y = 588;
        g.append('rect').attr('x', 120).attr('y', y).attr('width', 1680).attr('height', 348).attr('rx', 16).attr('fill', C.surf).attr('stroke', C.line);
        T(g, 150, y + 42, 'CLAIM', 'm20'); T(g, 740, y + 42, 'MODEL', 'm20'); T(g, 980, y + 42, 'HELD IN THE MODEL AS', 'm20'); T(g, 1770, y + 42, 'BOTH RESEARCHERS', 'm20', 'end');
        const chip = (cy, v, c) => {
          g.append('rect').attr('x', 1696).attr('y', cy - 38).attr('width', 74).attr('height', 54).attr('rx', 27).attr('fill', 'none').attr('stroke', c).attr('stroke-width', 2.5);
          T(g, 1733, cy - 1, v, 't30b', 'middle').style('fill', c);
        };
        const claim = (yy, m, text) => { T(g, 150, yy, m, 'm22'); wrapT(g, 230, yy, '“' + text + '”', 't30', 470, 38); };
        const held = (yy, model, el, v, c) => { T(g, 740, yy, model, 'm20'); T(g, 980, yy, el, 'uml-row').style('fill', c).style('font-size', '20px'); chip(yy + 8, v, c); };
        claim(y + 92, 'M9', 'The flight is introduced into the pre-departure sequence.');
        held(y + 92, 'SIX AGENTS · RUN 05', 'DepartureSequence.addFlight()', '1', C.ok);
        held(y + 150, 'ONE AGENT · RUN 03', 'No insertion operation', '0', C.bad);
        T(g, 1260, y + 150, 'status SEQUENCED', 't26');
        g.append('line').attr('x1', 150).attr('x2', 1770).attr('y1', y + 186).attr('y2', y + 186).attr('stroke', C.line);
        claim(y + 230, 'M14', 'ASAT - Actual start up Approval Time.');
        held(y + 230, 'ONE AGENT · RUN 05', 'class ASAT', '1', C.ok);
        held(y + 288, 'SIX AGENTS · RUN 01', 'Flight.startUpApprovalTime: TimeQuantity', '0.5', C.new);
        T(g, 980, y + 322, 'its description “…approval time values (TSAT, ASAT)…”', 't26');
      }
      if (n >= 4) {
        const g = fade(svg.append('g'), 4);
        T(g, 120, 982, 'Graders', 'm22').style('fill', C.ink);
        T(g, 250, 984, 'two researchers, blind to the configuration  ·  claude-opus-5 and claude-sonnet-5 on the same items', 't30');
      }
    }
  };

  /* ===================== box plots (s-hold, s-scaffold) ===================== */
  // the two researchers pooled (each item's grade is the mean of theirs): line at the mean, whiskers its 95% bootstrap
  // interval, box the middle half of the same bootstrap
  const CONF = [['multi', 'Six agents'], ['single', 'One agent'], ['singlehigh', 'One agent, high effort'], ['noscaffold', 'Probe: no scaffold or steps']];
  function boxPanel(svg, x0, y0, w, metric, confs, dom, ROW) {
    const sx = d3.scaleLinear().domain(dom).range([x0, x0 + w]), g = svg.append('g');
    T(g, x0, y0 - 18, metric === 'recall' ? 'Recall' : 'Precision', 't30b');
    const step = dom[1] - dom[0] > .3 ? .1 : .05;
    d3.range(dom[0], dom[1] + 1e-9, step).forEach(v => {
      g.append('line').attr('x1', sx(v)).attr('x2', sx(v)).attr('y1', y0).attr('y2', y0 + ROW * confs.length).attr('stroke', C.line);
      T(g, sx(v), y0 + ROW * confs.length + 30, v.toFixed(2), 'm20', 'middle');
    });
    confs.forEach(([c], i) => {
      const key = `${metric}:R:${c}`, [lo, hi] = CI(key), [q1, q3] = JSON.parse(PN('box:' + key)), y = y0 + i * ROW + ROW / 2, h = 36;
      const col = c === 'noscaffold' ? C.bad : C.acc, gg = g.append('g');
      gg.append('line').attr('x1', sx(lo)).attr('x2', sx(hi)).attr('y1', y).attr('y2', y).attr('stroke', col).attr('stroke-width', 3);
      [lo, hi].forEach(v => gg.append('line').attr('x1', sx(v)).attr('x2', sx(v)).attr('y1', y - 12).attr('y2', y + 12).attr('stroke', col).attr('stroke-width', 3));
      gg.append('rect').attr('x', sx(q1)).attr('y', y - h / 2).attr('width', Math.max(3, sx(q3) - sx(q1))).attr('height', h).attr('rx', 4)
        .attr('fill', col).attr('fill-opacity', .3).attr('stroke', col).attr('stroke-width', 2.5);
      gg.append('line').attr('x1', sx(N(key))).attr('x2', sx(N(key))).attr('y1', y - h / 2 - 4).attr('y2', y + h / 2 + 4).attr('stroke', C.ink).attr('stroke-width', 4);
      T(gg, sx(hi) + 16, y + 9, PN(key), 'm22').style('fill', col);
    });
    return { g, sx };
  }
  const rowLabels = (svg, x, y0, confs, ROW) => confs.forEach(([, lab], i) => T(svg, x, y0 + i * ROW + ROW / 2 + 11, lab, 't30'));
  SLIDES['s-hold'] = {
    steps: 1,
    step(s, n, instant) {
      instant = instant || bare();
      const svg = clear('hold-svg'), confs = CONF.slice(0, 3), y0 = 370;
      rowLabels(svg, 120, y0, confs, 92);
      boxPanel(svg, 560, y0, 520, 'recall', confs, [.8, 1], 92);
      boxPanel(svg, 1220, y0, 520, 'precision', confs, [.8, 1], 92);
      if (n >= 1) {
        const g = svg.append('g').attr('opacity', instant ? 1 : 0), y = 744;
        const mem = ['attribute', 'operation', 'relationship'].flatMap(k => ['A', 'B'].map(r => `recall:${r}:${k}`)).sort((a, b) => N(a) - N(b));
        g.append('rect').attr('x', 120).attr('y', y).attr('width', 1680).attr('height', 236).attr('rx', 16).attr('fill', C.surf).attr('stroke', C.line);
        T(g, 150, y + 50, `Across all configurations, class recall is ${PN('recall:B:class')} to ${PN('recall:A:class')} and member recall is ${PN(mem[0])} to ${PN(mem[mem.length - 1])}.`, 't30');
        T(g, 150, y + 98, 'Two recurring misses appeared only in descriptions', 't30');
        [['Who provides a time', 'M12', '“Provided by the Aircraft Operator/ Ground Handler.”'],
         ['What a partner does', 'M12', '“ATC refines the pre-departure sequence.”']].forEach(([lab, m, q], i) => {
          const yy = y + 152 + i * 48;
          T(g, 150, yy, lab, 't30b').style('fill', C.new);
          T(g, 520, yy, m, 'm22');
          T(g, 590, yy, q, 't30');
        });
        if (!instant) g.transition().duration(600).attr('opacity', 1);
      }
    }
  };
  SLIDES['s-scaffold'] = {
    steps: 2,
    step(s, n, instant) {
      instant = instant || bare();
      const svg = clear('scaf-svg'), y0 = 350;
      rowLabels(svg, 120, y0, CONF, 88);
      boxPanel(svg, 520, y0, 520, 'recall', CONF, [.5, 1], 88);
      const x = 1240, sm = M.single, ns = M.noscaffold;
      if (n >= 1) {
        const g = svg.append('g').attr('opacity', instant || n > 1 ? 1 : 0);
        T(g, x, 380, 'Median per run', 'm22');
        const rows = [['Classes', 'classes'], ['Operations', 'ops'], ['Bare timestamps', 'S3']];
        const sx = d3.scaleLinear().domain([0, 60]).range([0, 330]);
        rows.forEach(([lab, k], i) => {
          const y = 430 + i * 110, a = N(k + ':single:median'), b = N(k + ':noscaffold:median');
          T(g, x, y, lab, 't30');
          g.append('rect').attr('x', x).attr('y', y + 16).attr('height', 24).attr('width', Math.max(3, sx(a))).attr('fill', C.ok);
          T(g, x + Math.max(3, sx(a)) + 12, y + 36, PN(k + ':single:median') + ' one agent', 'm20');
          g.append('rect').attr('x', x).attr('y', y + 46).attr('height', 24).attr('width', Math.max(3, sx(b))).attr('fill', C.bad);
          T(g, x + Math.max(3, sx(b)) + 12, y + 66, PN(k + ':noscaffold:median') + ' probe', 'm20');
        });
        if (!instant && n === 1) g.transition().duration(600).attr('opacity', 1);
      }
      if (n >= 2) {
        // one time, three ways: what the manual says, what the scaffolded model keeps, what the probe keeps
        const g = svg.append('g').attr('opacity', instant ? 1 : 0), y = 822;
        const sup = (sm.gen.find(([a]) => a === 'ALDT') || [])[1], tq = sm.detail[sup].a.map(a => a[0]);
        const nsType = (ns.detail.Flight.a.find(a => a[0] === 'aldt') || [])[1], scType = (sm.detail.Flight.a.find(a => a[0] === 'aldt') || [])[1];
        T(g, 120, y - 22, 'One landing time becomes a class in the scaffolded example and a timestamp in the probe', 't30b');
        g.append('rect').attr('x', 120).attr('y', y).attr('width', 1680).attr('height', 170).attr('rx', 16).attr('fill', C.surf).attr('stroke', C.line);
        [800, 1320].forEach(xx => g.append('line').attr('x1', xx).attr('x2', xx).attr('y1', y + 18).attr('y2', y + 152).attr('stroke', C.line));
        T(g, 150, y + 38, 'THE MANUAL, MILESTONE 6', 'm20');
        T(g, 150, y + 84, '“Provided by ATC system or by ACARS”', 't26');
        wrapT(g, 150, y + 122, '“Data is available with an accuracy of +/- 1 minute.”', 't26', 620, 32);
        T(g, 830, y + 38, `ONE AGENT, ${sm.run.replace('single/', '').toUpperCase().replace('_', ' ')}`, 'm20').style('fill', C.ok);
        T(g, 830, y + 84, `aldt: ${scType}`, 'uml-row').style('font-size', '24px').style('fill', C.ink);
        wrapT(g, 830, y + 122, `a ${sup}: ${tq.join(', ')}`, 't26', 460, 32);
        T(g, 1350, y + 38, `PROBE, ${ns.run.replace('noscaffold/', '').toUpperCase().replace('_', ' ')}`, 'm20').style('fill', C.bad);
        T(g, 1350, y + 84, `aldt: ${nsType}`, 'uml-row').style('font-size', '24px').style('fill', C.ink);
        wrapT(g, 1350, y + 122, 'a bare timestamp: no source, no accuracy', 't26', 420, 32);
        if (!instant) g.transition().duration(600).attr('opacity', 1);
      }
    }
  };

  /* ===================== s-race: Pekora's six-agent relay against Marine ===================== */
  function nousagi(ctx, x, y, s, ph) {                 // Pekora's fan-rabbits, small white bunnies
    ctx.save(); ctx.translate(x, y - Math.abs(Math.sin(ph)) * 6 * s); ctx.scale(s, s);
    ctx.fillStyle = '#f4f6fb'; ctx.strokeStyle = '#b9cbe6'; ctx.lineWidth = 1.5;
    [-1, 1].forEach(d => { ctx.beginPath(); ctx.ellipse(d * 7, -34, 5, 13, d * .2, 0, 7); ctx.fill(); ctx.stroke(); });
    ctx.beginPath(); ctx.ellipse(0, -12, 17, 14, 0, 0, 7); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#2a0d14'; [-6, 6].forEach(d => { ctx.beginPath(); ctx.arc(d, -14, 2.2, 0, 7); ctx.fill(); });
    ctx.fillStyle = '#ff8fa3'; ctx.beginPath(); ctx.arc(0, -9, 1.8, 0, 7); ctx.fill();
    ctx.restore();
  }
  const RACE_MS = 10000;                                   // the pipeline's 13 minutes, played in 10 s
  const COIN = 8;                                          // coins per US$ of list-price cost
  function coins(ctx, x, y, n) {
    for (let c = 0; c < n; c++) { ctx.fillStyle = '#f2c230'; ctx.strokeStyle = '#a77d10'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.ellipse(x, y - c * 7, 15, 5, 0, 0, 7); ctx.fill(); ctx.stroke(); }
  }
  // Pekora carries the model down the line: a short run to each station, then a wait while that agent works
  function pekoraAt(prog, xs, finish) {
    if (prog >= 1) return { x: finish, run: false, at: -1 };
    const i = Math.min(5, Math.floor(prog * 6)), u = prog * 6 - i, from = i ? xs[i - 1] - 56 : 160, to = xs[i] - 56;
    const lerp = (a, b, t) => a + (b - a) * d3.easeQuadInOut(Math.min(1, Math.max(0, t)));
    if (u < .22) return { x: lerp(from, to, u / .22), run: true, at: -1 };
    if (i === 5 && u > .82) return { x: lerp(to, finish, (u - .82) / .18), run: true, at: -1 };
    return { x: to, run: false, at: i };
  }
  function drawRace(ctx, now, prog) {
    ctx.clearRect(0, 0, 1920, 1080);
    const L = 120, R = 1260, multi = N('minutes:multi:median'), single = N('minutes:single:median'), finish = R - 52;
    [470, 790].forEach(y => {
      ctx.fillStyle = 'rgba(255,255,255,.045)'; ctx.fillRect(L, y - 80, R - L, 120);
      ctx.strokeStyle = '#e9c46a'; ctx.setLineDash([26, 18]); ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(L, y + 40); ctx.lineTo(R, y + 40); ctx.stroke(); ctx.setLineDash([]);
    });
    ctx.strokeStyle = C.ink; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(R, 380); ctx.lineTo(R, 860); ctx.stroke();
    ctx.fillStyle = C.mute; ctx.font = `500 20px ${MONO}`; ctx.textAlign = 'center'; ctx.fillText('model done', R, 892);
    // clock: minutes elapsed in the race
    const mins = Math.min(multi, prog * multi);
    ctx.textAlign = 'right'; ctx.fillStyle = C.ink; ctx.font = `700 40px ${MONO}`; ctx.fillText(mins.toFixed(1) + ' min', R - 12, 336);
    const roles = ['Analyst', 'Class', 'Attribute', 'Operation', 'Relation', 'Reviewer'], xs = roles.map((r, i) => L + 110 + i * 165);
    const pk = pekoraAt(prog, xs, finish);
    roles.forEach((r, i) => {
      const on = pk.at === i;
      ctx.fillStyle = on ? C.ink : C.mute; ctx.font = `500 20px ${MONO}`; ctx.textAlign = 'center'; ctx.fillText(r, xs[i], 534);
      nousagi(ctx, xs[i], 504, 1.4, on ? now / 120 : 0);
    });
    // the attribute agent copies accuracy onto every time class while Pekora waits at its station
    const stamps = Math.min(+PN('accuracycopies'), Math.max(0, Math.floor((prog * 6 - 2.25) * 16)));
    for (let k = 0; k < stamps; k++) {
      const col = k % 4, rw = Math.floor(k / 4);
      ctx.save(); ctx.translate(xs[2] + 54 + col * 100, 318 + rw * 32); ctx.rotate(((k * 37) % 11 - 5) * .025);
      ctx.strokeStyle = C.bad; ctx.lineWidth = 2; ctx.strokeRect(-48, -15, 96, 27); ctx.fillStyle = C.bad; ctx.font = `600 16px ${MONO}`; ctx.textAlign = 'center';
      ctx.fillText('accuracy', 0, 4); ctx.restore();
    }
    if (stamps) { ctx.fillStyle = C.bad; ctx.font = `600 22px ${MONO}`; ctx.textAlign = 'left'; ctx.fillText(`accuracy copied into ${stamps} subclasses (one run in ${PN('runs:per')})`, xs[2], 290); }
    // Pekora, the model under her arm and the bill growing with every agent she visits
    const bob = pk.run ? Math.abs(Math.sin(now / 110)) * 6 : Math.abs(Math.sin(now / 400)) * 2;
    coins(ctx, pk.x - 50, 508, Math.round(N('cost:multi:median') * COIN * Math.min(1, prog)));
    // once Marine is home and Pekora is not: > < eyes, sweat, and a shaking ハヤク！ (hurry up!)
    const ps = Math.min(1, prog * multi / single), mx = 160 + ps * (finish - 160), run = ps < 1 && prog > 0, panic = ps >= 1 && prog < 1;
    Chibi.draw(ctx, 'pekora', pk.x, 512, 1.1, { face: 1, bob, eyes: prog >= 1 ? 'happy' : panic || pk.at === 2 ? 'squint' : 'open', mouth: 'open',
      sweat: panic ? (now / 450) % 1 : 0,
      armR: pk.run ? .9 : panic ? 2.9 + Math.sin(now / 70) * .3 : 2.4, armL: pk.run ? -.4 : panic ? 2.9 - Math.sin(now / 70) * .3 : 2.4,
      legL: pk.run ? Math.max(0, Math.sin(now / 110)) * 6 : 0, legR: pk.run ? Math.max(0, -Math.sin(now / 110)) * 6 : 0 });
    ctx.fillStyle = C.acc; ctx.fillRect(pk.x + 18, 452 - bob, 44, 26); ctx.fillStyle = C.ink; ctx.font = `600 13px ${MONO}`; ctx.textAlign = 'center'; ctx.fillText('model', pk.x + 40, 470 - bob);
    if (panic) {
      const jx = Math.sin(now / 37) * 2.5, jy = Math.cos(now / 43) * 2, bx0 = pk.x + 62 + jx, by0 = 404 + jy;
      ctx.fillStyle = '#fff'; ctx.strokeStyle = C.bad; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.roundRect(bx0, by0, 132, 44, 12); ctx.fill(); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(bx0 + 14, by0 + 42); ctx.lineTo(bx0 - 8, by0 + 58); ctx.lineTo(bx0 + 32, by0 + 42); ctx.closePath(); ctx.fill();
      ctx.beginPath(); ctx.moveTo(bx0 + 14, by0 + 44); ctx.lineTo(bx0 - 8, by0 + 58); ctx.lineTo(bx0 + 32, by0 + 44); ctx.stroke();
      ctx.fillStyle = C.bad; ctx.font = '800 27px "Yu Gothic UI", "Yu Gothic", "Hiragino Sans", "Noto Sans JP", "Meiryo", sans-serif'; ctx.textAlign = 'center';
      ctx.fillText('ハヤク！', bx0 + 66, by0 + 32);
    }
    // one agent covers the same distance in 5/13 of the time, for a third of the coins
    coins(ctx, mx - 56, 826, Math.round(N('cost:single:median') * COIN * ps));
    Chibi.draw(ctx, 'marine', mx, 830, 1.5, { face: 1, bob: run ? Math.abs(Math.sin(now / 110)) * 6 : Math.abs(Math.sin(now / 400)) * 2, eyes: run ? 'open' : 'happy',
      armR: run ? .9 : 2.8, armL: run ? -.4 : 2.8, legL: run ? Math.max(0, Math.sin(now / 110)) * 6 : 0, legR: run ? Math.max(0, -Math.sin(now / 110)) * 6 : 0 });
    if (ps >= 1) { ctx.fillStyle = C.ok; ctx.font = `700 30px ${MONO}`; ctx.textAlign = 'right'; ctx.fillText(`done at ${single} min`, mx - 90, 780); }
  }
  let raceRan = false;                                     // the race plays once; going back and forth shows it finished
  SLIDES['s-race'] = {
    steps: 3,
    step(s, n, instant) {
      const ctx = document.getElementById('cv-race').getContext('2d');
      unloop('race');
      if (bare()) { drawRace(ctx, 0, n >= 1 ? 1 : 0); return; }
      if (n === 0) { raceRan = false; loop('race', e => drawRace(ctx, e, 0)); return; }
      const animate = n === 1 && !instant && !raceRan, t0 = performance.now();
      raceRan = true;
      loop('race', () => { const now = performance.now(); drawRace(ctx, now, animate ? Math.min(1, (now - t0) / RACE_MS) : 1); });
    },
    leave() { unloop('race'); }
  };

  /* ===================== s-graders ===================== */
  SLIDES['s-graders'] = {
    steps: 3,
    step(s, n, instant) {
      instant = instant || bare();
      const svg = clear('grd-svg'), tot = N('jointdown:recall:n'), x0 = 560, grow = (sel, w, k) =>
        (!instant && n === k) ? sel.attr('width', 0).transition().delay(300).duration(900).ease(d3.easeCubicOut).attr('width', w) : sel.attr('width', w);
      // bar chart 1: of the claims both researchers marked down, how many each model grader gave full marks
      const sx = d3.scaleLinear().domain([0, tot]).range([0, 900]);
      T(svg, 120, 360, `The ${tot} recall claims both researchers graded 0.5 or 0: how many got full marks?`, 't30b');
      d3.range(0, tot + 1, 7).forEach(v => {
        svg.append('line').attr('x1', x0 + sx(v)).attr('x2', x0 + sx(v)).attr('y1', 386).attr('y2', 516).attr('stroke', C.line);
        T(svg, x0 + sx(v), 546, v, 'm20', 'middle');
      });
      [['claude-opus-5', 'opusfull'], ['claude-sonnet-5', 'sonnetfull']].forEach(([who, k], i) => {
        const y = 400 + i * 60, v = N('jointdown:recall:' + k);
        T(svg, 120, y + 32, who, 't30');
        grow(svg.append('rect').attr('x', x0).attr('y', y).attr('height', 44).attr('rx', 4).attr('fill', C.mute), n >= 1 ? sx(v) : 0, 1);
        if (n >= 1) {
          const lab = T(svg, x0 + sx(v) + 16, y + 31, `${v} of ${tot}`, 'm22').style('fill', C.ink);
          if (!instant && n === 1) lab.attr('opacity', 0).transition().delay(1100).duration(300).attr('opacity', 1);
        }
      });
      svg.append('line').attr('x1', x0).attr('x2', x0).attr('y1', 386).attr('y2', 516).attr('stroke', C.ink);
      // bar chart 2: where the generosity lands, the no-scaffold models that hold the least
      if (n >= 2) {
        const g = svg.append('g').attr('opacity', instant || n > 2 ? 1 : 0), ex = d3.scaleLinear().domain([0, 1]).range([0, 900]);
        const sg = k => PN(k).replace(/\$/g, '');
        T(g, 120, 610, 'Recall of the probe models by grader', 't30b');
        [0, .25, .5, .75, 1].forEach(v => {
          g.append('line').attr('x1', x0 + ex(v)).attr('x2', x0 + ex(v)).attr('y1', 630).attr('y2', 786).attr('stroke', v === 0 ? C.ink : C.line);
          T(g, x0 + ex(v), 812, v.toFixed(2), 'm20', 'middle');
        });
        [['Researchers', 'R', C.acc], ['claude-opus-5', 'opus', C.mute], ['claude-sonnet-5', 'sonnet', C.mute]].forEach(([lab, k, col], i) => {
          const key = `recall:${k}:noscaffold`, y = 640 + i * 48;
          T(g, 120, y + 28, lab, 't30');
          g.append('rect').attr('x', x0).attr('y', y + 6).attr('height', 32).attr('width', ex(N(key))).attr('rx', 3).attr('fill', col);
          T(g, x0 + ex(N(key)) + 16, y + 30, PN(key), 'm22').style('fill', C.ink);
        });
        T(g, 120, 862, `Pooled scaffolded scores differ by ${sg('gen:recall:scaffolded:min')} to ${sg('gen:recall:scaffolded:max')}. Probe scores are ${sg('gen:recall:noscaffold:min')} to ${sg('gen:recall:noscaffold:max')} higher.`, 't30');
        if (!instant && n === 2) g.transition().duration(600).attr('opacity', 1);
      }
      if (n >= 3) {
        const g = svg.append('g').attr('opacity', instant ? 1 : 0);
        T(g, 120, 930, `Models: US$${PN('judgecost:total')} and ${PN('judgeminutes:total')} min for all ${PN('items:all')} items. People: ${PN('hours:min')} to ${PN('hours:max')} hours each per metric.`, 't30');
        T(g, 120, 978, 'Let a model screen everything; have a person grade a sample, above all of recall', 't30b').style('fill', C.new);
        if (!instant) g.transition().duration(600).attr('opacity', 1);
      }
    }
  };

  /* ===================== s-engineer: from drawing by hand to reviewing a generated model ===================== */
  // step 0 the hand sketch draws itself; 1 the generated classes cascade in; 2 a review pass marks roughly one in seven
  SLIDES['s-engineer'] = {
    steps: 3,
    step(s, n, instant) {
      instant = instant || bare();
      const svg = clear('eng-svg'); defs(svg);
      const fresh = k => !instant && n === k;
      // the sketch, as on slide 2, drawn stroke by stroke when the slide opens
      T(svg, 170, 30, 'drawing by hand', 'm20', 'middle');
      const sk = svg.append('g').attr('transform', 'translate(0,40) scale(.34)');
      sk.append('rect').attr('width', 1000).attr('height', 600).attr('rx', 8).attr('fill', '#f4f0e6');
      let t = 0;
      HOOK.forEach(a => a.draw.forEach(d => {
        if (d[0] === 'rect') sketchRect(d[1], d[2], d[3], d[4], d[5]).forEach(p => {
          const path = sk.append('path').attr('d', p).attr('fill', 'none').attr('stroke', '#2e2e30').attr('stroke-width', 3);
          if (fresh(0)) {
            const L = path.node().getTotalLength();
            path.attr('stroke-dasharray', L).attr('stroke-dashoffset', L).transition().delay(t).duration(180).ease(d3.easeLinear).attr('stroke-dashoffset', 0);
            t += 140;
          }
        });
        else if (d[0] === 'text' || d[0] === 'note') {
          const tx = sk.append('text').attr('x', d[1]).attr('y', d[2]).attr('class', 'hand').text(d[3]);
          if (fresh(0)) { tx.attr('opacity', 0).transition().delay(t).duration(250).attr('opacity', 1); t += 160; }
        }
      }));
      if (n < 1) return;
      // the generated model: one box per class of the single agent's run
      const arrow = svg.append('line').attr('x1', 360).attr('x2', 420).attr('y1', 140).attr('y2', 140).attr('stroke', C.new).attr('stroke-width', 4).attr('marker-end', 'url(#eng-svg-arr)');
      const head = T(svg, 600, 30, n >= 2 ? 'reviewing a generated model' : `generated in ${PN('minutes:single:median')} min`, 'm20', 'middle');
      if (fresh(1)) { arrow.attr('opacity', 0).transition().duration(300).attr('opacity', 1); head.attr('opacity', 0).transition().duration(300).attr('opacity', 1); }
      const cls = M.single.classes, cols = 5, w = 64;
      cls.forEach((c, i) => {
        const x = 440 + (i % cols) * w, y = 40 + Math.floor(i / cols) * 34, flag = i % 7 === 3;
        const r = svg.append('rect').attr('x', x).attr('y', y).attr('width', w - 8).attr('height', 26).attr('rx', 4).attr('fill', C.surf).attr('stroke', C.acc).attr('stroke-width', 1.5);
        if (fresh(1)) r.attr('opacity', 0).transition().delay(200 + i * 28).duration(200).attr('opacity', 1);
        if (n >= 2) {
          const end = sel => sel.attr('stroke', flag ? C.new : C.ok).attr('fill', flag ? C.new : C.surf).attr('fill-opacity', flag ? .55 : 1).attr('stroke-width', flag ? 3 : 1.5);
          if (fresh(2)) end(r.transition().delay(200 + i * 45).duration(220)); else end(r);
        }
      });
      if (n >= 2) {
        const y = 40 + Math.ceil(cls.length / cols) * 34 + 30, g = svg.append('g');
        g.append('rect').attr('x', 440).attr('y', y - 16).attr('width', 22).attr('height', 18).attr('rx', 3).attr('fill', C.surf).attr('stroke', C.ok).attr('stroke-width', 1.5);
        T(g, 470, y, 'keep', 'm20');
        g.append('rect').attr('x', 560).attr('y', y - 16).attr('width', 22).attr('height', 18).attr('rx', 3).attr('fill', C.new).attr('fill-opacity', .55).attr('stroke', C.new).attr('stroke-width', 3);
        T(g, 590, y, 'example only', 'm20');
        if (fresh(2)) g.attr('opacity', 0).transition().delay(200 + cls.length * 45).duration(300).attr('opacity', 1);
      }
    }
  };

  /* ===================== s-close ===================== */
  function drawClose(ctx, t) {
    ctx.clearRect(0, 0, 1920, 1080);
    const b = k => Math.abs(Math.sin(t / 300 + k)) * 6;
    Chibi.draw(ctx, 'marine', 1440, 900, 2.6, { face: -1, bob: b(0), armR: 2.6 + Math.sin(t / 250) * .3, armL: .4, eyes: 'happy' });
    Chibi.draw(ctx, 'pekora', 1680, 900, 2.4, { face: -1, bob: b(1.3), armR: 2.7, armL: 2.7 + Math.sin(t / 230) * .3, eyes: 'happy', mouth: 'open' });
    [1250, 1330, 1810].forEach((x, i) => nousagi(ctx, x, 905, 1.5, t / 160 + i));
  }
  SLIDES['s-close'] = {
    enter() {
      const ctx = document.getElementById('cv-close').getContext('2d');
      if (bare()) { drawClose(ctx, 0); return; }
      loop('close', e => drawClose(ctx, e));
    },
    leave() { unloop('close'); }
  };
})();
