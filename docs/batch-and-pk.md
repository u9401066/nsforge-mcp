# NSForge 0.5 開發版 · 批次推導與雙室藥動學

一次交給工具一份已審閱的本機 JSONL，Agent 只讀需要判斷的部分。CLI 與可攜式 Skill 提供新功能。既有 MCP `task_run` 的單題契約與 91 個工具維持原樣。本文所有範例只用模型定義與合成公式。

後續版本加入[相連公式與增量推導](formula-graph.md)。以下 batch 操作處理獨立任務。現在也能以 `units` 識別 groups，以 `rate_ratio` 識別 clearance。用 `nsforge engines` 查看當前登錄。

## 架構與流程

**批次推導的產物**

```mermaid
flowchart LR
    N1["JSONL"] --> N2["逐列路由"] --> N3["SQLite 紀錄"]
    N3 --> N4["摘要"]
    N3 --> N5["逐列覆核"]
```

**三個藥動學問題怎麼讀**

```mermaid
flowchart LR
    N1["固定給藥條件"] --> N2["檢查觀測尺度"]
    N2 --> N3["可辨識則完成"]
    N2 --> N4["缺尺度則列入覆核"]
```

### 操作畫面

三筆單次給藥問題有一筆完成、兩筆待覆核。結束碼 1 表示有未決列。

![三筆單次給藥問題有一筆完成、兩筆待覆核](screenshots/batch.png)

## 從一個檔案開始

在已執行 `uv sync --locked --extra dev` 的工作樹中使用以下命令。每次指定新的 SQLite 檔。已安裝本版 CLI 時可省略 `uv run --locked`。

```sh
uv run --locked nsforge batch --store pk.sqlite3 < examples/batch/bolus.jsonl
uv run --locked nsforge inspect --store pk.sqlite3 --after 0
uv run --locked nsforge inspect --store pk.sqlite3 --row 2
```

[第一批三題](../examples/batch/bolus.jsonl) 會以代碼 1 結束。第二、三題都缺少辨別尺度的資訊。0 代表沒有需處理列，1 代表需要檢閱，2 代表命令或檔案錯誤。完整紀錄放在新建的本機 SQLite，包含輸入與算式，請勿提交或交給不可信的來源。每 256 列寫入一次，缺少完成摘要時拒絕讀取。中斷後用新檔重跑。此 CLI 供可信本機研究使用，沒有替任意 SymPy 工作提供 CPU 或記憶體隔離。

- 一行一題，上限 64 KiB。禁止重複鍵、非有限數及額外未宣告的欄位。依完整標準化 JSON 的 SHA-256 在同一批內重用結果，包括失敗。改變前提、單位、驗收條件或中繼資料會重算。未解析的損壞列只留錯誤訊息。
- `sample_rows` 最多列出五個需處理的相異項目。從 1 起算，`--after 0` 起每頁最多 20 個，依 `next_after` 繼續。`--row N` 讀回該題的報告與證據。輸入檔原始位元組與判定各有獨立摘要。檔內雜湊可檢查意外損壞，未提供數位簽章。
- 從明確的資料結構選工具。`variables` 送 [design](measurement-design.md)，`constraints` 送 Z3 的 `infer`（需要 inference extra），兩種 PK schema 如下，其餘使用具備明示驗收條件的 [DTS](../examples/batch/scalar.jsonl)。`completed` 包含反駁成功的情況。矛盾、未知、不可識別或需要額外資訊標記 `review`。
- DTS 預設 SymPy。以 `metadata.derivation_backend` 指定或整批選 `--engine sympy`、`--engine cortex/v1`、`--engine compare`。比較時請使用未指定後端的 DTS。拒絕衝突設定，缺件回傳錯誤。Cortex 每批序列重用 Node 程序，每 256 次請求替換程序，每題有 5 秒和 256 KiB 回覆上限。沒有跨批或跨租戶共用。
- 比較模式保留兩邊的結果。`accepted` 需要明示驗收通過、可匯出模型且兩邊模型雜湊相同。`different_models` 可能只是等價式的寫法不同，需要檢閱。兩邊共用 SymPy 驗算及匯出，無法據此判定獨立證明。原始 Lean 定義仍為 `unchecked`。先查 [Bridge 公開清冊](https://github.com/u9401066/nsforge-lean4-bridge/blob/main/docs/proof-catalog.md) 和上游定理，再決定是否需要新增證明。

## 兩個不同的可識別性問題

**單次靜脈注射** · [pk](../src/nsforge/application/pk.py) 從正參數、線性、兩室、初始周邊室為空的物質平衡矩陣出發，假定已知時間零且有從該時刻起精確連續的中央濃度。SymPy 計算正規化曲線的 Laplace 轉換，核對分母與分子無共同根，解係數方程並代回。接著以有理數消去法對三個速率和可用的尺度資訊推導最小量測組合。候選集合外的方案不參與最小性比較。

| observation | 由指定資料可識別 | 有助於辨別 CL 的單一補充資訊 |
|---|---|---|
| absolute_known_dose | CL、Q、Vc、Vp，已知 D | 無需新增 |
| absolute_unknown_dose | 三個速率及初始濃度，五個原始參數可一起縮放 | D、Vc 或 Vp 擇一 |
| normalized_known_dose | 三個速率，已知 D，其餘四個參數可一起縮放 | 初始絕對濃度、Vc 或 Vp 擇一 |

CL 為清除率，Q 為室間清除率，Vc 和 Vp 為兩室表觀容積，D 為輸入質量。各目標的 `plans` 保存重建所需的乘冪。`log2_ratio` 指出可把原值乘上 2 的哪些次方，在維持觀測的同時讓目標加倍。每組見證都會代回。這些結論不處理帶噪觀測、稀疏採樣、非線性清除或病人適用性。

**一般受迫 ODE** · [pk-ode](../plugins/nsforge/skills/nsforge/scripts/nsforge_discovery/julia/identify.jl) 使用 Julia 1.12.7 與 [StructuralIdentifiability.jl 0.6.1](https://docs.sciml.ai/StructuralIdentifiability/stable/)。假定單次實驗、一般初始狀態及已知且充分激發系統的輸入波形。固定亂數種子 42，演算法正確機率設定 0.99。每個分類受模型與演算法前提限制，這個數值與臨床信賴區間無關。

| forcing | 輸入及觀測 | [實際輸出](../plugins/nsforge/skills/nsforge/scripts/nsforge_discovery/julia/observed.json) |
|---|---|---|
| known_input | 已知絕對輸入，觀察中央濃度 | CL、Q、Vc、Vp 均 globally |
| unknown_input_scale | 輸入乘未知 D，觀察中央濃度 | 五個參數均 nonidentifiable |
| unit_gain | 單位增益，觀察按輸入尺度歸一的中央物質量 | CL、Q、Vc、Vp 均 nonidentifiable |

單次注射與持續激發是兩個實驗設計。以上分類分開保存。需要現算時，先在可信來源中安裝 Julia 和鎖定套件。下列為原始碼工作樹的命令。安裝 wheel 時以其 nsforge_discovery 套件目錄為準。

```sh
d=plugins/nsforge/skills/nsforge/scripts/nsforge_discovery/julia
julia --startup-file=no --project="$d" -e 'using Pkg; Pkg.instantiate(); Pkg.precompile()'
julia --startup-file=no --project="$d" "$d/identify.jl" known_input
uv run --locked nsforge batch --store forced.sqlite3 < examples/batch/ode.jsonl
```

首次預編譯在開發機耗時約五分鐘，須另行完成。CLI 每個相異情境啟動一次 Julia，逾 240 秒會明確失敗。只需查閱已收錄結果時，明示使用歷史紀錄。此路徑檢查腳本與 Manifest 雜湊，無須 Julia。引用時註明 recorded，並保留來源版本。

```sh
echo '{"schema":"nsforge.pk-ode/v1","forcing":"known_input","source":"recorded"}' | uv run --locked nsforge pk-ode
```

## 如何追蹤大批量工作

先依 [Cortex 安裝指引](cas-backends.md) 準備 Node 26.13+。維護者用 `NSFORGE_TEST_CORTEX=1 git hook run pre-commit -- --batch` 重播聚焦案例，另以 `git hook run pre-commit -- --pk-ode` 選測 Julia。一般使用者可用自己的可信任檔案產生摘要。

```sh
uv run --locked nsforge batch --engine compare --store current.sqlite3 < examples/batch/scalar.jsonl
uv run --locked nsforge inspect --store current.sqlite3 > current.json
uv run --locked nsforge inspect --store current.sqlite3 --against docs/batch-history/0.5.0-scalar.json
```

`--against` 接受先前的 SQLite 或 inspect 匯出的 JSON。只比較原檔 SHA-256、模式、列數、重用數和各引擎嘗試次數一致的工作。判定摘要包含相異題目的鍵、狀態與模型雜湊或專屬結論，刻意排除時間、隨機 ID 和 Z3 見證選擇。變更時退出 1，需查核原因。摘要無法偵測所有證據內容變化，保留原始證據供重播。

[第一筆紀錄](batch-history/0.5.0-scalar.json) 是三種不同醫學公式加一筆重複。兩個後端各求解三次，Node 啟動一次。時間涵蓋嚴格驗算和轉換；SymPy 先執行，兩邊會共用部分快取。first 是首筆，later_p50 和 later_p95 是後續相異請求的中位與第 95 百分位，可能包含重啟。三題不足以做效能排名。

| 聚焦回歸案例 | 實際計算 | CLI 摘要大小 |
|---|---|---|
| 同一筆 PPV 1 次 | 1 次 SymPy | 163 bytes |
| 同一筆 PPV 4,096 次 | 1 次 SymPy，重用 4,095 次 | 172 bytes |
| 513 個相異係數的線性量測式 | 513 次精確列消去，詳細報告共 95,308 bytes | 168 bytes |

表列數字為緊湊 JSON，不含換行。位元組大小不等於模型 token，也沒有計入 Agent 建立新輸入的成本。每次升級分開保存單題、大量重複、相異公式與大型表達式的摘要，連同乾淨 Git SHA、機器規格和套件鎖檔。先覆核判定差異和失敗比例，再比較同型工作所需的時間與回傳大小。不要自動按小樣本調整預設引擎。大量相異非線性公式、尖峰記憶體及不同硬體的表現仍待長期追蹤。
