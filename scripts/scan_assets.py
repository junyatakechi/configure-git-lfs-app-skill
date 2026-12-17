#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""リポジトリのファイルを拡張子ごとに数え、LFSに入れるものを決める材料を出す。読むだけで、何も変えない。

Usage:
  uv run scan_assets.py <リポジトリのパス> --limit-mib N [--top N]

見る対象は、gitが管理しているファイルと、まだ足していないが .gitignore に当たらないファイル。
出力は JSON で、次を持つ。サイズは手元のファイルのもので、MiB。
  拡張子                拡張子ごとの、件数・合計・最大・バイナリの件数・LFSの対象の件数。合計の大きい順
  LFS外のバイナリ       LFSの対象でないバイナリを持つ拡張子と、その件数・合計
  LFS外で上限を超える   LFSの対象でなく、--limit-mib を超えるファイル。大きい順
  LFS内の小さなテキスト LFSの対象になっている、1 MiB 未満のテキストの拡張子と件数（.meta の巻き込みなど）
  大文字を含む拡張子    大文字を含む拡張子と件数
  未変換                LFSの対象なのに、実体のままgitに入っているファイルの件数と例
バイナリかは、gitと同じく、先頭 8000 バイトに NUL があるかで見る。
リポジトリでないフォルダなら、標準エラーに出して終了コード1。git と git-lfs が要る。
"""
import argparse
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
MIB = 1024 * 1024
POINTER = b"version https://git-lfs.github.com/spec/"


def git(repo, *args, stdin=None):
    r = subprocess.run(["git", "-C", repo, *args], input=stdin, capture_output=True)
    if r.returncode != 0:
        sys.exit(f"git {args[0]} が失敗した: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def names(raw):
    return [n for n in raw.split(b"\0") if n]


def lfs_paths(repo, paths):
    """.gitattributes でLFSの対象になるパスの集合。"""
    if not paths:
        return set()
    out = git(repo, "check-attr", "-z", "--stdin", "filter", stdin=b"\0".join(paths) + b"\0").split(b"\0")
    return {out[i] for i in range(0, len(out) - 2, 3) if out[i + 2] == b"lfs"}


def unconverted(repo, tracked_lfs):
    """LFSの対象なのに、indexの中身がポインタでないもの。"""
    if not tracked_lfs:
        return []
    entries = {}
    for line in names(git(repo, "ls-files", "-s", "-z")):
        meta, path = line.split(b"\t", 1)
        mode, oid, stage = meta.split()
        if path in tracked_lfs and mode.startswith(b"100") and stage == b"0":
            entries[path] = oid
    out = git(repo, "cat-file", "--batch-check=%(objectname) %(objectsize)",
              stdin=b"\n".join(set(entries.values())) + b"\n").split(b"\n")
    size = {p[0]: int(p[1]) for p in (line.split() for line in out) if len(p) == 2 and p[1].isdigit()}
    bad = []
    for path, oid in entries.items():
        n = size.get(oid, 0)
        if n == 0:
            continue  # 空のファイルは、LFSでも空のまま
        if n > 1024 or not git(repo, "cat-file", "blob", oid.decode()).startswith(POINTER):
            bad.append(path)
    return bad


def main():
    ap = argparse.ArgumentParser(description="LFSに入れるものを決める材料を出す")
    ap.add_argument("repo")
    ap.add_argument("--limit-mib", type=float, required=True, help="LFSの外に置いてよいファイルの上限。中核判断の判断定数を渡す")
    ap.add_argument("--top", type=int, default=30, help="ファイルを並べる件数の上限")
    a = ap.parse_args()
    if not os.path.isdir(a.repo):
        sys.exit(f"フォルダが無い: {a.repo}")
    repo = git(a.repo, "rev-parse", "--show-toplevel").decode("utf-8").strip()

    tracked = set(names(git(repo, "ls-files", "-z")))
    paths = sorted(tracked | set(names(git(repo, "ls-files", "--others", "--exclude-standard", "-z"))))
    lfs = lfs_paths(repo, paths)

    ext, over, upper = {}, [], {}
    for raw in paths:
        path = raw.decode("utf-8", "surrogateescape")
        full = os.path.join(repo, path)
        if os.path.islink(full) or not os.path.isfile(full):
            continue
        size = os.path.getsize(full)
        with open(full, "rb") as f:
            head = f.read(8000)
        pointer = head.startswith(POINTER)
        binary = b"\0" in head
        suffix = os.path.splitext(path)[1]
        key = suffix.lower() or "(拡張子なし)"
        e = ext.setdefault(key, {"件数": 0, "合計": 0, "最大": 0, "バイナリ": 0, "LFS": 0,
                                 "外件数": 0, "外合計": 0, "小テキスト": 0})
        e["件数"] += 1
        e["合計"] += size
        e["最大"] = max(e["最大"], size)
        e["バイナリ"] += binary
        if raw in lfs:
            e["LFS"] += 1
            e["小テキスト"] += (not binary and not pointer and 0 < size < MIB)
        else:
            if binary:
                e["外件数"] += 1
                e["外合計"] += size
            if size > a.limit_mib * MIB:
                over.append((size, path))
        if suffix != suffix.lower():
            upper[suffix] = upper.get(suffix, 0) + 1

    def mib(n):
        return round(n / MIB, 2)

    def show(p):
        return p.encode("utf-8", "replace").decode("utf-8")

    order = sorted(ext.items(), key=lambda kv: -kv[1]["合計"])
    raw_git = unconverted(repo, lfs & tracked)
    result = {
        "リポジトリ": repo,
        "拡張子": [{"拡張子": show(k), "件数": v["件数"], "合計MiB": mib(v["合計"]), "最大MiB": mib(v["最大"]),
                    "バイナリの件数": v["バイナリ"], "LFSの対象の件数": v["LFS"]} for k, v in order],
        "LFS外のバイナリ": [{"拡張子": show(k), "件数": v["外件数"], "合計MiB": mib(v["外合計"])}
                            for k, v in sorted(ext.items(), key=lambda kv: -kv[1]["外合計"]) if v["外件数"]],
        "LFS外で上限を超える": [{"パス": show(p), "MiB": mib(s)} for s, p in sorted(over, reverse=True)[:a.top]],
        "LFS内の小さなテキスト": [{"拡張子": show(k), "件数": v["小テキスト"]} for k, v in order if v["小テキスト"]],
        "大文字を含む拡張子": [{"拡張子": show(k), "件数": n} for k, n in sorted(upper.items())],
        "未変換": {"件数": len(raw_git), "例": [show(p.decode("utf-8", "replace")) for p in raw_git[:a.top]]},
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
