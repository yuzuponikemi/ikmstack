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
/** 原図の中の場所。左上が 0,0、右下が 1,1 の [x, y, 幅, 高さ]。 */
export type Box = [number, number, number, number];
type Base = {from: number; head?: string; headAt?: number};
type Side = {icon: IconName; label: string; sub?: string; at?: number};
/** 原子配列の模型の記録(prepare.py が章の sims/<名前>.json から要る所だけ入れる)。 */
export type SimData = {n: number; m: number; offset: number; pitch: number; load: string; frame: {w: number; h: number; px: number[]};
  moves: {src: [number, number]; dst: [number, number]; path: [number, number][]; t0: number; t1: number; tr0: number; tr1: number; carried: boolean; lost: boolean}[]};
/** 計算したグラフ(章の sims/<名前>.json)。series の線は、段に名前が出たときに左から描かれる。lines が複数なら細い線の束。 */
export type PlotData = {xLabel: string; yLabel: string; x: [number, number]; y: [number, number]; xTicks: number[]; yTicks: number[];
  series: Record<string, {label: string; color: string; lines: [number, number][][]; dash?: boolean; fill?: boolean}>};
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
  | {type: 'figure'; fig: string; src: string; w: number; h: number; credit?: string; crop?: Box; views?: {crop: Box; at: number}[];
     marks?: {box: Box; text?: string; side?: 'top' | 'bottom' | 'left' | 'right'; color?: 'red' | 'blue' | 'orange' | 'green'; at: number}[]; labels?: {box: Box; text: string; rot?: number; at?: number}[]}
  | {type: 'array'; names: [string, string]; phases: {beam: 'none' | 'all' | 'second'; lit: 'none' | 'both' | 'second'; color?: 'purple' | 'green'; text: string; at: number}[]}
  | {type: 'wave'; rows: {label: string; sub?: string; amp: number; at: number}[]}
  | {type: 'error'; min: number; max: number; value: number; err: number; unit?: string; valueAt: number; errAt: number; ref?: {value: number; label: string; at: number}; notes?: {text: string; at: number}[]}
  | {type: 'sim'; sim: string; credit: string; until: number; data: SimData; stages: {show: 'load' | 'image' | 'detect' | 'move' | 'result'; text: string; at: number}[]}
  | {type: 'tweezer3d'; until: number; names?: [string, string]; stages: {show: 'beam' | 'trap' | 'array' | 'flood' | 'zone' | 'hide' | 'pair' | 'rydberg' | 'blocked'; text?: string; light?: 'purple' | 'green'; lit?: 'none' | 'both' | 'second'; empty?: boolean; at: number}[]}
  | {type: 'plot'; sim: string; credit: string; until: number; data: PlotData; stages: {show: string[]; text?: string; at: number}[]}
  | {type: 'layers3d'; until: number; stages: {show: 'stack' | 'focus' | 'all' | 'gradient' | 'select' | 'shelve'; plane?: 1 | 2 | 3; text?: string; at: number}[]}
  /** 全画面の3Dの映像(字幕と声なし)。cues は場面の中の出来事の時刻で、3D側の演出が使う。 */
  | {type: 'clip3d'; clip: string; src: string; until: number; cues: Record<string, number>}
  | {type: 'cavity'; until: number; stages: {show: 'rough' | 'filter' | 'single' | 'ring'; text?: string; at: number}[]}
  | {type: 'timeline'; items: {year: string; label: string; hot?: boolean; at: number}[]}
  | {type: 'balance'; notes: {text: string; at: number}[]}
);
