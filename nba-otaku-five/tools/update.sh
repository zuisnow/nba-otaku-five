#!/bin/sh
# 選手データ（public/players.json）を最新にする。nba-otaku-five フォルダの中で実行:  sh tools/update.sh
# 1) Basketball-Reference由来の公開データを取得  2) players.json を作り直す
set -e
RAW=tools/raw; mkdir -p "$RAW"
BASE=https://raw.githubusercontent.com/sumitrodatta/bball-reference-datasets/master/Data
for f in "Player Totals.csv" "Advanced.csv" "Player Play By Play.csv" "Player Career Info.csv" "All-Star Selections.csv" "Draft Pick History.csv" "Player Award Shares.csv" "Player Shooting.csv" "Team Summaries.csv" "End of Season Teams.csv"; do
  curl -fsSL --retry 3 -o "$RAW/$f" "$BASE/$(echo "$f" | sed 's/ /%20/g')"
done
python3 tools/build.py "$RAW" tools/curated.txt tools/kana_extra.txt public/players.json 2> tools/build-log.txt || { cat tools/build-log.txt; exit 1; }
head -n 2 tools/build-log.txt
python3 tools/attr.py "$RAW" public/attr.json   # 試合用の能力
# カタカナ名がまだない現役選手（tools/kana_extra.txt に「英語名|カタカナ名」で追記すると表示が日本語になる）
tail -n +4 tools/build-log.txt | sed 's/|$//' > tools/missing-kana.txt
echo "カタカナ名なしの現役: $(wc -l < tools/missing-kana.txt) 人"
