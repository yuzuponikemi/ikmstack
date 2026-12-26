// node draft_timing.mjs    声ができる前に、字数から仮の timing.json を作る(映像づくりを先に進めるため)
// 声を作ると、make_audio.py が本物の timing.json で置き換える
import fs from 'node:fs';
const N = JSON.parse(fs.readFileSync('narration.json', 'utf8')), CPS = 6.8, lines = {}; let t = 1.6, ch = null;
for (const [k, s] of N) { if (ch) t += ch == k[0] ? .45 : 1.15; ch = k[0]; const e = t + s.length / CPS; lines[k] = [+t.toFixed(3), +e.toFixed(3), s]; t = e; }
fs.writeFileSync('timing.json', JSON.stringify({duration: +(t + 7).toFixed(3), lines}, null, 1)); console.log('仮の長さ', (t + 7).toFixed(1) + '秒');
