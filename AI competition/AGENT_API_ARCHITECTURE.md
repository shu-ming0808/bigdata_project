# 雙情境助理、API 與資料邊界

2026-11-30 最新：已取消模型問答與 Power BI 詢問 AI 連結。此文件取代先前 Foundry Local／Azure／Prompt 寫回規劃；那些流程已不在目前產品範圍。

```mermaid
flowchart TD
    A[選單一課程] --> B[情境一：比較授課證據]
    A --> C[情境二：問卷量化]
    B --> D[固定計分、差距、證據與缺口]
    B --> E[使用者另選才計算 SMAA]
    C --> F[驗證同意、題號與缺答]
    F --> G[三構面換尺、支援需求與原文]
    D --> H[Power BI 離線快照或本機網頁呈現]
    E --> H
    G --> H
```

網頁透過 FastAPI 執行情境；Power BI 讀取同邏輯預先計算的快照，沒有模型、Prompt、認證金鑰或資料庫寫回。歷史總分保留；新增三來源整合評分供主畫面洽詢排序，與原歷史分數分列。

公開來源：synthetic-shared-v2 完整候選池與自行虛構問卷。真人來源：授權本機快照及 SQL 展示表，問卷預設全未知。API 的 source、課號及候選代碼均驗證；不接受 provider、Prompt、SQL 或任意檔案路徑。

模型提供者已移除；舊 chat API 明確回覆 410。Azure 並未部署，本次沒有任何付費模型呼叫。

## 三來源整合排序（2026-12-02）

`POST /api/assistant/integrated` 接受課號、來源及合計為 1 的正權重（預設 history=.6、research=.2、questionnaire=.2）。回傳三構面分數、加權貢獻、整合分數、洽詢名次及缺口。問卷缺答、未同意或研究身分未核對不補零；聯繫許可未確認不列洽詢。Power BI 使用相同 Python 函式的離線輸出，無模型呼叫。

## 跨校開課資料進件（本機工具）

原推薦程式可查指定的 MySQL 檢視表；快照建置與回測則讀取固定十二欄的 CSV。SQL Server 載入器用於 Power BI 展示。跨校進件採交換檔：由校方在自己的儲存後端建立唯讀匯出，每列代表一個學期的一筆開課。跨表聯結或多師名單彙整在匯出時完成。

[格式化工具](src/normalize_school.py) 提供兩個可由本機 Agent 呼叫的函式。規劃步驟只需欄名：`propose_mapping(headers)` 用已知別名提出十二欄對照，多義或陌生欄位留空，由 Agent 依學校資料字典或承辦人說明補足。執行步驟 `normalize(source, plan, output)` 在本機套用對照，逐列寫入暫存檔，驗證成功才替換標準 CSV。兩個函式亦可透過 CLI 獨立使用，與現行模型問答入口分開。

在本專案目錄依序執行（以下路徑為示例，先建立本機工作目錄）：

```sh
uv run python src/normalize_school.py propose local/school.json > local/mapping.json
# 依校方資料字典填妥 columns 與 values，再執行轉換。
uv run python src/normalize_school.py apply local/school.json local/mapping.json local/offerings.csv
uv run python src/build_demo_case.py local/offerings.csv --course-code CS01 --full-pool --output-dir local/school-a/batch-01 --version school-a-batch-01
```

來源支援 UTF-8 CSV 或 JSON 物件陣列。映射的 `columns` 以目標中文欄名對來源欄名；`values` 按欄逐值轉碼，例如 `{"授課語言":{"EN":"英語"},"是否為EMI課程":{"Y":"是"},"學年學期":{"2024-F":"1131"}}`。應依校方字典區分授課語言與正式 EMI 標記，使用字串保留流水號前置零。代碼未指定轉換時沿用原值；請核對各欄值域，尤其是下游按字串篩選的系所、學制、必選修、語言及開課狀態。重複學期加流水號、學期超出既有模型範圍、缺必要欄或找不到支援的目標課程時拒絕發布。

每次處理單一學校；映射、標準檔及快照應分校隔離。既有建置指令預設以課號命名與使用原資料集版本標記，跨校請以上述參數指定分校目錄與批次版本。不同學校的同一課號不可直接混入共用快照目錄。現有評分範圍仍為資工學士班必修課，跨校資料格式相容不代表模型已在該校驗證。

### 獨立選擇來源、快照儲存與模型

部署端設定 `SCHOOL_STORAGE_CONFIG` 為本機 JSON 的路徑。以下組合示範讀取 PostgreSQL 檢視表、將候選快照發布到 Azure Blob Storage，透過本機相容端點提出欄位草案。帳號密碼或連線字串由環境變數注入。設定檔由部署者管理。

```json
{
  "input": {"kind":"sql","url_env":"SCHOOL_DB_URL","schema":"public","source_view":"offerings_export"},
  "snapshots": {"kind":"azure_blob","connection_env":"SCHOOL_BLOB_CONNECTION","container":"school-evidence","school":"campus-a","batch":"2026-12-01"},
  "mapper": {"protocol":"chat_completions","endpoint":"http://localhost:8001/v1/chat/completions","model":"local-model"}
}
```

| kind | input 讀取 | snapshots 發布與讀取 |
|---|---|---|
| file | `source` 指向 CSV／JSON | `snapshot_dir` 為根目錄 |
| sql | `url_env`、`source_view` 和選用的 `schema`；讀部署者指定的表或檢視表 | `url_env` 與選用的 `schema`；發布到專用表 school_course_snapshots |
| azure_blob | `connection_env`、`container`、`source_blob` 指向 CSV／JSON Blob | 相同連線設定；路徑 snapshots/學校/批次/課號.json |

SQL URL 可使用 `postgresql+psycopg://…` 或 `mysql+pymysql://…`。所有快照後端都需要 school、batch；同鍵重跑可接受相同內容，更新內容須另開批次。先建立資料庫或 Blob container，SQL 發布帳號須能初始化專用表或由管理者預建。資料庫輸入和快照輸出可使用不同帳號。

```sh
uv sync --locked --extra storage
uv run --locked --extra storage python src/school_pipeline.py propose > local/mapping.json
# 核對映射並補足校方特有的值域
uv run --locked --extra storage python src/school_pipeline.py publish local/mapping.json CS01
```

FastAPI 使用同一設定並啟用原有授權本機入口 `AGENT_ALLOW_ACTUAL=true` 時，會從 snapshots 指定的後端讀取該校批次。未設定時沿用舊的本機目錄；公開合成案例仍由專案內讀取。研究契合度報告及 Power BI 報表維持獨立產製。

欄位規劃器可省略 mapper 以使用別名規則，或設定完整端點、model 與選用的 api_key_env。內建 `chat_completions`（Bearer 認證，可指向相容的本機服務）和 `anthropic_messages`（x-api-key）。其他協定可用 `{"command":["/absolute/path/to/adapter"],"pass_env":["MODEL_TOKEN"]}`：程式從 stdin 讀 JSON，stdout 回傳目標欄名至來源欄名或 null 的 JSON 物件。模型只接收來源欄名與初始對照；回傳欄位須經白名單及唯一性檢查。服務失敗或格式不合法時停止提案，已發布的批次不變。這個模型介面負責進件；下節的統計 Agent 是另一個設計原型，其規劃節點也僅依賴結構化動作契約，可由任一支援該契約的模型實作。

## 設計原型：由 LLM 選擇統計方法的循環

本節定義下一版後端。上方雙情境 API 是現行實作。本原型採 LangGraph 的共享狀態與條件邊，讓 LLM 處理問題語意、在允許的方法中選擇補查，並整理有來源的解釋。資料完整性、時間洩漏、訓練失敗、數值、區間與停止條件由程式判定；沒有統計門檻必須交由 LLM。固定選單同樣可驅動流程，加入 LLM 的增益仍須和固定工作流比較。 本案的設計優勢是讓 LLM 的方法選擇與解釋接受統計證據檢查；相較於未接統計驗證的推論流程，結果可依預定情境的重算而修正或限定。這是機制比較，不是相對準確率已獲證明，也不表示統計檢查能保證所有語意判斷正確。統計量由版本固定的 Python 工具產生。以下為設計稿，尚未接入服務。框架參考 [LangGraph workflows and agents](https://docs.langchain.com/oss/python/langgraph/workflows-agents)。

論文依據、LLM／程式／人工責任與驗收設計見 [Agent 診斷研究](evaluation/agent_diagnostics.md)。報告中的四張圖見 [報告圖表（含四張診斷流程）](pitch/agent-diagnostics.html)：問題分流、排名診斷、逐期預測診斷、結論驗證。圖為下一版設計，現行工具的完成範圍仍以下表為準。

預測標記為實際授課者，不能用 OLS 殘差常態性或等變異作為邏輯迴歸通關條件。診斷應查時間切分、候選覆蓋、訓練可行性、樣本外排序與基準差；只有要宣稱機率時才另驗校準。調參或修復須在訓練期內驗證，不得看測試結果反覆修到達標。類別不足或訓練失敗的回退策略須預先固定並納入失敗計數，不能默默排除失敗期。

### 一次任務的生命週期

```mermaid
flowchart TD
    I[解析問題與授權範圍] --> Q{分析目標與對象明確？}
    Q -->|否| H[詢問一個能解除歧義的問題]
    H -->|使用者回答| I
    Q -->|是| S[固定資料版本、目標與評估方案]
    S --> P[LLM 檢視證據與可用方法，選擇下一步]
    P --> V{選擇通過條件檢查？}
    V -->|要求合法分析| T[統計工具計算並保存證據]
    T --> E[檢查樣本、適用範圍與尚未回答的問題]
    E --> P
    V -->|提出結論| C{每項主張有對應證據？}
    C -->|是| F[輸出結論、限制與來源]
    C -->|仍有可取得的證據| P
    V -->|可修正的選擇錯誤| P
    V -->|無權限或無可行方法| B[輸出已知部分及缺口]
    C -->|無法驗證| B
```

所有指回規劃節點的邊共用有限預算。使用者若問「誰比較好」，先釐清指的是歷史授課依據、排名穩定性、教師意願，還是預測未來實際授課者。可以同時保留多個明確子問題。若目標是教學品質，現有資料缺少學習成效標記，應交付資料缺口。使用者補充問題後才恢復暫停的任務。

### 狀態與決策契約

| 狀態 | 誰寫入、何時固定 |
|---|---|
| 任務 | 入口固定資料授權、資料來源、課號或回測母體、截止學期、快照版本與指紋。候選代碼只在本次授權範圍內有效。 |
| 評估方案 | LLM 將問題拆為主張，列出各自主體、估計目標、必要證據與可接受的結論類型。驗證器在看結果前鎖定主要指標、基準、候選模型、資料切分及權重情境；變更須另立探索性任務。 |
| 證據帳本 | 工具追加 evidence_id、子問題、方法版本、輸入指紋、參數、seed、樣本單位、分母、排除原因、估計值、適用的不確定性量度、警告與資料來源。失敗只記原因；相同請求重用同一筆結果。 |
| 迴圈控制 | 執行器保存剩餘步數、時間、已嘗試的參數組合、失敗原因、待解缺口及最後一個已提交節點。恢復時驗證資料版本；資料變動則開新任務。 |

規劃器接收去識別摘要、方法目錄和帳本，不接收任意資料庫連線。每次僅能回傳一個結構化動作。分析動作需交代它會消除哪個缺口，以及下一輪要檢查哪個診斷量。完成動作需逐項引用 evidence_id。模型不能自行填入統計結果。

```text
Analyze(goal_id, method_enum, validated_args, gap_id, reason, expected_diagnostic)
Conclude([{goal_id, claim_type, evidence_ids, interpretation}], limitations)
Clarify(question, unresolved_field)
Insufficient([{goal_id, missing_observation, attempted_evidence_ids}])
```

### 流程日誌與人工覆核（後續規劃）

在上方證據帳本與迴圈狀態之外，以 `run_id`、`step_id`、父步驟與 `evidence_id` 關聯完整歷程。每一步保存開始／結束時間、分支、結構化選擇理由、工具與模型版本、參數、輸入資料指紋、結果及錯誤；結案保存停止原因、結論版本及引用。選擇理由是模型輸出的簡短說明，不宣稱記錄模型內部思考過程。保留失敗和被否決的步驟，審查才看得到為何改變方向。

可採用的現成能力（2026-12-01 查核官方文件）：

| 層次 | 套件或平台能力 | 本案仍需補上的內容 |
|---|---|---|
| 狀態保存 | [LangGraph Persistence](https://docs.langchain.com/oss/python/langgraph/persistence) 的 checkpointer 保存 thread 狀態，供查歷程、中斷恢復與人工介入。 | 狀態需納入本案的資料版本、任務契約與證據 ID；正式使用需持久儲存，記憶體 checkpointer 不保證重啟後保留。 |
| 執行追蹤 | [LangSmith Observability](https://docs.langchain.com/langsmith/observability) 可查看 trace、run、收集人工評註；或使用 [Langfuse Observability](https://langfuse.com/docs/observability/overview) 記錄模型、工具呼叫、輸入輸出、耗時與相關 metadata。 | 自行加入統計工具 span、資料／方法版本、seed、分母與證據關聯；供應商保持可替換，這些平台不是全部必裝。 |
| 審查與修正 | 平台的評註能力可作為審查介面基礎。 | 以追加紀錄保存審查人、時間、意見、待補證據及結論修訂版本；原始結果保留，修正可對照。依校方權限去識別及限制可見欄位與保存期間。 |

日誌用於查證「執行了什麼」，統計驗證用於檢查「主張有多少支持」，兩者分開。審查頁預計提供結論到證據再到工具呼叫的連結；數值核對與人工評註各有獨立狀態，不能因 trace 完整就標成統計有效。此機制尚未串接，驗收須涵蓋成功、工具失敗、資料缺漏及無進展退出，並檢查證據 ID 是否可回查。

[LangGraph 回放](https://docs.langchain.com/oss/python/langgraph/use-time-travel) 會重新執行檢查點之後的節點，模型與外部 API 結果可能改變。因此歷史檢視應先讀已保存的原始輸出；另行重跑須建立關聯的新 run，不能覆寫舊紀錄或宣稱必然重現相同結果。

### LLM 可選的統計分支

驗證器先依任務目標、資料與已取得證據列出可用方法；LLM 負責從中選擇、解釋並安排順序。分支可以串接，例如先解釋分差，再檢查權重敏感性。查詢問卷限於原問題確實涉及意願或支援的情況。

| 子問題與方法 | 執行前提 | 結果怎樣影響下一步 |
|---|---|---|
| 誰的歷史依據較多？五構面加權與分項差 | 驗證課號、唯一候選 ID、五個分項的名稱、有限值與上限，核對證據。宣稱全池排名須有完整池。新適配層須在一般比較前執行檢查；現行一般比較有缺分項風險。 | 回傳總分、差距最大項、方向及紀錄 ID。只有一人可回傳個人證據；同分如實揭示。問題只要求解釋，至此可提結論。 |
| 權重改變會換人嗎？SMAA-2 | 完整候選池與有效分項，固定正規化方式、權重分布、抽樣數和 seed。 | 比較各情境的第一名、前三名頻率與名次分布。候選至多三人時，前三名頻率不具區辨力；改讀第一名頻率或回報並列。各情境結論相反時須並列呈現。 |
| 研究專長是否改變排序？配對 A/B 敏感度分析 | 同一候選池、資料指紋相符、所有候選人都有研究契合度。沿用相同亂數，預定研究權重 5%、10%、15%。 | A 是歷史排名，B 是研究權重情境。紀錄名次變動及研究原文；缺一人就停用 B，仍可引用已驗證的 A。這項試驗衡量權重影響，無法估計教學成效。 |
| 教師意願與支援需求？問卷構面量化 | 對應候選人、同意分析、各構面三題有效。聯繫許可獨立檢查。 | 三題平均換尺為 0–100，缺答保留未知。結論標示自評、資料來源與支援項目；合成回答只供示範。 |
| 能否預測下一學期授課者？基準、固定加權與邏輯迴歸 | 歷史標記為實際授課，訓練資料早於測試學期。重用逐學期回測；同一學期、課號及候選池配對比較。優先讀符合問題的既有彙總，新的切分需另行設計。 | 至少與最近同課基準比較。預先指定 Top-1 或 Top-3 為主要指標，呈現任務數、命中差及相應區間；現有第一名差使用按課號叢集的 bootstrap。若目標指標缺區間，禁止借用另一指標的區間。區間跨零只支持「尚無明確改善」。 |

適配器可分別重用 [歷史證據](backend/decision_support.py)、[SMAA](backend/smaa.py)、[研究試驗](backend/research_fit.py)、[問卷量化](backend/questionnaire.py) 與[逐期回測](evaluation/rolling_teacher_backtest/README.md)。單課快照與跨學期彙總的分母不同，必須各自標示。對實際授課者的命中率、SMAA 名次頻率、教師自評分數各有獨立的主張類型。

### LangGraph 節點原型（偽碼）

```python
START -> intake -> lock_plan -> plan
# intake 有未決欄位時 interrupt；無資料權限時直接 close_with_gaps。
# plan 使用 with_structured_output(Action)，每次進入即扣一次規劃預算。

def plan(state):
    eligible = catalog.allowed(state.contract, state.evidence, state.scope)
    if budget_exhausted(state) or no_progress_twice(state):
        return close_with_verified_subset(state)
    return planner.choose(state.open_goals, eligible, state.evidence, state.last_feedback)

def dispatch(state, action):
    match action:
        case Analyze():
            validate_scope_method_args_and_prerequisites(state, action)
            return execute_or_reuse(action)  # 工具輸出經 schema 與資料指紋檢查
        case Conclude():
            return verify_claims(action, state.contract, state.evidence)
        case Clarify():
            return interrupt_for_missing_input(action)
        case Insufficient():
            return verify_unresolved_gaps(action, state)

# execute -> diagnostics -> plan
# verify_claims -> final 或帶具體缺口回 plan
# verify_unresolved_gaps -> partial/insufficient；仍有必要且可行的方法則回 plan
```

對可結構化的主張，驗證器逐項核對主張的母體、指標、數值、方向、比較對象與引用來源，並檢查所有預定情境及衝突結果是否被交代。通過才將已驗證數值填入固定報告欄位。數值與引用通過不代表自由文字的語意必然正確；無法用主張契約驗證的推論須保留為待審，不能宣稱已驗證。每份報告包含問題、方法選擇理由、數值及分母、證據 ID、限制、未解事項與狀態。狀態為「已回答」「部分回答」或「證據不足」。拒絕存取只回傳允許揭露的狀態。

原型預設最多 8 次規劃、120 秒；這是成本設計值，尚未做效能校準。無效輸出或不合法工具回傳明確原因供下一輪修正；暫時性工具錯誤只重試一次並使用相同輸入。缺資料改走仍合法的子問題。重複請求、重述同一主張或重讀快取皆不算進展。連續兩輪沒有新增證據或解除缺口、模型服務失敗、超時或步數用盡時，由執行器輸出可驗證部分及剩餘缺口。統計結果未達顯著也可以是完整結論。

### 紙上走查與驗收

1. **兩位候選人的差距與穩定性。** DEMO101 中 A 與 C 的同課經驗為 29.00 與 14.67。第一輪 LLM 選歷史分項比較，工具回傳差 14.33 分與紀錄 ID；診斷指出穩定性仍未回答。第二輪選全池 SMAA，回傳預定權重情境下的名次頻率。第三輪必須引用兩筆結果；情境間翻轉就輸出條件式結論。此走查未執行抽樣，沒有假填頻率。
2. **模型選擇得到負面結果。** 問「邏輯迴歸的第一名是否優於最近同課？」先固定主要指標，再讀 139 個歷史任務的配對回測。觀察差為 +1.44 個百分點，95% 區間為 −4.05 至 +5.84 個百分點。LLM 應在「尚無明確改善」結案；不得因結果不理想改以另一指標宣告勝出。
3. **資料不足仍能終止。** 要求解釋排名並納入研究契合度，但有候選人缺研究資料。A 通過可引用，B 被驗證器拒絕。合格輸出為「部分回答」、缺資料的候選代碼與所需欄位。若連五構面也不完整，只能列可查的授課紀錄並標示排名無法判定。
4. **失敗與恢復。** 模型兩次建議同一個已完成方法，帳本應只含一次成功計算並以無進展收束。中斷恢復後，相同快照可重用證據；快照版本改變，舊證據僅保留於原任務。任何一筆引用無法對回帳本，都不能輸出為已驗證主張。
