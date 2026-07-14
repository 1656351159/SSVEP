# 无外部 Trigger 硬件时的系统验证方案

> 适用场景：只有 Psytech / eego EE225 放大器，没有并行口/光电 trigger 输入。

## 一、先确认放大器本身正常

运行：

```powershell
Set-Location D:\300_konwledge\code\032MetaBCI-master\MetaBCI-master\002ssvepPyqt
.venv\Scripts\Activate.ps1
python scripts\00_probe_eego.py
```

应输出：

```
Amplifiers found: 1
[0] EE225 | serial=unknown
    sampling_rates=[500, 512, 1000, ...]
    reference_channels=64, bipolar_channels=24
```

如果为 0，检查 USB 线、驱动、放大器电源。

## 二、确认真实 EEG 数据流正常

运行：

```powershell
python scripts\05_eego_stream_test.py
```

检查输出：

| 指标 | 正常标准 | 意义 |
|------|----------|------|
| `Counter gaps: 0` | 必须为 0 | USB 传输无丢包 |
| `duplicates: 0` | 必须为 0 | 采样计数器无重复 |
| `Samples received` ≈ 采样率 × 秒数 | 1000 Hz × 10 s ≈ 10000 | 采样率正确 |
| EEG 范围在 ±100 µV 量级 | 正常 EEG 幅度 | 如果全是 0 或极大，检查导联 |

如果这一步正常，说明**放大器、驱动、采集线程都 OK**。

## 三、用自身生理信号做离线验证

### 3.1 闭眼 alpha 测试

1. 戴上电极帽，确保 OZ、O1、O2、PZ 等枕区电极阻抗良好。
2. 静坐，闭眼 20 秒，睁眼 20 秒，重复 3 次。
3. 运行采集脚本记录数据。
4. 用后续分析脚本看 8–12 Hz 功率是否在闭眼时明显增强。

```powershell
python scripts\06_alpha_check.py --file sessions_test\eego_stream_test\real_eeg_sample.hdf5
```

如果闭眼 alpha 明显 > 睁眼 alpha，说明：
- 电极接触良好
- 信号是真实 EEG
- 枕区通道位置正确

### 3.2 眨眼/咬牙伪迹测试

1. 睁眼注视屏幕中央。
2. 连续眨眼 5 次。
3. 咬牙 5 秒。
4. 看波形：眨眼应在前额/枕区看到大幅脉冲；咬牙应看到高频肌电 burst。

## 四、无 hardware trigger 时怎么对齐刺激和 EEG

没有 trigger 输入，只能用**时间戳对齐**：

1. **PsychoPy 刺激进程写事件日志**：每个 trial 的开始时间、目标、频率写入 `stimulus/events.csv`。
2. **EEG 数据带 host_timestamp**：`host_timestamp` 是电脑时间（秒）。
3. **离线对齐**：用两者的时间戳差，把刺激事件对齐到 EEG 样本。

精度：
- 如果刺激和采集都在同一台电脑，时间戳对齐误差约 10–50 ms。
- 对 SSVEP 来说足够做离线分析，但在线识别会有延迟和抖动。

## 五、在线识别能跑吗？

**严格说：没有 trigger，在线识别不完整。**

但可以做一个**伪在线验证**：

1. 运行 PsychoPy 刺激窗口（全屏闪烁）。
2. 同时运行真实 EEG 采集。
3. 刺激进程和 EEG 都记录时间戳。
4. 离线按时间戳切 epoch，跑 FBSCCA 分类。
5. 看指定目标 trial 的预测是否命中该目标。

如果命中率 > 随机水平（1/26 ≈ 3.8%），说明整个 pipeline 基本可用。

## 六、推荐检查顺序

```
1. 探测放大器 → 2. 10 秒 EEG 流检查 → 3. 闭眼 alpha 测试 → 4. 时间戳对齐的刺激+EEG 记录 → 5. 离线分类验证
```

## 七、当前代码里可用的脚本

| 脚本 | 用途 |
|------|------|
| `scripts/00_probe_eego.py` | 枚举放大器 |
| `scripts/05_eego_stream_test.py` | 真实 EEG 流质量检查 |
| `scripts/06_alpha_check.py` | 离线 alpha 功率分析 |
| `scripts/07_pseudoonline_ssvep.py` | 时间戳对齐 + 离线分类验证 |

## 八、下一步需要你自己确认

1. 电极帽是否已戴好？枕区电极（OZ、O1、O2、PZ）阻抗是否 < 10 kΩ？
2. 是否有并行口/LPT 或 USB trigger 盒子？（决定是否能做真正 online）
3. 显示器刷新率是多少？（决定 SSVEP 可用频率，建议至少 120 Hz）

如果只是想先证明"系统能跑"，做完第 1、2、3 步就够了。
