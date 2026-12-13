# 大學部英語授課專業選修的修課路徑

學生第一次選入英語專業選修之後，隔期會接著修、隔幾期才回來，還是在可觀察期間都沒有再修？這個專案以首次可見選入為起點，描述再次選課的時間與當期可見供給。學生正式年級須另有逐學期學籍資料才能確認。

## 在專案目錄重跑

```powershell
uv sync --locked --extra reports
uv run --locked --extra reports python src/analyze_elective_sequences.py
uv run --locked --extra reports python src/analyze_elective_colleges.py
uv run --locked python src/analyze_first_return.py
uv run --locked python -m unittest discover -s src
```

第一個分析讀取已授權的本機 MySQL、既有 login-path 和本機系所分類規則，重建八期序列、Hamming 距離與 PAM 分群，並輸出系所開課與實際跨系選課圖。班級成績分布僅供資料稽核。第二個入口整理各學院的群別組成。第三個入口只讀八期序列頻數，計算首次再修、各期仍可追蹤的人數，以及只由選入與未選入兩種狀態組成的 PrefixSpan 片段。

## 本機研究成果

- `outputs/elective_return/` 有首次後多久再修的報告、固定視窗表、風險人數表及共同片段。
- `outputs/elective_sequences_non_english_major/` 有八期分群、系所學期供給及首次再修與供給的交叉表。
- `outputs/reports/英語授課專業選修_研究報告/paper.tex` 是可編輯的研究報告，`第二次進度.md` 是手動維護的既有匯報稿。
- `outputs/research_history/` 保存先前研究底稿與數字來源。過去的語言轉換與成績分析作為研究歷程。

專案採 uv 鎖定環境。資料庫、來源檔、個人識別值、規則檔、實際結果及報告只在本機使用。同一倉庫另有競賽子專案，兩邊共用資料讀取模組。
