# 授課語言轉換與學生修課路徑研究

同一門必修從中文改用英語後，修這門課的學生，接下來三學期選了哪些英語專業選修？本研究比較各課轉換前後的選課比例、時間和去向，並查核後續選修本身是否也曾改變授課語言。學生正式年級須另有逐學期學籍資料才能確認。

## 研究流程

1. 先用「學期＋流水號」把修課對到實際開課班別，再以研究用學生鍵串接逐期紀錄。以學生、學期、班別為單位處理重列，排除無法確定班別的選入、退選及抵免。三期序列的 `0` 代表該期可觀察且未選入，無法判讀的學期視為缺漏。
2. 探索各觀察學期的英語專業選修參與率、各系可見的學士班開課，以及第一次選入後隔多少期再選。這些檢查用來決定三期追蹤窗，並提醒模型需考慮實際日曆學期與開課情況。
3. 把首次可見選入目標必修的學期設為起點。用前後選入比例及調整模型回答「有沒有更常選」，用原始序列、PAM 和 PrefixSpan 回答「在哪一期選」，再用課號、班別、授課語言及開課學制回查「接著選了哪門課」。

研究報告正文按這三個問題呈現，預設附錄集中呈現主要敏感度與查核索引。課程班數描述當期可見供給。個人選課資格、名額與意願須另有資料。

## 分析入口

八期學生分群描述整體修課經歷。轉換研究則將兩側學生對齊同一門必修，使用共同的三期分群、PrefixSpan 與逐課差異估計。先依下方指令完成八期序列與候選課清單，再執行 `src/analyze_switch_paths.py`。程式會核對本機候選清單中的開課狀態與八期序列頻數。各課分母、估計與去向見 `outputs/language_switch_pathways/`。學生鍵只供本機串接。

用 `uv run --locked python src/audit_switch_pathways.py` 重跑延伸分析。輸出 `audit_*.csv` 分別記錄首次參與的時間、模型對課程組成的敏感度、追蹤缺漏的界限、只計學士班課程的結果，以及兩門主要目的課的實際修課順序與學制。

用 `uv run --locked python src/analyze_switch_transitions.py` 查專業必修前兩期參與、同期其他英語授課專業必修、首次選入時的本系供給，以及同期中英並開班的資料可用性。全英語授課依開課欄位「英語」判定。研究範圍排除大一必修英文等語言學習課，以及觀察窗內屬於英美系的學生。

目的課分析以開課系所與課號回查另一側課表。三期結果可跨多類，首個參與學期則依同時選到的課數拆票，三類票數加總等於參與起點數。可核對 `audit_menu_pathway_components.csv`、`audit_menu_first_vote_components.csv` 及相應模型。

用 `uv run --locked python src/analyze_switch_course_completion.py` 比較選入、有停修或未到、以及至少一門有成績或結果的修課路徑。這個入口也依後續學期核對三門目的課的實際開班與選入。

用 `uv run --locked python src/analyze_required_course_entry.py` 從同系可見起始批次檢查必修轉英語後是否延後選入。程式用轉換前的眾數定義一般修課學期，納入仍在同系但未選課者，並回查課群選項、中文比較課及追蹤缺漏界限。

用 `uv run --locked python src/analyze_required_exposure.py` 比較課程起點前兩期及同期的其他全英語專業必修，並檢查同系、同期和相近修課背景下有多少可比起點。

用 `uv run --locked python src/analyze_switch_path_shapes.py` 將後三期分成未修、立即單期、延後單期、連續與中斷後返回五類。固定分母比較各類差異，並檢查放寬八期條件與改用較廣課程組成後的結果。

用 `uv run --locked python src/analyze_elective_workload.py` 重算後三期專業選修的班次及選課學分，並查中英文選修是出現在同一期還是分開各期。部分英語單列。兩種語言及總量皆保留同一個追蹤分母。

用 `uv run --locked python src/analyze_elective_parallel_destinations.py` 盤點同課同學期的中、英語專業選修，核對全校與本系的開課機會、學生實際選入，以及能否在相同課程與學期比較兩側的語言班。

用 `uv run --locked python src/analyze_longer_elective_followup.py` 以五期皆可觀察的固定樣本計算逐期累積選入，並檢查遺漏期間的比例界限及逐課排除後的模型可估性。

用 `uv run --locked python src/analyze_destination_language_change.py` 固定起點後的相對期別，要求目的課在對應學期都開課，再分辨另一側也開英語、整批轉英語或退回非全英語的課號。對整批轉換的課同時核對任一授課語言及英語班的選入。兩種分母口徑與較廣樣本可在 `audit_destination_language_transition_counts.csv` 查閱。

用 `uv run --locked python src/audit_switch_inference.py` 在同一個三期模型中比較按課程、開課單位與學生分組的估計區間。程式另列學生重複情形、比較資訊在各開課單位的集中程度，以及按課程或開課單位翻轉殘差符號的敏感度結果。路徑延伸把只在第二期及第三期選入分開，並在同一樣本對六類路徑與一項時點差做多重比較調整。輸出為本機的 `audit_inference_*.csv`。

用 `uv run --locked python src/audit_switch_timing.py` 把原始時點差拆成起點課程內的變化與各課人數占比的變化。程式將每個起點的票數分給當期實際選入的目的課，核對加總能還原粗估及調整差，並回查工程數學Ⅱ、物理化學兩個案例的開班學期。原十門課以八期完整及後三期可見兩種樣本核對。輸出為本機的 `audit_timing_decomposition*.csv`、`audit_timing_destination_votes.csv` 與 `audit_timing_case_calendar*.csv`。

同一程式會在各起點後三期核對兩門目的課的開班語言和實際選入，再將該目的課改按任一語言納計或從路徑移除。可在本機查閱 `audit_timing_case_all_language_slots.csv` 及 `audit_timing_case_path_recoding.csv`。

`audit_timing_case_contemporaneous_reference.csv` 另外列出與起點學生在日曆學期、所屬系所和觀察位置相同，但當期未見選入起點課的參照學生。參照格至少五人，並列出受涵蓋的起點人數與標準化參照率。觀察位置依首次可見學期推算。

`audit_timing_case_sections.csv`、`audit_timing_case_background.csv` 與 `audit_timing_case_required_overlap.csv` 核對起點班別、是否本系、觀察位置及同期共同修讀的本系必修。這些表以起點為分母，逐課列交集，供本機查核。

`audit_timing_destination_degree_counts.csv` 和 `audit_timing_destination_degree_models.csv` 固定學生樣本，分別以全英語學士班、碩博士班或所有學制重建三期路徑。分類依開課班別的學制欄位，研究對象仍為大學部學生。

用 `uv run --locked python src/audit_provisional_followup.py` 將 1151 暫行選課紀錄作為追蹤末期的敏感度檢查，比較追蹤至 1142 與 1151 的選入比例，並固定原先達門檻的課程組成重算。結果另存 `audit_provisional_followup_*.csv`。主分析使用 1142 作為追蹤上限。

## 在專案目錄重跑

```powershell
uv sync --locked --extra reports
uv run --locked --extra reports python src/analyze_elective_sequences.py
uv run --locked --extra reports python src/analyze_elective_colleges.py
uv run --locked python src/analyze_first_return.py
uv run --locked python src/build_switch_course_manifest.py
uv run --locked python src/analyze_switch_paths.py
uv run --locked python -m unittest discover -s src
```

第一個分析讀取已授權的本機 MySQL、既有 login-path 和本機系所分類規則，重建八期序列、Hamming 距離與 PAM 分群，並輸出系所開課與實際跨系選課圖。班級成績分布僅供資料稽核。第二個入口整理各學院的群別組成。第三個入口只讀八期序列頻數，計算首次再修、各期仍可追蹤的人數，以及只由選入與未選入兩種狀態組成的 PrefixSpan 片段。

候選課清單由 `build_switch_course_manifest.py` 建立。程式保留原本的同季語言轉換與雙側成績筆數門檻，輸出欄位只有開課識別、轉換時點及學分穩定標誌。若檔案已存在，預設核對逐欄相等。需要比較不同來源時，可用 `--output` 指定新的本機路徑。

## 本機研究成果

- `outputs/elective_return/` 有首次後多久再修的報告、固定視窗表、風險人數表及共同片段。
- `outputs/elective_sequences_non_english_major/` 有八期分群、系所學期供給及首次再修與供給的交叉表。
- `outputs/reports/英語授課專業選修_研究報告/paper.tex` 是可編輯的研究報告，`第二次進度.md` 是手動維護的既有匯報稿。
- `outputs/research_history/` 保存先前研究底稿與數字來源。成績分析作為歷史研究，現行報告以後續選課為結果。

在報告所在目錄連續兩次執行 `xelatex paper.tex` 可產生精簡附錄版。若要檢視全部延伸分析，改為連續兩次執行 `xelatex -jobname=paper_full "\def\FullResearchAppendices{1}\input{paper.tex}"`，輸出為 `paper_full.pdf`。

專案採 uv 鎖定環境。資料庫、來源檔、個人識別值、規則檔、實際結果及報告只在本機使用。同一倉庫另有競賽子專案，兩邊共用資料讀取模組。
