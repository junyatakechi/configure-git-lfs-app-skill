#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""リポジトリのLFSの設定を確かめる。読むだけで、何も変えず、サーバーにもつながない。鍵の値は出力しない。

Usage:
  uv run check_setup.py <リポジトリのパス>

出力は JSON で、`設定`（読み取った事実）と `問題`（直すところ）を持つ。問題があれば終了コード1。
  設定  git-lfs の版・フックの有無・.lfsconfig のURL（鍵は伏せる）・鍵の入り方・access と locksverify・
        手元の設定がURLを上書きしているか
  問題  動かない、または鍵がgitに残る設定
git-lfs が無い、リポジトリでないときは、標準エラーに出して終了コード2。
"""
import json
import os
import re
import subprocess
import sys
from urllib.parse import urlsplit, urlunsplit

sys.stdout.reconfigure(encoding="utf-8")


def run(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace").strip()


def split_url(url):
    """(ユーザー名も鍵も無いURL, キーIDがあるか, 鍵があるか)"""
    u = urlsplit(url)
    host = u.netloc.rsplit("@", 1)[-1]
    return urlunsplit((u.scheme, host, u.path, u.query, "")), bool(u.username), bool(u.password)


def main():
    if len(sys.argv) != 2:
        print("Usage: check_setup.py <リポジトリのパス>", file=sys.stderr)
        sys.exit(2)
    code, repo = run(sys.argv[1], "rev-parse", "--show-toplevel")
    if code != 0:
        print(f"gitのリポジトリではない: {sys.argv[1]}", file=sys.stderr)
        sys.exit(2)
    code, version = run(repo, "lfs", "version")
    if code != 0:
        print("git-lfs が入っていない", file=sys.stderr)
        sys.exit(2)

    facts, problems = {"git-lfs": version}, []

    _, hooks = run(repo, "rev-parse", "--git-path", "hooks")
    hook = os.path.join(repo, hooks, "pre-push")
    text = open(hook, encoding="utf-8", errors="replace").read() if os.path.isfile(hook) else ""
    facts["pre-pushフック"] = "git lfs" in text
    if not facts["pre-pushフック"]:
        problems.append("pre-push のフックにLFSが無い。このままpushすると、実体がサーバーに上がらない（`git lfs install --local`）")

    _, attrs = run(repo, "ls-files", "--", ".gitattributes")
    facts[".gitattributesをgitが管理している"] = bool(attrs)
    if not attrs:
        problems.append(".gitattributes がgitに入っていない")

    path = os.path.join(repo, ".lfsconfig")
    facts[".lfsconfig"] = os.path.isfile(path)
    if facts[".lfsconfig"]:
        _, url = run(repo, "config", "-f", path, "lfs.url")
        if url:
            bare, user, secret = split_url(url)
            facts["lfs.url"] = bare
            facts["鍵の入り方"] = "鍵まで入っている" if secret else "キーIDだけ" if user else "キーIDも鍵も無い"
            _, access = run(repo, "config", "-f", path, f"lfs.{bare}.access")
            facts["access"] = access or None
            github = (urlsplit(bare).hostname or "").endswith("github.com")
            if secret:
                problems.append(".lfsconfig に鍵が入っている。リポジトリを読める人は全員、履歴からも鍵を読める")
            elif access != "basic" and not github:
                problems.append(f"`lfs.{bare}.access` が basic でない。鍵を聞かずに、空の鍵でつないで失敗する")
            _, locks = run(repo, "config", "-f", path, "lfs.locksverify")
            facts["locksverify"] = locks or None
            if locks != "false" and not github:
                problems.append("`lfs.locksverify` が false でない。ロックの無いサーバーでは、最初のpushのたびに確かめに行く")
        _, tracked = run(repo, "ls-files", "--", ".lfsconfig")
        facts[".lfsconfigをgitが管理している"] = bool(tracked)
        if not tracked:
            problems.append(".lfsconfig がgitに入っていない。ほかの人の手元では、GitHub LFS につながる")
    _, local = run(repo, "config", "--local", "lfs.url")
    facts["手元のlfs.urlで上書きしている"] = bool(local)

    _, log = run(repo, "log", "--all", "-p", "--format=%x00%h", "--", ".lfsconfig")
    leaked = [c.split("\n", 1)[0] for c in log.split("\0") if re.search(r"^\+.*://[^/\s:@]+:[^/\s@]+@", c, re.M)]
    facts["鍵が入ったcommit"] = leaked
    if leaked:
        problems.append("履歴の .lfsconfig に鍵が残っている。いまのファイルから消しても、鍵は読める")

    print(json.dumps({"設定": facts, "問題": problems}, ensure_ascii=False, indent=2))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
