#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""リポジトリのLFSの設定を確かめる。読むだけで、何も変えない。鍵の値は出力しない。
ネットワークは、origin が github.com のとき、公開されているかを見るためだけに使う（ログインせずにページを開く）。

Usage:
  uv run check_setup.py <リポジトリのパス>

出力は JSON で、`設定`（読み取った事実）と `問題`（直すところ）を持つ。問題があれば終了コード1。
  設定  リポジトリの公開（公開／公開されていない／確かめられない）・git-lfs の版・フックの有無・.lfsconfig のURL（鍵は伏せる）・鍵の入り方・access と locksverify・
        手元の設定がURLを上書きしているか
  問題  動かない設定と、GitHub LFS につながる設定と、公開されているリポジトリ。鍵が .lfsconfig や履歴にあることは、`設定` に出すだけ
git-lfs が無い、リポジトリでないときは、標準エラーに出して終了コード2。
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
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


def visibility(repo):
    """origin のページを、ログインせずに開けるか。開けなければ、非公開か、まだ無い。"""
    _, url = run(repo, "config", "remote.origin.url")
    m = re.search(r"(?:^|[/@])github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$", url)
    if not m:
        return "確かめられない"
    req = urllib.request.Request(f"https://github.com/{m[1]}/{m[2]}", method="HEAD", headers={"User-Agent": "check-setup"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return "公開" if r.status == 200 else "確かめられない"
    except urllib.error.HTTPError as e:
        return "公開されていない" if e.code == 404 else "確かめられない"
    except OSError:
        return "確かめられない"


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

    facts, problems = {"リポジトリの公開": visibility(repo), "git-lfs": version}, []
    public = facts["リポジトリの公開"] == "公開"
    if public:
        problems.append("リポジトリが公開されている。誰でも、素材の設定と .lfsconfig を読める")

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
        if not url:
            problems.append(".lfsconfig に lfs.url が無い。GitHub LFS につながる")
        else:
            bare, user, secret = split_url(url)
            facts["lfs.url"] = bare
            facts["鍵の入り方"] = "鍵まで入っている" if secret else "キーIDだけ" if user else "キーIDも鍵も無い"
            _, access = run(repo, "config", "-f", path, f"lfs.{bare}.access")
            facts["access"] = access or None
            if (urlsplit(bare).hostname or "").endswith("github.com"):
                problems.append("lfs.url が GitHub LFS を指している")
            if not secret and access != "basic":
                problems.append(f"`lfs.{bare}.access` が basic でない。鍵を聞かずに、空の鍵でつないで失敗する")
            _, locks = run(repo, "config", "-f", path, "lfs.locksverify")
            facts["locksverify"] = locks or None
            if locks != "false":
                problems.append("`lfs.locksverify` が false でない。ロックの無いサーバーでは、最初のpushのたびに確かめに行く")
        _, tracked = run(repo, "ls-files", "--", ".lfsconfig")
        facts[".lfsconfigをgitが管理している"] = bool(tracked)
        if not tracked:
            problems.append(".lfsconfig がgitに入っていない。ほかの人の手元では、GitHub LFS につながる")
    else:
        problems.append(".lfsconfig が無い。GitHub LFS につながる")
    _, local = run(repo, "config", "--local", "lfs.url")
    facts["手元のlfs.urlで上書きしている"] = bool(local)

    _, log = run(repo, "log", "--all", "-p", "--format=%x00%h", "--", ".lfsconfig")
    leaked = [c.split("\n", 1)[0] for c in log.split("\0") if re.search(r"^\+.*://[^/\s:@]+:[^/\s@]+@", c, re.M)]
    facts["鍵が入ったcommit"] = leaked
    if leaked and public:
        problems.append("公開されている履歴の .lfsconfig に、鍵がある。いまのファイルから消しても、鍵は読める")

    print(json.dumps({"設定": facts, "問題": problems}, ensure_ascii=False, indent=2))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
