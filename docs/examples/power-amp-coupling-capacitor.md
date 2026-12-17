# 實例推導：Power Amp 輸出交聯電容設計

> **User Question**: 在 power amp 輸出加交聯電容，如何影響 5000Hz 以上的高音？  
> **Date**: 2026-01-01  
> **Domain**: Audio Circuits - High-Pass Filter Design

---

## 架構與流程

**理想一階高通電路**

```mermaid
flowchart LR
    N1["訊號源"] --> N2["串聯電容"] --> N3["負載電阻"]
    N3 --> N4["輸出電壓"]
```

**電容量的驗算方式**

```mermaid
flowchart LR
    N1["確認負載與截止頻率"] --> N2["解出電容"] --> N3["換算微法拉"] --> N4["代回截止頻率"]
```

### 操作畫面

理想一階 RC 電路在 8 Ω、5 kHz 下得到 3.979 μF。實際喇叭的阻抗可能隨頻率改變。

![理想一階 RC 電路在 8 Ω、5 kHz 下得到 3.979 μF](../screenshots/capacitor.png)

## 🎯 問題澄清

### 用戶需求
- 在 power amp 輸出端加交聯電容
- 目標：影響 5000Hz 以上的高頻
- 需考慮：輸出級電阻、電容 ESR、喇叭阻抗

### 電路拓撲

```
Power Amp Output
     │
     ├─ R_out (輸出級電阻)
     │
     ├─ C_coupling (交聯電容) + ESR
     │
     └─ Speaker (Z_speaker = 4Ω or 8Ω)
```

**重要澄清**：
- ⚠️ 交聯電容形成的是 **高通濾波器** (HPF)
- ✅ 它會「阻隔低頻、通過高頻」
- ❌ 它不會「增強」高頻，只會衰減低頻

如果目標是「提升高音」，有兩種可能：
1. **情境 A**：阻隔低頻雜訊，讓高頻相對突出 → 用交聯電容 (HPF)
2. **情境 B**：實際增益提升 → 需要主動電路 (Shelving EQ)

我們先推導情境 A（交聯電容 HPF）。

---

## 📐 推導流程（NSForge 框架）

### Step 0: 識別基礎原理

**Principle**: RC High-Pass Filter

```yaml
principle:
  id: rc_highpass
  base_form: "H(s) = s*R*C / (1 + s*R*C)"
  cutoff_freq: "f_c = 1 / (2*pi*R*C)"
```

### Step 1: 理想化分析

**已知**：
- 目標截止頻率：f_c = 5000 Hz
- 喇叭阻抗：R_speaker = 8Ω (假設)

**公式**：
$$f_c = \frac{1}{2\pi R_{speaker} C_{coupling}}$$

**反解電容值**：
$$C_{coupling} = \frac{1}{2\pi f_c R_{speaker}}$$

讓我用 sympy-mcp 計算：

```python
# 代入數值
f_c = 5000  # Hz
R_speaker = 8  # Ω
C_coupling = 1 / (2 * pi * f_c * R_speaker)
```

**結果（理想）**：
$$C_{coupling} = \frac{1}{2\pi \times 5000 \times 8} \approx 3.98 \mu F$$

---

### Step 2: 應用修正項 - 輸出級電阻

**Modification**: `output_impedance`

實際 power amp 有輸出阻抗 R_out（通常 0.01 ~ 0.1Ω）

**修正後的總電阻**：
$$R_{total} = R_{out} + R_{speaker}$$

**影響**：
- 如果 R_out = 0.05Ω → R_total ≈ 8.05Ω
- 截止頻率變化：f_c ≈ 4969 Hz（微幅降低）

**結論**：輸出級電阻影響不大（因為 R_out << R_speaker）

---

### Step 3: 應用修正項 - 電容 ESR

**Modification**: `capacitor_esr`

**物理意義**：
- 實際電容有等效串聯電阻 (ESR)
- 電解電容：ESR = 0.1 ~ 1Ω
- 薄膜電容：ESR = 0.01 ~ 0.1Ω

**等效電路**：
```
C_coupling + ESR (串聯) → 看起來像電阻增加
```

**修正後**：
$$R_{total} = R_{out} + ESR + R_{speaker}$$

**數值範例**（電解電容）：
- ESR = 0.5Ω
- R_total = 0.05 + 0.5 + 8 = 8.55Ω
- 新的截止頻率：f_c ≈ 4668 Hz

**實用建議**：
- ✅ 使用薄膜電容（低 ESR）
- ❌ 避免電解電容（ESR 高且隨溫度變化）

---

### Step 4: 應用修正項 - 喇叭阻抗頻率特性

**Modification**: `speaker_impedance_curve`

**關鍵洞察**：
⚠️ **喇叭阻抗不是常數！**

實際喇叭阻抗隨頻率變化：
```
頻率 (Hz)    |  阻抗 (Ω)
-------------|----------
   20        |   15      (共振峰)
  100        |    8      (標稱值)
 1000        |    8
 5000        |   10      (音圈電感效應)
10000        |   15
```

**影響分析**：
1. **在 5000Hz 附近**：
   - Z_speaker ≈ 10Ω (而非標稱 8Ω)
   - 實際 f_c = 1/(2π × 10 × 4μF) ≈ 3979 Hz
   - **截止頻率比預期低！**

2. **在共振頻率（~50Hz）**：
   - Z_speaker ≈ 15Ω
   - 低頻衰減更明顯

**修正方法**：
- 測量喇叭在目標頻率的實際阻抗
- 或使用阻抗平衡器（zobel network）

---

### Step 5: 完整推導結果

**實際轉移函數**：
$$H(j\omega) = \frac{j\omega (R_{out} + ESR + Z_{speaker}(\omega)) C}{1 + j\omega (R_{out} + ESR + Z_{speaker}(\omega)) C}$$

**實際截止頻率**（考慮所有因素）：
$$f_c = \frac{1}{2\pi (R_{out} + ESR + Z_{speaker}(f_c)) C}$$

**數值總結**（目標 5000Hz）：

| 情境 | R_total | C 所需 | 實際 f_c |
|------|---------|--------|----------|
| 理想（8Ω喇叭） | 8.00Ω | 3.98μF | 5000 Hz |
| +輸出阻抗 | 8.05Ω | 3.95μF | 4969 Hz |
| +電容ESR(薄膜) | 8.15Ω | 3.90μF | 4908 Hz |
| +電容ESR(電解) | 8.55Ω | 3.72μF | 4668 Hz |
| +喇叭阻抗變化(5kHz) | 10.55Ω | 3.01μF | **3979 Hz** ⚠️ |

**關鍵發現**：
- 🔴 **喇叭阻抗頻率特性是最大影響因素**
- 🟡 電容 ESR 次之（電解 vs 薄膜差異大）
- 🟢 輸出級電阻影響最小

---

## 🎓 設計建議

### 方案 A：精確設計（推薦）

1. **測量喇叭阻抗曲線**
   - 使用阻抗分析儀或 DATS V2
   - 記錄 5000Hz 的實際阻抗

2. **選擇低 ESR 電容**
   - 薄膜電容（聚丙烯 PP）
   - ESR < 0.1Ω

3. **補償計算**
   - 假設 5kHz 實際阻抗 = 10Ω
   - C = 1/(2π × 5000 × 10) ≈ 3.18μF
   - 選用標準值：3.3μF

4. **驗證**
   - 用 LTSpice 模擬
   - 實測頻率響應

### 方案 B：保守設計（簡單）

- 選用 2.2μF ~ 3.3μF 薄膜電容
- 截止頻率會落在 4 ~ 6 kHz 之間
- 對聽感影響不大（人耳敏感度差異）

### 方案 C：主動 Shelving Filter（真正提升高頻）

如果目標是「增強高音」而非「阻隔低頻」，應該用：

```
Op-amp Shelving Filter:
  - Boost 5kHz 以上 +3dB ~ +6dB
  - Q factor 控制提升範圍
  - 避免被動損耗
```

---

## 🧮 SymPy-MCP 計算腳本

讓我用 sympy-mcp 精確計算：

```python
# 引入變數
intro_many([
    {var: "R_out", pos_assumptions: ["positive", "real"]},
    {var: "ESR", pos_assumptions: ["positive", "real"]},
    {var: "R_speaker", pos_assumptions: ["positive", "real"]},
    {var: "C", pos_assumptions: ["positive", "real"]},
    {var: "f_c", pos_assumptions: ["positive", "real"]}
])

# 總電阻
R_total = introduce_expression("R_out + ESR + R_speaker")

# 截止頻率公式
expr = introduce_expression("f_c - 1/(2*pi*R_total*C)")

# 解出電容值
solve_algebraically(expr, "C", domain="real")
# → C = 1/(2*pi*f_c*(R_out + ESR + R_speaker))

# 代入數值
substitute_expression(C, {
    f_c: 5000,
    R_out: 0.05,
    ESR: 0.05,
    R_speaker: 10  # 5kHz 實測值
})
# → C ≈ 3.16 μF
```

---

## 📊 推導追溯

這個推導過程展示了 NSForge 框架的價值：

```
Base Principle:
  RC High-Pass Filter [來自基礎電路學]
  
  ↓ + Modification 1
  
考慮輸出阻抗:
  R_total = R_out + R_load
  [影響：微小，~1%]
  
  ↓ + Modification 2
  
考慮電容 ESR:
  R_total = R_out + ESR + R_load
  [影響：中等，電解 vs 薄膜差異大]
  
  ↓ + Modification 3
  
考慮喇叭阻抗曲線:
  Z_speaker(f) ≠ 常數
  [影響：最大，可達 25%]
  
  ↓ 最終結果
  
實際設計值: C ≈ 3.0~3.3 μF (薄膜電容)
實際截止頻率: ~4~5 kHz (視喇叭特性)
```

---

## 🎯 回答原問題

**Q1**: 容值怎樣影響濾波效應？
**A1**: 
- C 越大 → 截止頻率越低 → 保留更多低頻
- C 越小 → 截止頻率越高 → 衰減更多低頻
- 關係：f_c ∝ 1/C

**Q2**: 輸出級電阻有影響嗎？
**A2**: 
- ✅ 有，但影響很小（~0.6%）
- R_out 通常 < 0.1Ω，遠小於喇叭阻抗

**Q3**: 電容內部電阻有影響嗎？
**A3**: 
- ✅ 有，中等影響（~6%）
- **關鍵建議**：使用薄膜電容（ESR < 0.1Ω）
- 避免電解電容（ESR 可達 0.5~1Ω）

**Q4**: 喇叭阻抗有影響嗎？
**A4**: 
- ✅✅ **最大影響**（可達 25%）
- 喇叭阻抗隨頻率變化
- 建議：測量目標頻率的實際阻抗

**Q5**: 這樣能「增加」高音嗎？
**A5**: 
- ❌ 不能。交聯電容形成高通濾波，只能「衰減低頻」
- ✅ 如果目標是提升高頻增益，需要主動 shelving filter

---

## 🔧 實作建議

### 推薦方案
```yaml
component_selection:
  capacitor:
    type: "聚丙烯薄膜電容 (PP Film)"
    value: "3.3μF"
    voltage_rating: "100V"
    ESR: "< 0.05Ω"
    
  測試步驟:
    1. "測量喇叭在 5kHz 的實際阻抗"
    2. "用示波器驗證 -3dB 點"
    3. "聽感測試（白噪聲、音樂）"
```

---

**Status**: 完整推導完成  
**Framework Used**: NSForge Derivation Framework  
**Traceable to**: RC Filter Basic Principle + 3 Modifications  
**Educational Value**: 展示從理想到實際的推導過程
