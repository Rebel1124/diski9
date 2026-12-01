// CP5.4 browser checks for the milestone strip (record §15.77): run serve.py first (see it).
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); let fail = 0;
  const ok = (c, m) => { if (!c) { fail++; console.log('FAIL', m); } };
  for (const width of [390, 768, 1280]) {
    const p = await b.newPage({ viewport: { width, height: 900 } });
    await p.goto('http://127.0.0.1:8774/'); await p.waitForSelector('.ms'); await p.waitForTimeout(500);
    const r = await p.evaluate(() => {
      const strips = [...document.querySelectorAll('.ms')].map(s => {
        const t = s.querySelector('.ms-track').getBoundingClientRect();
        const ticks = [...s.querySelectorAll('.ms-tick')].map(k => {
          const b = k.getBoundingClientRect(); return (b.left + b.width / 2 - t.left) / t.width; });
        const fill = s.querySelector('.ms-fill').getBoundingClientRect().width / t.width;
        return { ticks, fill, on: s.querySelectorAll('.ms-tick.on').length,
                 checks: s.querySelectorAll('.ms-tick.on .ic-check').length,
                 offChecks: s.querySelectorAll('.ms-tick:not(.on) .ic-check').length,
                 aria: s.querySelector('.ms-track').getAttribute('aria-label'),
                 title: s.querySelector('.ms-now').innerText.trim(),
                 muted: s.querySelector('.ms-now').classList.contains('none') };
      });
      return { strips, over: document.documentElement.scrollWidth - innerWidth,
               body: document.body.innerText };
    });
    ok(r.over === 0, `${width}: horizontal overflow ${r.over}`);
    for (const s of r.strips) {
      const exp = [0.3, 0.6, 1.0];
      s.ticks.forEach((x, i) => ok(Math.abs(x - exp[i]) < 0.01, `${width}: tick ${i} at ${x.toFixed(3)}`));
      ok(s.on === s.checks && s.offChecks === 0, `${width}: check marks only on reached markers`);
      ok(/milestone points/.test(s.aria), `${width}: track has a text label`);
    }
    const [zero, exact, all] = r.strips;
    ok(zero.muted && zero.title.startsWith('Armchair Analyst') && zero.on === 0 && zero.fill < 0.01, `${width}: zero state`);
    ok(!exact.muted && exact.on === 2 && Math.abs(exact.fill - 0.6) < 0.01, `${width}: 300 at 60%`);
    ok(all.on === 3 && Math.abs(all.fill - 1) < 0.01 && /500 of 500/.test(all.aria), `${width}: above 500 capped`);
    ok(r.body.includes('640 pts') && r.body.includes('All three milestones reached'), `${width}: 640 pts unaltered`);
    ok(r.body.includes('Final milestone for this championship') && r.body.includes('Based on the last published standings.'), `${width}: completed/review`);
    console.log(width, 'strips', r.strips.length, 'ticks', r.strips[1].ticks.map(x => x.toFixed(3)).join(','), 'overflow', r.over);
  }
  await b.close(); console.log(fail ? `FAILED ${fail}` : 'ALL BROWSER CHECKS PASSED'); process.exit(fail ? 1 : 0);
})();
