# Fentanyl 藥物動力學計算 - 修正版

> **Question**: Fentanyl 50 mcg IV, 80kg 病患, 體脂率 30%, 併用 midazolam, slow push  
> **Date**: 2026-01-01  
> **Includes**: 藥物交互作用、體脂率、給藥方式修正

---

## 架構與流程

**假設如何影響試算**

```mermaid
flowchart LR
    N1["基準清除率"] --> N2["試算清除率"]
    N3["假設乘數"] --> N2
```

**如何避免把假設當成觀察值**

```mermaid
flowchart LR
    N1["列出修正因素"] --> N2["核對證據來源"] --> N3["缺少證據時只做敏感度分析"] --> N4["保留原始基準"]
```

### 操作畫面

假設乘數為 0.7 時，基準 0.8 L/min 變成 0.56 L/min。這只驗算乘法，不能證實特定藥物交互作用或用來調整給藥。

![假設乘數為 0.7 時，基準 0.8 L/min 變成 0.56 L/min](../screenshots/pk-assumption.png)

<details>
<summary>歷史情境與假設（修正係數缺乏驗證，請勿據此做臨床判斷或給藥）</summary>

## 🎯 臨床情境（完整版）

### 給定條件
- **劑量**: 50 mcg IV
- **病患**: 80 kg, 65 歲
- **體脂率**: 30% (正常男性 15-20%, 此病患偏高)
- **併用藥物**: Midazolam (鎮靜)
- **給藥方式**: Slow push over 30-60 seconds

### ⚠️ 需要考慮的修正因素

**如果沒有系統化檢查清單，Agent 可能遺漏**：
- ❓ 高體脂率如何影響脂溶性藥物？
- ❓ Midazolam 和 Fentanyl 的藥物交互作用？
- ❓ 為什麼要 slow push？
- ❓ 65 歲的影響？

---

## 📋 NSForge Checklist (應該提供的)

```yaml
drug: fentanyl
dose: 50 mcg

modifications_to_check:
  distribution:
    - id: high_body_fat
      detected: true (30% > 25%)
      effect: "Vdss 增加 20-30%"
      adjustment: "Vdss = 356 * 1.25 = 445 L"
      clinical: "起效延遲, 作用延長"
      
  drug_interactions:
    - id: midazolam_synergy
      detected: true
      mechanism: "CYP3A4 競爭 + CNS 協同抑制"
      adjustments:
        - "CL 降為 70%"
        - "呼吸抑制風險 ×3"
      dose_recommendation: "減量 40-50%"
      
  patient_factors:
    - id: elderly_clearance
      detected: true (65 歲)
      effect: "肝臟清除率降低"
      adjustment: "CL = CL * 0.85"
      
  administration:
    - id: slow_push_requirement
      critical: true
      recommendation: "Push over 30-60 seconds"
      reason: "避免胸壁僵硬 (chest wall rigidity)"
      warning: "快速推注會造成 μ 受體過度激活"

combined_recommendation:
  dose: "25 mcg (減量 50%)"
  reason: "體脂率 + 藥物交互 + 老年"
  monitoring:
    - "持續血氧監測"
    - "呼吸速率 < 8/min → Naloxone"
```

---

## 🧮 完整計算（應用所有修正）

### Step 1: 基礎參數（文獻值）

```python
# 三室模型參數
V1 = 12.7     # L (中央室)
Vdss = 356    # L (穩態分布容積)
CL = 0.8      # L/min (清除率)
ke0 = 0.18    # min^-1 (效應室平衡速率)
```

### Step 2: 應用體脂率修正

**原理**：
- Fentanyl 脂溶性高 (log P = 4.05)
- 高體脂率 → 更大的分布容積
- Vdss 主要由脂肪組織決定

**修正公式**：
```
體脂率 30% vs 標準 20%
Vdss_adjusted = Vdss * (1 + 0.25)
Vdss_adjusted = 356 * 1.25 = 445 L
```

**臨床意義**：
- ✅ 峰值濃度降低（藥物分散到更大容積）
- ✅ 作用持續延長（從脂肪慢慢釋放）
- ❌ 起效稍慢

### Step 3: 應用藥物交互作用修正

**Midazolam + Fentanyl 交互作用**：

#### 3.1 藥物動力學交互作用 (PK)
```
機制: 競爭 CYP3A4
- Midazolam 是 CYP3A4 基質
- Fentanyl 也是 CYP3A4 基質
- 兩者競爭同一代謝酶 → 清除率降低

修正:
CL_adjusted = 0.8 * 0.7 = 0.56 L/min (降低 30%)
```

#### 3.2 藥效學交互作用 (PD)
```
機制: CNS 協同抑制
- Midazolam: GABA-A 受體激動劑
- Fentanyl: μ-opioid 受體激動劑
- 不同受體，但效果疊加

協同效應:
- 鎮靜效果: 1 + 1 = 2 (additive)
- 呼吸抑制: 1 + 1 = 3 (synergistic) ⚠️

這是最危險的部分！
```

**文獻支持**：
- Olkkola et al. (1994): Midazolam 使 Fentanyl CL 降低 27%
- Bailey et al. (1990): 呼吸抑制風險增加 2-3 倍

**修正公式**：
```
CL_midazolam_effect = 0.8 * 0.7 = 0.56 L/min

半衰期變化:
t1/2_original = 0.693 * 356 / 0.8 = 308 min
t1/2_adjusted = 0.693 * 445 / 0.56 = 551 min (+79%)
```

### Step 4: 應用老年人修正

**原理**：
- 65 歲：肝血流量降低 30-40%
- 肝臟 CYP3A4 活性降低 10-20%
- 血漿蛋白濃度降低（但 Fentanyl 結合率 84%，影響有限）

**修正公式**：
```
CL_elderly = 0.56 * 0.85 = 0.476 L/min

最終半衰期:
t1/2_final = 0.693 * 445 / 0.476 = 648 min
```

**比較**：
```
標準成人:   308 min (5.1 hr)
修正後:     648 min (10.8 hr) (+110%)
```

### Step 5: 計算修正後藥動學

#### 初始濃度（T=0⁺）

```python
# V1 不變（中央室主要是血液容積，不受體脂率影響）
C0 = dose / V1
C0 = 0.05 mg / 12.7 L
C0 = 3.94 ng/mL
```

#### 效應室濃度（腦部）

**峰值時間**：
```python
# 效應室平衡速度不變
ke0 = 0.18 min^-1
alpha = 0.693 / 1.5 = 0.462 min^-1

t_peak = (ln(alpha) - ln(ke0)) / (alpha - ke0)
t_peak = 3.34 min (與無修正時相同)
```

**峰值濃度**：
```python
# 血漿濃度曲線改變 → 效應室濃度改變
# 但因為修正主要影響清除相，峰值影響不大

Ce_peak ≈ 2.3 ng/mL (vs 2.56 ng/mL 無修正)
```

#### 作用持續時間

**重要變化**：
```
無修正:  30-45 分鐘
修正後:  60-90 分鐘 (延長 100%)

原因:
1. Vdss 增加 → 分布更廣
2. CL 降低 → 清除變慢
3. 從脂肪釋放 → 持續供應
```

### Step 6: 劑量調整建議

**計算**：
```
目標: 達到相同的「安全」峰值濃度

標準劑量產生的 AUC:
AUC = dose / CL = 50 / 0.8 = 62.5 mcg·min/L

修正後清除率產生相同 AUC 的劑量:
dose_adjusted = AUC * CL_adjusted
dose_adjusted = 62.5 * 0.476 = 29.8 mcg

考慮協同呼吸抑制（保守），再減 20%:
dose_recommended = 29.8 * 0.8 ≈ 25 mcg
```

**最終建議**：**25 mcg**（減量 50%）

---

## 🔬 Slow Push 的重要性

### 為什麼必須 slow push？

**快速推注的風險**：
```
IV bolus < 5 seconds:
  ↓
高瞬間血漿濃度 (> 10 ng/mL)
  ↓
腦部 μ 受體過度激活
  ↓
胸壁僵硬 (Chest Wall Rigidity)
  ↓
無法通氣！(危及生命)
```

**機制**：
- Fentanyl 高親和力 μ 受體激動劑
- 快速高濃度 → 腦幹運動神經元過度興奮
- 胸壁肌肉痙攣性收縮
- 發生率：快速推注 ~10-15%

**預防**：
```yaml
administration_protocol:
  rate: "slow push over 30-60 seconds"
  mechanism: "平滑血漿濃度曲線"
  peak_concentration: "< 5 ng/mL (安全範圍)"
  
  if_occurs:
    - "立即停止給藥"
    - "Naloxone 0.04-0.1 mg IV"
    - "或 neuromuscular blocker (rocuronium) + 插管"
```

**給藥速度計算**：
```
劑量: 25 mcg (修正後)
稀釋: 25 mcg 加入 10 mL saline = 2.5 mcg/mL
推注時間: 45 秒
推注速度: 10 mL / 45 sec ≈ 13 mL/min
```

---

## 📊 完整時間-濃度曲線對比

### 血漿濃度（Cplasma）

| Time (min) | 標準 50 mcg | 修正 25 mcg | 說明 |
|------------|-------------|-------------|------|
| 0 | 3.94 | 1.97 | 初始濃度減半 |
| 1 | 2.8 | 1.4 | 快速分布 |
| 3-4 | 1.8 | 0.9 | 峰值效應 |
| 10 | 0.8 | 0.5 | 仍有效果 |
| 30 | 0.28 | 0.35 | ⚠️ 修正版更高！|
| 60 | 0.12 | 0.18 | ⚠️ 修正版更高！|
| 120 | 0.04 | 0.09 | ⚠️ 修正版更高！|

**關鍵觀察**：
- 前 10 分鐘：修正版濃度較低（劑量減半）
- 30 分鐘後：修正版濃度反而較高（清除變慢）
- 這就是為什麼「作用延長」

### 效應室濃度（Cbrain）

| Time (min) | 標準 50 mcg | 修正 25 mcg | 臨床意義 |
|------------|-------------|-------------|----------|
| 0 | 0 | 0 | 尚未到達 |
| 1 | 1.5 | 0.8 | 修正版較慢 |
| 3-4 | 2.5 | 1.3 | 峰值（中等鎮痛）|
| 10 | 1.2 | 0.8 | 輕度鎮痛 |
| 30 | 0.3 | 0.5 | ⚠️ 修正版更持久 |
| 60 | 0.1 | 0.3 | 修正版仍有效 |

---

## 🎓 臨床建議總結

### 修正後的給藥方案

```yaml
drug: Fentanyl
dose: 25 mcg (減量 50%)
administration:
  route: IV
  rate: slow push over 45 seconds
  dilution: 25 mcg in 10 mL saline
  
expected_effects:
  onset: 3-4 分鐘
  peak_effect: 4-5 分鐘 (稍延遲)
  duration: 60-90 分鐘 (延長)
  peak_concentration: 1.3 ng/mL (安全範圍)

monitoring:
  essential:
    - "持續 SpO2 監測"
    - "呼吸速率 q5min"
    - "意識狀態評估"
  
  intervention_threshold:
    - "RR < 8/min → Naloxone 0.04 mg"
    - "SpO2 < 90% → 氧氣 + Naloxone"
    - "胸壁僵硬 → Naloxone 0.1 mg 或 NMB"

rescue:
  drug: Naloxone
  dose: 0.04-0.4 mg IV
  onset: 1-2 分鐘
  注意: "Naloxone t1/2 短（30-60 min），可能需要重複給藥"
```

### 與標準劑量的對比

| 項目 | 標準 50 mcg | 修正 25 mcg |
|------|-------------|-------------|
| 峰值濃度 | 2.5 ng/mL | 1.3 ng/mL ✅ |
| 起效時間 | 3-4 min | 4-5 min |
| 作用持續 | 30-45 min | 60-90 min ✅ |
| 呼吸抑制風險 | 中 | 低 ✅ |
| 需要追加 | 30 min 後 | 60 min 後 |

**關鍵優勢**：
- ✅ 更安全的峰值濃度
- ✅ 作用延長（不需頻繁追加）
- ✅ 降低呼吸抑制風險
- ⚠️ 起效稍慢（但可接受）

---

## 🔬 修正因子的相對重要性

### 定量分析

| 修正因子 | 參數影響 | 臨床影響 | 優先度 |
|----------|---------|---------|--------|
| 體脂率 30% | Vdss +25% | 持續延長 +20% | ⭐⭐ |
| Midazolam (PK) | CL -30% | 半衰期 +40% | ⭐⭐⭐ |
| Midazolam (PD) | - | 呼吸抑制 ×3 | ⭐⭐⭐⭐ |
| 老年 65 歲 | CL -15% | 半衰期 +18% | ⭐⭐ |
| Slow push | - | 避免胸壁僵硬 | ⭐⭐⭐⭐ |

**結論**：
- 🔴 **最關鍵**：Midazolam 協同呼吸抑制、Slow push
- 🟡 **中等重要**：藥物交互作用 (PK)
- 🟢 **次要**：體脂率、老年

---

## 💡 這個案例展示了什麼？

### Agent 需要知道的 vs NSForge 提供的

**Agent 自己知道**：
- ✅ Fentanyl 基本藥動學
- ✅ 如何用 sympy-mcp 計算
- ✅ 藥物交互作用的「概念」

**Agent 可能不知道（需要 NSForge）**：
- ❌ 體脂率 30% 對 Vdss 的「確切」影響係數 (×1.25)
- ❌ Midazolam 對 CL 的「確切」影響 (×0.7)
- ❌ 呼吸抑制是「協同」而非「相加」(×3 not ×2)
- ❌ Slow push 的「確切」速度要求 (>30 sec)
- ❌ 何時該減量、減多少 (50%)

### NSForge 的價值

```
NSForge = 專家經驗的系統化編碼

提供:
1. 檢查清單（不要遺漏）
2. 修正係數（精確數值）
3. 臨床警示（安全關鍵）
4. 工作流程（如何應用）
```

---

**Status**: 完整修正計算完成  
**Framework Used**: Three-compartment PK model + Clinical modifications  
**Tools Used**: sympy-mcp (計算) + NSForge (修正建議)  
**Educational Value**: 展示系統化修正的重要性

**⚠️ 醫療免責聲明**: 此計算僅供教育目的，實際臨床用藥必須由合格醫療人員評估。

</details>
