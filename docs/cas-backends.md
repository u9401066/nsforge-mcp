# 跨語言求解器盤點與選擇

2026-12-13。先確認數學問題、輸入資料及輸出保證，再挑後端。MCP 代表呼叫介面。NSForge 記錄輸入、假設、版本、拒絕原因與驗算證據。第三方授權和可部署性需按選定版本審查。

## 架構與流程

**分別處理三種問題**

```mermaid
flowchart LR
    N1["數學需求"] --> N2["符號方程"]
    N1 --> N3["線性限制"]
    N1 --> N4["動態系統可識別性"]
```

**比較引擎的流程**

```mermaid
flowchart LR
    N1["固定輸入"] --> N2["記錄版本與語法"] --> N3["比較候選與定義域"] --> N4["分辨拒絕和無解"]
```

### 操作畫面

Cortex 轉接器回傳雙指數濃度式，另列形式驗證狀態。

![Cortex 轉接器回傳雙指數濃度式，另列形式驗證狀態](screenshots/cortex.png)

## 選擇表

以下除現行 SymPy、Z3 線性推論、[Julia 的三種 ODE 輸入實驗](batch-and-pk.md) 及下方三套實測外，僅查閱官方文件或專案資料。沒有將未測過的套件列為可呼叫功能。

| 生態系與來源 | 適合的任務 | 整合取捨 |
|---|---|---|
| Python [SymPy](https://docs.sympy.org/latest/modules/solvers/solvers.html)、[SageMath](https://doc.sagemath.org/html/en/reference/calculus/sage/calculus/desolvers.html) | 一般符號、精確代數、ODE。Sage 可調度多個後端 | 保留目前 SymPy 驗算。要比較獨立性時記錄 Sage 實際呼叫的引擎 |
| Julia [Symbolics.jl](https://docs.sciml.ai/Symbolics/stable/manual/solver/)、[ModelingToolkit.jl](https://docs.sciml.ai/ModelingToolkit/stable/) | 多項式求解、符號模型、微分代數方程與降階 | 適合耦合系統，需鎖 Julia 環境、初值、事件及變數消去映射 |
| Julia [StructuralIdentifiability.jl](https://docs.sciml.ai/StructuralIdentifiability/stable/) | ODE 參數局部、全域可識別性及可識別函數 | 醫學優先。先確認有理模型支援、已知輸入與初值假設，記錄機率型算法的保證。有限帶噪樣本需另驗 |
| Julia [DataDrivenDiffEq.jl](https://github.com/SciML/DataDrivenDiffEq.jl) | 從資料探索動態方程 | 產生競爭假說，使用獨立資料比較，避免把擬合當因果 |
| JS / TS [Cortex](https://github.com/cortex-js/compute-engine)、[Nerdamer](https://github.com/jiggzson/nerdamer)、[Algebrite](https://www.npmjs.com/package/algebrite)、[math.js](https://mathjs.org/docs/expressions/algebra.html) | MathJSON、代數與微積分、符號根、化簡與微分 | Cortex 提供結構化樹。其餘輸入語法、保留字及多解格式不同。不得把任意外部字串當程式執行 |
| Common Lisp [Maxima](https://maxima.sourceforge.io/)、[Yacas](https://www.yacas.org/)（C++） | 獨立通用 CAS、代數、積分及方程 | 可隔離執行批次程序，先定義分支、假設與穩定輸出格式 |
| C++ [SymEngine](https://symengine.org/)、[GiNaC](https://www.ginac.de/)、[Giac/Xcas](https://www-fourier.ujf-grenoble.fr/~parisse/giac.html) | 大型表達式操作、嵌入式代數、一般 CAS | 先評估速度瓶頸、原生二進位與授權，不預設功能與 SymPy 相同 |
| C [msolve](https://msolve.lip6.fr/) | 多變量多項式系統 | 適合消元與多解研究，需還原清分母排除的解與正值範圍 |
| Rust [Symbolica](https://symbolica.io/) | 大型符號運算、模式重寫 | 先檢查非商用與商用授權界線 |
| Java [Symja](https://github.com/axkr/symja_android_library)、.NET [AngouriMath](https://github.com/AngouriMath/AngouriMath) | JVM 或 C# 原生 CAS | 有相應部署需求再接入，逐模組覆核授權 |
| R [Deriv](https://cran.r-project.org/web/packages/Deriv/index.html)、[Ryacas](https://cran.r-project.org/web/packages/Ryacas/index.html)、[rxode2](https://nlmixr2.github.io/rxode2/) | 符號微分、呼叫 Yacas、藥動學 ODE 模擬 | Ryacas 共用 Yacas。rxode2 適合數值對照，留在實驗層 |
| C++ [CasADi](https://web.casadi.org/docs/)、[Z3](https://github.com/Z3Prover/z3) | 微分與約束最佳化、邏輯可滿足性與反例 | 分別保留最佳化停止原因及 SAT、UNSAT、UNKNOWN。避免宣稱通用符號解 |
| [Wolfram Language](https://reference.wolfram.com/language/ref/DSolve.html)、[Maple](https://www.maplesoft.com/support/help/Maple/view.aspx?path=dsolve) | 商用 ODE 與符號求解對照 | 需要獨立授權，預設不傳資料到外部 |

## 五個固定案例

[三套件歷史輸入和鎖檔](https://github.com/u9401066/nsforge-mcp/tree/d957212a1abd80a785bbd3b2475fad78ad56ffc1/scripts/cas-survey) · [原始輸出](../scripts/cas-survey/observed.jsonl)。Node 26.13.0。只比較指定方法的回傳形態，無時間排名或完整正確性保證。

| 目標 | Cortex 0.219.0 | Nerdamer 2.1.0 | Algebrite 1.4.0 |
|---|---|---|---|
| 脈壓變異率、單室、雙指數各一式 | 三個 MathJSON 候選 | 三個集合文字 | 三個文字結果 |
| x² = 4 | 兩根 | 兩根 | 兩根 |
| (x²−1)/(x−1) = 2 | 空陣列 | 空集 | roots 拒絕非多項式 |

最後一題在 x = 1 無定義。求解器拒絕與「無解」必須分開。保留 Cortex 的 MathJSON 邊界，降低跨語言重新解析字串的風險。Nerdamer 只供固定案例選測。

[現行輸入](../scripts/cas-survey/probe.mjs)保留五題，逐列核對[原結果的 Cortex 和 Nerdamer 欄位](../scripts/cas-survey/active.jsonl)。Algebrite 的 [npm 發行](https://registry.npmjs.org/algebrite)停在 2021 年，查核時[主線最近提交](https://github.com/davidedc/Algebrite/commit/4a91ef420f189d5157e6d313429bedabdf5a5a24)為 2022 年。它沒有承擔獨有的推導任務，已從日常比較的相依與執行路徑移除。歷史三套件結果保留原樣，兩套件選測不算重驗第三套。

## 使用

從原始碼根目錄執行。Node 至少 26.13，npm 至少 10.5。套件安裝選配，外掛不會自動下載執行環境。已安裝的 Skill 使用 SKILL.md 所在目錄下的 scripts/nsforge_discovery。MCP 宿主請在實際使用的 Python 套件 nsforge_discovery 目錄安裝 npm 相依。

```sh
d=plugins/nsforge/skills/nsforge/scripts/nsforge_discovery
npm ci --prefix "$d" --ignore-scripts
node "$d/cortex.mts" < examples/equations/biexponential.json
git hook run pre-commit -- --cortex
npm ci --prefix scripts/cas-survey --ignore-scripts
git hook run pre-commit -- --cas-survey
```

獨立命令以 stdin 接收 [nsforge.equation/v1](../examples/equations/) 的未解方程，stdout 送出候選與 nsforge.real/v1。任何語言均可透過 JSON 與退出碼呼叫。輸入上限 64 KiB，一個 result，1 至 32 個具名輸入，最多 16 個前提。只接受整數、符號、四則、exp 和有限正整數冪。目標須只出現一次且不能位於分母、冪或指數內。無法映射的運算、分支或回傳形態直接拒絕。比較式可偵測部分循環矛盾，不保證一般非線性可滿足性。輸入單位是標籤，需另查量綱和臨床語意。

向 CLI derive 或 MCP task_run 傳原本的 DTS，加入 `"metadata":{"derivation_backend":"cortex/v1"}`。選定後端後不靜默切換。未指定仍用 SymPy。推導紀錄含輸入摘要、符號對照、原始 MathJSON 解、輸出樹及後端版本。這是轉換與求解紀錄，未追蹤 CAS 內部每一步。MCP 宿主仍使用 Python，SymPy 負責既有驗算。主機核對回傳結構與分母守衛，失去條件即拒絕。Lean 匯出仍標記 unchecked。模型雜湊一致僅表示編碼一致。task_explore 尚未接入。

## 大量公式與可識別性

首輪 [批次推導與雙室 PK 實驗](batch-and-pk.md) 已把三種單次注射觀測與三種一般受迫 ODE 分開。可重播既有分類或以鎖定的 Julia 專案重算。後續比較需分開記錄相異題數、拒絕率、啟動成本及後續題目的耗時。有限時點、採樣誤差與參數碰界留給獨立實驗。
