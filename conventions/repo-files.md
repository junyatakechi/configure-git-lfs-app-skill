# リポジトリに置くもの

対象のリポジトリに、何を、どの形で置くか。判断ではなく、出力の様式。

| ファイル | 中身 | すでにあるとき |
|---|---|---|
| `.gitattributes` | 種類ごとに `# 3D Models` のような見出しのコメントを付け、その下にパターンを並べる。置き場所で絞ったもの・打ち消す行の順で、後ろに置く。フックを置くなら、最後に `.githooks/* text eol=lf` を足す。フックの改行を、OSと手元の設定に依らず LF にそろえる | 今の行を残し、足す分だけを書く |
| `.lfsconfig` | `lfs.url`・`lfs.locksverify`。キーIDだけを書くときは、`access` も。GitHub LFS に置くなら、作らない | 変える前に、指示者に伝える |
| `.githooks/pre-commit` | [scripts/pre-commit](../scripts/pre-commit) の写し。`__MAX_MIB__` を、`J6` の【LFSの外に置いてよい上限】の値に書き替える。実行の権限を付けて入れる（`git add --chmod=+x`） | 今のフックを残し、上書きしない |
| `README.md` の「Git LFS」の節 | [readme-section.md.example](readme-section.md.example) を、対象の拡張子と呼び名・鍵の置き方に合わせて直したもの。差し替えの指示のコメントは残さない | 節があれば直し、無ければ最後に足す |

commitは、LFSの設定だけで1つにし、素材の追加と混ぜない。メッセージは、そのリポジトリの今までの書き方に合わせる。
