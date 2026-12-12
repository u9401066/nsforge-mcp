<div align="center">

<img src="docs/images/nsforge-hero.svg" alt="NSForge — Neurosymbolic Forge" width="820">

# 🔥 Neurosymbolic Forge (NSForge)

**把「概念」鍛造成可驗證、可溯源的「公式」。**
NSForge 提供可追溯的符號推導核心。Agent 可透過外掛、JSON CLI 或 [MCP](https://modelcontextprotocol.io/) 伺服器執行驗證。

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12+-green.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP%20SDK-2.3.0-purple.svg)](https://modelcontextprotocol.io/)
[![Tools](https://img.shields.io/badge/MCP%20tools-91-8b5cf6.svg)](docs/tools-reference.md)
[![Harness](https://img.shields.io/badge/verification-14%20gates-brightgreen.svg)](#-驗證-harness)

🌐 [English](README.md) | **繁體中文**

</div>

**開發版** · [安裝 Agent 外掛及 CLI](docs/agent-plugin.md) · [v0.5 醫學研究規劃](docs/v0.5-plan.md) · [專案分工與相依原則](docs/responsibilities.md)

---

## 💡 為什麼需要 NSForge？

LLM 擅長**理解與規劃**，但直接徒手做符號數學會**幻覺、前後矛盾、產出無法驗證的結果**。NSForge 劃出一條清楚的界線：

| LLM 負責… | NSForge 負責… |
| --------- | ------------- |
| 理解問題 | 精確符號運算 |
| 規劃推導 | 追蹤每一步的**溯源** |
| 解釋結果 | **驗證**（維度、邊界、等價） |
| — | 存放公式、生成程式碼 |

> **北極星：** 結果中的每個符號、算式、數值、程式碼都要有**工具調用作為出生證明**；AI 徒手計算的比例趨近於零。

**NSForge 不是公式資料庫** — 而是一座**推導工廠**。公式是*輸入*（來自 SymPy‑MCP、Wikidata、BioModels、你）；*運算子*（組合 · 代入 · 求解 · 驗證 · 證明）才是產品。

---

## 🪜 實體化階梯（Reification Ladder）

核心理念：從模糊的**概念**，一次一個確定性階梯，攀爬到可執行、**帶溯源的程式碼**。

<div align="center">
<img src="docs/images/reification-ladder.svg" alt="實體化階梯：概念 → 符號 → 推導 → 演算法，每一階都記入溯源帳本" width="760">
</div>

```mermaid
flowchart LR
    C["💭 概念<br/>一個目標"] --> S["🔤 符號<br/>型別 + 單位"]
    S --> D["🧩 推導<br/>組合而成"]
    D --> V{"✅ 驗證"}
    V -->|"未通過"| D
    V -->|"通過"| A["⚙️ 演算法<br/>程式碼"]
    A -. "帳本完整才產碼" .-> L[["📒 溯源帳本"]]
    C -.-> L
    S -.-> L
    D -.-> L
```

> 📖 深入：[實體化階梯方向](docs/reification-ladder-direction.md) · [泛公式探討路線圖](docs/general-formula-exploration-roadmap.md)

---

## 🌍 生態系：不重複造輪子

NSForge 與其他 MCP 伺服器**協作**，而非競爭。

```mermaid
flowchart TB
    subgraph SY["🔢 sympy-mcp · 32 工具"]
        direction LR
        SY1["基礎公式：F=ma、PV=nRT、Arrhenius"]
        SY2["常數 · ODE / PDE / 矩陣"]
    end
    subgraph NS["🔨 nsforge-mcp · 91 工具 — 你在這裡"]
        direction LR
        NS1["推導框架<br/>組合 · 驗證 · 產碼"]
        NS2["溯源成果庫"]
        NS3["公式搜尋<br/>Wikidata · BioModels · SciPy"]
    end
    subgraph US["🎯 usolver-mcp · 可選"]
        US1["Z3 · OR-Tools · CVXPY · HiGHS"]
    end
    SY -->|"基礎公式"| NS
    NS -->|"備妥模型"| US
    NS -->|"存放創造的公式"| REPO[("formulas/derivations")]
```

| ✅ 屬於 NSForge | ❌ 請用其他工具 |
| -------------- | -------------- |
| 溫度修正消除率 | 基礎物理公式 → sympy-mcp |
| 體脂調整分布容積 | 物理常數 → sympy-mcp |
| 腎功能劑量調整 | 臨床評分 → medical-calc-mcp |
| 自訂複合 PK/PD 模型 | 教科書公式 → 參考文獻 |

---

## 📦 安裝

**需求：** Python 3.12+ 與 [`uv`](https://docs.astral.sh/uv/)（建議）。

```bash
uv add nsforge-mcp          # 或：pip install nsforge-mcp
```

<details>
<summary>從原始碼安裝</summary>

```bash
git clone https://github.com/u9401066/nsforge-mcp.git
cd nsforge-mcp
uv sync --all-extras
uv run python -c "import nsforge; print(nsforge.__version__)"
```
</details>

### 設定為 MCP 伺服器

```json
{
  "mcpServers": {
    "nsforge": { "command": "uvx", "args": ["nsforge-mcp"] }
  }
}
```

### MCP 2.1 契約與工具 profiles

目前開發版精確 pin 穩定版 MCP Python SDK 2.3.0 與協議修訂版
`2026-07-28`。91 個 catalog 能力與 legacy 回應字典維持相容；
啟動時固定 profile 讓 discovery 更精準，不刪除任何能力：

| `NSFORGE_TOOL_PROFILE` | 工具數 | 用途 |
| --- | ---: | --- |
| `legacy`（預設） | 82 | v0.3 相容面；`NSFORGE_ENABLE_MUSIC=1` 仍可擴為 91 |
| `workflow` | 17 | 建議的 resource-first 嚴格 agent 工作流 |
| `scientific` | 35 | 無狀態符號計算、化簡與驗證 |
| `interactive` | 35 | workflow 加會話編輯與 handoff |
| `full` | 91 | 完整相容／discovery 面，含 music |

Profile 在 server 建立時凍結，未知值會 fail closed。Compact profiles
拒絕未知欄位，並套用已宣告的 enum 與數值範圍；精簡 descriptions、
profile membership 與 metadata 均由中央 `ToolSpec` registry 產生。
Machine-readable capability manifest 已升為 schema v4。

MCP 2 client 另可取得：

- 明確的 `structured_output=True`，同時保留既有
  `structuredContent`＋文字 dual channel；
- 應用層失敗設協議 `isError`，但不更動 legacy 錯誤內容；
- 每個工具的 title、icon、行為 annotations 與 namespaced `_meta`；
- `nsforge://manifest`、`nsforge://health`、`nsforge://north-star`、
  `nsforge://derivations/{result_id}` 相容 resource，以及不可變的
  `nsforge://runs/{run_id}`、`nsforge://runs/{run_id}/events`、
  detached `nsforge://sessions/{session_id}` 與 `nsforge://artifacts/{sha256}` resource
  templates；
- phase-event progress、完成 run 與驗證綁定 artifact 的 `ResourceLink`、
  resource updated 通知與 OpenTelemetry tool/session/run correlation。

Compact workflow 使用 allowlist 且不執行 `eval` 的 expression parser。Strict task
run 透過 SQLite Unit of Work 原子寫入不可變、tenant-scoped 的 run、
ordered phase events、provenance nodes、verification evidence 與 content-addressed
artifacts。驗證失敗、evidence 缺失／過期、caller assertion、tenant 或 subject
digest 不符、provenance 不完整，都會阻止 artifact codegen。

相關 process 設定為 `NSFORGE_TENANT_ID`（預設 `local`）、`NSFORGE_RUN_DB`
（預設 `data/nsforge-strict.sqlite3`）與 `NSFORGE_ARTIFACT_ROOT`（預設
`./artifacts`）。Tenant id 必須是 opaque slug；output path 必須解析在 artifact
root 之內。

預設仍使用 stdio；若要明確啟用僅綁定 loopback 介面的 Streamable HTTP：

```bash
NSFORGE_MCP_TRANSPORT=streamable-http \
NSFORGE_MCP_HOST=127.0.0.1 \
NSFORGE_MCP_PORT=8000 \
NSFORGE_MCP_PATH=/mcp \
uv run nsforge-mcp
```

所有 HTTP bind 都會啟用 MCP 2.1 Host／Origin 驗證，防範 DNS rebinding。非
loopback bind 還必須同時明確確認並提供 Host allowlist，例如：

```bash
NSFORGE_MCP_TRANSPORT=streamable-http \
NSFORGE_MCP_HOST=0.0.0.0 \
NSFORGE_MCP_ALLOW_REMOTE=1 \
NSFORGE_MCP_ALLOWED_HOSTS=mcp.example.com,mcp.example.com:* \
uv run nsforge-mcp
```

瀏覽器 client 還必須設定精確的 `NSFORGE_MCP_ALLOWED_ORIGINS`。Origin allowlist
留空時，只接受沒有 `Origin` header 的非瀏覽器請求，並拒絕所有帶 Origin 的請求。
這些檢查不是身分驗證：remote HTTP 仍須置於真正的 authentication、authorization
與 TLS 邊界後方。`NSFORGE_TENANT_ID` 會限制 strict run／resource lookup，
但它是 process 設定，不是 caller authentication。沒有可信 IdP 或 principal
resolver 時，一個 server instance 仍是一個 tenant trust boundary。Legacy
sessions 與 saved derivations 仍使用 process globals 與 JSON／YAML 相容儲存，
所以每次 stateful legacy call 都應傳明確 `session_id`。相容狀態與 strict
SQLite store 都不會跨 replica 共享；水平擴展需要 shared state、artifact backend
與 distributed coordination。`NSFORGE_MCP_HTTP_JSON_RESPONSE=1` 是 opt-in，無法串流
request-scoped progress；需要進度通知時請保留預設值 `0`。

Python SDK 2.3.0 尚未實作 MCP Tasks，因此 NSForge 不對外宣稱私有仿作。
取消 `asyncio.to_thread` 的 await 不會中止 worker thread，所以不會誤報 terminal
progress；有 `timeout_s` 的呼叫仍使用可終止 process。隔離 process 會保存相同的
canonical phase events，但只在 process 回傳後重播 progress；預設無 timeout 路徑才是
逐 phase 即時送達。

---

## 🎬 運作方式 — SymPy-MCP 優先

黃金法則：**先用 SymPy-MCP 計算與驗證，再用 NSForge 記錄**（每一步都帶溯源與人類洞見）。

```mermaid
flowchart LR
    A["🤖 LLM<br/>理解與規劃"] --> B["🔢 SymPy-MCP<br/>計算與驗證"]
    B --> C["🔨 NSForge<br/>記錄步驟 + 溯源"]
    C --> D{"還有<br/>步驟？"}
    D -->|"是"| B
    D -->|"否"| E["✅ 完成<br/>存檔公式 + 程式碼"]
```

| 任務 | 工具 | 原因 |
| ---- | ---- | ---- |
| 數學運算 | SymPy-MCP | 完整 ODE / PDE / 矩陣 |
| 公式顯示 | `derivation_show` | 讓使用者逐步確認 |
| 知識存放 | NSForge | 有溯源、可搜尋 |
| 維度檢查 | NSForge `check_dimensions` | 物理單位驗證 |

---

## 🧭 自主任務編排（L2 / L3）

交給 NSForge 一份宣告式**推導任務規格（DTS）**，它就替你跑完整條階梯。`task_explore` 把單一答案變成**驗證過的答案空間**：跑 base 推導＋每個 alternative，再對倖存者排序。

```mermaid
flowchart TD
    DTS["📋 推導任務規格 DTS"] --> BASE["base 推導"]
    DTS --> ALT1["alternative 1"]
    DTS --> ALT2["alternative 2"]
    BASE --> V["驗證 · acceptance 神諭 · 溯源"]
    ALT1 --> V
    ALT2 --> V
    V --> RANK["🏆 排序候選<br/>已驗證 · 通過神諭數 · 較簡潔"]
```

- `task_plan` — 把 DTS 實體化為帶溯源的有序計畫
- `task_run` — 端到端跑完整條階梯，回傳 run／artifact links 並回報 phase progress（可選硬逾時 `timeout_s`）
- `task_explore` — 回傳**所有**分支、不可變 evidence 與連結 artifacts

> 📖 [泛公式探討路線圖](docs/general-formula-exploration-roadmap.md)

---

## 🎛️ 步進式控制

像操作版本控制文件一樣導覽與編輯推導。表達式不可直接改（維持驗證的誠實）——要改結果就 `rollback` 回有效狀態再重新推導。

```mermaid
stateDiagram-v2
    direction LR
    state "推導中" as deriving
    state "較早步驟" as earlier
    [*] --> deriving
    deriving --> deriving: get_step / update_step / insert_note
    deriving --> earlier: rollback
    earlier --> deriving: 重新推導新路徑
    deriving --> [*]: 完成並存檔
```

`derivation_get_step` · `derivation_update_step` · `derivation_rollback` · `derivation_insert_note` · `derivation_delete_step`——詳見[工具參考](docs/tools-reference.md#-derivation-engine-31)。

---

## 🛠️ 工具總覽 — 91 個 catalog 工具 · 建議 workflow profile 為 17

| 模組 | 數 | 說明 |
| ---- | :-: | ---- |
| 🔥 推導引擎 | 31 | 有狀態會話：組合、步驟、追蹤、存放 |
| 🔢 計算 | 12 | 極限、級數、求和、不等式、機率 |
| 🔣 進階代數與變換 | 14 | 展開/因式/部分分式… + Laplace / Fourier |
| ✅ 驗證 | 6 | 等式、微分、積分、維度 |
| 🌐 公式搜尋 | 6 | Wikidata、BioModels、SciPy 常數 |
| 💻 程式碼生成 | 4 | Python、LaTeX、報告、SymPy 腳本 |
| 📝 表達式 | 3 | 解析、驗證、抽取符號 |
| 🧭 任務編排 | 3 | `task_plan` / `task_run` / `task_explore` |
| 🧭 推薦器 | 1 | 檢索增強的下一步排序 |
| 🎵 音樂 _(`full` 或 legacy opt-in)_ | 9 | 符號音調 → 波形、頻譜、WAV |
| 🧩 Runtime 自述 | 2 | `nsforge_health` · `nsforge_manifest`（agent harness） |

> 📖 **含每個工具的完整清單：** [工具參考](docs/tools-reference.md) · 機器可讀 [`capabilities.json`](docs/agent/capabilities.json)

---

## ✅ 驗證 Harness

一個指令即真理。`python scripts/check.py` 跑 **14 個 gate**——全綠就是「完成」的定義。

```
lint · format · type · security · import · manifest · mcp · test · bench · generic · provenance · package · harness · diff
```

- **mcp** — MCP 2.1 discovery、schema、metadata、payload 相容性、resources、prompts 與 legacy-client mode
- **security** — executable source 沒有 Bandit high-severity finding
- **bench** — 已知推導能正確重現
- **generic** — *未曾手寫*、隨機組合的公式也能正確推導（證明 NSForge 是推導*演算法*，而非手建公式庫）
- **provenance** — 每個 benchmark 推導都帶完整溯源帳本（無徒手推導洩漏）
- **package** — 建立 sdist／wheel、檢查 runtime assets、隔離安裝並 smoke-test installed MCP
- **harness** — 用版本、manifest 與 gate／文件一致性守衛驗證器本身

```bash
python scripts/check.py            # 所有 gate
python scripts/check.py --json     # 機器可讀（供 agent）
```

---

## 📚 推導成果庫

推導出的公式會保存 derivation metadata 與 lineage 摘要——LaTeX、SymPy 形式、組合了哪些基礎公式、步驟說明、驗證狀態、臨床／物理脈絡。

| 推導 | 領域 | 說明 |
| ---- | ---- | ---- |
| [溫度修正消除率](formulas/derivations/pharmacokinetics/temp_corrected_elimination.md) | PK | 一階消除 + Arrhenius |
| [NPO 抗生素效應](formulas/derivations/pharmacokinetics/npo_antibiotic_effect.md) | PK/PD | Henderson-Hasselbalch + Emax |
| [溫度修正 Michaelis-Menten](formulas/derivations/pharmacokinetics/temp_corrected_michaelis_menten.md) | PK | 飽和動力學 + 溫度 |
| [依身體組成的生理性 Vd](formulas/derivations/pharmacokinetics/physiological_vd_body_composition.md) | PBPK | 依身體組成調整 Vd |

> 🐍 完整範例：[`examples/npo_antibiotic_analysis.py`](examples/npo_antibiotic_analysis.py)

---

## 🧠 Agent 技能

NSForge 內建 **20 個技能**，教 agent 如何有效使用工具——7 個 NSForge 工作流（`nsforge-derivation-workflow`、`nsforge-formula-search`、`nsforge-verification-suite`…）加上 13 個通用開發技能。

> 📖 [NSForge 技能指南](docs/nsforge-skills-guide.md)

---

## 🔗 可選：NSForge → USolver

NSForge 推導出*懂領域*的公式；[USolver](https://github.com/sdiehl/usolver) 找出*數學最佳*的數值。

```mermaid
flowchart LR
    N["🔨 NSForge<br/>推導修正後公式"] --> P["derivation_prepare_for_optimization"]
    P --> U["🎯 USolver<br/>Z3 · OR-Tools · CVXPY"]
    U --> R["最佳參數"]
```

> 📖 技能：[`nsforge-usolver-collab`](.claude/skills/nsforge-usolver-collab/SKILL.md)

---

## 🏗️ 架構與開發

DDD 架構，純領域核心搭配可替換的 MCP 層（`nsforge` 核心**不依賴** MCP）。

```bash
uv sync --all-extras     # 環境
uv run pytest            # 測試
python scripts/check.py  # 完整 harness（14 gate）
uv run nsforge-mcp       # 啟動伺服器
```

> 📖 [架構](ARCHITECTURE.md) · [貢獻指南](CONTRIBUTING.md) · [NSForge vs SymPy-MCP](docs/nsforge-vs-sympy-mcp.md)

---

## 🗺️ 路線圖

實體化階梯階段 1–6 **已落地**（引擎 → 評測 → 推薦器 → 自我修正 → 溯源 → explore mode）。剩餘：Lean4 形式驗證（可選）與多 agent 基礎設施。

> 📖 [ROADMAP.md](ROADMAP.md) · [泛公式探討路線圖](docs/general-formula-exploration-roadmap.md)

---

## 📄 授權

[Apache License 2.0](LICENSE)

<div align="center">

**NSForge** — *透過驗證式推導鍛造新公式 · 神經與符號的交會*

</div>
