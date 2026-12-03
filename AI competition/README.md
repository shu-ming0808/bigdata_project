# EMI 師資證據與問卷量化助理

協助 EMI 開課承辦人整理教師候選與授課依據，整合教師授課證據、研究專長及問卷；另列支援需求，供人工洽詢與核對。

> **目前版本（2026-12-02）：**已完成授課證據、研究專長與問卷的三來源整合洽詢排序，預設 60%／20%／20%（未校準展示設定）。保留兩個規則情境；無語言模型或雲端呼叫。下方 Azure 段落屬保留的規劃說明，目前未部署。公開問卷完全虛構；真人問卷全未知。

## 分析流程

```mermaid
flowchart TD
    A[正常開課與單一教師紀錄] --> B[同課／相關課候選與五構面證據]
    B --> C[情境一：分項比較、授課證據與缺口]
    D[虛構問卷：同意與缺答檢查] --> E[情境二：三構面量化與支援需求]
    C --> J[授課60%＋研究20%＋問卷20%整合評分]
    E --> J
    R[研究專長文字契合度] --> J
    J --> F[兩頁 Power BI：整合排序、分項貢獻與缺口]
    A --> G[過去學期建立候選與訓練排序模型]
    G --> H[下一學期測試，逐期滾動]
    H --> I[與最近／最常同課基準比較]
```

## 三來源整合評分

第一頁候選表與第二頁教師橫條已使用整合洽詢排序：

`整合分數 = 0.60 × 授課歷史原分 + 0.20 × 研究契合度百分制 + 0.20 × 問卷三構面平均`

每個分項與加權貢獻保留兩位小數，總分為三項貢獻之和。問卷三構面各須三題完整、同意分析；缺資料不補零、不重分配權重。聯繫許可未確認或明確不同意者不列洽詢名次，同分並列。正式聘任資格、意願與排課仍需人工確認。

- DEMO101：示例教師 A 為 **73.53 分**、C 為 **44.15 分**；G 缺答、B 未同意分析，均保留於明細但不硬湊三人。
- 研究與問卷已實際影響整合分數；原五構面分數及既有 A/B 研究試驗保留作比較。
- 真人目前沒有可對應的獲授權問卷，49 筆候選課程明細整合分數均未知，未套用合成回答。
- **權重與問卷尚未校準；下方歷史回測不能作為此整合評分已驗證的證據。**
- [計分、缺答與實作說明](INTEGRATED_SCORING.md)；API：`POST /api/assistant/integrated`。

## 固定權重 Grid 比較：基準與較高誤差散點圖

以同一批 **156 筆合成標記**比較37組固定權重，每組全期固定，不逐期改權重。下圖依觀察到的 **RMSE ≥ 6.610** 篩選，包含60／20／20基準與30組較高誤差設定，共31點；X軸為授課歷史權重（%），Y軸為RMSE（越小越好），標記部分完整權重，不加連線。

![固定權重基準與較高誤差組合的RMSE散點圖](evaluation/fixed_weight_grid_demo/baseline_higher_rmse_scatter.png)

**60／20／20在此篩選子集中最低，是篩選條件造成的結果，不能作為它最佳的證明。**另有6組RMSE較低未畫在此圖，全部保留在完整表格中。37組最低為50／20／30（5.528），60／20／20（6.610）排名第7。各點其餘權重也不同，不把圖形解讀為單獨增加授課權重的效果；合成標記也不是真實適任驗證。

[完整37組、篩選方式與限制](evaluation/fixed_weight_grid_demo/README.md)｜[完整結果CSV](evaluation/fixed_weight_grid_demo/all_weights.csv)｜[本圖31組CSV](evaluation/fixed_weight_grid_demo/baseline_higher_rmse_scatter.csv)｜[目前定稿簡報](pitch/campus.pptx)

```powershell
uv run --locked python src/compare_fixed_weight_grid.py --synthetic-demo --output evaluation/fixed_weight_grid_demo
uv run --locked --extra reports python src/render_fixed_weight_grid.py
uv run --locked --extra reports python src/render_weight_scatter.py
```

以下保留先前的逐期估計流程作方法比較，不代表目前展示已採用學得權重。

## 權重的滾動 RMSE 校準

已新增非負且合計為1的權重估計程式，逐期用先前已取得的專家評分訓練，再測下一期；與固定60/20/20、等權、只看授課及訓練均分比較。**目前沒有真人專家標記，只有明確標示的合成流程驗證**：13個測試學期、156筆測試案例，估計權重RMSE=5.51，固定權重=6.61；不是實際適任效果，不會自動部署權重。

[方法、限制與合成結果](evaluation/integrated_weight_calibration_demo/README.md)｜[真實專家標記待填模板](public_demo/calibration/expert_rating_template.json)

```powershell
uv run --locked python src/build_calibration_demo.py
uv run --locked python src/calibrate_integrated_weights.py '<真實專家標記JSON路徑>'
```

## 滾動回測結果

只用先前學期資料，於 1071–1151 測試 17 期、139 個課程學期任務（18 個課號）。固定規則更新歷史；邏輯迴歸只用更早期的實際授課標記訓練，沒有隨機打散或用測試期調權重。

| 方法 | 第一名命中率 | 前三名至少命中一人 |
| --- | ---: | ---: |
| 五構面固定規則 | 80.58% | 92.09% |
| 歷史標記邏輯迴歸 | 84.89% | 92.09% |
| 最近同課教師 | 83.45% | 89.93% |
| 最常同課教師 | 84.17% | 90.65% |

**目前沒有明確優於簡單基準的證據。**五構面減最近同課的第一名命中差為 −2.88 個百分點，95% 課號叢集 bootstrap 區間 −10.96 至 4.10；邏輯迴歸差為 +1.44，區間 −4.05 至 5.84。兩者皆跨零。

英語授課子樣本只有 8 個任務，五構面第一名 25%、前三名 62.5%；首次可見英語授課僅 3 個任務，不能以整體高命中宣稱 EMI 推薦有效。這是實際授課安排的歷史重現，不是教師適任或教學品質驗證。

![滾動回測方法比較](evaluation/rolling_teacher_backtest/comparison.svg)

[完整方法、逐期結果與限制](evaluation/rolling_teacher_backtest/README.md)。公開僅彙總統計；教師姓名、逐課結果與原始資料留在被忽略的 outputs/。下一步是增加 EMI 轉換案例與真實意願／排課標記，再以專家盲評和承辦人查證時間檢查實用性。

## 問卷與啟動

- [虛構問卷與量化規則](QUESTIONNAIRE.md)：接受程度、承接意願、自評準備各三題；缺答不補零、支援不扣分；三構面平均後作整合評分的問卷分項。尚未發放或驗證信效度。
- [公開展示 PBIX](public_demo/EMI_Public.pbix)：完全虛構的課程、教師與問卷，離線操作，不需後端或金鑰；第二頁可向下捲動看兩情境與研究專長。
- [研究專長與 A/B 方法](RESEARCH_FIT.md)、[API／SMAA 操作](AGENT_SMAA.md)。權重可於未來依專家成對比較以 AHP 校準，目前未實施。

```powershell
uv sync --locked
uv run --locked python src/rolling_teacher_backtest.py '<授權本機開課 CSV 路徑>'
uv run --locked --extra reports python src/render_backtest_report.py
# 選用網頁：啟動後端；另一個終端在 frontend 執行 npm ci、npm run dev
uv run --locked uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

58 項整合評分、校準與既有流程測試、前端建置通過。公開合成資料用於操作展示，未用作真實回測的訓練標記；正式教師資格、意願與排課仍須人工核對。

## 為何做這個主題

> 隱私更新：Power BI 中的教師姓名已改為中間字 O 遮罩，例如「王小明 → 王O明」。候選排名、橫條、摘要與證據表使用相同遮罩；候選仍以 CandidateKey 關聯。原始資料不改，遮罩後仍不得把具授課紀錄的報表當作完全匿名資料公開。

既有 EMI 報表請關閉後，在本目錄依序執行下列指令，再於 Power BI Desktop 重新整理並儲存：

    uv run --locked python src/mask_existing_powerbi.py
    uv run --locked python src/load_powerbi_sqlserver.py

第一步遮罩本機產生的展示資料、清除舊的匯入快取，保留手調版面及來源快照；後續重建與 SQL 匯入也會自動遮罩。三字以上姓名保留首尾，中間全部換成 O；兩字只保留首字，單字全部遮罩。同課若遮罩後重名，須改用候選代碼辨識，避免圖表合併。

學校推動 EMI 課程時，可能面臨師資難尋或教師承接意願不足，增加基層承辦人的協調負擔。本作品以資工系必修課為起點，整合歷年授課、英語教學與新近性證據，透過候選排序、Power BI 查詢及 AI 說明，協助快速找到可洽詢教師並回查推薦依據；資格、意願與排課仍由各系所確認。

## 為何選擇 Azure 與 Power BI

本作品要協助校務承辦人，從歷年開課紀錄找到可追溯的教師候選。工具選擇同時考慮校務資料的保密需求，以及承辦人實際查詢、比較與查證的操作負擔。

### Azure：以校方可管理的 AI 服務作為規劃方向

校務資料包含教師姓名、授課紀錄及可能涉及個人的資訊，使用範圍受資料授權與保密約定限制。因此規劃採用 Azure OpenAI，由組織管理資源、存取權限與後端憑證，並在獲准部署時評估角色權限、私人端點及網路限制。模型僅根據必要的結構化證據協助整理理由，分數仍由可回查的程式規則計算。

目前真實校務快照只使用本機摘要；Azure 流程僅供合成案例測試，Power BI 尚未直接串接 Azure。尚未完成真實 Azure 部署呼叫或私人端點設定驗證。未取得校方資料外送授權前，原始資料與具名證據維持本機，不因參賽而上傳模型服務。

參考：[Microsoft 資料、隱私與安全說明](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)、[組織權限架構](https://learn.microsoft.com/azure/architecture/ai-ml/architecture/baseline-openai-e2e-chat)、[私人端點與網路設定](https://learn.microsoft.com/en-us/azure/foundry-classic/openai/how-to/network)。

### Power BI：讓校務人員以選課、比較與查證完成工作

Power BI 作為主要展示與查詢介面，讓承辦人不用操作 Python 或 SQL，就能選擇課程、比較候選教師的分項證據分數，再點選教師查看授課歷史與證據 ID。兩頁導覽將「先看候選」與「再查依據」串起來，也把未知行政資格保留為待核對事項，支援人工決策。

- **容易閱讀：**以橫條排名、分項表格及文字摘要呈現，降低逐筆翻找資料的負擔。
- **容易查證：**課程、候選與證據連動，可追溯推薦依據；實際能節省多少時間，仍需承辦人操作測試。
- **方便維護：**連接本機 SQL Server 的專用展示表，透過 Import 重新整理取得更新資料；分數、資料與介面各自維護。
- **控制資料範圍：**目前只在本機 Desktop 使用，未發布 Power BI Service。Import 報表可能包含具名資料，PBIX、模型與輸出也需當作受保護檔案，不公開下載；未來分享須另核對校方授權、工作區及存取權限。

## Demo：兩頁式 Power BI

目前以 **[新版 EMI.pbip](outputs/powerbi_hiring_style/EMI.pbip)** 取代網頁 Demo 作為主要展示入口。[本機操作說明](outputs/powerbi_hiring_style/操作說明.md)。請用 Power BI Desktop 開啟。

此相對連結供本機使用；outputs/ 被 Git 排除，所以 GitHub 不提供報表與教師明細下載。

| 頁面 | 內容與操作 |
| --- | --- |
| 01 課程與候選比較 | 選單一課號，查看候選覆蓋、排名及五構面分數；按「查看推薦」進第二頁 |
| 02 教師得分與授課證據 | 唯讀顯示第一頁選定課程；教師總分橫條由高到低，點教師篩選摘要與授課證據，改選課程須返回第一頁 |

第二頁已加入研究專長摘錄、文字契合度、官方來源、擷取時間與身分核對狀態；另可選 5%／10%／15% 的研究權重查看 A/B 試驗名次與分數。這些試驗不會改動上方正式推薦橫條。研究資料不足時保留「未知／未計算」，並顯示完整候選池的缺口。[Power BI 更新與解讀](RESEARCH_FIT.md#6-power-bi-第二頁)。

### 更新新版報表

若來源改變，先重建真實候選快照，再在本目錄依序執行：

    uv run --locked python src/build_powerbi_demo.py
    uv run --locked python src/load_powerbi_sqlserver.py
    uv run --locked python src/style_powerbi_demo.py
    uv run --locked python src/build_powerbi_two_pages.py
    uv run --locked python src/build_powerbi_hiring_style.py

最後用 Desktop 開啟新版 EMI.pbip 並重新整理。產生器重跑會覆寫對應輸出定義；手動微調後請另存工作副本。報表、教師明細與資料均只留本機，未發布雲端。

目前只保留兩個展示入口：`public_demo/EMI_Public.pbix`（公開合成版）與 `outputs/powerbi_hiring_style/EMI.pbip`（本機真實資料版）。舊的一頁式、早期兩頁式與重複背景圖已清理。前述產生器仍是新版的建置步驟，中繼檔改放被 Git 排除的 `tmp/powerbi_build/`，不再列為獨立展示版本；`Employee Hiring and History.pbix` 是新版重建所需的原始版型，保留於本機。

其他學校提供開課匯出檔時，依[跨校進件與欄位映射](AGENT_API_ARCHITECTURE.md#跨校開課資料進件本機工具)轉換後再建置候選快照。


## 書面報告

目前以使用者手動整理的 **19頁定稿**作為主要版本：[下載 PowerPoint（含內嵌 Demo 影片）](pitch/campus.pptx)。第19頁為示範影片，長約4分21秒；下載後以Microsoft PowerPoint開啟，在投影片放映模式點選影片播放。GitHub網頁不提供完整PowerPoint影片播放。

上傳副本只壓縮內嵌影片，保持19頁、全部文字與版面、播放設定、1912×1076解析度、30fps及完整片長。PPTX由約289MB降至約11.5MB；使用者的本機原始定稿保留。影片使用H.264視訊與AAC音訊，沒有外部影片檔案依賴。

已檢查封裝CRC、內嵌媒體關聯、完整影音解碼及抽樣畫面。僅影片媒體內容變更，其他封裝項目內容一致；尚未在PowerPoint介面實測點播。若採3分鐘成果發表，4分21秒影片需另行挑選播放片段。

舊版[Typst原始碼](pitch/campus.typ)、[圖表預覽](pitch/agent-diagnostics.html)及`pitch/build_diagnostics.py`保留作17頁歷史版本參考，未同步使用者手動定稿，請勿用舊產生器覆寫目前19頁簡報。方法與設計依據仍可參閱[架構說明](AGENT_API_ARCHITECTURE.md#設計原型由-llm-選擇統計方法的循環)及[診斷研究](evaluation/agent_diagnostics.md)。

格式參考：[Microsoft支援的影片格式](https://support.microsoft.com/en-us/powerpoint/video-and-audio-file-formats-supported-in-powerpoint)。
