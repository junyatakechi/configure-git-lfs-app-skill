# configure-git-lfs-cloudflare-app-skill

バイナリアセットを含むリポジトリに、Git LFS の管理を組み込むアプリケーションスキル。
GitHub LFS の無料枠を超えるリポジトリでは、実体の置き場を Cloudflare R2＋自前のプロキシに替えて、費用を数分の1以下に抑える。対象の選び方から、メンバー向けの説明まで行う。Unity に限らず使える。対象は、非公開で運用するリポジトリ。

## 必要なもの

- [Claude Code](https://docs.claude.com/en/docs/claude-code/overview) か [Codex](https://developers.openai.com/codex)
- `git` と [Git LFS](https://git-lfs.com/)
- `uv`（Python 3.11 以上）
- Cloudflare R2 を使うときは、[Cloudflare](https://dash.cloudflare.com/sign-up) のアカウントと [Node.js](https://nodejs.org/)
- `SKILL.md` の frontmatter の `metadata.dependencies` に書いてある依存するスキル

## インストール

プロジェクトのフォルダで、Claude Code では `.claude/skills/` に、Codex では `.agents/skills/` にクローンする。

```bash
git clone https://github.com/junyatakechi/configure-git-lfs-cloudflare-app-skill.git .claude/skills/configure-git-lfs-cloudflare-app-skill
```

## セットアップ

1. 依存するスキルを、このスキルと同じ `skills/` フォルダに並べて置く。
2. Cloudflare R2 を使うときだけ、次を行う。
   1. [R2 のページ](https://dash.cloudflare.com/?to=/:account/r2/overview)で、R2 を契約する。支払い方法の登録が要る。
   2. `.env.example` のキーを、プロジェクトのフォルダ直下の `.env` に足す。キーの中身は、`.env.example` のコメントにある。プロキシをまだ立てていなければ、`GIT_LFS_PROXY_HOST` は空のままでよい。
   3. 次を実行し、開いたブラウザで Cloudflare にログインする。

      ```bash
      npx wrangler login
      ```

## 使い方

スキル名だけを指定して呼ぶ。指名しないと、このスキルは読み込まれない。Codex では、例の `/` を `$` に替えて指名する。

```
/configure-git-lfs-cloudflare-app-skill
```
