import {useLayoutEffect, useRef, useState} from 'react';
import type {CSSProperties, ReactNode} from 'react';
import {Img, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Cavity, Layers3D, Plot, Sim, Tweezer3D} from './Scenes';
import type {Box, IconName, Visual} from './types';

const INK = '#3a2c22', ORANGE = '#e8833a', BLUE = '#3b7fb8', GREEN = '#4a9a3f', RED = '#cf4436', SOFT = '#f6ecdc';

const row: CSSProperties = {display: 'flex', alignItems: 'center', justifyContent: 'center'};

/** at 秒になったら弾んで現れる度合い(0〜1)。 */
const usePop = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  return (at: number) => spring({frame: frame - Math.round(at * fps), fps, config: {damping: 14, stiffness: 170, mass: 0.6}});
};
const Pop = ({at, children, style}: {at: number; children: ReactNode; style?: CSSProperties}) => {
  const p = usePop()(at);
  return <div style={{...style, opacity: Math.min(1, p * 1.5), transform: `scale(${0.7 + 0.3 * p})`}}>{children}</div>;
};
const Text = ({children, size, color = INK}: {children: string; size: number; color?: string}) => (
  <div style={{fontSize: size, fontWeight: 700, color, lineHeight: 1.35, whiteSpace: 'pre-line', textAlign: 'inherit'}}>{children}</div>
);

/** いちばん長い行が幅 w に入る字の大きさ(上限 max)。半角は半分の幅とみなす。 */
const fitText = (s: string, w: number, max: number) => {
  const len = Math.max(...s.split('\n').map((l) => [...l].reduce((n, c) => n + (c.charCodeAt(0) < 0x80 ? 0.66 : 1), 0)));
  return Math.min(max, Math.floor(w / Math.max(1, len)));
};

/** 字の大きさを1としたときの行の幅。 */
const fitTextWidth = (s: string) => [...s].reduce((n, c) => n + (c.charCodeAt(0) < 0x80 ? 0.62 : 1), 0);

/** 中身が枠より大きければ、はみ出さない大きさまで縮める。 */
const Fit = ({children}: {children: ReactNode}) => {
  const box = useRef<HTMLDivElement>(null), inner = useRef<HTMLDivElement>(null);
  const [k, setK] = useState(1);
  useLayoutEffect(() => {
    if (!box.current || !inner.current) return;
    const next = Math.min(1, box.current.clientHeight / inner.current.offsetHeight, box.current.clientWidth / inner.current.offsetWidth);
    if (Math.abs(next - k) > 0.005) setK(next);
  });
  return <div ref={box} style={{flex: 1, minHeight: 0, ...row}}><div ref={inner} style={{flexShrink: 0, transform: `scale(${k})`}}>{children}</div></div>;
};

const Icon = ({name, size, color = BLUE}: {name: IconName; size: number; color?: string}) => {
  const s = {fill: 'none', stroke: color, strokeWidth: 7, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const};
  const man = (x: number, y: number, k: number) => (
    <g key={x} transform={`translate(${x} ${y}) scale(${k})`} fill={color}><circle cx={0} cy={-22} r={13} /><path d="M-22 26 Q-22 -4 0 -4 Q22 -4 22 26Z" /></g>
  );
  const body: Record<IconName, ReactNode> = {
    clock: <g {...s}><circle cx={50} cy={50} r={38} /><path d="M50 28 V50 L66 60" /></g>,
    person: man(50, 58, 1.35),
    team: <g>{[man(22, 50, 0.85), man(78, 50, 0.85), man(50, 62, 1.1)]}</g>,
    balance: <g {...s}><path d="M50 16 V84 M30 84 H70 M18 30 H82 M18 30 L6 58 H30Z M82 30 L70 58 H94Z" /></g>,
    code: <g {...s}><path d="M32 28 L10 50 L32 72 M68 28 L90 50 L68 72 M58 20 L42 80" /></g>,
    bug: <g {...s}><ellipse cx={50} cy={56} rx={22} ry={28} /><path d="M50 30 V84 M28 46 L12 36 M28 60 H8 M30 74 L14 86 M72 46 L88 36 M72 60 H92 M70 74 L86 86 M38 30 L30 16 M62 30 L70 16" /></g>,
    lock: <g {...s}><rect x={20} y={46} width={60} height={42} rx={8} /><path d="M32 46 V32 A18 18 0 0 1 68 32 V46 M50 62 V72" /></g>,
    money: <g {...s}><circle cx={50} cy={50} r={38} /><path d="M34 28 L50 50 L66 28 M50 50 V76 M36 54 H64 M36 65 H64" /></g>,
    bulb: <g {...s}><path d="M36 70 Q36 60 29 52 A27 27 0 1 1 71 52 Q64 60 64 70Z M38 82 H62 M43 93 H57" /></g>,
    warn: <g {...s}><path d="M50 14 L90 84 H10Z M50 40 V60 M50 72 V73" /></g>,
    server: <g {...s}><rect x={16} y={14} width={68} height={30} rx={6} /><rect x={16} y={56} width={68} height={30} rx={6} /><path d="M30 29 H31 M30 71 H31 M48 29 H70 M48 71 H70" /></g>,
    doc: <g {...s}><path d="M22 10 H62 L80 28 V90 H22Z M36 42 H66 M36 58 H66 M36 74 H54" /></g>,
    search: <g {...s}><circle cx={43} cy={43} r={28} /><path d="M64 64 L88 88" /></g>,
    gear: <g {...s}><circle cx={50} cy={50} r={14} /><circle cx={50} cy={50} r={29} />{[0, 45, 90, 135, 180, 225, 270, 315].map((a) => <path key={a} d="M50 21 V9" transform={`rotate(${a} 50 50)`} />)}</g>,
    pen: <g {...s}><path d="M16 84 L22 62 L68 16 L84 32 L38 78Z M58 26 L74 42" /></g>,
    branch: <g {...s}><circle cx={28} cy={20} r={10} /><circle cx={28} cy={80} r={10} /><circle cx={74} cy={34} r={10} /><path d="M28 30 V70 M74 44 Q74 60 28 62" /></g>,
    flag: <g {...s}><path d="M24 90 V12 M24 16 H78 L66 33 L78 50 H24" /></g>,
    chat: <g {...s}><path d="M12 18 H88 V66 H48 L30 84 V66 H12Z M30 36 H70 M30 50 H56" /></g>,
    chart: <g {...s}><path d="M14 12 V86 H90 M32 74 V54 M52 74 V40 M72 74 V24" /></g>,
    hammer: <g {...s}><path d="M20 86 L54 46 M40 28 L56 14 L86 44 L72 58Z" /></g>,
    pot: <g {...s}><path d="M18 46 H82 V70 Q82 86 66 86 H34 Q18 86 18 70Z M8 54 H18 M82 54 H92 M36 34 Q30 26 36 18 M52 34 Q46 26 52 18 M68 34 Q62 26 68 18" /></g>,
    plane: <g {...s}><path d="M50 10 Q57 10 57 24 V40 L90 60 V69 L57 59 V76 L68 85 V91 L50 86 L32 91 V85 L43 76 V59 L10 69 V60 L43 40 V24 Q43 10 50 10Z" /></g>,
    key: <g {...s}><circle cx={30} cy={50} r={18} /><path d="M48 50 H90 M76 50 V66 M88 50 V62" /></g>,
    heart: <g {...s}><path d="M50 84 L16 50 A19 19 0 0 1 50 26 A19 19 0 0 1 84 50Z" /></g>,
    book: <g {...s}><path d="M50 24 Q34 12 12 16 V78 Q34 74 50 86 Q66 74 88 78 V16 Q66 12 50 24Z M50 24 V86" /></g>,
    speed: <g {...s}><path d="M14 72 A40 40 0 1 1 86 72 M50 62 L68 36 M50 62 H51" /></g>,
    trash: <g {...s}><path d="M16 26 H84 M38 26 V14 H62 V26 M26 26 L31 88 H69 L74 26 M43 42 V72 M57 42 V72" /></g>,
    cycle: <g {...s}><path d="M82 42 A34 34 0 0 0 20 36 M18 58 A34 34 0 0 0 80 64 M20 16 V37 H41 M80 84 V63 H59" /></g>,
  };
  return <svg viewBox="0 0 100 100" width={size} height={size}>{body[name]}</svg>;
};

const Mark = ({kind}: {kind: 'o' | 'x' | 'tri' | 'dot'}) => {
  const c = {o: GREEN, x: RED, tri: ORANGE, dot: BLUE}[kind];
  const s = {fill: 'none', stroke: c, strokeWidth: 14, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const};
  return (
    <svg viewBox="0 0 100 100" width={78} height={78} style={{flexShrink: 0}}>
      {kind === 'o' ? <circle cx={50} cy={50} r={34} {...s} /> : kind === 'x' ? <path d="M20 20 L80 80 M80 20 L20 80" {...s} />
        : kind === 'tri' ? <path d="M50 18 L86 80 H14Z" {...s} /> : <circle cx={50} cy={50} r={16} fill={c} />}
    </svg>
  );
};

/** 論文や本の原図。crop の範囲を枠いっぱいに出し、views の時刻に次の範囲へ寄る。marks は囲みと札、labels は原図の英語を隠す日本語の札。 */
const Figure = ({v}: {v: Extract<Visual, {type: 'figure'}>}) => {
  const pop = usePop();
  const t = useCurrentFrame() / useVideoConfig().fps;
  const W = 900, H = v.head ? 468 : 530;
  const stops = [{crop: v.crop ?? ([0, 0, 1, 1] as Box), at: v.from}, ...(v.views ?? [])];
  const n = stops.filter((s) => s.at <= t).length - 1, cur = stops[Math.max(0, n)], prev = stops[Math.max(0, n - 1)];
  const x = Math.min(1, Math.max(0, (t - cur.at) / 0.7)), k = n > 0 ? x * x * (3 - 2 * x) : 1;
  const c = cur.crop.map((q, i) => prev.crop[i] + (q - prev.crop[i]) * k);
  const s = Math.min(W / (c[2] * v.w), H / (c[3] * v.h)); // 原図の1画素が画面で何画素になるか
  const w = c[2] * v.w * s, h = c[3] * v.h * s;
  const at = (b: Box) => ({x: (b[0] - c[0]) * v.w * s, y: (b[1] - c[1]) * v.h * s, w: b[2] * v.w * s, h: b[3] * v.h * s});
  const inside = (b: Box) => b[0] + b[2] / 2 >= cur.crop[0] && b[0] + b[2] / 2 <= cur.crop[0] + cur.crop[2] && b[1] + b[3] / 2 >= cur.crop[1] && b[1] + b[3] / 2 <= cur.crop[1] + cur.crop[3];
  const ox = (W - w) / 2, oy = (H - h) / 2;
  return (
    <div style={{width: W}}>
      <div style={{position: 'relative', width: W, height: H}}>
        <div style={{position: 'absolute', left: ox, top: oy, width: w, height: h, overflow: 'hidden', background: '#fff', borderRadius: 8}}>
          <Img src={staticFile(v.src)} style={{position: 'absolute', maxWidth: 'none', left: -c[0] * v.w * s, top: -c[1] * v.h * s, width: v.w * s, height: v.h * s}} />
          {(v.labels ?? []).filter((l) => t >= (l.at ?? 0)).map((l, i) => {
            const b = at(l.box), r = l.rot ?? 0, lw = r ? b.h : b.w, lh = r ? b.w : b.h, ls = l.text.split('\n');
            return <div key={i} style={{position: 'absolute', left: b.x, top: b.y, width: b.w, height: b.h, background: '#fff', ...row}}>
              <div style={{flexShrink: 0, width: lw, transform: r ? `rotate(${r}deg)` : undefined, textAlign: 'center', whiteSpace: 'pre', fontWeight: 700, color: INK, lineHeight: 1.15,
                fontSize: Math.min(fitText(l.text, lw, 32), Math.floor(lh / ls.length / 1.1))}}>{l.text}</div></div>;
          })}
        </div>
        {(v.marks ?? []).map((m, i) => {
          if (!inside(m.box) || t < m.at || (n > 0 && k < 1 && m.at < cur.at)) return null;
          const b = at(m.box), p = pop(m.at), col = m.color ? {red: RED, blue: BLUE, orange: ORANGE, green: GREEN}[m.color] : [RED, BLUE, ORANGE, GREEN][i % 4], side = m.side ?? 'top';
          const ls = (m.text ?? '').split('\n'), fs = 30, tw = Math.max(...ls.map((q) => fitTextWidth(q))) * fs + 28, th = ls.length * fs * 1.25 + 10;
          const bx = ox + b.x, by = oy + b.y;
          const lx = side === 'left' ? bx - tw - 10 : side === 'right' ? bx + b.w + 10 : bx + b.w / 2 - tw / 2;
          const ly = side === 'top' ? by - th - 8 : side === 'bottom' ? by + b.h + 8 : by + b.h / 2 - th / 2;
          return <div key={i} style={{opacity: Math.min(1, p * 1.5)}}>
            <div style={{position: 'absolute', left: bx - 6, top: by - 6, width: b.w + 12, height: b.h + 12, boxSizing: 'border-box', border: `6px solid ${col}`, borderRadius: 14, transform: `scale(${1.25 - 0.25 * p})`}} />
            {m.text ? <div style={{position: 'absolute', left: Math.min(W - tw, Math.max(0, lx)), top: Math.min(H - th, Math.max(0, ly)), width: tw, height: th, ...row, background: col, borderRadius: 12,
              color: '#fff', fontSize: fs, fontWeight: 700, lineHeight: 1.25, whiteSpace: 'pre', textAlign: 'center'}}>{m.text}</div> : null}
          </div>;
        })}
      </div>
      <div style={{textAlign: 'right', fontSize: 22, color: '#8a7666', marginTop: 4, height: 28}}>{v.credit ?? ''}</div>
    </div>
  );
};

const Body = ({v}: {v: Visual}) => {
  const pop = usePop();
  const t = useCurrentFrame() / useVideoConfig().fps;
  switch (v.type) {
    case 'section': case 'clip3d': return null;
    case 'figure': return <Figure v={v} />;
    case 'sim': return <Sim v={v} />;
    case 'plot': return <Plot v={v} />;
    case 'layers3d': return <Layers3D v={v} />;
    case 'cavity': return <Cavity v={v} />;
    case 'tweezer3d': return <Tweezer3D v={v} />;
    case 'compare': {
      // 補足が2行のときは絵と字を少し小さくして、カードの上下に余白を残す
      const two = [v.left, v.right].some((x) => x.sub?.includes('\n'));
      return (
        <div style={{...row, gap: v.op ? 18 : 36}}>
          {[v.left, v.right].map((x, i) => (
            <div key={i} style={{display: 'contents'}}>
              {i === 1 && v.op ? <Pop at={x.at ?? v.from + 0.5}><Text size={110} color={ORANGE}>{v.op}</Text></Pop> : null}
              <Pop at={x.at ?? v.from + i * 0.25} style={{width: 390, height: 390, background: SOFT, borderRadius: 24, display: 'flex', flexDirection: 'column',
                alignItems: 'center', justifyContent: 'center', gap: two ? 8 : 14, textAlign: 'center'}}>
                <Icon name={x.icon} size={two ? 108 : 130} color={i ? ORANGE : BLUE} />
                <div style={{height: 108, ...row}}><Text size={fitText(x.label, 370, 40)}>{x.label}</Text></div>
                {x.sub ? <Text size={fitText(x.sub, 366, two ? 30 : 34)} color={i ? ORANGE : BLUE}>{x.sub}</Text> : null}
              </Pop>
            </div>
          ))}
        </div>
      );
    }
    case 'cards': {
      // 3個までは1段、4個は2×2、5・6個は3個ずつ2段(2段のときは絵を小さくする)
      const n = v.items.length, two = n > 3, cols = n === 4 ? 2 : Math.min(3, n);
      return (
        <div style={{display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: two ? 18 : 26, width: cols * 276 + (cols - 1) * 26 + 4}}>
          {v.items.map((x, i) => (
            <Pop key={i} at={x.at} style={{width: 276, height: two ? 212 : 320, background: SOFT, borderRadius: 24, textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: two ? 10 : 26}}>
              <Icon name={x.icon} size={two ? 92 : 150} color={[BLUE, ORANGE, GREEN][i % 3]} /><Text size={fitText(x.label, 256, two ? 36 : 42)}>{x.label}</Text>
            </Pop>
          ))}
        </div>
      );
    }
    case 'checks': return (
      <div style={{display: 'flex', flexDirection: 'column', gap: 24, alignItems: 'stretch', width: 860}}>
        {/* 行が多いときは図を出さない(枠からはみ出す) */}
        {v.icon && v.rows.reduce((n, r) => n + r.text.split('\n').length, 0) <= 2 ? <div style={{alignSelf: 'center'}}><Icon name={v.icon} size={120} /></div> : null}
        {v.rows.map((r, i) => (
          <Pop key={i} at={r.at} style={{display: 'flex', alignItems: 'center', gap: 28, background: SOFT, borderRadius: 20, padding: '14px 30px'}}>
            <Mark kind={r.mark} /><Text size={fitText(r.text, 690, 42)}>{r.text}</Text>
          </Pop>
        ))}
      </div>
    );
    case 'flow': {
      const w = Math.min(250, Math.floor((888 - (v.steps.length > 3 ? 42 : 56) * (v.steps.length - 1)) / v.steps.length));
      return (
        <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16}}>
          <div style={{...row, gap: 8}}>
            {v.steps.map((x, i) => (
              <div key={i} style={{display: 'contents'}}>
                {i ? <Pop at={x.at} style={{width: v.steps.length > 3 ? 26 : 40}}><svg viewBox="0 0 40 60" width={v.steps.length > 3 ? 26 : 40}><path d="M8 10 L30 30 L8 50" fill="none" stroke={ORANGE} strokeWidth={9} strokeLinecap="round" strokeLinejoin="round" /></svg></Pop> : null}
                <Pop at={x.at} style={{width: w, minHeight: 250, background: SOFT, borderRadius: 22, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 16, textAlign: 'center', padding: '14px 8px', boxSizing: 'border-box'}}>
                  {x.icon ? <Icon name={x.icon} size={v.steps.length > 3 ? 84 : 110} color={[BLUE, ORANGE, GREEN, RED][i % 4]} /> : null}
                  <Text size={fitText(x.label, w - 14, 36)}>{x.label}</Text>
                </Pop>
              </div>
            ))}
          </div>
          {v.loop ? <Pop at={v.steps[v.steps.length - 1].at + 0.4}><svg viewBox="0 0 700 60" width={700}><path d="M660 4 V34 H40 V8 M26 22 L40 6 L54 22" fill="none" stroke={ORANGE} strokeWidth={8} strokeLinecap="round" strokeLinejoin="round" /></svg></Pop> : null}
        </div>
      );
    }
    case 'big': return (
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 22, textAlign: 'center'}}>
        {v.icon ? <Pop at={v.from}><Icon name={v.icon} size={150} /></Pop> : null}
        <Pop at={v.textAt ?? v.from + 0.1}><Text size={fitText(v.text, 880, 96)} color={ORANGE}>{v.text}</Text></Pop>
        {v.sub ? <Pop at={v.subAt ?? (v.textAt ?? v.from) + 0.5}><Text size={fitText(v.sub, 860, 40)}>{v.sub}</Text></Pop> : null}
      </div>
    );
    case 'graph': {
      const W = 640, H = 340;
      const g = {flat: () => 0.3, linear: (x: number) => 0.12 + 0.5 * x, super: (x: number) => 0.08 + 0.86 * x ** 3, down: (x: number) => 0.82 - 0.66 * x ** 0.7};
      return (
        <svg viewBox={`-60 -16 ${W + 290} ${H + 80}`} width={880} style={{overflow: 'visible'}}>
          <path d={`M0,-6 V${H} H${W + 14} M${W},${H - 13} l16,13 l-16,13`} fill="none" stroke={INK} strokeWidth={6} strokeLinecap="round" strokeLinejoin="round" />
          <text x={W} y={H + 48} textAnchor="end" fontSize={32} fontWeight={700} fill={INK}>{v.xLabel}</text>
          <text x={-28} y={H / 2} textAnchor="middle" fontSize={30} fontWeight={700} fill={INK} transform={`rotate(-90 -28 ${H / 2})`}>{v.yLabel}</text>
          <text x={0} y={H + 48} fontSize={24} fill="#8a7666">※ イメージ図</text>
          {v.series.map((q, i) => {
            const to = Math.min(1, Math.max(0, (t - q.at) / 1.4)), c = [BLUE, RED, GREEN][i % 3];
            if (!to) return null;
            const d = Array.from({length: 61}, (_, k) => (k / 60) * to).map((x) => `${x * W},${H - g[q.shape](x) * H}`).join(' L');
            return <g key={i}><path d={`M${d}`} fill="none" stroke={c} strokeWidth={10} strokeLinecap="round" />
              <text x={W + 24} y={H - g[q.shape](1) * H + 12} fontSize={Math.min(34, Math.floor(215 / q.label.length))} fontWeight={700} fill={c} opacity={to === 1 ? 1 : 0}>{q.label}</text></g>;
          })}
        </svg>
      );
    }
    case 'range': {
      const end = (x: {label: string; sub?: string; at: number}, c: string, a: 'flex-start' | 'flex-end') => (
        <Pop at={x.at} style={{width: 410, display: 'flex', flexDirection: 'column', alignItems: a, textAlign: a === 'flex-start' ? 'left' : 'right', gap: 8}}>
          <Text size={fitText(x.label, 400, 46)} color={c}>{x.label}</Text>{x.sub ? <Text size={fitText(x.sub, 400, 30)}>{x.sub}</Text> : null}
        </Pop>
      );
      return (
        <div style={{width: 860}}>
          <div style={{height: 110, ...row, transform: `translateX(${((v.mid?.pos ?? 0.5) - 0.5) * 760}px)`}}>{v.mid ? <Pop at={v.mid.at} style={{background: '#fff', border: `5px solid ${INK}`, borderRadius: 18, padding: '6px 26px'}}><Text size={fitText(v.mid.label, 700, 38)}>{v.mid.label}</Text></Pop> : null}</div>
          <svg viewBox="0 0 860 70" width={860}><defs><linearGradient id="rg"><stop offset="0" stopColor={BLUE} /><stop offset="1" stopColor={ORANGE} /></linearGradient></defs>
            <rect x={30} y={27} width={800} height={16} rx={8} fill="url(#rg)" /><path d="M34 8 L8 35 L34 62Z" fill={BLUE} /><path d="M826 8 L852 35 L826 62Z" fill={ORANGE} />
            {v.mid && t >= v.mid.at ? <path d="M0 24 L-16 2 H16Z" fill={INK} transform={`translate(${430 + ((v.mid.pos ?? 0.5) - 0.5) * 760} 0)`} /> : null}</svg>
          <div style={{display: 'flex', justifyContent: 'space-between', marginTop: 14}}>{end(v.left, BLUE, 'flex-start')}{end(v.right, ORANGE, 'flex-end')}</div>
        </div>
      );
    }
    case 'shape': {
      // 上から順の層。pyramid は下が広い、inverted は上が広い、hourglass は真ん中が細い
      const n = v.layers.length, H = 340, W = 440, h = H / n;
      const w = (y: number) => W * (v.shape === 'pyramid' ? 0.12 + 0.88 * y : v.shape === 'inverted' ? 1 - 0.88 * y : 0.16 + 0.84 * Math.abs(2 * y - 1));
      return (
        <div style={{...row, gap: 34}}>
          <svg viewBox={`-10 -6 ${v.notes ? 700 : 860} ${H + 12}`} width={v.notes ? 560 : 780}>
            {v.layers.map((l, i) => {
              const k = pop(l.at), y0 = i / n, y1 = (i + 1) / n, cx = W / 2, ys = [y0, (y0 + y1) / 2, y1];
              const side = (sgn: number) => ys.map((y) => `${cx + (sgn * w(y)) / 2},${y * H}`);
              const c = [RED, ORANGE, BLUE, GREEN][i % 4];
              return <g key={i} opacity={Math.min(1, k * 1.5)}>
                <polygon points={[...side(-1), ...side(1).reverse()].join(' ')} fill={c} stroke="#fffdf6" strokeWidth={6} />
                <path d={`M${cx + w((y0 + y1) / 2) / 2 + 8} ${(i + 0.5) * h} H${W + 14}`} stroke={c} strokeWidth={4} strokeDasharray="2 10" strokeLinecap="round" />
                <text x={W + 26} y={(i + 0.5) * h + 12} fontSize={fitText(l.label, v.notes ? 220 : 380, 36)} fontWeight={700} fill={INK}>{l.label}</text></g>;
            })}
          </svg>
          {v.notes ? <div style={{display: 'flex', flexDirection: 'column', gap: 16, width: 290}}>
            {v.notes.map((x, i) => <Pop key={i} at={x.at} style={{background: SOFT, borderRadius: 18, padding: '12px 18px'}}><Text size={fitText(x.text, 254, 32)}>{x.text}</Text></Pop>)}</div> : null}
        </div>
      );
    }
    case 'bar': {
      const total = v.parts.reduce((s, x) => s + x.value, 0);
      return (
        <div style={{width: 860}}>
          <div style={{display: 'flex', height: 130, borderRadius: 20, overflow: 'hidden', background: SOFT}}>
            {v.parts.map((x, i) => {
              const k = Math.min(1, pop(x.at));
              return <div key={i} style={{width: `${(x.value / total) * 100}%`, background: [BLUE, ORANGE, RED, GREEN][i % 4], opacity: k, ...row}}>
                {x.value / total >= 0.12 ? <Text size={x.value / total > 0.3 ? 60 : 38} color="#fff">{/約|およそ/.test(x.label) ? `約${x.value}${v.unit ?? '%'}` : `${x.value}${v.unit ?? '%'}`}</Text> : null}</div>;
            })}
          </div>
          <div style={{display: 'flex', flexDirection: 'column', gap: 12, marginTop: 26}}>
            {v.parts.map((x, i) => <Pop key={i} at={x.at} style={{display: 'flex', alignItems: 'center', gap: 18}}>
              <div style={{width: 34, height: 34, borderRadius: 8, background: [BLUE, ORANGE, RED, GREEN][i % 4]}} /><Text size={fitText(`${x.label} ${x.value}%`, 780, 38)}>{/\d/.test(x.label) ? x.label : `${x.label}  ${x.value}${v.unit ?? '%'}`}</Text></Pop>)}
          </div>
        </div>
      );
    }
    case 'matrix': {
      const W = 700, H = 340;
      const end = {fontSize: 26, fill: '#8a7666', fontWeight: 700};
      return (
        <svg viewBox={`-80 -10 ${W + 110} ${H + 90}`} width={870} style={{overflow: 'visible'}}>
          <path d={`M0,${H} V0 M-13,14 L0,-4 L13,14 M0,${H} H${W} M${W - 14},${H - 13} L${W + 4},${H} L${W - 14},${H + 13}`} fill="none" stroke={INK} strokeWidth={6} strokeLinecap="round" strokeLinejoin="round" />
          <text x={W / 2} y={H + 58} textAnchor="middle" fontSize={34} fontWeight={700} fill={INK}>{v.xLabel}</text>
          <text x={-44} y={H / 2} textAnchor="middle" fontSize={34} fontWeight={700} fill={INK} transform={`rotate(-90 -44 ${H / 2})`}>{v.yLabel}</text>
          {v.xEnds ? <g><text x={10} y={H + 38} {...end}>{v.xEnds[0]}</text><text x={W - 6} y={H + 38} textAnchor="end" {...end}>{v.xEnds[1]}</text></g> : null}
          {v.yEnds ? <g><text x={16} y={H - 14} {...end}>{v.yEnds[0]}</text><text x={24} y={22} {...end}>{v.yEnds[1]}</text></g> : null}
          {v.items.map((x, i) => {
            const k = pop(x.at), c = [BLUE, ORANGE, GREEN, RED][i % 4], fs = fitText(x.label, 250, 32), ls = x.label.split('\n');
            const hh = ls.length * fs * 1.3 + 22;
            return <g key={i} opacity={Math.min(1, k * 1.5)} transform={`translate(${150 + x.x * (W - 300)} ${H - 62 - x.y * (H - 156)}) scale(${0.7 + 0.3 * k})`}>
              <rect x={-138} y={-hh / 2} width={276} height={hh} rx={18} fill="#fff" stroke={c} strokeWidth={6} />
              {ls.map((q, j) => <text key={j} y={(j - (ls.length - 1) / 2) * fs * 1.3 + fs * 0.36} textAnchor="middle" fontSize={fs} fontWeight={700} fill={INK}>{q}</text>)}</g>;
          })}
        </svg>
      );
    }
    case 'integral': {
      // 横が時間、縦がそのときのプログラミングの手間。塗った面積がソフトウェアエンジニアリング
      const W = 780, H = 350, n = 120;
      // 大小に意味を持たせない(本は、書く手間と保守の手間のどちらが大きいとは言っていない)
      const f = (x: number) => 0.56 + 0.07 * Math.sin(x * 19) + 0.045 * Math.sin(x * 43 + 1);
      const line = Math.min(1, Math.max(0, (t - v.from - 0.3) / 2));
      const end = v.phases[0]?.at ?? v.fill + 3;
      const fill = Math.min(1, Math.max(0, (t - v.fill) / Math.max(1.5, Math.min(3, end - v.fill))));
      const pts = (to: number) => Array.from({length: n + 1}, (_, i) => i / n).filter((x) => x <= to).map((x) => `${x * W},${H - f(x) * H}`).join(' L');
      return (
        <svg viewBox={`-60 -20 ${W + 90} ${H + 90}`} width={870} style={{overflow: 'visible'}}>
          {fill > 0 ? <path d={`M0,${H} L${pts(fill)} L${fill * W},${H}Z`} fill={ORANGE} opacity={0.4} /> : null}
          {line > 0 ? <path d={`M${pts(line)}`} fill="none" stroke={ORANGE} strokeWidth={9} strokeLinejoin="round" /> : null}
          <path d={`M0,-10 V${H} H${W + 14} M${W},${H - 13} l16,13 l-16,13`} fill="none" stroke={INK} strokeWidth={6} strokeLinecap="round" strokeLinejoin="round" />
          <text x={W} y={H + 50} textAnchor="end" fontSize={32} fontWeight={700} fill={INK}>時間</text>
          <text x={-28} y={H / 2} textAnchor="middle" fontSize={28} fontWeight={700} fill={INK} transform={`rotate(-90 -28 ${H / 2})`}>プログラミング</text>
          <text x={0} y={H + 50} fontSize={24} fill="#8a7666">※ イメージ図</text>
          {v.phases.map((p, i) => {
            const k = pop(p.at), x = [0.13, 0.47, 0.8][i] * W;
            return <g key={i} opacity={Math.min(1, k * 1.5)} transform={`translate(${x} ${H - 62}) scale(${0.7 + 0.3 * k})`}>
              <rect x={-75} y={-36} width={150} height={72} rx={36} fill="#fff" stroke={ORANGE} strokeWidth={5} />
              <text y={14} textAnchor="middle" fontSize={40} fontWeight={700} fill={INK}>{p.label}</text></g>;
          })}
        </svg>
      );
    }
    case 'timeline': {
      const n = v.items.length, H = Math.min(128, Math.floor(480 / n)), shown = v.items.filter((x) => x.at <= t).length;
      return (
        <div style={{position: 'relative', width: 870, height: n * H}}>
          <div style={{position: 'absolute', left: 203, top: H / 2, width: 8, height: Math.max(0, shown - 1) * H, background: '#cbbda9', borderRadius: 4}} />
          {v.items.map((x, i) => (
            <Pop key={i} at={x.at} style={{position: 'absolute', top: i * H, height: H, width: 870, display: 'flex', alignItems: 'center'}}>
              <div style={{width: 180, textAlign: 'right'}}><Text size={fitText(x.year, 176, 40)} color={x.hot ? ORANGE : BLUE}>{x.year}</Text></div>
              <div style={{width: 30, height: 30, borderRadius: 15, margin: '0 22px 0 12px', background: x.hot ? ORANGE : BLUE, border: '5px solid #fffdf6', boxSizing: 'border-box', flexShrink: 0}} />
              <div style={{flex: 1, background: x.hot ? '#fbe3cc' : SOFT, borderRadius: 16, padding: '7px 22px'}}><Text size={fitText(x.label, 575, 34)}>{x.label}</Text></div>
            </Pop>
          ))}
        </div>
      );
    }
    case 'array': {
      // 2種類が市松に並ぶ格子。beam は光の当たる範囲、lit はその光に反応する(光る)もの
      const ph = v.phases.filter((p) => p.at <= t).at(-1), k = ph ? Math.min(1, (t - ph.at) / 0.5) : 0;
      const c = ph?.color === 'green' ? '#4fb06a' : '#8a5cd0', nx = 8, ny = 4, S = 82;
      return (
        <div style={{width: 860, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14}}>
          <div style={{...row, gap: 44}}>{v.names.map((q, i) => <div key={i} style={{...row, gap: 12}}><div style={{width: 30, height: 30, borderRadius: 15, background: i ? BLUE : RED}} /><Text size={32}>{q}</Text></div>)}</div>
          <svg viewBox={`-30 -14 ${nx * S + 60} ${ny * S + 28}`} width={740}>
            <rect x={-24} y={-8} width={nx * S + 48} height={ny * S + 16} rx={24} fill={c} opacity={ph?.beam === 'all' ? 0.26 * k : 0} />
            <path d={[...Array.from({length: ny}, (_, j) => `M0 ${(j + 0.5) * S} H${nx * S}`), ...Array.from({length: nx}, (_, i) => `M${(i + 0.5) * S} 0 V${ny * S}`)].join(' ')} stroke="#cbbda9" strokeWidth={3} />
            {Array.from({length: nx * ny}, (_, n) => {
              const i = n % nx, j = Math.floor(n / nx), second = (i + j) % 2 === 1, x = (i + 0.5) * S, y = (j + 0.5) * S;
              const on = ph && (ph.lit === 'both' || (ph.lit === 'second' && second));
              const glow = on ? k * (0.75 + 0.25 * Math.sin(t * 6 + n)) : 0;
              return <g key={n}>
                {ph?.beam === 'second' && second ? <circle cx={x} cy={y} r={38} fill={c} opacity={0.3 * k} /> : null}
                {on ? <g stroke="#f5b82e" strokeWidth={6} strokeLinecap="round" opacity={glow}>{Array.from({length: 8}, (_, q) => { const a = (q * Math.PI) / 4; return <path key={q} d={`M${x + 25 * Math.cos(a)} ${y + 25 * Math.sin(a)} L${x + 35 * Math.cos(a)} ${y + 35 * Math.sin(a)}`} />; })}</g> : null}
                <circle cx={x} cy={y} r={18} fill={second ? BLUE : RED} /></g>;
            })}
          </svg>
          {ph ? <Pop key={ph.at} at={ph.at} style={{background: SOFT, borderRadius: 20, padding: '8px 34px'}}><Text size={fitText(ph.text, 780, 38)}>{ph.text}</Text></Pop> : <div style={{height: 67}} />}
        </div>
      );
    }
    case 'wave': return (
      <div style={{width: 870, display: 'flex', flexDirection: 'column', gap: 20}}>
        {v.rows.map((r, i) => {
          const H = v.rows.length > 2 ? 130 : 180, to = Math.min(1, Math.max(0, (t - r.at) / 1.2)), c = [BLUE, ORANGE, GREEN][i % 3];
          const d = Array.from({length: 121}, (_, k) => (k / 120) * to).map((x) => `${x * 520},${H / 2 - Math.sin(x * Math.PI * 6) * r.amp * (H / 2 - 12)}`).join(' L');
          return <Pop key={i} at={r.at} style={{display: 'flex', alignItems: 'center', gap: 26, background: SOFT, borderRadius: 22, padding: '12px 24px'}}>
            <div style={{width: 270}}><Text size={fitText(r.label, 262, 40)} color={c}>{r.label}</Text>{r.sub ? <Text size={fitText(r.sub, 262, 30)}>{r.sub}</Text> : null}</div>
            <svg viewBox={`0 0 526 ${H}`} width={526}><path d={`M0 ${H / 2} H526`} stroke="#cbbda9" strokeWidth={3} strokeDasharray="8 8" /><path d={`M${d}`} fill="none" stroke={c} strokeWidth={9} strokeLinecap="round" strokeLinejoin="round" /></svg></Pop>;
        })}
        <div style={{fontSize: 24, color: '#8a7666'}}>※ イメージ図</div>
      </div>
    );
    case 'error': {
      const X = (q: number) => 40 + ((q - v.min) / (v.max - v.min)) * 780, u = v.unit ?? '';
      const e = Math.min(1, Math.max(0, (t - v.errAt) / 0.8)), a = pop(v.valueAt), rf = v.ref ? pop(v.ref.at) : 0;
      const step = [0.5, 1, 2, 5, 10, 20].find((q) => (v.max - v.min) / q <= 8) ?? 50;
      const ticks = Array.from({length: 60}, (_, i) => Math.ceil(v.min / step) * step + i * step).filter((q) => q <= v.max + 1e-9);
      return (
        <div style={{width: 860, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12}}>
          <svg viewBox="0 0 860 300" width={860}>
            <path d="M20 230 H840" stroke={INK} strokeWidth={5} strokeLinecap="round" />
            {ticks.map((q) => <g key={q}><path d={`M${X(q)} 222 V238`} stroke={INK} strokeWidth={4} /><text x={X(q)} y={274} textAnchor="middle" fontSize={28} fontWeight={700} fill="#8a7666">{`${q}${u}`}</text></g>)}
            {v.ref ? <g opacity={Math.min(1, rf * 1.5)}><path d={`M${X(v.ref.value)} 60 V230`} stroke={GREEN} strokeWidth={6} strokeDasharray="12 10" /><text x={X(v.ref.value)} y={44} textAnchor="middle" fontSize={32} fontWeight={700} fill={GREEN}>{v.ref.label}</text></g> : null}
            {e > 0 ? <g><rect x={X(v.value - v.err * e)} y={122} width={X(v.value + v.err * e) - X(v.value - v.err * e)} height={56} rx={8} fill={ORANGE} opacity={0.35} />
              <path d={`M${X(v.value - v.err * e)} 150 H${X(v.value + v.err * e)} M${X(v.value - v.err * e)} 126 V174 M${X(v.value + v.err * e)} 126 V174`} stroke={ORANGE} strokeWidth={7} strokeLinecap="round" /></g> : null}
            <g opacity={Math.min(1, a * 1.5)}><circle cx={X(v.value)} cy={150} r={15} fill={RED} /><text x={X(v.value) - 14} y={104} textAnchor="end" fontSize={44} fontWeight={700} fill={RED}>{`${v.value}${u}`}</text></g>
          </svg>
          {(v.notes ?? []).map((x, i) => <Pop key={i} at={x.at} style={{background: SOFT, borderRadius: 20, padding: '8px 34px', textAlign: 'center'}}><Text size={fitText(x.text, 780, 38)}>{x.text}</Text></Pop>)}
        </div>
      );
    }
    case 'balance': {
      const a = Math.sin((t - v.from) * 2.1) * 9; // 決めかねて揺れる天秤
      const r = (a * Math.PI) / 180, X = 150 * Math.cos(r), Y = 150 * Math.sin(r);
      const pan = (x: number, y: number, c: string) => <g key={x} transform={`translate(${x} ${y})`}>
        <path d="M0 0 L-52 88 M0 0 L52 88" stroke={INK} strokeWidth={4} /><path d="M-66 88 H66 Q54 124 0 124 Q-54 124 -66 88Z" fill={c} /></g>;
      return (
        <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14}}>
          <svg viewBox="-240 -30 480 250" height={205}>
            <path d="M0 0 V200 M-70 206 H70" stroke={INK} strokeWidth={10} strokeLinecap="round" />
            <path d={`M${-X} ${-Y} L${X} ${Y}`} stroke={INK} strokeWidth={10} strokeLinecap="round" />
            {pan(-X, -Y, BLUE)}{pan(X, Y, ORANGE)}<circle r={14} fill={INK} />
          </svg>
          {v.notes.map((x, i) => <Pop key={i} at={x.at} style={{background: SOFT, borderRadius: 20, padding: '6px 34px', textAlign: 'center'}}><Text size={36}>{x.text}</Text></Pop>)}
        </div>
      );
    }
  }
};

export const VisualView = ({v}: {v: Visual}) => {
  const p = usePop()(v.headAt ?? v.from);
  return (
    <div style={{flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0, paddingBottom: 18}}>
      {v.head ? <div style={{textAlign: 'center', fontSize: Math.min(50, Math.floor(880 / v.head.length)), fontWeight: 700, marginTop: 10, opacity: Math.min(1, p * 1.5), whiteSpace: 'nowrap'}}>{v.head}</div> : null}
      <Fit><Body v={v} /></Fit>
    </div>
  );
};
