# 0.6 開發版 · 公式依賴圖與增量推導

同一個研究裡，一條公式的結果常是另一條的輸入。`graph` 從宣告建立依賴圖，依序推導，保留各式的前提與驗算結果，再輸出能共用的算術步驟。彼此獨立的任務繼續使用 [batch](batch-and-pk.md)，避免把不同研究裡同名的變數連起來。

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

## W1 組織細胞與間質的水分交換

[雙水池範例](../examples/graph/tissue-water.jsonl) 把水交換拆成兩個可獨立重播的問題。先取外部交換後的狀態。細胞內與間質各有正水量 `vi, ve`（mL）和正的有效滲透粒子量 `ni, ne`（mOsm）。這個子步只移動水，兩側粒子量固定。時間常數是模型輸入，沒有使用臨床估計值。

| JSONL 行 | 前提 | 推導結果 | 驗算參考與限制 |
|---|---|---|---|
| 2 | 步長 dt ≥ 0，時間常數 tau > 0，兩者以秒計 | alpha = dt / (dt + tau) | 假設向平衡水量作一階隱式鬆弛，以無因次比 dt / tau 表示剩餘比例，並檢查 dt = 0 |
| 3 | 四個池參數均正，0 ≤ alpha ≤ 1 | shift = alpha × (ni × ve − ne × vi) / (ni + ne) | 以兩側等濃度時細胞分得的總水量比例 ni / (ni + ne) 計算目標差額，另檢查 alpha = 0 |

正的 shift（mL）表示流入細胞，細胞加、間質減同一筆。alpha = 1 只適用於第二式獨立指定的理想平衡。若兩池起始水量相同但間質粒子較多，流向反轉，將負值截為零會破壞鬆弛模型。tau = 0 違反前提，即使某些步長下算式仍有值也要拒絕。

```sh
f=examples/graph/tissue-water.jsonl
uv run --locked nsforge graph --store water.sqlite3 < "$f"
uv run --locked nsforge inspect --store water.sqlite3 --schedule
sed -n '2p' "$f" | uv run --locked nsforge derive
sed -n '3p' "$f" | uv run --locked nsforge derive
```

單題重播以 `derive` 的 `input_digest` 為準，圖內帶引擎設定的 `effective_input_sha256` 另有用途。交接時另記實際版本的完整 Git SHA。

| 輸出與 Lean 參數順序 | input_digest | formal.model_sha256 |
|---|---|---|
| alpha (dt, tau) | `2119166e67d675d702837b82d0861c8c8585b0dfc7998e7f0844548dea385d92` | `f2210599fb44ad813b2ace359dfb0fb97d6061fbac714059ec5ef7d7c1a9825e` |
| shift (alpha, ne, ni, ve, vi) | `15b8bb1b352c396b4d8293717455d10f58776be6a0a8452abff2013a050b1f5a` | `38dc03734da555bbd91aa7a5f95e18b24469d15122c0a089a2d62bda3a73c8e2` |

[回歸測例](../tests/test_tissue_water.py) 用精確有理數重播正向、反向、等張及零步長。兩種驗算參考都來自同一模型。工具保留各式的 Lean 定義供下游核對，標為 unchecked。跨步前提、浮點誤差、時間常數與粒子量的選取及臨床效度仍須分別審查。

## 等體積、固定水量的 Gibbs–Donnan 平衡

[四式範例](../examples/graph/donnan.jsonl)假設理想稀溶液、兩側各 v L，只允許單價陽、陰離子通過。所有濃度均為 mmol/L。內側不可透負電荷的當量大小為 Xv，其中 `fixed = X ≥ 0`。兩庫可透陰離子合計 Tv，其中 `salt = T > 0`。若另有陽離子總量，先核對它等於 (T+X)v，並確認 v > 0。圖只接收 T、X，無法自行檢查第三筆庫存。

```sh
uv run --locked nsforge graph --store donnan.sqlite3 < examples/graph/donnan.jsonl
uv run --locked nsforge inspect --store donnan.sqlite3 --schedule
```

兩側各自電中性。外側每種離子濃度皆為 y，內側陰、陽離子分別為 a、c。等濃度積條件是 ac = y²。令 D = 2T+X，四列按序給出下列結果。

| 輸出 | 推導依據 | 等價式 |
|---|---|---|
| `outside` | (T−y)(T−y+X) = y²，消去平方項後 D > 0 保證唯一解 | y = T(T+X)/D |
| `coion` | ac = y² 兩邊同加 ay，得 a(T+X) = Ty | a = T²/D |
| `counterion` | 內側電中性 c = a+X | c = (T+X)²/D |
| `excess` | (a+c)²−(2y)² = (c−a)²，兩個總濃度相加為 D | a+c−2y = X²/D |

以 T=120、X=60 重播，外側各 72，內側陰離子 48、陽離子 108，兩邊乘積均為 5184。可透粒子濃度內側多 12 mmol/L。X=0 時兩側相等。[分數測例](../tests/test_donnan.py)用原乘積式二分夾根，並驗收兩種庫存與無效輸入。排程避開大 X 時的 T−y 與小 X 時的 a+c−2y 相減消去，未保證浮點溢位或下溢安全。不可由固定電荷當量直接推算不可透粒子數，也不能據此推論水流或膠體滲透壓。
