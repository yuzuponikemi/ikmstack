import {Img, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Chara, Line, Speaker} from './types';

export const COLORS: Record<Speaker, {main: string; dark: string; name: string}> = {
  Zundamon: {main: '#7ac943', dark: '#2f6b14', name: 'ずんだもん'},
  Metan: {main: '#f06ba8', dark: '#94245a', name: '四国めたん'},
};

/** 今の口の形。母音の列(行の先頭からの秒)から引く。話していなければ閉じる。 */
export const mouthAt = (line: Line | undefined, t: number): string => {
  if (!line) return '';
  let shape = '';
  for (const [s, v] of line.mouth) { if (line.start + s > t) break; shape = v; }
  return shape;
};

/** まばたき。キャラごとに周期をずらす。 */
const blinking = (t: number, offset: number) => {
  const cycle = 3.7 + offset * 0.9;
  const p = (t + offset * 1.7) % cycle;
  return p < 0.13;
};

const Placeholder = ({who, mouth, closed}: {who: Speaker; mouth: string; closed: boolean}) => {
  const c = COLORS[who];
  const h: Record<string, [number, number]> = {'': [26, 3], N: [18, 4], a: [34, 30], i: [38, 10], u: [16, 14], e: [34, 20], o: [24, 26]};
  const [rx, ry] = h[mouth] ?? h[''];
  return (
    <svg viewBox="0 0 400 640" style={{width: '100%'}}>
      <path d="M60 640 Q60 400 200 400 Q340 400 340 640Z" fill={c.main} />
      <circle cx={200} cy={230} r={165} fill="#ffe9d6" stroke={c.dark} strokeWidth={6} />
      <path d="M35 230 A165 165 0 0 1 365 230 Q300 120 200 150 Q100 120 35 230Z" fill={c.main} />
      {[140, 260].map((x) => <ellipse key={x} cx={x} cy={245} rx={16} ry={closed ? 2.5 : 26} fill="#333" />)}
      <ellipse cx={200} cy={325} rx={rx} ry={ry} fill="#a33" />
    </svg>
  );
};

export const Character = ({who, line, side, width, chara}: {who: Speaker; line?: Line; side: 'left' | 'right'; width: number; chara?: Chara}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = frame / fps;
  const active = line?.speaker === who;
  const mouth = active ? mouthAt(line, t) : '';
  const face = (active ? line?.face : line?.react) ?? 'normal';
  const closed = blinking(t, who === 'Metan' ? 1 : 0);
  // 話し始めに一度だけ軽く跳ねる。話していない側は少し暗くする
  const since = active && line ? t - line.start : 9;
  const hop = interpolate(since, [0, 0.12, 0.28], [0, -16, 0], {extrapolateRight: 'clamp'});
  // 驚き・ショックは小刻みに震える
  const shake = face === 'shock' ? Math.sin(t * 55) * 4 : 0;
  const breath = Math.sin(t * 1.6 + (who === 'Metan' ? 1 : 0)) * 3;
  const layer = {position: 'absolute' as const, left: 0, top: 0, width: '100%'};
  return (
    <div style={{position: 'absolute', bottom: 0, [side]: chara ? -50 : 0, width: chara ? 580 : width, transform: `translateX(${shake}px) translateY(${hop + breath + 6}px)`,
      filter: active ? 'none' : 'brightness(0.88) saturate(0.9)'}}>
      {chara ? (
        <div style={{position: 'relative', width: '100%', aspectRatio: chara.aspect}}>
          <Img src={staticFile(chara.images[`${face}|${closed ? 'closed' : 'open'}|${mouth}`] ?? chara.images['normal|open|'])} style={layer} />
        </div>
      ) : <Placeholder who={who} mouth={mouth} closed={closed} />}
    </div>
  );
};
