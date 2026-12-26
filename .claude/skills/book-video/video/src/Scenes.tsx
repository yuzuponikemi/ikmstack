import {random, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Visual} from './types';

const RED = '#cf4436', BLUE = '#3b7fb8', INK = '#3a2c22', ORANGE = '#e8833a', GREEN = '#2fa866';
const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const ease = (x: number) => { const c = clamp(x); return c * c * (3 - 2 * c); };
const mix = (a: number, b: number, k: number) => a + (b - a) * k;

const Caption = ({text}: {text?: string}) => (
  <div style={{height: 62, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
    {text ? <div style={{background: '#f6ecdc', borderRadius: 20, padding: '8px 34px', fontSize: 36, fontWeight: 700, color: INK, whiteSpace: 'pre'}}>{text}</div> : null}
  </div>
);

/** いまの段と、その段が始まってからの秒・その段の長さ。 */
const useStage = <S extends {at: number}>(stages: S[], until: number) => {
  const t = useCurrentFrame() / useVideoConfig().fps;
  const i = stages.filter((s) => s.at <= t).length - 1;
  return {t, i, cur: stages[i] as S | undefined, dt: i < 0 ? 0 : t - stages[i].at, len: i < 0 ? 1 : (stages[i + 1]?.at ?? until) - stages[i].at};
};

/** 原子配列の模型の記録を再生する。load 装填 / image 撮影 / detect 判定 / move 並べ替え / result 結果。 */
export const Sim = ({v}: {v: Extract<Visual, {type: 'sim'}>}) => {
  const {t, i, cur, dt, len} = useStage(v.stages, v.until);
  const d = v.data, n = d.n, S = 420 / n, show = cur?.show;
  const has = (s: string) => v.stages.some((x, j) => x.show === s && j < i);
  const xy = (r: number, c: number): [number, number] => [(c + 0.5) * S, (r + 0.5) * S];
  // 運んだ後の配置。move の段では、模型の時計を段の長さに引き伸ばして進める
  const T0 = d.moves[0]?.t0 ?? 0, T1 = d.moves.at(-1)?.t1 ?? 1;
  const clock = show === 'move' ? mix(T0, T1, clamp((dt - 0.3) / Math.max(0.5, len - 1.3))) : has('move') || (show === 'result' && !v.stages.some((x) => x.show === 'move')) ? T1 + 1 : T0 - 1;
  const occ = new Set<number>();
  [...d.load].forEach((q, k) => { if (q === '1') occ.add(k); });
  const flying: {x: number; y: number}[] = [];
  // まとめて運ぶ1回分(t0 が同じ)は、先に元の席を全部空けてから、行き先を埋める
  for (const t0 of [...new Set(d.moves.map((m) => m.t0))]) {
    const sweep = d.moves.filter((m) => m.t0 === t0 && clock >= m.tr0);
    sweep.forEach((m) => occ.delete(m.src[0] * n + m.src[1]));
    sweep.forEach((m) => { if (clock >= m.tr1 && m.carried && !m.lost) occ.add(m.dst[0] * n + m.dst[1]); });
  }
  for (const m of d.moves) {
    if (clock < m.tr0 || clock >= m.tr1 || !m.carried) continue;
    const p = clamp((clock - m.tr0) / (m.tr1 - m.tr0)) * (m.path.length - 1), k = Math.min(m.path.length - 2, Math.floor(p)), f = p - k;
    flying.push({x: (mix(m.path[k][0], m.path[k + 1][0], f) / d.pitch + 0.5) * S, y: (mix(m.path[k][1], m.path[k + 1][1], f) / d.pitch + 0.5) * S});
  }
  const count = occ.size + flying.length, o = d.offset, tg = show === 'move' || show === 'result' || has('detect');
  const missing = show === 'result' ? Array.from({length: d.m * d.m}, (_, k) => (o + Math.floor(k / d.m)) * n + o + (k % d.m)).filter((k) => !occ.has(k)) : [];
  const max = Math.max(...d.frame.px);
  return (
    <div style={{width: 880, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8}}>
      <div style={{display: 'flex', gap: 34, alignItems: 'center'}}>
        <svg viewBox="-8 -8 436 436" width={400}>
          <rect x={-4} y={-4} width={428} height={428} rx={14} fill={show === 'image' ? '#141225' : '#fff'} stroke="#cbbda9" strokeWidth={4} />
          {show === 'image' ? <g opacity={ease(dt / 0.8)}>{d.frame.px.map((q, k) => {
            const w = 420 / d.frame.w, a = clamp(q / (max * 0.55));
            return a > 0.03 ? <rect key={k} x={(k % d.frame.w) * w} y={Math.floor(k / d.frame.w) * w} width={w + 0.4} height={w + 0.4} fill="#b9a4ff" opacity={a} /> : null;
          })}</g> : <g>
            {tg ? <rect x={o * S + 2} y={o * S + 2} width={d.m * S - 4} height={d.m * S - 4} rx={10} fill={GREEN} opacity={0.14} stroke={GREEN} strokeWidth={5} /> : null}
            {Array.from({length: n * n}, (_, k) => { const [x, y] = xy(Math.floor(k / n), k % n); return <circle key={k} cx={x} cy={y} r={S * 0.32} fill="none" stroke="#ddd0bd" strokeWidth={2.5} />; })}
            {[...occ].map((k) => {
              const [x, y] = xy(Math.floor(k / n), k % n), p = show === 'load' ? ease((dt - random(`a${k}`) * Math.min(2, len * 0.5)) / 0.35) : 1;
              return <g key={k} opacity={p}><circle cx={x} cy={y - (1 - p) * 40} r={S * 0.23} fill={BLUE} />
                {show === 'detect' ? <circle cx={x} cy={y} r={S * 0.38} fill="none" stroke={ORANGE} strokeWidth={4} opacity={ease((dt - 0.1 - Math.floor(k / n) * 0.06) / 0.3)} /> : null}</g>;
            })}
            {flying.map((f, k) => <g key={k}><circle cx={f.x} cy={f.y} r={S * 0.42} fill={GREEN} opacity={0.3} /><circle cx={f.x} cy={f.y} r={S * 0.25} fill={BLUE} /></g>)}
            {missing.map((k) => { const [x, y] = xy(Math.floor(k / n), k % n); return <circle key={k} cx={x} cy={y} r={S * 0.36} fill="none" stroke={RED} strokeWidth={5} opacity={ease(dt / 0.4)} />; })}
          </g>}
        </svg>
        <div style={{width: 400, display: 'flex', flexDirection: 'column', gap: 18, color: INK, fontWeight: 700}}>
          {v.stages.map((s, k) => <div key={k} style={{display: 'flex', alignItems: 'center', gap: 16, opacity: k > i ? 0.25 : 1}}>
            <div style={{width: 46, height: 46, borderRadius: 23, background: k === i ? ORANGE : k < i ? GREEN : '#cbbda9', color: '#fff', fontSize: 28, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0}}>{k + 1}</div>
            <div style={{fontSize: 32, whiteSpace: 'pre', lineHeight: 1.2, color: k === i ? INK : '#8a7666'}}>{s.text}</div></div>)}
          <div style={{fontSize: 28, color: BLUE}}>{t < (v.stages[0]?.at ?? 0) ? ' ' : `原子 ${count}個`}{show === 'move' ? `　時計 +${((clock - T0) / 1000).toFixed(1)}ミリ秒` : ''}</div>
        </div>
      </div>
      <div style={{alignSelf: 'flex-end', fontSize: 22, color: '#8a7666'}}>{v.credit}</div>
    </div>
  );
};

type P3 = [number, number, number];
/** 立体の図。pair 2個の原子 / rydberg 片方が大きく膨らむ / blocked もう片方が膨らめない / beam 光の焦点 / trap 原子が捕まる / array 焦点を並べる / flood 光が全体に当たる / zone 測る原子を離れた所へ運ぶ / hide 残す原子を別の光で覆ってから当てる。 */
export const Tweezer3D = ({v}: {v: Extract<Visual, {type: 'tweezer3d'}>}) => {
  const {t, i, cur, dt} = useStage(v.stages, v.until);
  const show = cur?.show ?? v.stages[0].show, two = show === 'pair' || show === 'rydberg' || show === 'blocked', single = show === 'beam' || show === 'trap' || two;
  const yaw = (two ? 0.25 : 0.5) + (two ? 0.12 : 0.22) * Math.sin((t - v.from) * 0.35), pitch = single ? 0.3 : 0.62, zoom = single ? 78 : 78;
  const pr = ([x, y, z]: P3) => {
    const X = x * Math.cos(yaw) - y * Math.sin(yaw), Y = x * Math.sin(yaw) + y * Math.cos(yaw), k = 14 / (14 + Y * Math.cos(pitch) - z * Math.sin(pitch));
    return {x: 440 + X * zoom * k, y: 200 + (Y * Math.sin(pitch) * -1 - z * Math.cos(pitch)) * zoom * k, k, depth: Y};
  };
  const beam = (cx: number, cy: number, w0: number, zr: number, L: number, N: number, op: number, key: string) => (
    <g key={key} style={{mixBlendMode: 'multiply'}}>{Array.from({length: N}, (_, q) => {
      const z = -L + (2 * L * q) / (N - 1), r = w0 * Math.sqrt(1 + (z / zr) ** 2), c = pr([cx, cy, z]);
      return <ellipse key={q} cx={c.x} cy={c.y} rx={r * zoom * c.k} ry={Math.max(1.5, r * zoom * c.k * Math.sin(pitch))} fill={GREEN} opacity={op * Math.min(1, 0.35 + (0.35 * w0) / r)} />;
    })}</g>
  );
  const atom = (p: P3, r: number, col: 'red' | 'blue', lit: number, key: string) => {
    const c = pr(p), R = r * zoom * c.k;
    return <g key={key}>{lit > 0 ? <circle cx={c.x} cy={c.y} r={R * (2.7 + 0.35 * Math.sin(t * 7 + p[0] * 3 + p[1]))} fill="url(#lit)" opacity={lit} /> : null}
      <circle cx={c.x} cy={c.y} r={R} fill={`url(#${col})`} /></g>;
  };
  const defs = <defs>
    <radialGradient id="red" cx="35%" cy="30%"><stop offset="0" stopColor="#ffb3a8" /><stop offset="0.55" stopColor={RED} /><stop offset="1" stopColor="#7c1f15" /></radialGradient>
    <radialGradient id="blue" cx="35%" cy="30%"><stop offset="0" stopColor="#b5dcff" /><stop offset="0.55" stopColor={BLUE} /><stop offset="1" stopColor="#173f61" /></radialGradient>
    <radialGradient id="lit"><stop offset="0.3" stopColor="#ffc928" stopOpacity="0.95" /><stop offset="1" stopColor="#ffc928" stopOpacity="0" /></radialGradient>
  </defs>;
  const veiled = show === 'hide' && v.stages[i - 1]?.show === 'hide'; // 前の段で、もう覆ってある
  let body;
  if (two) {
    // 左の原子を持ち上げると、影響の届く範囲(球)が広がり、右の原子は同時には持ち上がれない
    const g = show === 'pair' ? 0 : show === 'rydberg' ? ease(dt / 1.2) : 1, A: P3 = [-0.95, 0, 0], B: P3 = [0.95, 0, 0], a = pr(A), b = pr(B);
    const hit = show === 'blocked' ? ease(dt / 0.6) : 0, sway = show === 'blocked' ? Math.exp(-dt * 1.2) * Math.sin(dt * 16) * 10 : 0;
    body = <g>
      <circle cx={a.x} cy={a.y} r={mix(20, 178, g)} fill={ORANGE} opacity={0.16 * g} /><circle cx={a.x} cy={a.y} r={mix(20, 178, g)} fill="none" stroke={ORANGE} strokeWidth={4} strokeDasharray="10 10" opacity={g} />
      {[A, B].map((p, k) => <g key={k}>{beam(p[0], p[1], 0.09, 0.2, 1.5, 44, 0.09, `t${k}`)}</g>)}
      <circle cx={a.x} cy={a.y} r={mix(16, 62, g)} fill="url(#lit)" opacity={g} />
      {atom(A, 0.2, 'blue', 0, 'A')}<g transform={`translate(${sway} 0)`}>{atom(B, 0.2, 'blue', 0, 'B')}</g>
      {hit > 0 ? <g opacity={hit} stroke={RED} strokeWidth={11} strokeLinecap="round"><path d={`M${b.x + 34} ${b.y - 66} l34 34 m0 -34 l-34 34`} /></g> : null}
    </g>;
  } else if (single) {
    const k = show === 'trap' ? ease((dt - 0.6) / 1.6) : 0, wob = (s: number, f: number) => Math.sin(t * f + s) * mix(0.16, 0.05, k);
    const on = i < 0 ? 0 : i === 0 ? ease(dt / 0.8) : 1, lens = pr([0, 0, -2.25]);
    body = <g>
      <ellipse cx={lens.x} cy={lens.y} rx={118} ry={118 * Math.sin(pitch)} fill="#bfe3f2" stroke="#5a9bb8" strokeWidth={5} opacity={0.9} />
      <text x={lens.x + 138} y={lens.y + 12} fontSize={30} fontWeight={700} fill="#5a7f90">レンズ</text>
      {beam(0, 0, 0.13, 0.24, 2.1, 70, 0.075 * on, 'b')}
      {show === 'trap' ? atom([mix(1.5, 0, k) + wob(0, 5), mix(-0.8, 0, k) + wob(2, 6.3), mix(1.1, 0, k) + wob(4, 4.1)], 0.17, 'blue', 0, 'a') : null}
      {on === 1 ? <g><path d={`M${440 + 30} 200 H${440 + 150}`} stroke={INK} strokeWidth={4} strokeDasharray="4 9" strokeLinecap="round" /><text x={600} y={211} fontSize={32} fontWeight={700} fill={INK}>焦点</text></g> : null}
    </g>;
  } else {
    const zone = show === 'zone' ? ease((dt - 0.3) / 1.6) : 0, flood = show === 'flood' ? ease(dt / 0.9) : show === 'hide' && cur?.lit !== 'none' ? ease((dt - (veiled ? 0 : 1.4)) / 0.9) : show === 'zone' ? ease((dt - 2) / 0.6) : 0;
    const nx = 6, ny = 4, sites = Array.from({length: nx * ny}, (_, q) => ({q, x: (q % nx) - (nx - 1) / 2, y: Math.floor(q / nx) - (ny - 1) / 2, second: (q % nx + Math.floor(q / nx)) % 2 === 1}));
    const light = cur?.light === 'green' ? '#59b96c' : '#8a5cd0';
    // zone では、測る原子(青)だけを右の区画へ運ぶ
    const blues = sites.filter((s) => s.second), pos = (s: (typeof sites)[0]): P3 => {
      if (!s.second) return [s.x - 1.5 * zone, s.y, 0];
      const j = blues.indexOf(s), to: P3 = [2.6 + (j % 3) * 0.95, Math.floor(j / 3) - 1.5, 0];
      return [mix(s.x, to[0], zone), mix(s.y, to[1], zone), 0.9 * Math.sin(Math.PI * zone)];
    };
    const sheet = (x0: number, x1: number) => ([[x0, -2.2, 0], [x1, -2.2, 0], [x1, 2.2, 0], [x0, 2.2, 0]] as P3[]).map(pr).map((p) => `${p.x},${p.y}`).join(' ');
    const lit = cur?.lit ?? 'none';
    body = <g>
      {show === 'zone' ? <g>{([[-4.4, 1.5], [2.0, 5.1]] as const).map(([a, b], q) => <polygon key={q} points={sheet(a, b)} fill={q ? BLUE : RED} opacity={0.08 * zone} stroke={q ? BLUE : RED} strokeWidth={4} strokeDasharray="10 8" />)}</g> : null}
      {flood > 0 ? <polygon points={show === 'zone' ? sheet(2.0, 5.1) : sheet(-3.4, mix(-3.4, 3.4, flood))} fill={light} opacity={show === 'zone' ? 0.4 * flood : 0.36} /> : null}
      {sites.map((s) => ({s, p: pos(s)})).sort((a, b) => pr(b.p).depth - pr(a.p).depth).map(({s, p}) => {
        const born = show === 'array' && i <= 0 ? ease((dt - (s.q % nx) * 0.12 - Math.floor(s.q / nx) * 0.08) / 0.5) : 1;
        const glow = lit === 'both' || (lit === 'second' && s.second) ? clamp((flood - (show === 'zone' ? 0 : (s.x + 3.4) / 6.8)) * 6) : 0;
        return <g key={s.q} opacity={born}>{beam(p[0], p[1], 0.07, 0.13, 0.95, 15, 0.12, `b${s.q}`)}{show === 'hide' && !s.second ? <g opacity={veiled ? 1 : ease((dt - 0.1) / 0.7)}><circle cx={pr(p).x} cy={pr(p).y} r={27} fill={INK} opacity={0.32} /><circle cx={pr(p).x} cy={pr(p).y} r={27} fill="none" stroke={ORANGE} strokeWidth={5} /></g> : null}{cur?.empty && random(`e${s.q}`) < 0.5 ? null : atom(p, 0.15, s.second && v.names ? 'blue' : v.names ? 'red' : 'blue', glow, `a${s.q}`)}</g>;
      })}
    </g>;
  }
  return (
    <div style={{width: 880, display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
      {!single && v.names ? <div style={{display: 'flex', gap: 40, height: 40}}>{v.names.map((q, k) => <div key={k} style={{display: 'flex', alignItems: 'center', gap: 12, fontSize: 32, fontWeight: 700, color: INK}}>
        <div style={{width: 28, height: 28, borderRadius: 14, background: k ? BLUE : RED}} />{q}</div>)}</div> : null}
      <svg viewBox="0 0 880 400" width={880} height={!single && v.names ? 360 : 400} style={{overflow: 'visible'}}>{defs}{body}</svg>
      <Caption text={cur?.text} />
      <div style={{alignSelf: 'flex-end', fontSize: 22, color: '#8a7666'}}>※ イメージ図</div>
    </div>
  );
};

/** 計算したグラフ。段に新しく出た線だけが、左から伸びる。 */
export const Plot = ({v}: {v: Extract<Visual, {type: 'plot'}>}) => {
  const {t, i, cur} = useStage(v.stages, v.until), d = v.data;
  const X = (x: number) => 110 + ((x - d.x[0]) / (d.x[1] - d.x[0])) * 740, Y = (y: number) => 330 - ((y - d.y[0]) / (d.y[1] - d.y[0])) * 300;
  const shown = cur?.show ?? [];
  const since = (n: string) => { let k = i; while (k > 0 && v.stages[k - 1].show.includes(n)) k--; return v.stages[k].at; };
  return (
    <div style={{width: 880, display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
      <div style={{display: 'flex', gap: 34, height: 44, alignItems: 'center'}}>{shown.map((n) => <div key={n} style={{display: 'flex', alignItems: 'center', gap: 12, fontSize: 28, fontWeight: 700, color: INK, whiteSpace: 'nowrap'}}>
        <div style={{width: 38, height: 0, borderTop: `7px ${d.series[n].dash ? 'dashed' : 'solid'} ${d.series[n].color}`}} />{d.series[n].label}</div>)}</div>
      <svg viewBox="0 0 880 418" width={880} height={418}>
        {d.yTicks.map((y) => <g key={y}><path d={`M110 ${Y(y)} H850`} stroke="#e6dccb" strokeWidth={2.5} /><text x={98} y={Y(y) + 9} fontSize={25} textAnchor="end" fill={INK}>{y}</text></g>)}
        {d.xTicks.map((x) => <text key={x} x={X(x)} y={362} fontSize={25} textAnchor="middle" fill={INK}>{x}</text>)}
        <path d="M110 30 V330 H850" fill="none" stroke={INK} strokeWidth={4} />
        <text x={480} y={396} fontSize={28} fontWeight={700} textAnchor="middle" fill={INK}>{d.xLabel}</text>
        <text transform="translate(32 180) rotate(-90)" fontSize={28} fontWeight={700} textAnchor="middle" fill={INK}>{d.yLabel}</text>
        {shown.map((n) => {
          const s = d.series[n], p = ease((t - since(n)) / 2.4), many = s.lines.length > 1;
          return <g key={n}>{s.lines.map((l, k) => {
            const cut = l.slice(0, Math.max(2, Math.ceil(l.length * p))), path = cut.map(([x, y], q) => `${q ? 'L' : 'M'}${X(x).toFixed(1)} ${Y(y).toFixed(1)}`).join('');
            return <g key={k} opacity={p > 0 ? 1 : 0}>{s.fill ? <path d={`${path}L${X(cut.at(-1)![0])} 330L${X(cut[0][0])} 330Z`} fill={s.color} opacity={0.16} /> : null}
              <path d={path} fill="none" stroke={s.color} strokeWidth={many ? 2.5 : 6} opacity={many ? 0.5 : 1} strokeLinejoin="round" strokeDasharray={s.dash ? '14 10' : undefined} /></g>;
          })}</g>;
        })}
      </svg>
      <Caption text={cur?.text} />
      <div style={{alignSelf: 'flex-end', fontSize: 22, color: '#8a7666'}}>{v.credit}</div>
    </div>
  );
};

const PLANES = ['#e8833a', '#23a69a', '#7d7d86'];
/** 立体に重ねた3つの面。右のグラフは、縦が高さ(左の面とそろう)、横が共鳴の周波数。 */
export const Layers3D = ({v}: {v: Extract<Visual, {type: 'layers3d'}>}) => {
  const {t, i, cur, dt} = useStage(v.stages, v.until);
  const show = cur?.show ?? v.stages[0].show, n = (cur?.plane ?? 2) - 1, prev = v.stages[i - 1];
  const field = show === 'gradient' || show === 'select', had = prev && (prev.show === 'gradient' || prev.show === 'select');
  const g = field ? (had ? 1 : ease(dt / 1)) : had ? 1 - ease(dt / 0.8) : 0, yaw = 0.5 + 0.12 * Math.sin((t - v.from) * 0.35), pitch = 0.36;
  const pr = ([x, y, z]: P3) => {
    const a = x * Math.cos(yaw) - y * Math.sin(yaw), b = x * Math.sin(yaw) + y * Math.cos(yaw), k = 14 / (14 + b);
    return {x: 300 + a * 74 * k, y: 184 - b * Math.sin(pitch) * 74 * k - z * 74, k, b};
  };
  const zs = [-1.65, 0, 1.65], light = show === 'all' || show === 'select' || show === 'shelve' || show === 'focus' ? ease((dt - (show === 'shelve' ? 1 : 0)) / 0.8) : 0;
  const col = show === 'focus' ? '#8a5cd0' : show === 'select' ? '#4fb4e6' : '#59b96c';
  const freq = (p: number) => 690 + (p - 1) * 62 * g;
  const lamp = field ? freq(prev?.show === 'select' && prev.plane ? mix(prev.plane - 1, n, ease(dt / 0.8)) : n) : 0;
  return (
    <div style={{width: 880, display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
      <svg viewBox="0 0 880 410" width={880} height={410} style={{overflow: 'visible'}}>
        <defs><radialGradient id="glow"><stop offset="0.25" stopColor="#ffc928" stopOpacity="0.95" /><stop offset="1" stopColor="#ffc928" stopOpacity="0" /></radialGradient></defs>
        <g transform={`translate(${130 * (1 - g)} 0)`}>
        {light > 0 ? <rect x={60} y={4} width={480 * light} height={376} rx={18} fill={col} opacity={0.17} /> : null}
        {zs.map((z, p) => {
          const born = show === 'stack' && i <= 0 ? ease((dt - p * 0.6) / 0.6) : 1, sharp = show !== 'focus' || p === n;
          const lit = light * (show === 'all' ? 1 : show === 'select' ? +(p === n) : show === 'shelve' ? +(p !== n) : show === 'focus' ? (p === n ? 1 : 0.4) : 0);
          const cover = show === 'shelve' && p === n ? ease(dt / 0.7) : 0;
          const c = ([[-1.9, -1.9, z], [1.9, -1.9, z], [1.9, 1.9, z], [-1.9, 1.9, z]] as P3[]).map(pr);
          return <g key={p} opacity={born}>
            <polygon points={c.map((q) => `${q.x},${q.y}`).join(' ')} fill={PLANES[p]} opacity={cover ? 0.08 : 0.17} stroke={PLANES[p]} strokeWidth={3} />
            {Array.from({length: 16}, (_, q) => pr([(q % 4) - 1.5, Math.floor(q / 4) - 1.5, z])).sort((a, b) => b.b - a.b).map((q, k) => <g key={k} style={sharp ? undefined : {filter: 'blur(4px)'}}>
              {lit > 0 ? <circle cx={q.x} cy={q.y} r={27 * q.k * (1 + 0.1 * Math.sin(t * 7 + k))} fill="url(#glow)" opacity={lit} /> : null}
              <circle cx={q.x} cy={q.y} r={10.5 * q.k} fill={PLANES[p]} stroke="#fff" strokeWidth={2} opacity={1 - 0.45 * cover} />
              {cover > 0 ? <circle cx={q.x} cy={q.y} r={17 * q.k} fill={INK} fillOpacity={0.18} stroke={INK} strokeWidth={3} strokeDasharray="6 5" opacity={cover} /> : null}
            </g>)}
            <text x={26} y={184 - z * 74 + 10} fontSize={30} fontWeight={700} textAnchor="middle" fill={PLANES[p]}>{`面${p + 1}`}</text>
          </g>;
        })}
        {show === 'focus' ? <g><path d={`M548 ${184 - zs[n] * 74} L584 ${184 - zs[n] * 74 - 18} v36Z`} fill={col} /><text x={594} y={184 - zs[n] * 74 + 11} fontSize={30} fontWeight={700} fill={col}>ピント</text></g> : null}
        </g>
        {g > 0 ? <g opacity={g}>
          <path d="M590 26 V342 H850" fill="none" stroke={INK} strokeWidth={4} /><text x={720} y={380} fontSize={27} fontWeight={700} textAnchor="middle" fill={INK}>反応する光の周波数</text>
          <path d={`M${freq(-0.25)} ${184 + 1.25 * 122.1} L${freq(2.25)} ${184 - 1.25 * 122.1}`} stroke="#b9ab97" strokeWidth={5} strokeDasharray="4 9" strokeLinecap="round" />
          {show === 'select' ? <g opacity={light}><path d={`M${lamp} 34 V340`} stroke={col} strokeWidth={9} opacity={0.75} /><text x={lamp} y={20} fontSize={26} fontWeight={700} textAnchor="middle" fill="#2585b5">当てた光</text></g> : null}
          {zs.map((z, p) => <circle key={p} cx={freq(p)} cy={184 - z * 74} r={show === 'select' && p === n ? 18 : 13} fill={PLANES[p]} stroke="#fff" strokeWidth={3} />)}
        </g> : null}
      </svg>
      <Caption text={cur?.text} />
      <div style={{alignSelf: 'flex-end', fontSize: 22, color: '#8a7666'}}>※ イメージ図</div>
    </div>
  );
};

/** 共振器。rough・filter はゆらぎを落とす2枚の鏡、single・ring は結晶で波長を半分にする。 */
export const Cavity = ({v}: {v: Extract<Visual, {type: 'cavity'}>}) => {
  const {t, cur, dt} = useStage(v.stages, v.until), show = cur?.show ?? v.stages[0].show, UV = '#7a3fd0';
  const sine = (x0: number, x1: number, y: number, len: number, amp: number, jit = 0, sp = 5) => Array.from({length: Math.max(2, Math.round((x1 - x0) / 3))}, (_, k) => {
    const x = x0 + k * 3, n = jit * (Math.sin(x * 0.21 - t * 9) + Math.sin(x * 0.083 + t * 5.3));
    return `${k ? 'L' : 'M'}${x} ${(y + amp * Math.sin((x / len) * 2 * Math.PI - t * sp + n) + n * 7).toFixed(1)}`;
  }).join('');
  const mirror = (x: number, y: number, a: number, k: number) => <rect key={k} x={-9} y={-56} width={18} height={112} rx={7} fill="#a9d3e6" stroke="#5a9bb8" strokeWidth={4} transform={`translate(${x} ${y}) rotate(${a})`} />;
  let body;
  if (show === 'rough' || show === 'filter') {
    const on = show === 'filter' ? ease(dt / 1.2) : 0;
    body = <g>
      <path d={sine(20, 288, 190, 62, 26, 0.9)} fill="none" stroke={ORANGE} strokeWidth={7} />
      <text x={150} y={310} fontSize={30} fontWeight={700} textAnchor="middle" fill={INK}>ふるえた光</text>
      {on > 0 ? <g><rect x={312} y={150} width={256} height={80} fill={ORANGE} opacity={0.14 * on} />
        {[0, 1, 2, 3].map((q) => { const p = (t * 0.9 + q / 4) % 1, x = 316 + 248 * (p < 0.5 ? p * 2 : 2 - p * 2); return <circle key={q} cx={x} cy={172 + q * 12} r={8} fill={ORANGE} opacity={on} />; })}
        <g opacity={ease((dt - 1.2) / 0.8)}><path d={sine(592, 860, 190, 62, 24)} fill="none" stroke={ORANGE} strokeWidth={7} /><text x={726} y={310} fontSize={30} fontWeight={700} textAnchor="middle" fill={INK}>整った光</text></g></g> : null}
      {mirror(300, 190, 0, 0)}{mirror(580, 190, 0, 1)}<text x={440} y={310} fontSize={30} fontWeight={700} textAnchor="middle" fill="#5a7f90">2枚の鏡の間</text>
    </g>;
  } else {
    const ring = show === 'ring', on = ring ? ease(dt / 2.5) : 0, y = ring ? 290 : 200;
    const P: [number, number][] = [[220, 290], [640, 290], [560, 90], [300, 90]];
    const at = (p: number) => { const q = ((p % 1) + 1) % 1 * 4, k = Math.floor(q), f = q - k, a = P[k], b = P[(k + 1) % 4]; return [mix(a[0], b[0], f), mix(a[1], b[1], f)]; };
    body = <g>
      <path d={sine(20, ring ? 212 : 384, y, 60, 14)} fill="none" stroke={RED} strokeWidth={6} />
      {ring ? <g><polygon points={P.map((p) => p.join(',')).join(' ')} fill="none" stroke={RED} strokeWidth={4 + 20 * on} opacity={0.2 + 0.25 * on} strokeLinejoin="round" />
        {Array.from({length: Math.round(3 + 15 * on)}, (_, q) => { const [x, yy] = at(t * 0.45 + q / Math.round(3 + 15 * on)); return <circle key={q} cx={x} cy={yy} r={8} fill={RED} />; })}
        {mirror(P[0][0], P[0][1], -28, 0)}{mirror(P[1][0], P[1][1], 28, 1)}{mirror(P[2][0], P[2][1], -28, 2)}{mirror(P[3][0], P[3][1], 28, 3)}</g>
        : <path d={sine(476, 850, y - 14, 60, 13)} fill="none" stroke={RED} strokeWidth={6} />}
      <path d={sine(476, 850, y + (ring ? 0 : 16), 36, ring ? 6 + 18 * on : 5)} fill="none" stroke={UV} strokeWidth={ring ? 4 + 6 * on : 3} opacity={ring ? 0.3 + 0.7 * on : 0.8} />
      <rect x={384} y={y - 34} width={92} height={68} rx={8} fill="#e9e2f8" stroke="#8f7cc0" strokeWidth={4} /><text x={430} y={y + 11} fontSize={30} fontWeight={700} textAnchor="middle" fill={INK}>結晶</text>
      <text x={110} y={y + 64} fontSize={28} fontWeight={700} textAnchor="middle" fill={RED}>赤い光</text><text x={770} y={y + 64} fontSize={28} fontWeight={700} textAnchor="middle" fill={UV}>{ring ? '強い紫外の光' : '弱い紫外の光'}</text>
    </g>;
  }
  return <div style={{width: 880, display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
    <svg viewBox="0 0 880 380" width={880} height={380}>{body}</svg><Caption text={cur?.text} /><div style={{alignSelf: 'flex-end', fontSize: 22, color: '#8a7666'}}>※ イメージ図</div>
  </div>;
};
