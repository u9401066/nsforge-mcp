# 推導器的維護策略

目標是讓新增後端的工作量集中在數學差異。核心負責契約、生命週期與證據，第三方套件的語法和版本變動留在各自轉接器。先用 `nsforge engines` 取得當前程式的命令、輸入辨識方式與選配環境線索。這個命令不下載套件或啟動外部求解器，檔案存在也不能保證可以求解。

## 新功能先判斷能重用哪一層

| 需求 | 維護範圍 | 驗收重點 |
|---|---|---|
| 新的單一未知數求解器 | 實作 [Worker](../src/nsforge/application/scalars.py)，在 WORKERS 增加一筆受信任的建構器 | 原始未解方程、轉換無損、保留分母、輸入與模型雜湊、缺件及超時 |
| 新的專項分析，例如量測設計 | 在 [ROUTES](../src/nsforge/application/routes.py) 登錄一筆 Route，沿用或實作求解函式 | 命令與辨識鍵唯一，定義完成條件、未決、版本與可重播判定 |
| 新的研究情境 | 優先新增輸入檔、對照和前提 | 只改一個條件時能否產生預期反例 |
| 已有套件的等效封裝 | [盤點底層引擎](cas-backends.md) 並記錄重疊 | 共用底層演算法的結果不能充當獨立驗證 |

### 標量介面

主程式從 DTS 建立 nsforge.equation/v1。Worker.request 接收這個物件。回覆欄位包含 backend、source、input_digest、derived_expression、steps 和 formal。formal 必須為 unchecked，附 nsforge.real/v1 模型及 model_sha256。主程式重新解析並核對，不允許外部求解器自授驗證。輸入只選固定識別碼。不得由任務提供執行檔、環境、匯入路徑或程式碼。

[實例](../src/nsforge/infrastructure/cortex.py) 將外部程序限制在明確的輸入輸出與執行時限。Worker 另提供 close、metrics、versions 和 prerequisites。所有套件、原生程序及鎖檔版本應能在紀錄中區辨。批次結束自動關閉已用程序，單題只存活一次呼叫。新增標量後端會擴大 compare 所要求的集合。發行前先重播舊案例並建立新基準，不能悄悄略過缺件。

### 專項介面

專項使用獨立的問題及回答語意。以固定 schema 或明確的頂層鍵選擇。CLI 與 batch 共用同一個函式，新增命令不另複製分支。graph 只處理標量。增加 MCP 工具仍需單獨評估傳輸需求、權限與工具契約。優先延用現存 CLI、Skill、task_run 和模型格式。

## 升級與退出

1. 先看新增能力、獨立性、授權、安裝成本和具體失敗案例。研究中的引擎先留在文件與可重播試題，避免把所有套件塞進預設安裝。
2. 主版本以 pyproject.toml 的 project.version 為準。執行 `python scripts/sync_version.py --write` 同步兩個 Python 套件、兩個外掛清單、三個引用檔、能力清單及 uv.lock。它不改寫歷史觀察，也不取代變更 MCP 工具時的清單產生器。只有同步目前版本欄位時可用離線鎖定。
3. 依實際變更選擇 `git hook run pre-commit -- --graph`、`--adapter-types`、`--cortex`、`--pk-ode` 或 `--batch`。不要啟動全量測試或 CI。比較時分開首筆、後續、重複及相異公式，結果變化優先於耗時。保留原始依賴鎖檔與可重播的歷史摘要。
4. 若上游停止維護或失去實際用途，移除登錄、執行碼與選配依賴，同步修改呼叫端、測例及文件。先前的研究紀錄保留其當時所用的引擎與版本。缺少指定後端時明確失敗。

[替身後端測例](../tests/test_scalars.py) 核對身分、輸入摘要、假設範圍、外部自授信任及資源釋放。[專項測例](../tests/test_routes.py) 核對單題與批次的結果。若為了接入同型求解器需要改嚴格驗算、MCP 來源紀錄和批次儲存，先釐清是否真的需要改共同契約。
