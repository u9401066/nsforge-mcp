# NSForge Agent Harness

## 開發與提交規則

- 早期開發直接改寫，移除被取代的 API、別名及舊版分支。同步更新呼叫端、測例、契約與文件。保留可稽核的歷史結果、來源與資料版本，禁止默默改寫凍結紀錄。
- 只執行本機 pre-commit。依暫存變更選必要的檔案或具名測例，限制輸出。不得執行全量測試、全庫檢查、基準、pre-push 測試或 GitHub Actions（含排程及手動觸發）。若其他文件、範例或工具預設值有衝突，以此規則為準。
- 初次設定執行 `git config core.hooksPath .githooks`。提交前先暫存，使用 `git hook run pre-commit` 或由 git commit 自動執行。報告選測範圍，不將局部通過宣稱為全庫驗證。
- 升級時比對穩定版與共用套件鎖檔，依專案獨立安裝。禁止跳過相依解析或強制覆寫不相容的版本。

Workspace instructions for autonomous agents (Copilot, Cline, Codex, OpenHands,
Hermes, …) working in the **Neurosymbolic Forge (NSForge)** repository.

## Goal

Help build and operate NSForge — an MCP server that turns *concepts* into
verifiable, traceable *entities* (symbols → derivations → algorithms). The AI
orchestrates; deterministic tools reify. See
`docs/reification-ladder-direction.md` for the north star.

## North Star

> Every symbol / equation / value / line of code in a final result must have a
> tool call as its "birth certificate" (provenance). The AI must not hand-derive
> any of them.

Success = the amount the AI computes by hand approaches zero.

## Working Style

- Use Traditional Chinese unless the user asks otherwise.
- Prefer exact file paths, command output summaries, and verification results.
- Offload mechanical/deterministic steps (symbolic calculation, simplification,
  code generation) to tools — do not hand-derive formulas.
- When changing behavior, add a focused regression test under `tests/`.

## Repo Layout (DDD)

- `src/nsforge/domain/`: pure domain models/value objects (no I/O)
- `src/nsforge/application/`: use-cases / orchestration
- `src/nsforge/infrastructure/`: adapters (sympy engine, formula sources, file I/O)
- `src/nsforge_mcp/`: MCP tool layer + server wiring (`server.py`, `tools/`)
- `docs/agent/capabilities.json`: machine-readable tool manifest (self-describing)

## Guardrails

- Keep `src/nsforge/domain` free of I/O and infrastructure imports.
- Keep strict typing and use focused staged checks.
- Prefer `uv run ...` so tools use the project venv.
- Avoid destructive git ops (`reset --hard`, `clean -fdx`) unless asked.
- Never commit secrets or generated outputs (`dist/`, `.venv/`, `data/`).
- After adding/removing an `@mcp.tool`, regenerate the manifest:
  `python scripts/gen_capabilities.py`.
- MCP runtime baseline: exact SDK 2.3.0 pin, protocol `2026-07-28`, `MCPServer`, 91 catalog
  tools. Fixed startup profiles are legacy 82 (default), workflow 17,
  scientific 35, interactive 35, and full 91. Change schemas and callers together through `ToolSpec`.
- Compact profiles reject unknown inputs and enforce declared enum/range
  constraints. Strict task runs persist tenant-scoped immutable run, event,
  evidence, and artifact records in SQLite and expose them through
  `nsforge://runs/{run_id}`, `nsforge://runs/{run_id}/events`,
  `nsforge://sessions/{session_id}`, and `nsforge://artifacts/{sha256}` resources.

## Related Files

- `docs/reification-ladder-direction.md` — architecture direction
- `scripts/check.py` — historical verification harness, outside the commit workflow
- `scripts/gen_capabilities.py` — capability manifest generator
- `.github/copilot-instructions.md` — Copilot rules
- `memory-bank/activeContext.md` — current focus

## 專案分工與開發準則

先讀[分工與相依原則](docs/responsibilities.md)。

- 新增推導先指明輸入、前提、輸出與反例。計算放在核心或相應的後端，CLI、Skill 與 MCP 共用同一結果語義。
- 保留未知、矛盾與不可識別的差異。既有量表、病例歸因、長時間耦合模擬和 Lean 清冊由各自專案維護。
- 選配後端要測試有安裝和缺少套件兩種路徑。更新鎖檔時核對 SDK、協定與工具雜湊，僅跑提交前受影響的選測。
- 提議新證明前，先用 [proof-search](docs/agent-plugin.md#search-for-prior-proofs) 查清冊名稱與上游結論。記錄來源版本、型別、假設、映射及剩餘缺口。優先引用可重用的定理。查無結果、來源缺漏或映射未決時，保留未驗證狀態，不自動展開證明。

- 外掛回饋以去識別查詢、固定來源、實際漏查或誤判、預期下一步及最小回歸案例保存。查重優先使用外掛內建的離線搜尋，並檢查不同領域縮寫衝突。

## 批次推導與長期追蹤

- 依[轉接器維護策略](docs/adapter-maintenance.md)選擇標量 Worker 或專項 Route，優先重用現有契約與輸入檔。新增引擎先列獨特能力、可重現失敗與退出方法。僅調整開發版本時，改 pyproject.toml 再執行 `python scripts/sync_version.py --write`。
- 明確屬於同一符號空間的相連公式使用 [graph](docs/formula-graph.md)。只在明示的可信快照中重用驗收通過的未變更結果。保留前提與各自來源。

- 有已審閱的公式檔時，優先使用 [batch](docs/batch-and-pk.md)，先讀摘要和問題列，按需查單筆證據。僅當需要驗證或先前紀錄不適用時重算。明示 recorded 與 compute，禁止以歷史結果冒充本次實算。
- 更換求解器或鎖檔時，用 pre-commit 重播受影響的固定案例。分開記錄相異公式與重複列、模型判定、封裝版本、啟動與後續成本。保存經覆核的公開合成摘要，保留舊版紀錄。拒絕率、未決與假設差異先於速度排名。不得用位元組數宣稱實際 token 用量。

## 引用與來源

- 名稱、作者、授權或套件版本改動時同步 CITATION.cff、CITATION.bib 和 CITING.md。引用時記錄實際使用的完整 Git SHA。DOI、ORCID 只填已確認的識別碼。
- 新增研究結果要分別記錄軟體、文獻或資料、數學前提與驗證範圍。保留第三方授權，不公開病例、受限資料或私人相依清單。

## Application boundary

Keep domain-specific research inputs, model regressions and study protocols in the consuming project. Preserve immutable historical references. For a solver defect, reduce the problem to a portable fixture and add that regression here. Do not append a study log to the agent skill or require a checkout of a consumer.

## 人類審閱與圖解規範

所有層級、所有語言的 README 與重點文件都要有至少兩張不同的 Mermaid 圖。第一張解釋元件及資料邊界，第二張呈現操作順序、失敗或停止條件。圖前寫清楚要回答的問題，優先使用讀者在介面上找得到的名稱。維護架構、流程、介面或研究狀態時，同一提交更新相關圖與說明。規劃、合成示範與已驗收結果要分清楚。

**推導覆核要核對的內容**

```mermaid
flowchart LR
    A["原始方程與定義域"] --> B["候選式及驗算"]
    B --> C["可支持的主張"]
    B --> D["仍待核對的限制"]
```

**文件更新順序**

```mermaid
flowchart LR
    A["核對本版行為"] --> B["更新元件與流程圖"]
    B --> C["有示範時擷取實際畫面"]
    C --> D["檢視渲染與遮蔽敏感內容"]
    D --> E["暫存後執行本機選測"]
```

- 重點文件涵蓋架構、主要入口、整合、操作與驗證指南。新增或移動時更新 [.githooks/visual-docs.tsv](.githooks/visual-docs.tsv)。每列第一欄為文件，後續各欄為該頁要顯示的 PNG 截圖，欄位以 Tab 分隔，清單路徑一律從庫根目錄起算。產生式文件須同步維護產生器與來源。
- 程式 Demo 以 `<!-- demo -->` 標記，附本機介面或終端實際輸出、可重現的輸入或命令、讀圖重點與限制。用有替代文字的 Markdown 相對路徑嵌入對應 PNG，不能用概念圖或捏造的回應冒充。符號驗算與 Lean 狀態分開標示。禁止病人身分、機密、憑證、隱藏評測資料或未授權內容。
- [.githooks/visual-docs](.githooks/visual-docs) 只讀暫存版本與受影響的文件，檢查不同圖塊、已登錄圖片的引用與檔頭。提交前另在支援 Mermaid 的預覽中確認箭頭、標籤和內容，審閱者確認畫面與步驟吻合。
