#!/usr/bin/env python3
"""坂本アヒル氏の立ち絵 PSD から、表情×目×口の透過 PNG を public/chars/ に書き出す。

使い方: uv run --with 'psd-tools[composite]' python -I export_chars.py <W>/video zunda.psd metan.psd
PSDTool の決まり: 名前が * で始まるレイヤーは同じ階層で1つだけ表示、! で始まるものは常に表示。
素材は git に入れない。
"""
import json
import sys
from pathlib import Path

from PIL import Image
from psd_tools import PSDImage

OUT = Path(sys.argv.pop(1)) / "public" / "chars"

Z_EYES = ["!目/*目セット", "!目/*目セット/!黒目/*普通目"]
Z_BODY = ["*服装1", "*服装1/*いつもの服", "!枝豆/*枝豆通常"]
ZR, ZL = "*服装1/!右腕/*", "*服装1/!左腕/*"
M_EYES = ["!目/*目セット", "!目/*目セット/!黒目/*カメラ目線"]
M_BODY = ["*白ロリ服"]
MR, ML = "*白ロリ服/!右腕/*", "*白ロリ服/!左腕/*"

# 表情: open/closed は目、mouth は口の上書き(閉じ口は "")、show は記号などの追加表示
CONF = {
    "Zundamon": {
        "body": Z_BODY,
        "mouths": {"": "*むふ", "a": "*ほあー", "i": "*ほあ", "u": "*ゆ", "e": "*ほあ", "o": "*お", "N": "*むふ"},
        "symbols": ["記号など/汗1", "記号など/汗2", "記号など/涙", "!顔色/かげり"],
        "faces": {
            "normal": {"on": ["!眉/*普通眉", "!顔色/*ほっぺ", ZR + "基本", ZL + "基本"], "open": Z_EYES + ["!目/*目セット/*普通白目"], "closed": ["!目/*UU"]},
            "smile": {"on": ["!眉/*上がり眉", "!顔色/*ほっぺ2", ZR + "手を挙げる", ZL + "腰"], "open": ["!目/*にっこり"], "closed": ["!目/*にっこり"]},
            "think": {"on": ["!眉/*困り眉2", "!顔色/*ほっぺ", ZR + "基本", ZL + "考える"], "open": ["!目/*目セット", "!目/*目セット/!黒目/*目逸らし", "!目/*目セット/*普通白目"], "closed": ["!目/*UU"], "mouth": {"": "*ゆ", "N": "*ゆ"}},
            "surprise": {"on": ["!眉/*上がり眉", "!顔色/*ほっぺ", ZR + "手を挙げる", ZL + "手を挙げる"], "open": Z_EYES + ["!目/*目セット/*見開き白目"], "closed": Z_EYES + ["!目/*目セット/*見開き白目"], "mouth": {"": "*お", "N": "*お"}},
            "smug": {"on": ["!眉/*怒り眉", "!顔色/*ほっぺ2", ZR + "腰", ZL + "腰"], "open": Z_EYES + ["!目/*目セット/*普通白目"], "closed": ["!目/*UU"]},
            "troubled": {"on": ["!眉/*困り眉1", "!顔色/*ほっぺ", ZR + "口元", ZL + "基本"], "open": Z_EYES + ["!目/*目セット/*普通白目"], "closed": ["!目/*UU"], "mouth": {"": "*んー", "N": "*んー", "i": "*んあー", "e": "*んあー", "a": "*んあー"}, "show": ["記号など/汗1"]},
            "shock": {"on": ["!眉/*困り眉1", "!顔色/*青ざめ", ZR + "苦しむ", ZL + "苦しむ"], "open": ["!目/*〇〇"], "closed": ["!目/*〇〇"], "mouth": {"": "*んへー", "N": "*んへー", "i": "*んあー", "e": "*んあー", "a": "*んあー"}, "show": ["記号など/汗1", "!顔色/かげり"]},
        },
        "crop": (150, 90, 970, 1090),
    },
    "Metan": {
        "body": M_BODY,
        "mouths": {"": "*ほほえみ", "a": "*わあー", "i": "*▽", "u": "*ゆ", "e": "*▽", "o": "*お", "N": "*ほほえみ"},
        "symbols": ["記号など/汗", "!顔色/かげり"],
        "faces": {
            "normal": {"on": ["!眉/*太眉ごきげん", "!顔色/*普通2", MR + "普通", ML + "普通"], "open": M_EYES + ["!目/*目セット/*普通白目"], "closed": ["!目/*目閉じ2"]},
            "smile": {"on": ["!眉/*太眉ごきげん", "!顔色/*普通2", MR + "普通", ML + "口元に指"], "open": ["!目/*目閉じ"], "closed": ["!目/*目閉じ"]},
            "point": {"on": ["!眉/*太眉ごきげん", "!顔色/*普通2", MR + "指差す", ML + "普通"], "open": M_EYES + ["!目/*目セット/*普通白目"], "closed": ["!目/*目閉じ2"]},
            "surprise": {"on": ["!眉/*太眉こまり", "!顔色/*普通2", MR + "普通", ML + "普通"], "open": M_EYES + ["!目/*目セット/*見開き白目"], "closed": M_EYES + ["!目/*目セット/*見開き白目"], "mouth": {"": "*お", "N": "*お"}},
            "serious": {"on": ["!眉/*太眉おこ", "!顔色/*普通2", MR + "指差す", ML + "普通"], "open": M_EYES + ["!目/*目セット/*普通白目"], "closed": ["!目/*目閉じ2"], "mouth": {"": "*む", "N": "*む"}},
            "troubled": {"on": ["!眉/*太眉こまり", "!顔色/*普通2", MR + "普通", ML + "口元に指"], "open": M_EYES + ["!目/*目セット/*普通白目"], "closed": ["!目/*目閉じ2"], "mouth": {"": "*む", "N": "*む"}, "show": ["記号など/汗"]},
        },
        "crop": (100, 10, 980, 1100),
        "flip": True,  # 画面の左に立たせるので、中央(右)を向かせる
    },
}


def select(psd, path, on=True):
    g = psd
    names = path.split("/")
    for i, name in enumerate(names):
        hit = [x for x in g if x.name == name]
        if len(hit) != 1:
            raise SystemExit(f"レイヤーが1つに決まらない: {path} ({name}: {len(hit)})")
        if on and name.startswith("*"):
            for x in g:
                if x.name.startswith("*"):
                    x.visible = False
        hit[0].visible = on if i == len(names) - 1 else True
        g = hit[0]


manifest = {}
OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob("*.png"):
    old.unlink()
for (who, c), path in zip(CONF.items(), sys.argv[1:3], strict=True):
    psd = PSDImage.open(path)
    for p in c["body"]:
        select(psd, p)
    images, made = {}, {}
    for face, f in c["faces"].items():
        for p in c["symbols"]:
            select(psd, p, on=False)
        for p in f["on"]:
            select(psd, p)
        for p in f.get("show", []):
            select(psd, p)
        for ek in ("open", "closed"):
            for p in f[ek]:
                select(psd, p)
            for mk, m in {**c["mouths"], **f.get("mouth", {})}.items():
                key = (face, tuple(f[ek]), m)
                if key not in made:
                    select(psd, "!口/" + m)
                    im = psd.composite(force=True, viewport=(0, 0, *psd.size)).crop(c["crop"])
                    if c.get("flip"):
                        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                    made[key] = f"chars/{who}_{len(made):03d}.png"
                    im.save(OUT.parent / made[key])
                images[f"{face}|{ek}|{mk}"] = made[key]
    manifest[who] = {"images": images, "aspect": im.width / im.height}
    print(who, len(c["faces"]), "表情", len(made), "枚")
(OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
