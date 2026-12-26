# 図と演出: 台本 → 板書の図 + 行ごとの表情・効果音・テロップ

ずんだもん(右・聞き手)と四国めたん(左・案内役)の解説動画。中央の板書に、台詞に合わせて図が出る。
**音を消しても、板書だけで話の要点が追える**ことがゴール。

## 入力(パスは依頼文にある)

- `lines.txt`: `番号|話者|台詞|根拠の単元ID`。番号は0始まりで、`## 節` の行は数えない。
- `timing.json`: 各行の秒数(`start` / `end`。`section` の要素を除いて数えると行番号と一致)。
- `units.txt`: 章の訳文。図に書く事実の根拠。
- 例: スキルの `assets/example_{lines.txt,visuals.json,direction.json}`(別の題材。書き方と密度の見本)

## 1. 図 `visuals.json`(JSON の配列、出る順)

時刻はすべて `[行番号]`(その行の頭)か `[行番号, "その行に実在する言葉"]`(その言葉のところ)で書く。

共通: `"type"`, `"from"`(図が出る時刻。次の図の from まで表示)、`"head"`(見出し、20字以内。section と big 以外は必須)、`"headAt"`(任意)。

| type | 使いどころ | 項目 |
|---|---|---|
| `section` | 節の最初の行。節名を大きく出す | なし |
| `compare` | 2つの対比 | `op`("≠" "→" "⇄" ">" "" など。右側と同時に出る)、`left` / `right`: `{icon,label,sub?,at?}` |
| `cards` | 並列の2〜6個(4個以上は2段になる) | `items`: `[{icon,label,at}]` |
| `checks` | 正誤・条件・要点の列(最大4行) | `icon?`、`rows`: `[{mark,text,at}]`。mark は `o` 正しい/望ましい・`x` 本が否定するもの/困りごと・`tri` 条件つき(条件も書く)・`dot` 中立の事実 |
| `flow` | 手順・因果・循環(2〜4段) | `steps`: `[{icon?,label,at}]`、`loop?`(最後から最初へ戻る) |
| `big` | 用語の名前・数字・決めの一言 | `head?`、`icon?`、`text`(14字以内)、`textAt?`(名前が台詞の後半で出るとき)、`sub?`(1行22字、2行まで)、`subAt?` |
| `graph` | 増え方・減り方のイメージ | `xLabel`、`yLabel`、`series`: `[{shape,label,at}]`(shape は flat/linear/super/down、最大3本、label は7字以内) |
| `range` | 両端のある幅 | `left` / `right`: `{label,sub?,at}`、`mid?`: `{label,at,pos?}`(pos は 0=左端〜1=右端、省くと中央) |
| `shape` | 層の形そのものが要点(ピラミッドなど) | `shape`(pyramid 下が広い / inverted 上が広い / hourglass 真ん中が細い)、`layers`: `[{label,at}]`(上から順、2〜4層)、`notes?`: `[{text,at}]`(最大3、1行8字くらい) |
| `bar` | 全体に占める割合 | `parts`: `[{label,value,at}]`(value は数。「約」は label に書くと、帯の中の数にも付く。label に数字を書くと、横に値を重ねて出さない)、`unit?`(既定 %) |
| `matrix` | 2つの軸の上に例を置く | `xLabel`、`yLabel`、`xEnds?` / `yEnds?`: `["小さい","大きい"]`、`items`: `[{label,x,y,at}]`(x・y は 0〜1、label は1行8字で2行まで) |
| `array` | 2種類のものが交互に並ぶ格子に、光や操作が全体/片方だけに及ぶ様子 | `names`: `["赤の名前","青の名前"]`、`phases`: `[{beam,lit,color?,text,at}]`(3つまで。次の phase で置き換わる。beam 当たる範囲・lit 反応するもの: none / all(lit は both) / second=青だけ。color: purple / green) |
| `timeline` | 年表(3〜6行。上から古い順) | `items`: `[{year,label,hot?,at}]`(year は「2024」「2024秋」など。hot は今日の主役。label は1行17字) |
| `wave` | 信号の揺れの大きさの違い | `rows`: `[{label,sub?,amp,at}]`(3つまで。amp は 0〜1。label は1行7字) |
| `error` | 測った値と誤差の幅、比べる基準 | `min` `max`(軸)、`value` `err` `unit?`、`valueAt` `errAt`、`ref?`: `{value,label,at}`、`notes?`: `[{text,at}]`(2つまで) |
| `sim` | 自作の模型の記録を動かして見せる(原子配列の装填→撮影→判定→並べ替え) | `sim`: `sims/` の記録名、`credit`: 「自作の模型(論文の測定ではない)」、`stages`: `[{show,text,at}]`(5つまで。show: load / image / detect / move / result。move は4秒以上。text は1行11字) |
| `tweezer3d` | 光ピンセットの立体の図 | `stages`: `[{show,text?,light?,lit?,at}]`(show: beam 焦点 / trap 原子が捕まる / array 焦点を並べる / flood 光を全体に当てる / zone 測る原子(青)を離れた区画へ運んで、そこだけに当てる / hide 残す原子(赤)を別の光で覆ってから、全体に当てる / pair 並んだ2個 / rydberg 左の原子が持ち上がり、影響の届く範囲が広がる / blocked 右の原子は同時には持ち上がれない。lit 反応するもの: none / both / second=青。light: purple / green。array に `"empty": true` で約半分の席を空ける)、`names?`: `["赤の名前","青の名前"]`。動きは段が替わるたびに始めから。beam・trap / array・flood・zone・hide / pair・rydberg・blocked の3組は同じ図に混ぜない |
| `plot` | 自作の計算のグラフを、線が左から伸びる形で見せる(目盛りつき。原図の代わりにはしない) | `sim`: `sims/` の記録名、`credit`: 「自作の模型(論文の測定ではない)」、`stages`: `[{show,text?,at}]`(5つまで。show は、その段で見せる series の名前の配列。前の段から続く線はそのまま、新しい線だけ伸びる。前の線を残すなら毎回書く) |
| `layers3d` | 立体に重ねた3つの面(下から 1 橙・2 青緑・3 灰)と、磁場で面を選ぶしくみ | `stages`: `[{show,plane?,text?,at}]`(5つまで。show: stack 面が1つずつ現れる / focus plane にピントを合わせて撮る。光は全部に当たり、ほかの面はぼける / all 光を全体に当て全部が反応 / gradient 高さで磁場が変わり、右のグラフで共鳴の周波数が面ごとにずれる / select 光は全体に当たるが、周波数の合う plane だけ反応 / shelve plane を避難させ、残りの面だけ反応)。plane は focus・select・shelve で必須。gradient と select は続けても動きがやり直しにならない。ほかは段ごとに始めから |
| `cavity` | 向かい合う鏡や輪の中で光が回るしくみ | `stages`: `[{show,text?,at}]`(show: rough ふるえた光が鏡へ向かう / filter 2枚の鏡の間を往復し、整った光だけが抜ける / single 赤い光が結晶を1回だけ通り、紫が少し出る / ring 4枚の鏡の輪で赤い光が回って強まり、紫がたくさん出る)。rough・filter と single・ring は同じ図に混ぜない |
| `clip3d` | 全画面の3Dの映像。形・場所・動きが要点のところ(依頼文に3Dの場面があるときだけ) | `clip`(場面の名前)、`cues`: `{合図の名前: [行, "言葉"]}`。書き方は `clips3d.md`。`head` は要らない |
| `figure` | 論文などの原図そのもの(囲みと日本語の札つき) | `fig`、`credit`、`crop?`、`views?`、`marks?`、`labels?`。書き方は `figures.md`(原図のある材料だけ) |
| `balance` | 天秤(判断・釣り合い) | `notes`: `[{text,at}]`(最大2) |

icon: clock team person balance code cycle bug lock money bulb warn server doc search gear pen branch flag chat chart hammer pot plane key heart book speed trash

- 1枚は **8〜20秒(おおむね2〜6行)**。話題が変わったら替える。用語の名前だけを見せる `big` は3〜7秒でよい。1章で90〜110枚(節の扉を含む)が目安。見出しだけで中身が出ない時間は5秒まで。
- 項目は、台詞でその話が出る瞬間に1つずつ出す。先に答えを見せない。
- 1項目は、1行20字以内で2行まで(`\n` で改行)。対比やカードの中の `label`(3段までの `flow` も)は1行10字、4段の `flow` は1行5字、`sub` は1行16字くらいが読みやすい。台詞の丸写しではなく、要点の言葉にする。
- 節の最初は `section` を出し、2〜4秒後(同じ行の後半の言葉か、次の行)に次の図へ替える。
- 対比で「どちらを取るか」が要点なら、`sub` で示す(≠ だけでは伝わらない)。
- 話の始まり(挨拶の間)は図を出さず、章の題名を見せておく。最初の図は、章の問いが出るところから。
- 同じ type を3枚続けない。用語の初登場は `big` で名前を見せる(`shape` や `matrix` でそのまま見せられるなら、見出しを `headAt` で名前に合わせて出せばよい)。まとめの節は、要点を1つずつ別の図で出し、最後の1枚で全部を並べて締める。

**事実の決まり**: 図に書くのは台詞か単元にあることだけ。限定語(「多くの場合」「おそらく」)を落として断定にしない。`graph` は本が増減の形を言っているときだけ使う。`x` は本が否定しているものか、本が困りごととして挙げたものだけに付け(本の主張そのものや否定文には付けない。二重否定に読める)、ずんだもんの早とちりに付けるときは直後の訂正に合わせて出す。

## 2. 演出 `direction.json`(JSON の配列、全部の行に1つずつ)

`{"line":番号, "face":話者の表情, "react"?:聞き手の表情, "se"?:"jump"|"shock", "telop"?:{"text":8字以内,"at":時刻,"who"?:"Zundamon"|"Metan"(どちらの頭上に出すか。省くと話者)}, "zoom"?:true}`

- Zundamon: normal smile think surprise smug troubled shock ／ Metan: normal smile point surprise serious troubled
- 表情は台詞の気持ちに合わせる。normal は全体の3割以上に残し、同じ話者で3行続けて normal 以外にしない。`shock` は章で3〜5回まで。
- `react` は相手の言葉に反応するときだけ(全体の3割まで)。
- `telop` と `se` は、それぞれ1分に1つくらい(40秒以上あける)。`zoom` は章で4〜6回。図の音は自動で付くので書かない。
- telop はツッコミか心の声。本の主張を書かない。

書き終えたら、依頼文の検査を回し、「問題なし」になるまで直す。検査は形式しか見ないので、質(台詞の要点か、音なしで追えるか、本に無い断定が無いか)は自分で見直す。
完了報告は、検査の出力、迷った点、部品が足りずに表しきれなかった場面だけ。
