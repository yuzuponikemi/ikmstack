export type Speaker = 'Zundamon' | 'Metan';
export type Line = {speaker: Speaker; line: string; start: number; end: number; mouth: [number, string][]; section: number;
  /** 話者の表情、聞き手の表情(省くと normal)、テロップ、ズーム */
  face?: string; react?: string; telop?: {text: string; at: number; who?: Speaker}; zoom?: boolean};
/** 立ち絵。無ければ仮の絵を描く。images のキーは "smile|open|a" のように 表情|目|口。どれも同じ大きさの透過 PNG。 */
export type Chara = {images: Record<string, string>; aspect: number};
export type Props = {
  title: string; book: string; audio: string; duration: number;
  sections: {name: string; start: number}[]; lines: Line[]; visuals: Visual[]; sounds: {name: string; at: number}[]; bgm: boolean;
  charas: Partial<Record<Speaker, Chara>>;
};

export type IconName = 'clock' | 'team' | 'person' | 'balance' | 'code' | 'cycle' | 'bug' | 'lock' | 'money' | 'bulb' | 'warn' | 'server'
  | 'doc' | 'search' | 'gear' | 'pen' | 'branch' | 'flag' | 'chat' | 'chart' | 'hammer' | 'pot'
  | 'plane' | 'key' | 'heart' | 'book' | 'speed' | 'trash';
type Base = {from: number; head?: string; headAt?: number};
type Side = {icon: IconName; label: string; sub?: string; at?: number};
/** 板書の図。at などは動画の先頭からの秒(prepare.py が台詞の言葉から求める)。 */
export type Visual = Base & (
  | {type: 'section'}
  | {type: 'compare'; op: string; left: Side; right: Side}
  | {type: 'cards'; items: {icon: IconName; label: string; at: number}[]}
  | {type: 'checks'; icon?: IconName; rows: {mark: 'o' | 'x' | 'tri' | 'dot'; text: string; at: number}[]}
  | {type: 'integral'; fill: number; phases: {label: string; at: number}[]}
  | {type: 'flow'; steps: {icon?: IconName; label: string; at: number}[]; loop?: boolean}
  | {type: 'big'; icon?: IconName; text: string; textAt?: number; sub?: string; subAt?: number}
  | {type: 'graph'; xLabel: string; yLabel: string; series: {shape: 'flat' | 'linear' | 'super' | 'down'; label: string; at: number}[]}
  | {type: 'range'; left: {label: string; sub?: string; at: number}; right: {label: string; sub?: string; at: number}; mid?: {label: string; at: number; pos?: number}}
  | {type: 'shape'; shape: 'pyramid' | 'inverted' | 'hourglass'; layers: {label: string; at: number}[]; notes?: {text: string; at: number}[]}
  | {type: 'bar'; parts: {label: string; value: number; at: number}[]; unit?: string}
  | {type: 'matrix'; xLabel: string; yLabel: string; items: {label: string; x: number; y: number; at: number}[]; xEnds?: [string, string]; yEnds?: [string, string]}
  | {type: 'balance'; notes: {text: string; at: number}[]}
);
