import {AbsoluteFill, Audio, interpolate, OffthreadVideo, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Character, COLORS} from './Character';
import {VisualView} from './Visuals';
import type {Props, Visual} from './types';

const FONT = '"BIZ UDPGothic", "Hiragino Maru Gothic ProN", "Hiragino Kaku Gothic ProN", sans-serif';
const phrase = {wordBreak: 'auto-phrase' as never, textWrap: 'balance' as never};

/** 板書の見出しは、いちばん長いカタカナ語が枠(約900px)に入る大きさにする。 */
const fit = (s: string) => {
  const longest = Math.max(...(s.match(/[ァ-ヶー]+/g) ?? ['']).map((w) => w.length));
  return Math.min(96, Math.floor(880 / Math.max(longest + 2, 9)));
};

const MAX = 25; // 字幕1行の字数の上限(68px で枠に収まる数)
/** 長い字幕は句読点で2行に割る。長さが最もそろう切れ目を選ぶ。上限を超えた行は subtitleSize で字を小さくする。 */
export const splitLine = (s: string): string[] => {
  if (s.length <= MAX) return [s];
  const cuts = [...s.matchAll(/[、。？！]/g)].map((m) => m.index + 1).filter((i) => i < s.length);
  if (!cuts.length) return [s];
  const best = cuts.reduce((a, b) => (Math.abs(s.length / 2 - a) <= Math.abs(s.length / 2 - b) ? a : b));
  return [s.slice(0, best), s.slice(best)];
};

const subtitleSize = (ls: string[]) => Math.min(68, Math.floor(1730 / Math.max(...ls.map((l) => l.length))));

const Board = ({title, book, sections, now, visual}: {title: string; book: string; sections: Props['sections']; now: number; visual?: Visual}) => {
  const {fps} = useVideoConfig();
  const t = useCurrentFrame() / fps;
  const cur = sections[now];
  const inn = interpolate(t - (cur?.start ?? 0), [0, 0.5], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <div style={{position: 'absolute', left: 450, right: 450, top: 52, height: 724, borderRadius: 28, background: '#fffdf6',
      border: '10px solid #5b4636', boxShadow: '0 14px 0 rgba(60,40,20,.25)', padding: '30px 50px 34px', boxSizing: 'border-box',
      display: 'flex', flexDirection: 'column', color: '#3a2c22'}}>
      <div style={{fontSize: 30, color: '#8a7666'}}>{book}</div>
      {visual && visual.type !== 'section' ? <VisualView key={visual.from} v={visual} /> : <div style={{flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', textAlign: 'center',
        opacity: inn, transform: `translateY(${(1 - inn) * 30}px)`}}>
        <div lang="ja" style={{fontSize: fit(cur ? cur.name : title), fontWeight: 700, lineHeight: 1.35, ...phrase}}>{cur ? cur.name : title}</div>
      </div>}
      {/* いまどの節か */}
      <div style={{display: 'flex', gap: 12}}>
        {sections.map((s, i) => (
          <div key={s.name} style={{flex: 1, height: 14, borderRadius: 7, background: i < now ? '#c9b8a6' : i === now ? '#e8833a' : '#ece3d6'}} />
        ))}
      </div>
    </div>
  );
};

/** 話者のそばに斜めに出るツッコミのテロップ。 */
const Telop = ({text, at, right}: {text: string; at: number; right: boolean}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  if (frame / fps < at) return null;
  const p = spring({frame: frame - at * fps, fps, config: {damping: 9, stiffness: 190, mass: 0.6}});
  return (
    <div style={{position: 'absolute', top: 235, [right ? 'right' : 'left']: 60, fontSize: 74, fontWeight: 700, color: '#ffe14a', whiteSpace: 'nowrap',
      WebkitTextStroke: '18px #c22d1f', paintOrder: 'stroke fill', transform: `rotate(${right ? 7 : -7}deg) scale(${p})`}}>{text}</div>
  );
};

const cameFrom3D = (all: Visual[], v: Visual) => all[all.indexOf(v) - 1]?.type === 'clip3d';
const FADE = 0.35; // 板書と3Dの切り替わり(秒)
/** 全画面の3Dの映像。板書の上に重ね、出入りで溶かす。次も3Dなら、消さずに次の場面を上に溶かし込む。 */
const Clip = ({v, chained}: {v: Extract<Visual, {type: 'clip3d'}>; chained: boolean}) => {
  const {fps} = useVideoConfig();
  const t = useCurrentFrame() / fps, f0 = Math.round(v.from * fps);
  return (
    <AbsoluteFill style={{opacity: interpolate(t, [v.from, v.from + FADE, v.until, v.until + FADE], [0, 1, 1, chained ? 1 : 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})}}>
      <Sequence from={f0} durationInFrames={Math.ceil((v.until - v.from + FADE) * fps)}><OffthreadVideo muted src={staticFile(v.src)} /></Sequence>
    </AbsoluteFill>
  );
};

export const Dialogue = (p: Props) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = frame / fps;
  // 字幕は次の行が始まるまで出し続ける(行間の短い無音で消えてちらつくのを防ぐ)
  let line = p.lines[0];
  for (const l of p.lines) { if (l.start > t) break; line = l; }
  let now = -1;
  p.sections.forEach((s, i) => { if (s.start <= t) now = i; });
  const cur = p.visuals.filter((v) => v.from <= t).at(-1);
  // 3Dの間、下の板書は直前の図のままにする
  const visual = p.visuals.filter((v) => v.from <= t && v.type !== 'clip3d').at(-1);
  const clips = p.visuals.filter((v) => v.type === 'clip3d').filter((v) => t >= v.from && t < v.until + FADE);
  const chained = (v: Visual) => p.visuals[p.visuals.indexOf(v) + 1]?.type === 'clip3d';
  // 3Dの間は2人を隅に小さくする(0 = ふつう、1 = 小さい)
  const small = clips.length > 1 ? 1 : clips.length ? interpolate(t, [clips[0].from, clips[0].from + FADE, clips[0].until, clips[0].until + FADE], [cameFrom3D(p.visuals, clips[0]) ? 1 : 0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}) : 0;
  const corner = (side: 'left' | 'right') => ({transform: `scale(${1 - 0.36 * small})`, transformOrigin: `${side} bottom`});
  if (!line) return null;
  const c = COLORS[line.speaker];
  const zoom = line.zoom && cur?.type !== 'clip3d' ? interpolate(t - line.start, [0, 0.18], [1, 1.08], {extrapolateRight: 'clamp'}) : 1;
  const last = p.duration;
  const sub = splitLine(line.line);
  const stroke = {WebkitTextStroke: `16px ${c.dark}`, paintOrder: 'stroke fill' as const};
  return (
    <AbsoluteFill style={{fontFamily: FONT, background: 'linear-gradient(#cfeaf5 0%, #eaf6e4 70%, #d9c7a8 70%, #c9b28d 100%)'}}>
      {p.audio ? <Audio src={staticFile(p.audio)} /> : null}
      {p.bgm ? <Audio loop src={staticFile('sounds/bgm.wav')} volume={(f) => 0.13 * interpolate(f / fps, [0, 1, last - 1.5, last], [0, 1, 1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'})} loopVolumeCurveBehavior="extend" /> : null}
      {p.sounds.map((s, i) => <Sequence key={i} from={Math.round(s.at * fps)} layout="none"><Audio src={staticFile(`sounds/${s.name}.wav`)} volume={0.35} /></Sequence>)}
      <AbsoluteFill style={{transform: `scale(${zoom})`, transformOrigin: line.speaker === 'Zundamon' ? '88% 60%' : '12% 55%'}}>
      <Board title={p.title} book={p.book} sections={p.sections} now={now} visual={visual} />
      {clips.map((v) => <Clip key={v.from} v={v} chained={chained(v)} />)}
      <AbsoluteFill style={corner('left')}><Character who="Metan" side="left" width={440} line={line} chara={p.charas.Metan} /></AbsoluteFill>
      <AbsoluteFill style={corner('right')}><Character who="Zundamon" side="right" width={440} line={line} chara={p.charas.Zundamon} /></AbsoluteFill>
      </AbsoluteFill>
      {line.telop ? <Telop key={line.start} text={line.telop.text} at={line.telop.at} right={(line.telop.who ?? line.speaker) === 'Zundamon'} /> : null}
      <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 270, background: 'rgba(20,16,12,.55)'}} />
      <div style={{position: 'absolute', left: 90, right: 90, bottom: 18, height: 236, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
        <div lang="ja" style={{fontSize: subtitleSize(sub), fontWeight: 700, lineHeight: 1.42, color: '#fff', textAlign: 'center', ...phrase, ...stroke}}>{sub.map((l, i) => <div key={i}>{l}</div>)}</div>
      </div>
      <div style={{position: 'absolute', right: 24, top: 14, fontSize: 22, color: small > 0.5 ? '#dfe5e8' : '#5b4636'}}>VOICEVOX:ずんだもん / VOICEVOX:四国めたん / 立ち絵:坂本アヒル</div>
    </AbsoluteFill>
  );
};
