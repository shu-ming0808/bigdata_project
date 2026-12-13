# 本機分析環境

在研究子專案目錄使用 PowerShell。uv.lock 和 .python-version 固定套件與 Python 版本。

```powershell
uv sync --locked --extra reports
uv run --locked --extra reports python src/analyze_elective_sequences.py
uv run --locked python src/analyze_first_return.py
```

校務查詢需本機已授權的資料庫、系所分類檔及 MySQL login-path。已有八期序列頻數時，首次再修分析只讀該本機彙總。更新套件後以 uv lock 更新鎖定檔。
