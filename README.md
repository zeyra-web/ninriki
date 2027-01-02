# N人力診断

AI を持ったあなたは、いま何人力？

この1か月に AI（Claude Code）がやった仕事を、「人なら何人分か」の1つの数字にする診断です。FDEバンクが作りました。

Mac で Claude Code を使っている人向けです。Windows と Codex は、まだ対応していません（確かめられていません）。

- 診断のページ：https://fdebank.jp/ninriki/
- 定義：v1.2

## 使い方

### Claude Code に頼む（おすすめ）

1. [診断のページ](https://fdebank.jp/ninriki/) で「診断文をコピー」を押す（中身はこのリポジトリの `prompt.txt` と同じです）
2. Claude Code の新しい会話に貼る
3. 数分待つと、結果が出て、結果のカードのページがブラウザで開く

### 自分で実行する

次のコマンドは、取ってきたプログラムの指紋（下の「指紋」の値）が公開している版と同じかを確かめてから実行します。違えば「STOP: program changed」と出て、何も実行しません。

```bash
curl -fsSL https://fdebank.jp/ninriki/ninriki.py | python3 -c "import sys,hashlib;_NINRIKI_SRC=sys.stdin.buffer.read();exec(compile(_NINRIKI_SRC,'ninriki.py','exec')) if hashlib.sha256(_NINRIKI_SRC).hexdigest()=='280628cacd2a5c85a684db1b67b4f0ef94624d910eeefb3631bcd2a587e13686' else sys.exit('STOP: program changed')"
```

ブラウザを開きたくないときは、次のようにします。

```bash
curl -fsSL https://fdebank.jp/ninriki/ninriki.py | NINRIKI_NO_OPEN=1 python3 -c "import sys,hashlib;_NINRIKI_SRC=sys.stdin.buffer.read();exec(compile(_NINRIKI_SRC,'ninriki.py','exec')) if hashlib.sha256(_NINRIKI_SRC).hexdigest()=='280628cacd2a5c85a684db1b67b4f0ef94624d910eeefb3631bcd2a587e13686' else sys.exit('STOP: program changed')"
```

Python 3.9 以上で動きます。追加で入れるものはありません。

## 利用条件

この道具は無料・無保証です。ご自分のパソコンで、ご自分の判断でお使いください。使った時点で、利用条件に同意したものとします。

https://fdebank.jp/ninriki/terms/

## 指紋（SHA-256）

診断のページの診断文は、取ってきた `ninriki.py` の指紋が次の値と同じかを確かめてから実行します。違えば実行しません。

```
280628cacd2a5c85a684db1b67b4f0ef94624d910eeefb3631bcd2a587e13686
```

自分で確かめるときは、次のようにします。

```bash
curl -fsSL https://fdebank.jp/ninriki/ninriki.py | shasum -a 256
```

## このプログラムがすること・しないこと

- 読むもの：このパソコンのホームフォルダにある `.claude/projects` の中の、Claude Code の記録
- このほかに確かめるもの：有効稼働を数えるため、記録に出てくるフォルダと、その上のフォルダに `.git` と公開の設定ファイル（`vercel.json`・`.vercel`・`netlify.toml`）があるかどうか、`.github/workflows` の設定ファイルを開いて「deploy」という言葉があるかどうか。中身は出しません
- 出すもの：時間と件数の数字だけ。会話の中身・ファイル名・会社名は出しません
- 通信：記録や数字を外に送りません。記録を書き換えることも、ファイルを作ることもありません。ほかのパソコンやサーバーにもつなぎません
- 結果のカード：数字はアドレスの `#` のうしろに入ります。`#` のうしろはサーバーに送られないので、結果は自分のブラウザの中だけで表示されます

## 数え方（あらまし）

```
N人力 ＝ 1（自分） ＋ AI がやった時間の合計 ÷ 160
```

- 期間は、直前の終わった月（1日 0時〜末日 24時。そのパソコンの時刻で）。その月に記録が無いときだけ、今月の1日から今まで（定義 v1.2。v1.1 までは実行時刻の720時間前から）
- AI の操作（ファイルを書く・直す、コマンド、外部サービスの道具、調べもの）を、決まった表で「人がやったら何時間か」に直して足します
- 160 は、1人が1か月に働く時間（1日8時間 × 20日）です
- 仕事の種類は7つ（ドキュメント作成／データ集計・分析／開発・実装／クリエイティブ制作／オペレーション／リサーチ／その他）
- 動き方は3つ（人の直接指示／AI の自律実行／AI 間の委任）
- 有効稼働は、作った成果物のうち「公開した」「後の作業で使った」跡があるものです

称号は次の5つです。

| 称号 | N人力 |
|---|---|
| 相棒つき | 1.0〜 |
| ひとりチーム | 2.0〜 |
| ひとり課 | 5.0〜 |
| ひとり部署 | 10.0〜 |
| ひとり会社 | 30.0〜 |

細かい決まりは、`ninriki.py` の中の表（表A〜表G）とコメントがそのまま定義です。

## 注意

- 量るのは、そのパソコンの中で Claude Code が動かしたものだけです。Claude Code 以外の AI、claude.ai のチャット、クラウドで動いた分は入りません
- 数字は「人がやったら何時間か」の目安で、質や成果の大きさを示すものではありません
- 量るのは、診断したパソコン1台の分です
- 全員が同じ基準で量れるように、数え方を変えた版には「N人力診断」の名前を使わないでください

## ライセンス

MIT License
