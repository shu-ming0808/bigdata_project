# 授課語言轉換與學生修課路徑研究

**同一門大學部必修從中文改用英語後，學生接下來三學期會更常選英語專業選修嗎？會在哪一期選，又會接著選到哪門課？**

這是以國立中央大學歷年開課與修課紀錄進行的巨量資料專題。開課紀錄範圍為 1051–1151，主分析追蹤至 1142。我們以學生第一次可辨識選入同一門必修的學期為起點，往後追三期，再把看見的變化追到實際開課班別。

## 主要發現

| 想回答的問題 | 得到的結果 |
| --- | --- |
| **有沒有更常選？** | 考慮實際學期與可觀察的學生背景後，現有資料沒有顯示整體英語專業選修參與率明確增加。 |
| **有沒有改到更晚才選？** | 原始序列看起來從第二期移向第三期。調整學期、學生背景及多重比較後，證據仍不足以支持普遍延後。 |
| **差異出在哪裡？** | 逐班回查發現，有些路徑的變化來自後續課本身改用英語，有些則在授課語言維持不變時，選入比例也出現變化。只計學士班開設的選修，原先看起來往後移的現象就消失了。 |

只看「有沒有選」，會把選課時間和去向合在一起。比如 `010` 和 `001` 都只選過一期，但一個在必修後第二期，另一個在第三期。把選課順序排開，再對照實際開班，才能找出原始比例的變化從哪裡出現。

## 從資料到結論

```mermaid
flowchart LR
    A["開課與修課紀錄"] --> B["配對班別、去重、處理缺漏"]
    B --> C["探索參與時點與開課供給"]
    C --> D["找出轉換必修，對齊後三期"]
    D --> E["比較參與率與修課序列"]
    E --> F["回查後續課號、語言與班別"]
```

| 步驟 | 做了什麼 |
| --- | --- |
| **資料處理** | 用「學期＋課程流水號」找到實際班別，用研究用學生鍵跨期連結。核對重列、停修、退選、抵免與無法確認的班別。序列中 `0` 表示該期有紀錄但沒有選入目標課，無法判讀的學期保留缺漏。 |
| **探索性資料分析（EDA）** | 先看各期有多少人選英語專業選修、多久會再選，以及本系當期有哪些課能在課表上查到。隔一期沒修的人仍可能在第二、三期回來，因此主分析追蹤三期。 |
| **建立比較樣本** | 先核對同一門必修的開課紀錄，選出由中文轉為全英語、前後有足夠資料的課。每個起點是一位學生第一次可辨識選入的一門必修，同一人可以提供多個起點。 |
| **比較比例與順序** | 先算原始選入率，再調整實際學期與可見背景。用 Hamming 距離逐期比較，PAM 找整段路徑代表，PrefixSpan 找常見片段，再分辨連續選入和隔一期再選。 |
| **查核課程去向** | 用實際課號、開課班別、授課語言及開課學制核對。分開看同一門後續課是否換語言，以及選到該課的人數是否也有變化。 |

研究對象為大學部學生，排除英美系、大一必修英文等語言學習課與通識。全英語依開課資料的「英語」欄值辨識。課表只能確認有開班，名額、選課資格、申請與正式學籍仍需另行取得。研究結果描述前後差異，授課語言本身的因果效果仍無法確認。

## 程式入口

| 想看什麼 | 程式 |
| --- | --- |
| 八期序列、分群與各系開課 | [analyze_elective_sequences.py](src/analyze_elective_sequences.py) |
| 隔期再選與首次再選時間 | [analyze_first_return.py](src/analyze_first_return.py) |
| 語言轉換課程篩選 | [build_switch_course_manifest.py](src/build_switch_course_manifest.py) |
| 三期路徑、分群與前後差異 | [analyze_switch_paths.py](src/analyze_switch_paths.py) |
| 時點差與代表課程回查 | [audit_switch_timing.py](src/audit_switch_timing.py) |

<details>
<summary>延伸查核程式</summary>

| 查核主題 | 程式 |
| --- | --- |
| 分群路徑、相鄰期轉移與修課結果 | [路徑類型](src/analyze_switch_path_shapes.py)、[修課結果](src/analyze_switch_course_completion.py) |
| 起點選入時點與同期英語必修 | [起點選入](src/analyze_required_course_entry.py)、[同期必修](src/analyze_required_exposure.py) |
| 課程供給、平行班與目的課語言轉換 | [供給與同期比較](src/analyze_switch_transitions.py)、[平行班](src/analyze_elective_parallel_destinations.py)、[目的課語言變化](src/analyze_destination_language_change.py) |
| 背景、學制、課序與估計區間 | [路徑查核](src/audit_switch_pathways.py)、[群聚與多重比較](src/audit_switch_inference.py)、[各學院分群](src/analyze_elective_colleges.py) |
| 修課量、追蹤期間與暫行紀錄 | [修課門數與學分](src/analyze_elective_workload.py)、[五期追蹤](src/analyze_longer_elective_followup.py)、[暫行追蹤](src/audit_provisional_followup.py) |

</details>

## 在授權環境重跑

在研究專案目錄執行。實際分析需要已授權的本機 MySQL、MySQL login-path 和系所分類規則。環境設定見 [UV_SETUP.md](UV_SETUP.md)。

```powershell
uv sync --locked --extra reports
uv run --locked --extra reports python src/analyze_elective_sequences.py
uv run --locked python src/analyze_first_return.py
uv run --locked python src/build_switch_course_manifest.py
uv run --locked python src/analyze_switch_paths.py
uv run --locked python src/audit_switch_inference.py
uv run --locked python src/audit_switch_timing.py
uv run --locked python -m unittest discover -s src
```

<details>
<summary>本機成果與報告編譯</summary>

- `outputs/elective_sequences_non_english_major/` 存放八期序列、分群及開課供給圖表。
- `outputs/elective_return/` 存放第一次選後多久再選的分析。
- `outputs/language_switch_pathways/` 存放候選課清單、各課分母、序列頻數、估計與案例查核。
- `outputs/reports/英語授課專業選修_研究報告/` 存放 LaTeX 與兩版 PDF。歷次研究底稿在 `outputs/research_history/`。

在報告所在目錄連續兩次執行 `xelatex paper.tex` 產生匯報版。要產生完整查核版，連續兩次執行 `xelatex -jobname=paper_full "\def\FullResearchAppendices{1}\input{paper.tex}"`。

</details>

GitHub 提供研究流程與可重跑程式。受保密約定保護的校務資料、個人識別值、分析輸出及研究報告保留在本機。
