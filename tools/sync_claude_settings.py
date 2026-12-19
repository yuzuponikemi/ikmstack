#!/usr/bin/env python3
"""sync_claude_settings.py — .lab-config.json の設定値から .claude/settings.json を自動生成・同期するツール

.claude/settings.json 自体はローカル環境の絶対パス（Google Driveのパスなど）を含むため、
git管理から除外します。代わりにテンプレートファイル .claude/settings.json.template と
本スクリプトを用いて、各ローカル環境で設定ファイルを同期します。

既存の settings.json は**上書きしない**。テンプレートにあって手元に無い hook と
additionalDirectories だけを足す(マージ)。以前は「無いときだけ生成」だったため、
一度作られた PC には後から増えた hook(SessionStart の sync_status、peer_gate)が
届かず、push 漏れの警告が出ないまま E073〜E075 の取りこぼしが起きた(2026-12-19)。
setup が毎回これを呼ぶ。

  python3 tools/sync_claude_settings.py              # マージ(既定)
  python3 tools/sync_claude_settings.py --overwrite  # テンプレートから作り直す
  python3 tools/sync_claude_settings.py --selftest
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def _hook_key(cmd: str) -> str:
    """hook の同一性。ハーネスの tool を呼ぶものは `tools/<name>.py <mode>` で同定する
    (パスやインタプリタの書き方が PC ごとに違っても同じ hook とみなす)。"""
    m = re.search(r"tools/([\w.-]+\.py)(?:\s+(\w+))?", cmd)
    return f"{m.group(1)} {m.group(2) or ''}".strip() if m else cmd.strip()


def merge_settings(existing: dict, template: dict) -> tuple[dict, list[str]]:
    """template にあって existing に無いもの(hook・追加ディレクトリ・未設定の鍵)だけを足す。"""
    out = json.loads(json.dumps(existing))
    added: list[str] = []
    for k, v in template.items():
        if k not in ("hooks", "permissions") and k not in out:
            out[k] = v
            added.append(k)
    tdirs = template.get("permissions", {}).get("additionalDirectories", [])
    edirs = out.setdefault("permissions", {}).setdefault("additionalDirectories", [])
    for d in tdirs:
        if d not in edirs:
            edirs.append(d)
            added.append(f"additionalDirectories: {d}")
    hooks = out.setdefault("hooks", {})
    for event, groups in template.get("hooks", {}).items():
        have = {_hook_key(h.get("command", "")) for g in hooks.get(event, []) for h in g.get("hooks", [])}
        for g in groups:
            missing = [h for h in g.get("hooks", []) if _hook_key(h.get("command", "")) not in have]
            if not missing:
                continue
            target = next((x for x in hooks.setdefault(event, [])
                           if x.get("matcher") == g.get("matcher")), None)
            if target is None:
                hooks[event].append({**g, "hooks": missing})
            else:
                target.setdefault("hooks", []).extend(missing)
            added += [f"{event}[{g.get('matcher', '')}]: {_hook_key(h.get('command', ''))}" for h in missing]
    return out, added


def _selftest() -> int:
    tmpl = {"permissions": {"additionalDirectories": ["../shared-kb"]}, "hooks": {
        "SessionStart": [{"hooks": [{"type": "command", "command": "cd x && python3 tools/sync_status.py --hook"}]}],
        "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "python3 tools/peer_gate.py pre"}]}]}}
    mine = {"permissions": {"additionalDirectories": ["/drive"], "allow": ["Bash(ls)"]}, "hooks": {
        "SessionStart": [{"hooks": [{"type": "command", "command": "py -3 C:/nb/tools/sync_status.py --hook"}]}],
        "PostToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "ruff"}]}]}}
    out, added = merge_settings(mine, tmpl)
    fails = []
    if len(out["hooks"]["SessionStart"][0]["hooks"]) != 1:
        fails.append("書き方の違う同じ hook(sync_status)を二重に足した")
    if "PreToolUse" not in out["hooks"]:
        fails.append("足りない hook(peer_gate)を足さなかった")
    if out["permissions"].get("allow") != ["Bash(ls)"] or "PostToolUse" not in out["hooks"]:
        fails.append("手元の設定を消した")
    if "../shared-kb" not in out["permissions"]["additionalDirectories"]:
        fails.append("追加ディレクトリを足さなかった")
    if merge_settings(out, tmpl)[1]:
        fails.append("2回目でも何か足した(冪等でない)")
    for f in fails:
        print(f"FAIL: {f}", file=sys.stderr)
    if fails:
        return 1
    print("--selftest: sync_claude_settings のマージ検査すべて期待どおり")
    return 0


def main() -> int:
    # Windows の Python は stdout が cp1252 で、日本語の print が UnicodeEncodeError になる
    # (santai で再現。setup は pipefail なので setup ごと失敗扱いになる)。
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    if "--selftest" in sys.argv:
        return _selftest()
    overwrite = "--overwrite" in sys.argv
    root_dir = Path.cwd()  # install モデルでは tools/ が harness への symlink。記録層の設定を読み書きする
    config_file = root_dir / ".lab-config.json"
    template_file = root_dir / ".claude" / "settings.json.template"
    if not template_file.exists():
        # A notebook usually has no template of its own: fall back to the harness's
        # (tools/ is a symlink into the harness, so this file's grandparent is the harness).
        template_file = Path(__file__).resolve().parent.parent / ".claude" / "settings.json.template"
    target_file = root_dir / ".claude" / "settings.json"

    # 1. Load config
    if not config_file.exists():
        print(f"Error: {config_file.name} not found. Please create it first.", file=sys.stderr)
        return 1

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            config = json.load(f)
    except Exception as e:
        print(f"Error: Failed to parse {config_file.name}: {e}", file=sys.stderr)
        return 1

    drive_root = config.get("google_drive_root", "")
    drive_path = ""
    if drive_root:
        # Resolve the base folder of google_drive_root (strip 'experiments/' if present)
        # e.g., "~/Library/CloudStorage/GoogleDrive-<account>/共有ドライブ/<drive>/<notebook>/experiments/"
        # -> "~/Library/CloudStorage/GoogleDrive-<account>/共有ドライブ/<drive>/<notebook>/"
        p = Path(drive_root)
        if p.name == "experiments":
            drive_path = str(p.parent)
        elif "experiments" in p.parts:
            # If it's a subpath under experiments, or ends with experiments
            idx = p.parts.index("experiments")
            drive_path = str(Path(*p.parts[:idx]))
        else:
            drive_path = str(p)

    # 2. Load template
    defaults = {
        "permissions": {
            "additionalDirectories": [
                "../shared-kb"
            ]
        }
    }
    if template_file.exists():
        try:
            with open(template_file, "r", encoding="utf-8") as f:
                template = json.load(f)
                defaults.update(template)
        except Exception as e:
            print(f"Warning: Failed to load template {template_file.name}: {e}", file=sys.stderr)

    # Ensure permissions structure exists
    defaults.setdefault("permissions", {})
    dirs = defaults["permissions"].setdefault("additionalDirectories", [])

    # Convert paths to clean string format and avoid duplicates
    cleaned_dirs = []
    for d in dirs:
        if d not in cleaned_dirs:
            cleaned_dirs.append(d)

    if drive_path:
        # Avoid duplicate drive path
        drive_path_normalized = str(Path(drive_path))
        drive_path_posix = drive_path_normalized.replace("\\", "/")
        
        # Check if already exists in some format
        exists = False
        for existing in cleaned_dirs:
            ext_norm = str(Path(existing)).replace("\\", "/")
            if ext_norm.lower() == drive_path_posix.lower():
                exists = True
                break
        if not exists:
            # Add to the permissions
            cleaned_dirs.append(drive_path_normalized)
            print(f"Adding Drive path to additionalDirectories: {drive_path_normalized}")
    else:
        print("Warning: 'google_drive_root' is empty in config, skipping Drive permission sync.")

    defaults["permissions"]["additionalDirectories"] = cleaned_dirs

    # 3. Write target setting file — 既存があればマージ(手元の設定は消さない)
    if target_file.exists() and not overwrite:
        try:
            existing = json.loads(target_file.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"Error: {target_file} が読めないのでマージしません({e})。直すか --overwrite で作り直す", file=sys.stderr)
            return 1
        merged, added = merge_settings(existing, defaults)
        if not added:
            print(f"{target_file}: テンプレートの hook・設定はすべて入っている(変更なし)")
            return 0
        defaults = merged
        for a in added:
            print(f"  追加: {a}")
    try:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        with open(target_file, "w", encoding="utf-8") as f:
            json.dump(defaults, f, indent=2, ensure_ascii=False)
        print(f"Successfully generated {target_file}")
    except Exception as e:
        print(f"Error: Failed to write {target_file.name}: {e}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
