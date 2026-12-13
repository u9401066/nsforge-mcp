# Changelog

所有重要變更都會記錄在此檔案中。

格式基於 [Keep a Changelog](https://keepachangelog.com/zh-TW/1.0.0/)，
專案遵循 [語義化版本](https://semver.org/lang/zh-TW/)。

## [Unreleased]

- 0.6.0 開發版加入 [graph 與增量推導](docs/formula-graph.md)，保留獨立驗收與前提。公開 [engines、後端契約與版本同步](docs/adapter-maintenance.md)。CLI 與批次共用專項登錄，標量求解器共用嚴格驗算與 MCP 來源追蹤。

- 0.5.0 開發版加入 [batch、inspect 與雙室 PK](docs/batch-and-pk.md)，以 SQLite 保存逐題結果、比較同一份工作檔的判定與成本。Skill 按任務載入說明。Cortex 可共用程序，Julia 的 StructuralIdentifiability.jl 可選現算或查閱明示的歷史紀錄。
- 新增 `nsforge groups`（Pint 無因次群）與 `nsforge infer`（可選 Z3 線性實數推論、反例與矛盾前提），共用 Agent Skill。

- 新增 NSForge Agent Skill、Codex 和 Claude Code 外掛描述檔，並提供本機 JSON CLI。
  `derive` 使用嚴格驗證流程，`clearance` 檢查一室線性模型內的清除率方向。
- 更新鎖檔與 MCP SDK 2.3.0，補列 NumPy、OpenTelemetry API 與測試用 Starlette。
  CI 依鎖檔安裝，以 `uv audit` 取代未使用且限制 filelock 版本的 Safety。
- 相容 Python 3.13 的 docstring 縮排變更，保留既有 MCP 契約。
  Python 字串列舉改用 StrEnum，直接 str() 取得值。

## [0.4.0] - 2026-08-31

### Added

- 🧰 **固定 tool profiles 與中央 `ToolSpec` registry** — 保留 91 個 catalog
  能力與 `legacy=82`（預設），新增 `workflow=17`、`scientific=35`、
  `interactive=35`、`full=91`。Profile 於 server construction 凍結；未知
  profile fail closed。Compact surfaces 使用精簡 descriptions、拒絕 unknown
  fields，並套用明確 enum／numeric constraints；`symbolic_equal` 保留為
  `verify_equality` 的 deprecated alias。
- 🧬 **Strict provenance kernel** — 新增 immutable `Run`、ordered `PhaseEvent`、
  `ProvenanceNode`、`VerificationEvidence` 與 content-addressed `Artifact`。
  Canonical SHA-256 將 inputs、outputs、parents、evidence 與 artifacts 綁定；caller
  assertion 可被記錄但永遠不是 trusted evidence。
- 🗃️ **Tenant-scoped SQLite revision store** — application `RunStore` / Unit of Work
  port 與 infrastructure SQLite adapter 以 WAL、foreign keys、optimistic revision 將
  run／events／provenance／evidence／artifact metadata 與 bytes 在同一 transaction
  commit／terminal revision 不可就地改寫。
- 🔗 **Immutable MCP resources 與 `ResourceLink`** — 新增
  `nsforge://runs/{run_id}`、`nsforge://runs/{run_id}/events` 與
  `nsforge://artifacts/{sha256}` templates，另以 `nsforge://sessions/{session_id}`
  提供 detached workflow session snapshot。`task_run` / `task_explore` 的既有
  structured payload 外附 run／artifact links，並發 resource-updated notifications。
- 📊 **單一 phase event stream 與 OTel correlation** — 真實 phase events 同時驅動
  provenance、SQLite persistence、MCP progress 與 OpenTelemetry events；span 連結
  tool／session／run correlation id，不記錄完整 expression、code 或 artifact bytes。
- 🧪 **14-gate release harness** — 新增 `security`（Bandit high-severity）與
  `package`（sdist／wheel inventory、隔離安裝與 installed MCP smoke）；完整清單為
  lint、format、type、security、import、manifest、mcp、test、bench、generic、
  provenance、package、harness、diff。

### Changed

- 📌 **Exact stable dependency 與 manifest v4** — release dependency 改為 `mcp==2.1.1`，
  並由 package／contract smoke 驗證實際安裝版；capability manifest schema v4 新增
  tool profiles、strict validation constraints 與 immutable resource contract。
- 🛠️ **Resource-first compact surface** — health、manifest、run、event、artifact 與
  saved derivation 的讀取由 resources 承擔；tools 保留單一決定性動作，不併成
  難以溯源的 mega-tool。Legacy/full 工具名稱與回應 payload 維持相容。
- ✅ **分離 execution 與 verification status** — task payload 加入 `execution_status`、
  `verification_status`、`run_id`、`correlation_id`、revision 與 resource metadata。
  Strict artifact codegen 必須同時通過 trusted evidence、subject digest、tenant、
  revision／policy 與 provenance DAG 檢查。
- 📦 **相容狀態與 trusted state 分層** — 既有 process-global sessions、JSON
  與 YAML repository 繼續作為 legacy adapter；strict workflow 以 SQLite run store 為權威。

### Fixed

- 🔒 **No-eval expression parser** — 所有 caller expression 改走 allowlisted token
  transformation + AST constructor，不再以 SymPy `parse_expr`／`sympify` 執行輸入所產生
  的 Python。拒絕 import、attribute、lambda、comprehension、dynamic callable，
  並保留長度、深度、power tower 與 AST-node budgets；另拒絕 eager literal exponent
  大於 10000，及組合／gamma-family special functions 的大整數參數；`polygamma`
  另採 128 的較嚴格上限，避免合法語法同步耗盡 worker。
- 🛡️ **Path containment** — repository category、artifact name 與 music output path
  均經正規化／root containment，拒絕 traversal、absolute escape 與 symlink escape；
  music artifact root 在工具註冊時凍結，後續 environment drift 不會重導輸出。
- ⛔ **驗證失敗不再產碼** — failed acceptance 即使舊 provenance ledger 完整，
  也不會在 strict workflow 留下 generated code 或 artifact。

### Known limitations

- `NSFORGE_TENANT_ID` 是 server scope，不是身分驗證；沒有可信 IdP／principal
  resolver 時，一個 instance 仍是單 tenant trust boundary。SQLite、legacy state 與
  artifact bytes 皆無 cross-replica sharing。
- 取消 `asyncio.to_thread` await 不會中止 worker；NSForge 不會誤發 Finished，
  hard timeout 仍使用可終止 process。
- MCP Python SDK 2.1.1 尚未實作 Tasks extension；`task_run` 不是 MCP Tasks。

## [0.3.0] - 2026-08-31

### Added

- 🧭 **MCP 2 discovery primitives** — 新增 `nsforge://manifest`、`nsforge://health`、`nsforge://north-star` resources、`nsforge://derivations/{result_id}` 已存推導 resource template，以及 `forge_verified_derivation` prompt；穩定 list/discovery 回應帶五分鐘 public cache hints。
- 🧪 **第 12 個 `mcp` gate** — official in-memory client 同時驗證預設 82／完整 91 工具、v0.2.4 schema 與 payload hash、全工具 metadata、structured output、application-error `isError`、resources、prompt、cache hints 與 legacy-client mode；release harness 共 12 gates。
- 🛡️ **MCP 2 統一結果 envelope（跨全部工具）** — `EnvelopeMCP` 在 `register_all_tools` 邊界替每個工具明確設定 `structured_output=True`；SDK 1.25 已有的 `structuredContent`＋text dual channel 及其 body／hash 完整保留。本次另替既有錯誤 JSON 加上 protocol `isError=true` semantic signal；未處理例外仍統一為 `{success: false, error: {type, message, tool}}`，`functools.wraps` 保留簽章與既有 schema。
- 🏭 **生產級強化（tool 收斂＋wheel 打包＋可觀測性）** — (1) **精簡預設面**：`music`（9 工具）改 opt-in（`NSFORGE_ENABLE_MUSIC=1`），預設 91→82（少工具＝更好的工具選擇）；`nsforge_mcp/config.py` 單一真相、manifest 加 `optional_modules`／`default_tool_count`、`nsforge_health` 報告 active vs catalog。(2) **manifest 打包進 wheel**（hatch force-include），`uvx` 安裝也能自描述。(3) **stderr 啟動日誌**（`NSFORGE_LOG_LEVEL`）＋伺服器 `website_url`／版本 metadata。harness 亦守衛 `nsforge_mcp.__version__`（第三份版本）與 optional metadata。
- 🧩 **Agent harness 完整化（自描述＋自守衛）** — agents 賴以工作的基座現在自描述且自守衛：manifest **v3**（`docs/agent/capabilities.json` 自描述 version／north-star／modules／12 個 live gates／MCP contract／commands）；runtime 自省 MCP tools `nsforge_health`＋`nsforge_manifest`；`harness` gate 另守衛版本單一真相、manifest／gate 對齊、工具 metadata 品質與 AGENTS.md 漂移。
- 🌳 **explore mode（roadmap 階段 6）** — `task_explore`（`application/explorer.py`）：把 DTS 的 `alternatives` 當分支，對 base＋每個 alternative 各跑完整 L3 迴圈，回傳**所有**驗證候選（依 verified>通過神諭數>簡潔排序，各帶 acceptance＋provenance）。把「推導一個答案」變成「探索驗證過的答案空間」。
- 🧱 **infra 純程式碼收尾：DI 組合根 + process-pool timeout** — `nsforge_mcp/composition.py`：組合根（frozen `Services`：engine/verifier/session_manager/repository）+ `get_services()`（雙重檢查鎖），object graph「建一次、注入」的單一組裝點；`task.py`／`derivation.py` 全改走它（消除每次 `new` engine/verifier、自有 `_manager` 全域與 7 處重複 `Path("formulas")`）。`nsforge/infrastructure/timeout.py` `run_with_timeout`（spawn 子行程硬牆鐘逾時、超時即 terminate→`ComputationTimeout`）；`task_run`/`task_explore` 加 opt-in `timeout_s`，可真殺失控推導。
- 🧬 **provenance ledger 強制（roadmap 階段 5）** — 每個推導帶「出生證明」帳本（`domain/provenance.py`：base 公式＝input、每步＝工具、最終＝engine）；`task_run` 的 codegen **只在 provenance 完整時才產碼**（拒無溯源產物），並由 `provenance` gate（`scripts/provenance.py`）驗證每個 benchmark 推導都可溯源。把北極星從約定升級成架構。
- 🔁 **自我修正環（roadmap 階段 4）** — `task_run` 的 `run()` 成 critic-retry 迴圈：base 推導未通過 acceptance 時，依 DTS 新增的 `alternatives`（候選修正）逐一重試、重跑神諭，取第一個通過者；全程記於 `TaskRunResult.attempts`。閉環「探索→驗證→修正→再驗證」。
- 🪜 **接完推導階梯（roadmap A）** — `task_run` 現在跑完 concept → symbol → derivation → **verify** → **code**：新增 `solve_for`（`engine.solve` 隔離未知數，如 `d=v*t`→`t=d/v`）、**ALGORITHM 產碼**（純 `domain/codegen.py` 把已驗證推導組成 Python 函數，回傳 `generated_code`）、**acceptance 神諭執行**（equivalence/boundary/limit 走引擎、dimensional 走 domain Verifier；回傳每項結果與單一 `verified` 信任旗標）；DTS 的 `assumptions`（如 `k>0`）接入符號上下文使極限正確。新增 `engine.limit`。
- 🧭 **檢索增強推薦器（roadmap C）** — `derivation_suggest_next(goal, current_expression, candidates)`（`domain/suggester.py` 純排序 + `tools/suggest.py`）：依「候選是否定義現況符號＋目標詞重疊」排序開放來源候選（retrieve-then-rank，學自 ReProver）。
- 🧪 **通用性 gate（`generic`）** — `scripts/genericity.py`：程序化隨機生成「從未手寫」的公式組合，過 L3 編排器後與**獨立** SymPy `.subs()` 參考答案交叉比對（40/40）。結構性證明 NSForge 是通用推導演算法、非手建公式庫。（roadmap 階段 2 延伸）
- 🧪 **推導評測 gate（`bench`）** — `benchmarks/*.json`（5 個已知推導：PK／力學／電路）+ `scripts/bench.py`：用引擎 `equals` 符號比對推導結果與期望（順序無關），把「程式碼綠」升級成「推導正確」。（roadmap 階段 2）

### Changed

- 🚀 **MCP stable 2.x 升級** — 專案升至 0.3.0、`mcp>=2.1.1,<3` 與 protocol revision `2026-07-28`，server 由 `FastMCP` 遷移至 `MCPServer`。91 個 catalog tools（預設 82、music 9 opt-in）的名稱、輸入／輸出 schema 及既有回應 payload 保持相容；每個工具新增 title、icon、標準 annotations 與 namespaced `org.nsforge/*` `_meta`。`task_run`／`task_explore` 透過 MCP `Context` 回報實際進度。
- 🌐 **安全的 transport 選擇** — stdio 仍為預設；新增明確 opt-in 的 loopback Streamable HTTP（host／port／path／JSON response／stateless 可由環境設定）。所有 HTTP bind 都以 MCP 2.1 `TransportSecuritySettings` 驗證 Host／Origin；非 loopback 綁定需 `NSFORGE_MCP_ALLOW_REMOTE=1`、明確 Host allowlist 與外部 authentication／authorization／TLS。Process state 是單一 trust boundary，多 client 須明確傳 `session_id` 並每 tenant 使用獨立 instance；JSON-response mode 不串流 request-scoped progress。
- 🔒 **並行狀態與持久化強化** — 因應 MCP 2 worker-thread 執行模型，`SessionManager`、每個 `DerivationSession` 與 `DerivationRepository` 加入 re-entrant locking；session mutation／複合操作序列化、compound read 與 completion 使用 detached point-in-time snapshot，YAML 以同目錄暫存檔及 atomic replace 寫入，避免競態與半寫檔案。
- 📖 **README 大改版（雙語 + 視覺化）** — 以自含式 SVG（hero、實體化階梯）＋ Mermaid 流程圖（生態系、SymPy-first 工作流、explore、步進控制）取代 ASCII art；完整工具表移至 `docs/tools-reference.md`（91 tools、11 modules；82 default）的單一真相，並補上 MCP 2.1 contract、resources／prompt 與安全 transport 範例；中英文對照同步。
- ♻️ **維度分析下沉 domain（roadmap B）** — SI 維度邏輯集中到 `infrastructure/dimensional.py`（單一真相，化約成基本維度使 `N/kg`==`m/s**2`），`domain` 的 `BasicVerifier.check_dimensions` 真正實作（消除 "not yet implemented" stub），MCP `check_dimensions` 工具委派同一 helper（DRY）。

## [0.2.4] - 2026-01-21

### Fixed

- 🛠️ **類型安全性修正** - 修復 41 個 MyPy 類型錯誤
  - `simplify.py`: 修正 int/bool 類型混淆 (lines 168-184, 252-258)
  - `sympy_engine.py`: 為 equals() 方法添加顯式 bool() 轉換 (line 213)
  - `derivation.py`: 使用 Union type `str | float` 處理 param_value (line 1904)
  - `wikidata_formulas.py`: 完整類型標註 (lines 285-324)
  - `biomodels.py`: 新增內部函數與上下文管理器類型標註 (lines 305-443)
  - `adapters/__init__.py`: 使用 TYPE_CHECKING 模式避免循環導入 (lines 1-46)
  - `formula.py`: 重新命名變數避免類型衝突

- 🎨 **程式碼品質提升**
  - Ruff 自動修正 17 issues (f-strings, 未使用 imports)
  - 格式化 8 個檔案以保持一致性
  - 新增安全豁免標記 (biomodels.py line 253: trusted XML source)

- 🔒 **安全性**
  - Bandit 掃描通過 (0 critical/high issues)
  - 3 個 Low severity issues 均為可接受模式 (intentional try-except-pass, trusted XML)

### Changed

- 📚 **ARCHITECTURE.md 完整重寫**
  - 新增完整 DDD 架構文檔 (~150 lines)
  - 76 個工具詳細分類
  - 資料流程圖與目錄結構說明

- 📦 **版本同步**
  - `pyproject.toml` version 更新至 "0.2.4"
  - `src/nsforge/__init__.py` __version__ 更新至 "0.2.4"
  - `src/nsforge_mcp/__init__.py` __version__ 更新至 "0.2.4"

### Technical Details

- **MyPy 驗證**: 標準模式 0 errors in 28 files ✅
- **測試狀態**: 31/31 passed in 5.79s ✅
- **覆蓋率**: Domain layer 100%, 整體 29% ✅
- **Ruff 狀態**: 1 minor E402 in test file (acceptable) ✅

---

## [Unreleased - Future]

### Added

- � **推導評測 gate（泛公式探討階段 2）**：`benchmarks/*.json`（4 個已知推導）+ `scripts/bench.py` 用符號相等比對推導結果與期望，已納入 `scripts/check.py` 成為 `bench` gate（harness 7→8 gate，把「程式碼綠」升級成「推導正確率」）
- �🔗 **L3 編排器接通運算核心（泛公式探討階段 1）**：`task_run` 的 derivation 階段從 `PLANNED` → 實際透過 `SymbolicEngine` 組合 base_formulas（代入鏈），回傳 `derived_expression`；`Modification` 新增 `target` 欄位支援自動代入。範例：溫度校正得 `C = C0*exp(-A*t*exp(-Ea/(R*T)))`
- 🤖 **Agent 自駕基座（self-driving substrate）**
  - `scripts/check.py`：單一 ground-truth 驗證 harness（lint/format/type/import/manifest/test/diff），支援 `--json` 供 agent 解析
  - `scripts/gen_capabilities.py` + `docs/agent/capabilities.json`：從 `@mcp.tool` AST 自動產生的工具能力清單
  - `.github/workflows/ci.yml`：CI 驗證流程
  - `docs/reification-ladder-direction.md`：實體化階梯方向文件
- 🆕 **L2 宣告式推導任務規格 + L3 編排器**（2 個新 MCP 工具 `task_plan` / `task_run`）
  - `src/nsforge/domain/task_spec.py`（`DerivationTaskSpec`）、`src/nsforge/application/task_orchestrator.py`
  - 把大型推導任務實體化為帶 provenance 的工具調用計畫（symbol → derivation → algorithm）
  - 範例：`tasks/examples/temperature_corrected_elimination.json`

### Fixed

- 🔧 修復 41 個 mypy strict 型別錯誤（adapters、formula/simplify/derivation tools、sympy_engine）
  - 含 `formula.py` 過濾 `FormulaInfo | None` 的真實 bug
- 🔧 修復符號解析：`C0`/`V1`/`k10` 等數字後綴符號會被 implicit-multiplication 拆成乘積（`C0`→`C*0`）；L3 編排器改為先用 `MathContext` 宣告所有符號再解析

### Changed

- 🧹 agent harness 去除 asset-aware-mcp 污染：`AGENTS.md`、`.clinerules/*` 改為 NSForge 專屬，驗證統一走 `scripts/check.py`
- 📈 工具總數 76 → 87（含 9 個 music 工具；生態系 108 → 119）
- 📌 依賴上限：`mcp>=1.0.0` → `mcp>=1.25,<2`（MCP SDK v2.0 即將發布且為破壞性重寫：`FastMCP`→`MCPServer`，先釘 `<2` 避免 `uv sync` 自動拉到 v2 而爆掉）；`sympy>=1.13` → `sympy>=1.14`（對齊已測試、最新穩定版）

### Added

- 🧬 **生理學 Vd 體組成調整模型** (2026-01-16)
  - **完整 PBPK 推導**：Poulin-Theil 組織分布模型
  - **驗證分析**：9 種藥物測試，發現 logP-only Kp 預測的根本限制
  - **公式重新定位**：從「通用 Vd 預測」→「體組成調整公式」
  - **適用範圍定義**：logP > 2、中性分子、被動擴散
  - **文檔**：`formulas/derivations/pharmacokinetics/physiological_vd_body_composition.md`
  - **Python 實作**：`examples/physiological_vd_model.py` (PhysiologicalVdModel 類別)

- 🆕 **Phase 2 - 積分變換工具** (4 個新 MCP 工具)
  - **P2 Laplace 變換** (2 個，🔥🔥 高優先度)：
    - `laplace_transform_expression` - Laplace 變換 exp(-k*t) → 1/(s+k)
    - `inverse_laplace_transform_expression` - 反 Laplace 變換（ODE 代數解 → 時域解）
  - **P2 Fourier 變換** (2 個，🔥 優先度)：
    - `fourier_transform_expression` - Fourier 變換（頻域分析）
    - `inverse_fourier_transform_expression` - 反 Fourier 變換（頻域 → 時域）
- 🧪 **Phase 2 測試套件**：`tests/test_phase2_tools.py` - 所有 4 個工具通過測試
- 📊 **涵蓋率提升**：SymPy 涵蓋率從 90% 提升至 92%
- 🔬 **藥動學應用增強**：
  - 與 `apart_expression` 搭配，完整 Laplace 變換工作流
  - 多隔室模型完整求解（s-domain → time-domain）
  - 轉移函數分析（穩定性、響應）
- 🆕 **Phase 1 - 進階代數簡化工具** (10 個新 MCP 工具)
  - **P0 基礎代數** (7 個)：
    - `expand_expression` - 展開表達式 (x+1)² → x²+2x+1
    - `factor_expression` - 因式分解 x²-1 → (x-1)(x+1)
    - `collect_expression` - 收集同類項
    - `trigsimp_expression` - 三角函數化簡 sin²+cos² → 1
    - `powsimp_expression` - 冪次化簡 x²·x³ → x⁵
    - `radsimp_expression` - 根式化簡 1/(√3+√2) → -√2+√3
    - `combsimp_expression` - 組合函數化簡 n!/(n-2)! → n(n-1)
  - **P1 有理函數處理** (3 個)：
    - `apart_expression` - 部分分式分解（關鍵：反 Laplace 變換準備）
    - `cancel_expression` - 約分有理式
    - `together_expression` - 合併分式

### Changed

- 🔧 **工具註冊系統**
  - 擴展 `simplify.py` 模組至 1150+ 行（Phase 1 + Phase 2）
  - Phase 2 工具整合至同一註冊函數

### Technical Details

- **Phase 2 設計原則**：
  - Laplace 變換：ODE → 代數方程（s-domain）
  - 反 Laplace：與 apart_expression 完美搭配
  - Fourier 變換：週期性給藥分析、頻譜分析
- **變數處理**：正確的符號替換（t→s、x→k）
- **收斂條件**：Laplace 變換返回收斂平面資訊
- **Phase 1 設計原則**：精確控制（expand vs simplify 的確定性差異）
- **Python 兼容**：加入 `from __future__ import annotations` 支援 Python 3.9

---

## [0.2.2] - 2026-01-03

### Added
- 🎛️ **步驟控制系統** - 5 個新 MCP 工具，完整 CRUD 控制推導步驟
  - `derivation_get_step` - 查讀任一步驟詳情（表達式、註記、假設）
  - `derivation_update_step` - 更新步驟元資料（註記、假設、限制）
  - `derivation_delete_step` - 刪除最後一步（安全限制）
  - `derivation_rollback` - ⚡ 回滾到任一步驟，刪除後續步驟
  - `derivation_insert_note` - 在任一位置插入說明性註記
- 📖 **README 大幅更新**
  - 新增「步驟控制功能」專區，含 ASCII 流程圖
  - 核心能力從 3 個增加到 4 個（新增 CONTROL）
  - 工具數量更新：31 → 36（推導引擎 21 → 26）
- 🧪 **完整測試覆蓋**
  - `tests/test_step_crud.py` - 步驟 CRUD 單元測試
  - `tests/demo_crud.py` - 互動式 CRUD 示範

### Changed
- 🧠 **Skills 文件更新**
  - `nsforge-derivation-workflow/SKILL.md` 新增步驟 CRUD 工具表格
  - `docs/nsforge-skills-guide.md` 工具數量 41 → 46
- 🔧 **程式碼品質**
  - Ruff 檢查通過（65 個問題已修復）
  - 新增 `# noqa: ARG002` 標記保留參數

### Technical Details
- **新增方法**：`DerivationSession` 類別新增 5 個方法（~150 行）
- **安全設計**：表達式不可直接編輯，需透過 rollback 重新推導
- **自動重編號**：插入/刪除步驟後自動調整步驟編號
- **持久化整合**：所有 CRUD 操作自動觸發 session 儲存

---

## [Unreleased]
- 新增 `nsforge groups`（Pint 無因次群）與 `nsforge infer`（可選 Z3 線性實數推論、反例與矛盾前提），共用 Agent Skill。

- 新增 NSForge Agent Skill、Codex 和 Claude Code 外掛描述檔，並提供本機 JSON CLI。
  `derive` 使用嚴格驗證流程，`clearance` 檢查一室線性模型內的清除率方向。
- 更新鎖檔與 MCP SDK 2.3.0，補列 NumPy、OpenTelemetry API 與測試用 Starlette。
  CI 依鎖檔安裝，以 `uv audit` 取代未使用且限制 filelock 版本的 Safety。
- 相容 Python 3.13 的 docstring 縮排變更，保留既有 MCP 契約。
  Python 字串列舉改用 StrEnum，直接 str() 取得值。

### Added
- 🎯 **NSForge Skills 系統** - 5 個專業推導工作流程
  - `nsforge-derivation-workflow` - 完整推導工作流（會話→載入→推導→驗證→存檔）
  - `nsforge-verification-suite` - 驗證工具組合（等式、導數、積分、維度分析）
  - `nsforge-formula-management` - 公式庫管理（查詢、取得、更新、刪除）
  - `nsforge-code-generation` - 程式碼/報告生成（Python、LaTeX、Markdown、SymPy 腳本）
  - `nsforge-quick-calculate` - 快速計算（簡化、展開、因式分解、求解、微分、積分）
- 📚 **完整文檔系統**
  - `docs/nsforge-skills-guide.md` (588 行) - Agent 使用指南與黃金法則
  - `.claude/skills/nsforge-verification-suite/SKILL.md` (522 行) - 驗證工具技能定義
  - Skills 觸發詞、工作流程圖、41 個工具清單
- 🔬 **高品質推導範例** (3 個完整案例)
  - **NPO 抗生素效應** (`formulas/derivations/pharmacokinetics/npo_antibiotic_effect.md`)
    - Henderson-Hasselbalch + Emax 模型
    - pH 依賴性吸收（弱酸性抗生素）
    - 臨床場景：Amoxicillin 在 NPO 患者效力可降低 >90%
  - **溫度校正 Michaelis-Menten** (`formulas/derivations/pharmacokinetics/temp_corrected_michaelis_menten.md`)
    - 非線性飽和動力學 + Arrhenius 溫度依賴
    - 酵素活性溫度效應（Vmax、Km 校正）
    - 臨床場景：CPB 手術體溫 32°C 時酵素活性降低
  - **Cisatracurium 多次給藥** (`derivation_sessions/session_ce30161d.json`, `formulas/derived/ce30161d.yaml`)
    - 水解型藥物累積模型
    - 溫度校正消除率（Arrhenius）
    - 穩態波峰/波谷計算（累積因子 R_ac）
    - 8 步完整推導 + 臨床註記
- 🐍 **Python 應用範例**
  - `examples/npo_antibiotic_analysis.py` (251 行)
  - 實作 NPO 抗生素效應模型
  - 臨床場景分析（pH 2.0, 4.5, 7.0）
  - 繪圖與臨床建議生成
- 🔄 **Handoff 機制**
  - `derivation_export_for_sympy()` - 導出狀態給 SymPy-MCP
  - `derivation_import_from_sympy()` - 從 SymPy-MCP 導入結果
  - `derivation_handoff_status()` - 查看能力邊界
  - 支援 ODE/PDE、矩陣運算、極限、級數等複雜操作
- 📝 **步進式推導工作流**
  - `derivation_record_step()` - 記錄每步計算 + 人類洞見
  - `derivation_add_note()` - 加入臨床註記、假設、限制
  - 演化式推導：每步都可加入新知識
- ✅ **驗證工具增強**
  - `symbolic_equal()` - 快速等式驗證
  - `verify_equality()` - 完整驗證報告
  - `verify_derivative()` - 導數反向驗證
  - `verify_integral()` - 積分反向驗證
  - `check_dimensions()` - 維度一致性檢查
  - `reverse_verify()` - 逆向求解驗證

### Changed
- 📖 **README 大幅更新**
  - 新增推導範例表格（4 個案例）
  - 新增 NPO 抗生素效應範例段落
  - 連結至 Python 實作範例
  - 繁體中文版同步更新
- 🧠 **Memory Bank 更新**
  - `progress.md` 記錄 3 個高品質推導案例
  - 記錄完整文檔系統建立
  - 記錄 Python 應用範例

### Technical Details
- **推導會話數量**：3 個完整案例（9ed14ddb, c8cbb753, ce30161d）
- **公式庫增長**：4 個推導 Markdown 文件 + 3 個 YAML 元資料
- **文檔總量**：~1,361 行（Skills 文檔）+ 4 個推導文檔 + 1 個 Python 範例
- **SymPy-MCP 整合**：完整 Handoff 機制支援複雜計算
- **驗證工具**：6 個驗證函數涵蓋等式、導數、積分、維度

## [0.1.0] - 2025-12-15

### Added
- 初始化專案結構
- 新增 Claude Skills 支援
  - `git-doc-updater` - Git 提交前自動更新文檔技能
- 新增 Memory Bank 系統
  - `activeContext.md` - 當前工作焦點
  - `productContext.md` - 專案上下文
  - `progress.md` - 進度追蹤
  - `decisionLog.md` - 決策記錄
  - `projectBrief.md` - 專案簡介
  - `systemPatterns.md` - 系統模式
  - `architect.md` - 架構文檔
- 新增 VS Code 設定
  - 啟用 Claude Skills
  - 啟用 Agent 模式
  - 啟用自定義指令檔案
