// node render.mjs check                文字の重なり・はみ出しと、描き直しても同じ絵になるかを調べる
// node render.mjs shots 3,10,25 [名前]  静止画 → _generated/<名前>/
// node render.mjs sheet 3 [名前]        3秒ごとの一覧 → _generated/<名前>/(目視用)
// node render.mjs video [fps] [名前]    全編(1080p)→ _generated/<名前>.mp4
// node render.mjs web [名前]            全編を720pに縮める(ページ用)→ _generated/<名前>_web.mp4
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import {fileURLToPath} from 'node:url'; import {spawn} from 'node:child_process'; import {chromium} from 'playwright-core';
const dir = path.dirname(fileURLToPath(import.meta.url)), out = path.join(dir, '_generated'), name = JSON.parse(fs.readFileSync(path.join(dir, 'viz.json'))).name, [, , mode, arg, sub] = process.argv;
const usage = () => { console.log(fs.readFileSync(fileURLToPath(import.meta.url), 'utf8').split('\n').filter(l => l.startsWith('//')).join('\n')); process.exit(1); };
if (!['check', 'shots', 'sheet', 'video', 'web'].includes(mode) || (mode == 'shots' && !arg)) usage();
fs.mkdirSync(out, {recursive: true}); const ff = a => spawn('ffmpeg', ['-y', '-loglevel', 'error', ...a], {stdio: ['pipe', 'inherit', 'inherit']}), wait = p => new Promise((r, j) => p.on('close', c => c ? j(Error('ffmpeg が失敗した')) : r()));
if (mode == 'web') {   // ページとチャットに載せられる大きさ(28MB)に収まるまで、圧縮を強める
  const v = arg || name, f = `${out}/${v}_web.mp4`; let mb;
  for (const crf of [23, 26, 29, 32]) { await wait(ff(['-i', `${out}/${v}.mp4`, '-vf', 'scale=1280:-2', '-c:v', 'libx264', '-preset', 'veryslow', '-tune', 'animation', '-crf', crf + '', '-c:a', 'copy', '-movflags', '+faststart', f])); mb = fs.statSync(f).size / 1048576; console.log(`${v}_web.mp4`, mb.toFixed(1) + 'MB', '圧縮', crf); if (mb < 28) break; }
  if (mb >= 28) { console.log('28MB に収まらなかった。動画を短くするか、分ける'); process.exit(1); } process.exit(); }
if (mode == 'video' && !fs.existsSync(out + '/audio.wav')) { console.error('_generated/audio.wav が無い。先に uv run make_audio.py'); process.exit(1); }

const type = {html: 'text/html', js: 'text/javascript', json: 'application/json'}; let sink;
const sv = http.createServer((q, r) => {
  if (q.method == 'POST') { const b = []; q.on('data', d => b.push(d)); q.on('end', async () => { await sink(Buffer.concat(b)); r.end('ok'); }); return; }
  const f = path.join(dir, path.normalize(q.url.split('?')[0])); if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404); return r.end(); }
  r.writeHead(200, {'content-type': (type[f.split('.').pop()] || 'application/octet-stream') + ';charset=utf-8'}); fs.createReadStream(f).pipe(r);
}).listen(0, '127.0.0.1'); await new Promise(r => sv.on('listening', r));
const b = await chromium.launch({channel: 'chrome', headless: true, args: [...(process.platform == 'darwin' ? ['--use-angle=metal'] : []), '--enable-gpu', '--ignore-gpu-blocklist']}), p = await b.newPage({viewport: {width: 1920, height: 1080}}); let errors = 0;
p.on('console', m => ['error', 'warning'].includes(m.type()) && !m.location().url.endsWith('favicon.ico') && console.log('[page]', m.text().slice(0, 600))); p.on('pageerror', e => { errors++; console.log('[err]', e.message, e.stack); });
await p.goto(`http://127.0.0.1:${sv.address().port}/render.html`); await p.waitForFunction('window.ready', null, {timeout: 60000}).catch(() => { console.error('画面を用意できなかった(上のエラーを見る)'); process.exit(1); });
const D = await p.evaluate('D'); console.log('GPU', await p.evaluate('gpu'), '長さ', D);
const t0 = Date.now(), sec = () => ((Date.now() - t0) / 1000).toFixed(0) + '秒';
if (mode == 'check') {
  const txt = await p.evaluate('checkText()'), rep = await p.evaluate('checkRepeat()'); console.log(txt.length ? txt.join('\n') : '文字: 重なり・はみ出しなし'); console.log(rep.length ? '同じ時刻なのに絵が変わる(前のコマに頼った動きがある):\n' + rep.join('\n') : '描き直し: 同じ絵になる'); errors += txt.length + rep.length;
} else if (mode == 'shots') {
  const d = path.join(out, sub || 'shots'); fs.mkdirSync(d, {recursive: true}); for (const t of arg.split(',').map(Number)) { sink = async x => fs.writeFileSync(`${d}/${t.toFixed(1).padStart(5, '0')}.jpg`, x); await p.evaluate(t => shot(t, .9), t); } console.log(d);
} else if (mode == 'sheet') {
  const d = path.join(out, sub || 'sheet'), step = +arg || 3, ts = []; fs.mkdirSync(d, {recursive: true}); for (let t = step / 2; t < D; t += step) ts.push(t);
  for (let i = 0; i < ts.length; i += 16) { sink = async x => fs.writeFileSync(`${d}/${String(i / 16 + 1).padStart(2, '0')}.jpg`, x); await p.evaluate(a => sheet(a), ts.slice(i, i + 16)); } console.log(d, Math.ceil(ts.length / 16) + '枚');
} else {
  const fps = +arg || 30, n = Math.floor(D * fps), f = `${out}/${sub || name}.mp4`, x = ff(['-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', fps, '-i', '-', '-i', out + '/audio.wav', '-vf', 'scale=in_range=full:out_range=tv:out_color_matrix=bt709', '-c:v', 'libx264', '-preset', 'slow', '-crf', '19', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', f]), done = wait(x);
  sink = d => new Promise(r => x.stdin.write(d) ? r() : x.stdin.once('drain', r));
  for (let i = 0; i < n; i++) { await p.evaluate(t => shot(t, .96), i / fps); if (i % 300 == 0) console.log(i, '/', n, sec()); } x.stdin.end(); await done; console.log(f, (fs.statSync(f).size / 1048576).toFixed(1) + 'MB', sec());
}
await b.close(); sv.close(); process.exitCode = errors ? 1 : 0;
