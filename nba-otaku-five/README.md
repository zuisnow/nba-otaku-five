# NBA OTAKU FIVE（アプリ版・オンライン対戦つき）

```
sora-apps/
├─ .github/workflows/nba-otaku-five-data.yml   データ自動更新（毎朝6時すぎ）
└─ nba-otaku-five/
   ├─ public/          スマホに配る中身（ゲーム本体・選手データ・アイコン）
   ├─ worker/index.js  オンライン対戦のサーバー
   ├─ wrangler.jsonc   Cloudflare の設定
   ├─ package.json
   └─ tools/           データ作成スクリプト・カタカナ名辞書
```

オンライン対戦のサーバーを動かすため、Cloudflare「Pages」ではなく「Workers」で公開する。

## 1. GitHub に置く
- git を使う：zip の中身2つ（`.github` と `nba-otaku-five`）を sora-apps の直下にコピーして
  `git add .github nba-otaku-five && git commit -m "NBA OTAKU FIVE" && git push`
- ブラウザだけ：
  1. sora-apps → Add file → Upload files に `nba-otaku-five` フォルダをドラッグ → Commit changes
  2. Add file → Create new file → 名前に `.github/workflows/nba-otaku-five-data.yml` と入力し、
     同じ名前のファイルの中身を貼り付けて Commit（「.」で始まるフォルダはPCで隠れて見えないことがあるため。
     Mac は ⌘+Shift+. 、Windows は「表示 → 隠しファイル」で見える）

## 2. Cloudflare で公開
1. ダッシュボード → Workers & Pages → Create application
2. Import a repository の Get started → GitHub の sora-apps を選ぶ
   （一覧に出ないときは GitHub 側で Cloudflare アプリに sora-apps へのアクセスを許可する）
3. 設定
   - Project name：`nba-otaku-five`（wrangler.jsonc の name と必ず同じにする）
   - Git branch：main（sora-apps の既定ブランチ）
   - Build command：空
   - Deploy command：`npx wrangler deploy`（最初から入っている）
   - Root directory：`nba-otaku-five`
4. Save and Deploy。終わると `https://nba-otaku-five.<自分の名前>.workers.dev` が出る
5. そのURLを開き、「フレンドとオンライン」→「部屋を作る」で5文字のコードが出れば成功

同じリポジトリの他アプリまで毎朝デプロイされないよう、各プロジェクトの Settings → Build の
Build watch paths（Include）を自分のフォルダだけにしておく。このアプリは `nba-otaku-five/*`。

## 3. スマホに入れる
- Android：Chrome でURLを開く → ︙ →「アプリをインストール」または「ホーム画面に追加」→「インストール」
- iPhone：Safari でURLを開く → 共有 →「ホーム画面に追加」（「Webアプリとして開く」が出たらオン）→ 追加

## 4. 自動更新
- GitHub → Actions →「NBA OTAKU FIVE データ自動更新」→ Run workflow で最初の1回を試す
- 以後は毎朝6時すぎに実行。変わっていれば public/players.json をコミット → Cloudflare が自動で公開し直す
- 実行結果の Summary に、カタカナ名がまだない現役選手が出る。tools/kana_extra.txt に `英語名|カタカナ名` で足す
- push が Permission denied で失敗：Settings → Actions → General → Workflow permissions を Read and write に
- 止まっていたら：Actions でこのワークフローを開いて Enable workflow
- 毎年6月、優勝が決まったら tools/build.py の CHAMP に `2027:'NYK'` のように1つ足す（優勝回数だけは手動）

## 5. オンライン対戦の仕様
- ホストが部屋を作り、招待リンクか5文字のコードで1人を招待。お題とルールはホストが決める
- 通信が切れても、アプリを閉じても、同じ端末で開き直せば続きから。部屋は最後に入室・試合開始してから24時間で消える
- PG・SG・SF・PF・Cを1人ずつ、出場経験のあるポジションにだけ置ける（判定基準は tools/build.py の positions）
- オンラインでは「異議あり」は使えない（データの判定がすべて）
- 2人の選手データの版がそろっていないと入室できない。2人ともアプリを開き直せばそろう

## 6. 勉強モードの問題
- 用語・歴史などの問題、歴代ファイナル、選手の豆知識は public/study.json に入っている
- 問題を足す：trivia に `{"lv":1,"cat":"用語","q":"問題文","ch":["正解","はずれ","はずれ","はずれ"],"ex":"解説"}`
  （正解は必ず先頭に書く。画面では毎回並べ替わる。lv は 1=やさしい 2=ふつう 3=オタク。cat は 用語・歴史・選手・球団 のどれか）
- 毎年6月に finals へ `[2027,"優勝球団の略称","相手の略称","4-2","ファイナルMVPの英語名"]` を1行足す
- 選手データからの問題（所属球団・身長比べ・ドラフト同期など）は、毎朝の自動更新で勝手に新しくなる
- 連続日数や成績は、その端末のブラウザの中だけに保存される

## 手元で動かす
`npm install && npx wrangler dev` → http://localhost:8787

