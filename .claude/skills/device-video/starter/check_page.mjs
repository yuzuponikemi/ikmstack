// node check_page.mjs   index.html を PC とスマホの幅で開き、全場面の画像を _generated/page/ に出す。はみ出し・速さ・エラーも表示
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import {fileURLToPath} from 'node:url'; import {chromium} from 'playwright-core';
const dir = path.dirname(fileURLToPath(import.meta.url)), out = path.join(dir, '_generated/page'), name = JSON.parse(fs.readFileSync(path.join(dir, 'viz.json'))).name;
const type = {html: 'text/html', js: 'text/javascript', json: 'application/json', mp4: 'video/mp4', jpg: 'image/jpeg'}; fs.mkdirSync(out, {recursive: true});
const sv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u == '/') u = '/index.html'; const f = u == '/video.mp4' ? path.join(dir, `_generated/${name}_web.mp4`) : path.join(dir, path.normalize(u)); if (!f.startsWith(dir) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); } r.writeHead(200, {'content-type': type[f.split('.').pop()] || 'application/octet-stream'}); fs.createReadStream(f).pipe(r); }).listen(0, '127.0.0.1'); await new Promise(r => sv.on('listening', r));
const b = await chromium.launch({channel: 'chrome', headless: true, args: [...(process.platform == 'darwin' ? ['--use-angle=metal'] : []), '--ignore-gpu-blocklist']}); let bad = 0;
for (const [n, w, h] of [['pc', 1280, 860], ['sp', 390, 800]]) {
  const p = await b.newPage({viewport: {width: w, height: h}, deviceScaleFactor: n == 'sp' ? 2 : 1});
  p.on('console', m => { if (m.type() == 'error' && !m.location().url.endsWith('favicon.ico')) { bad++; console.log(n, m.text().slice(0, 300), m.location().url); } }); p.on('pageerror', e => { bad++; console.log(n, e.message, e.stack); });
  await p.goto(`http://127.0.0.1:${sv.address().port}/`); await p.waitForFunction('window.ready', null, {timeout: 40000}); await p.waitForTimeout(800); await p.screenshot({path: `${out}/${n}_top.png`});
  const over = await p.evaluate('document.documentElement.scrollWidth-innerWidth'); if (over > 0) bad++; console.log(n, '横はみ出し', over); await p.evaluate("document.getElementById('st').scrollIntoView()");
  for (let i = 0; i < await p.evaluate('count'); i++) { await p.evaluate(i => pick(i), i); await p.waitForTimeout(1500); await p.screenshot({path: `${out}/${n}_${i}.png`}); }
  if (n == 'pc') console.log('1秒あたりのコマ数', await p.evaluate(() => new Promise(r => { let c = 0; const s = performance.now(), f = () => { c++; performance.now() - s > 2000 ? r(c / 2) : requestAnimationFrame(f); }; f(); })));
}
console.log(out); await b.close(); sv.close(); process.exitCode = bad ? 1 : 0;
