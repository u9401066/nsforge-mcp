# 0.6 開發版 · 公式依賴圖與增量推導

同一個研究裡，一條公式的結果常是另一條的輸入。`graph` 從宣告建立依賴圖，依序推導，保留各式的前提與驗算結果，再輸出能共用的算術步驟。彼此獨立的任務繼續使用 [batch](batch-and-pk.md)，避免把不同研究裡同名的變數連起來。

## 架構與流程

**合成清除率的依賴**

```mermaid
flowchart LR
    N1["外部輸入"] --> N2["上游公式"] --> N3["下游公式"]
    N2 --> N4["共享運算"]
    N4 --> N5["其他分支"]
```

**只重算受影響的部分**

```mermaid
flowchart LR
    N1["讀取前次紀錄"] --> N2["核對輸入摘要"] --> N3["標記變更與下游"] --> N4["重新推導"] --> N5["檢查各列狀態"]
```

### 操作畫面

清除率依賴圖接受五列，並列出共享運算數。

![清除率依賴圖接受五列，並列出共享運算數](screenshots/graph.png)

## 用五條合成藥動學公式重現

在開發庫根目錄安裝 `uv sync --locked --extra dev`。每次建立新檔案，保留舊版供覆核。下列命令預設使用 SymPy。

```sh
uv run --locked nsforge engines
uv run --locked nsforge graph --store first.sqlite3 < examples/graph/clearance.jsonl
uv run --locked nsforge inspect --store first.sqlite3 --row 1
uv run --locked nsforge inspect --store first.sqlite3 --schedule
uv run --locked nsforge graph --reuse first.sqlite3 --store next.sqlite3 < examples/graph/clearance.jsonl
```

[範例](../examples/graph/clearance.jsonl) 使用已知清除率、表觀容積與質量，按名稱推斷連線。每筆任務的 `given` 列出直接輸入，`unknowns` 指定一個輸出，`metadata.output_unit` 指定輸出單位。第一行宣告所有外部輸入，後續行沿用單題 DTS。行號從第一條公式算起，與實際執行順序無關。

```mermaid
flowchart LR
    CL[clearance] --> R[rate]
    V[volume] --> R
    V --> I[initial]
    M[mass] --> I
    M --> L[loss]
    R --> L
    M --> F[flux]
    R --> F
    L --> D[decline]
    V --> D
```

| 操作 | 求解次數 | 可沿用結果 | 限制 |
|---|---:|---:|---|
| 首次編譯 | 5 | 0 | 兩條相同的乘法共用一個運算節點，各自接受驗算 |
| 原檔再跑，指定前一份可信紀錄 | 0 | 5 | 仍會核對輸入、執行環境與證據摘要 |
| 在 loss 的 assumptions 加入 `mass < 100` | 2 | 3 | loss 與 decline 重算，flux 的前提獨立 |
| 把 rate 的等價驗收參考改成 0，從頭執行 | 2 | 0 | rate 驗收失敗，三條下游 blocked，initial 仍可完成 |

這些結果來自[聚焦回歸測例](../tests/test_graph.py)。測例同時比較增量與從頭重算的判定和排程，並用一組合成值獨立重播運算。範例不提供個人化用藥或臨床有效性結論。

## 輸入、輸出與限制

- 僅接受可轉為 `nsforge.equation/v1` 的單目標任務，必須明列驗收條件。每行最多 64 KiB，一張圖最多一萬條公式、任務本文 32 MiB。圖的規劃需載入相依關係，獨立批次仍可串流。
- 凡在 `given` 中宣告的符號都形成相依關係。先檢查缺少來源、未用外部輸入、重複定義、循環、單位標籤不符及目標位於除數等情形。單位標籤精確比對，不自動換算或推斷檢體、量測時間與臨床定義。
- `--engine compare` 對未指定後端的任務使用所有已登錄標量引擎。失敗、未決或模型不一致都會阻擋下游。只在來源和前提都經覆核後使用結果。0 代表無待處理列，1 代表查閱 `--after 0` 的問題列，2 代表輸入、環境或檔案錯誤。
- `--reuse` 只讀取操作者明確指定、已審閱的本地圖檔。每筆鍵涵蓋原任務、選用引擎與直接上游的鍵及模型摘要，遞迴涵蓋整條依賴鏈。主程式碼摘要、受追蹤版本或引擎環境改變時保守重算。只沿用先前 accepted 的紀錄，`reused_from` 指向來源摘要。舊報告內的耗時屬原執行，本次統計僅計實際嘗試。不要從陌生來源載入 SQLite。內容雜湊無法驗證作者身分，資料庫也沒有完整環境的密碼學認證。
- 圖的修改與版本成本比較用途不同。`--against` 僅供相同工作檔及相同嘗試次數的成本比較。不要拿減少求解次數的重用案例替代大量相異公式的測量。

## 給下游工具的排程契約

`inspect --schedule` 輸出 `nsforge.schedule/v1`。steps 的零起算索引識別節點，每個運算只引用較早的節點。input 帶名稱與單位，int 帶整數，exp 帶一個索引，pow 帶底數索引及整數次方，四則帶左右索引。outputs 的 value 是結果索引，parents 為直接前驅，requires 比較兩個節點。**取用任何輸出前，必須遞迴檢查其 parents 和所有 requires**，先排除無效除數等未定義運算。失敗的輸出不會納入排程。

只有結構相同或交換加法、乘法兩個運算元的實數子式會共用步驟。same_expression_as 表示相同輸出單位與值節點，仍各有假設，不能據此交換兩份證據。例如 loss 要求正質量，flux 允許零。保留每份原模型與方程；此層不做一般代數等價判定、浮點誤差承諾、跨公式前提可滿足性證明或全圖 Lean 驗證。排程明列 unchecked。
