# 最少還需要量什麼？

從守恆律出發可以建立方程，但同一組觀測可能符合多個狀態。先問目標是否在所有相容狀態都相同，再決定要解方程、增加量測，或保留反例。

## 可重播的雙區熱量例子

同一段時間、同一能量單位。外部淨輸入全部進入核心，唯一內部傳遞由核心到皮膚。core 和 skin 是兩區儲能變化，transfer 是淨傳遞量。這是刻意簡化的合成模型。

```sh
uv run --locked nsforge design <<'JSON'
{"variables":["core","skin","external","transfer"],"laws":{"core_balance":{"core":"1","external":"-1","transfer":"1"},"skin_balance":{"skin":"1","transfer":"-1"}},"observations":{"total":{"core":"1","skin":"1"}},"target":{"transfer":"1"},"candidates":{"core_probe":{"core":"1"},"skin_probe":{"skin":"1"},"external_meter":{"external":"1"}}}
JSON
```

只知道總量時，核心少一單位、皮膚多一單位、外部輸入不變、內部傳遞多一單位，仍滿足兩條守恆式。再測外部輸入只會重複總量。工具列出兩種最小方案，量核心便可用總量減核心，以皮膚儲能變化則直接得到傳遞量。若加入皮膚散熱，必須改寫守恆式重算。

## 兩個通道的波足時差能辨識血管傳遞時間差嗎？

[雙通道合成案例](../examples/design/foot.json)假設兩處壓力波足屬於同一搏，所有差值均取第二通道減第一通道，單位為毫秒。原始時差 `foot` 包含血管傳遞時間差 `vascular`、時鐘偏移差 `clock` 和裝置延遲差 `device`。

```sh
uv run --locked nsforge design < examples/design/foot.json
```

觀測矩陣的秩為 1，仍有兩個不可觀測的方向。工具回傳的 `invisible_delta` 顯示，傳遞時間差增加 1 ms、時鐘偏移差減少 1 ms，原始讀值完全相同。

在這份候選清單內，唯一最小方案同時需要時鐘同步量測 `sync` 與裝置校正量測 `calibration`。把合成讀值代入回傳係數，得到 `vascular = foot − sync − calibration = 18 − 4 − 3 = 11 ms`。對調通道後，結果為 −11 ms。若時鐘已校正，就不能再扣一次偏移差。若能直接獨立量到兩種偏移的總和，只需新增一項量測，見[重播案例](../tests/test_foot_design.py)。工具不檢查兩處是否同搏，也不提供裝置校正資料。

## 同一搏的 QT 能決定 JT 或前向射血量嗎？

兩個合成案例都假設 Q、J、T 三個標記來自同一搏、同一時鐘，按先後排序。以秒記錄時刻，則 `QRS = 1000(J − Q)`、`JT = 1000(T − J)`，兩者相加得到 QT（ms）。前向射血量 `ejected`（mL）另由該搏完整機械窗量得。模型沒有把心電間期換算成血量的方程。

```sh
uv run --locked nsforge design < examples/design/beat-jt.json
uv run --locked nsforge design < examples/design/beat-forward.json
```

- [求 JT](../examples/design/beat-jt.json) 時，QT 同為 340 ms，QRS 與 JT 仍可能分別為 100、240 ms 或 140、200 ms。即使射血量同為 50 mL，仍須補量 `qrsWidth` 才能用 `JT = QT − QRS` 還原目標。
- [求前向射血量](../examples/design/beat-forward.json) 時，已知 QT、QRS，再量 JT 只會重複已有資訊。[重播案例](../tests/test_beat_design.py)固定三個時刻，兩個完整的 ¼ 秒機械窗可分別量到 0 和 50 mL。候選中只有 `forwardVolume` 能分辨兩者。

共同平移三個標記不改變間期，單獨偏移 J 卻能保持 QT 而改變 JT。工具不檢查事件配對。未觀測或尚未結束的機械窗不可填零，也不能直接用兩次 R 峰之間的總量代替指定搏次的輸出。

## 已知三庫血量變化，還需要量哪一條流路？

同一時窗內以 mL 記有向積分量。中心庫向動脈泵出 `P`，動脈向靜脈送出 `D`，靜脈回到中心庫 `R`。輸入 `I` 和流失 `L` 都在靜脈端。三庫變化依序為 `ΔA = P − D`、`ΔV = D − R + I − L`、`ΔC = R − P`。

```sh
uv run --locked --extra inference nsforge infer < examples/infer/loop.json
uv run --locked nsforge design < examples/design/loop.json
```

[有界合成例](../examples/infer/loop.json)給定三庫變化 (2, −1, 0)、輸入 3、流失 2 和 20 ≤ D ≤ 26。當 D 為 23 或 24 時，P 分別為 25 或 26，所以嚴格大於 25 的命題仍未決。

[線性設計](../examples/design/loop.json)只用收支等式。三條內流同增 1 mL 仍保持所有觀測。候選中單獨補量 D 或 R，即可用 `P = ΔA + D` 或 `P = R − ΔC` 還原。重測外部淨量或全庫變化無效。[精確重播](../tests/test_loop_design.py)也核對反向傳輸，並示範一條邊記反時兩庫誤差如何在總帳相消。此結論不涉及給定壓流關係後的動態解唯一性。

## 總肺血量變化能辨識通過肺血管床的血量嗎？

[肺循環合成案例](../examples/design/bed.json)只考慮同一時段內的兩個血液分庫，假設沒有其他支路。所有量均為 mL。`right`、`bed`、`left` 分別為右室射出量、通過肺血管床的血量及左室射出量。肺動脈庫變化量 `pa = right − bed`，肺靜脈庫變化量 `pv = bed − left`。

```sh
uv run --locked nsforge design < examples/design/bed.json
```

若右室射出 8、左室射出 7，總肺血量增加 1。當 `bed` 從 5 增至 6，兩庫變化量由 (+3, −2) 變成 (+2, −1)，總和仍為 1。這正是工具回傳的不可觀測方向。

任選一個分庫量測其變化即可還原 `bed`。量得 `pa` 就用 `left + lung_change − pa`，量得 `pv` 就用 `left + pv`。[重播案例](../tests/test_bed_design.py)核對兩種最小方案，也驗證重測總量仍無法區分兩組狀態。跨時段的讀值不能直接套用。

## 已校準的 EIT 通道能辨識哪一葉的位移？

[五葉合成案例](../examples/design/plane.json)以同一對呼吸狀態之間的體積變化（mL）表示各葉位移，依序為左上、左下、右上、右中、右下。`total` 是獨立量得的五葉位移總和，不能直接用口端潮氣量代替。電阻抗斷層掃描（EIT）的通道已配準，原始阻抗變化（AU）已依已知增益（AU/mL）換到共同的 mL 尺度，以下權重無單位。

```sh
uv run --locked nsforge design < examples/design/plane.json
```

若只知道 `total` 和權重為 (2, 2, 1, 1, 1) 的 `plane`，左上葉增加 10 mL、左下葉減少 10 mL 會保持兩個讀值不變。將權重加倍的 `scaled` 仍看不出差異。唯一能單獨補足左上葉資訊的候選是權重為 (2, 1, 0, 0, 0) 的 `independent`。

以合成讀值代入，`lul = total + independent − plane = 300 + 250 − 450 = 100 mL`。即使用上全部通道，右上葉與右中葉的等量反向變動仍無法分辨。[重播案例](../tests/test_plane_design.py)核對兩種不可觀測方向。這個結論以已知靈敏度為前提，無法藉此校準裝置或驗證配準。

## 如何獨立驗算

令 x 為實向量，每列是線性函數。A 疊合已知定律、已有量測和選用的候選量測，t 是目標列。若 A x = b 有解，任兩個解的差 d 滿足 A d = 0。

* `coefficients` 給出係數 w。逐欄驗算 wᵀA = t，便可用 wᵀb 還原目標。定律的已知右側常數也要乘入。未列出的權重視為零。
* `invisible_delta` 給出原觀測下的 d。逐列驗算 A d = 0、t d = 1，即可構造 x 和 x + d。此處 A 只含原定律與原量測。
* `identified` 表示原資料已足夠。`additional_measurements` 按大小窮舉候選子集，列出第一個可行大小的所有方案。`insufficient_candidates` 再給出用盡候選仍不可區分的 `delta_even_with_all`。秩與未觀測維度均描述原系統。

輸入 1–24 個變數。定律、已有量測各至多 24 列，候選至多 8 列（最多驗 256 個子集）。各組列名不可重複。名稱以英文字母起頭，限英數及底線，最長 48 字元。各列非零，省略係數視為零。係數用字串表示整數、有限小數或正分母分數，每部分至多 12 位。全程以有理數計算。

此命令只檢查結構，沒有傳入 b，不檢查實測一致性、狀態正值、單位、雜訊或個別量測成本。最小指候選中新增列數最少。見證是數學上的狀態差，不能直接當作生理可行的病例。輸出可用算術重驗，形式證明需另核對命題。

## 推導工具的下一步

| 原理 | 想解決的錯誤 | 驗收方式 |
|---|---|---|
| 量綱與尺度對稱 | 換單位改變結論、不同參數組其實等價 | 串接現有 groups，對單位重標度做變形測試，保留不變群與對稱反例 |
| 對偶與穩健估計 | 兩個理論上可行的方案，誤差放大率差很多 | 對每列誤差上界 εᵢ，先驗算 Σᵢ abs(wᵢ) εᵢ 的保守界，再以線性規劃找最小界與對偶見證 |
| 實驗設計與可觀測性 | 不同時間點可能比新增通道更有用 | 對已知線性離散系統展開 C、CF、CF² 各列，以給定成本比較採樣方案，對未觀測方向回放兩條軌跡 |
| 數值分析與反例 | 連續等式在離散化、捨入或截斷後失效 | 分開給出實數定理、有限步誤差界、失敗輸入，先查 proof-search 再補缺口 |

### 如何衡量對通用 agent 的增益

同一模型、時間及工具預算，對照一般程式執行環境與加裝外掛。用保留的合成系統，隨機換名、打亂列、加入冗餘量測與極小非零係數。逐題由獨立有理數秩計算重建全部最小解，再重播每個見證。比較錯判可識別率、最小方案完整率、見證通過率、成本和跨次一致性。先固定評分程式，再解封題目。目前測試以 SymPy 做獨立對照，尚未進行模型對戰。

## 非線性第一步：正值單項式

對嚴格正值、沒有其他邊界限制的變數，可將乘積、商、有理次方的整個識別問題轉到對數空間。各列填入指數。每條定律表示乘積等於已知正值，常數倍率先移到右側。輸入需採一致的基準單位。若方程有解，取底數 2 的對數在整個正值域上是一對一映射，所以結果對此模型是全域的。

例如簡化單室模型 CL = k·V。定律寫成 CL·V⁻¹·k⁻¹ = 1，已知 k，想辨識 CL。

```sh
uv run --locked nsforge design <<'JSON'
{"model":"positive_monomials","variables":["CL","V","k"],"laws":{"identity":{"CL":"1","V":"-1","k":"-1"}},"observations":{"rate":{"k":"1"}},"target":{"CL":"1"},"candidates":{"square_rate":{"k":"2"},"volume":{"V":"1"}}}
JSON
```

回傳 log2_ratio 為 CL、V 各 1，k 為 0。把每個變數乘以 2 的對應次方，得到另一組觀測完全相同、清除率加倍的解。量測 k² 仍然看不出差別。最小方案只有 V，將已知定律右側和兩個量測值各依 powers 取冪後相乘，便重建 CL。

若所有候選仍不足，另回傳 log2_ratio_even_with_all。指數計算全程使用精確分數，不需對資料取浮點對數。含加法、零值、負值、有限生理範圍、噪音或時變 ODE 的問題仍需其他模型。宿主必須先核對前提，禁止以這項結論推斷病人的給藥方式。

### 兩個封閉容積庫的壓差曲線能辨識阻力嗎？

[合成案例](../examples/design/relaxation.json)假設兩庫均在線性工作段，壓力為固定外壓加上超過非應力容積的血量（mL）除以順應性（mL/mmHg）。兩庫之間只有被動阻力 R（mmHg·min/L），沒有外部流入或流出。壓差 d 為第一庫減第二庫的壓力，有號流量為 d/R（L/min）。

```sh
uv run --locked nsforge design < examples/design/relaxation.json
```

以秒計時，令 `Ceq = C₁C₂/(C₁+C₂)`，則 `d′ = −d/τ`、`τ = 60 R Ceq / 1000`。輸入的 `decayTime` 取換算後的數值 `1000τ/60 = R Ceq`，`decayRate` 是這個數值的倒數。只在壓差與流量皆正時使用本例的正單項式模型。

令兩側外壓相等，非應力容積均為零。兩組參數都給出初始壓差 2 mmHg、τ 為 0.3 秒，故整條壓差曲線相同。

| 初始容積（mL） | C₁、C₂（mL/mmHg） | R（mmHg·min/L） | 初始流量（L/min） |
|---|---|---|---|
| 110、90 | 10、10 | 1 | 2 |
| 55、45 | 5、5 | 2 | 1 |

在指定候選中，獨立量到 Ceq 或同一時點的流量，任一項即可還原 R。再提供衰減率仍無法區分兩組。若初始容積和各庫壓力基準也已知，須把新增資訊納入模型。

[精確分數重播](../tests/test_relaxation_design.py)另驗算兩條 R=2 的並聯支路、外壓平移、逆流與零流。以經典四階 Runge–Kutta 推進，步長 0.05 秒的壓差倍率為 26329/31104，步長 0.9 秒卻達 11/8。後者即使兩組數值結果相同且總量守恆，也把真實衰減算成了增長。

### 體重與消失速率足以還原基準清除率嗎？

[合成案例](../examples/design/allometry.json)採用 [Anderson 與 Holford（2008）](https://doi.org/10.1146/annurev.pharmtox.48.113006.094708) 摘要的體型縮放假設。令 s = W/(70 kg)，CL = CLref·s^(3/4)（L/min），V = Vref·s（L）。假設兩個基準值未知，所有量皆正，單室一階消失速率 k = CL/V（min⁻¹）。

```sh
uv run --locked nsforge design < examples/design/allometry.json
```

只量得 s 與 k 時，六個變數的約束秩為 5。取 s 的正四次根 t = 6/5，則清除率倍率為 t³，容積倍率為 t⁴，消失速率倍率為 1/t。基準值 (CLref, Vref) 取 (2, 8) 或 (4, 16) 都得到 k = 5/24 min⁻¹。再量時間常數 1/k 仍無法區分。

在列出的候選中，獨立量得 CL、V、Vref 任一項即可，分別由 CL/t³、kV/t³、k·Vref·t 還原 CLref。[精確分數重播](../tests/test_allometry_design.py)核對三個方案、基準點與兩種體型的倍率。本例未納入成熟度和身體組成，不能用多室模型的終末斜率代替 k。

### 油氣分配係數愈大，最低肺泡分壓就成反比下降嗎？

[合成案例](../examples/design/oil.json)假設油種、溫度、物種、族群、刺激、動作端點、背景用藥和分壓規約一致。油氣分配係數 λ 與 MAC 分率 f 都無量綱。用各自的參照壓 P 求分壓 p = fP，再比較 R = λᵦpᵦ/(λₐpₐ)。所有量均為正，兩個壓力須統一單位。

```sh
uv run --locked nsforge design < examples/design/oil.json
```

已知兩個 λ 和 f 時，參照壓 Pₐ 減半會使 R 加倍，觀測值卻不變。只需補 Pᵦ/Pₐ 就能求 R。若沒有獨立壓力比，則需取得兩個參照壓。重算分率比無法補足資料。

[精確分數重播](../tests/test_oil_design.py)取 λ 為 50、100、200，f 為 0.04、0.02、0.0125。參照壓同為 760 mmHg 時，分壓依次降低，λp 卻為 1520、1520、1900 mmHg。前兩者符合精確反比，第三者只符合下降趨勢。若前兩者參照壓分別改為 400 和 1000 mmHg，分壓變成 16 和 20 mmHg，排序與分率相反。這組例子只檢查數學條件，無法估計經驗相關強度或證明作用機轉。
