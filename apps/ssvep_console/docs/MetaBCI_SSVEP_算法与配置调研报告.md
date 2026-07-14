# MetaBCI SSVEP 算法与配置调研报告

> 来源：自动调研 MetaBCI-master 与 timeflux_eego-master 相关模块  
> 日期：2026-07-09  
> 用途：为 002ssvepPyqt PyQt 控制台对接 MetaBCI 算法提供依据

## 1. 文件清单与核心作用

| 文件路径 | 核心作用 |
|---|---|
| `metabci/brainda/paradigms/ssvep.py` | `SSVEP` Paradigm 类，仅校验 `dataset.paradigm == "ssvep"`，作为 `BaseParadigm` 子类存在。 |
| `demos/ssvep_demo.py` | 离线 SSVEP 分类演示，使用 `Wang2016` 数据集对比 `FBSCCA/FBECCA/FBDSP/FBTRCA/FBTDCA`。 |
| `demos/brainflow_demos/Online_ssvep.py` | NeuroScan 在线反馈演示，从 `.cnt` 训练 `FBTDCA`，通过 LSL 输出预测标签。 |
| `metabci/brainstim/paradigm.py` | 刺激界面类，含 `SSVEP` 视觉刺激配置（频率/相位/颜色序列），依赖 PsychoPy。 |
| `metabci/brainstim/framework.py` | `Experiment` 类，管理窗口创建、paradigm 注册与主循环。 |
| `metabci/brainda/datasets/tsinghua.py` | `Wang2016/BETA` 数据集定义，含 40 目标频率、相位、事件编码。 |
| `metabci/brainflow/amplifiers.py` | 在线放大器基类、`RingBuffer`、`Marker`、`NeuroScan`、`LSLapps` 等。 |
| `timeflux_eego-master/ssvep_online_analyzer.py` | 无训练滑动窗口在线分析器，基于 `FBSCCA`，用于 eego 实时预览。 |

## 2. SSVEP 刺激频率/相位配置

### 2.1 Wang2016 40 目标方案

频率 8.0–15.8 Hz，步进 0.2 Hz；相位以 `0, 0.5, 1.0, 1.5`（弧度，乘以 π）循环排列。

### 2.2 选取 26 个目标

直接取前 26 组频率/相位，并绑定 A–Z：

```python
symbols = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
freqs = WANG2016_FREQS[:26]
phases = WANG2016_PHASES[:26]
```

### 2.3 刺激颜色序列

`SSVEP.config_color` 使用 `sinusoidal_sample` 按刷新率生成每帧颜色。

## 3. 信号预处理流程

| 步骤 | 操作 |
|---|---|
| 通道选择 | `PZ, PO5, PO3, POZ, PO4, PO6, O1, OZ, O2` |
| 降采样 | 通常到 250 Hz 或 256 Hz |
| 滤波 | 带通滤波器组（FBSCCA）或自定义 data_hook |
| 去均值 | `X - mean(X, axis=-1)` |

## 4. 特征提取与分类算法接口

统一 sklearn 风格：

```python
from metabci.brainda.algorithms.decomposition import (
    FBSCCA, FBTRCA, FBTDCA, generate_filterbank, generate_cca_references
)

Yf = generate_cca_references(freqs, srate, duration, phases, n_harmonics)
model = FBSCCA(filterbank, filterweights=filterweights)
model.fit(X_train, y_train, Yf=Yf)
pred = model.predict(X_test)
```

| 算法 | 是否需要校准 |
|---|---|
| FBSCCA | 否 |
| FBECCA | 是 |
| FBTRCA | 是 |
| FBTDCA | 是 |
| FBDSP | 是 |

## 5. 分类器训练与预测

- 模型可用 `joblib` 保存/加载。
- 在线预测时单条样本需扩展 batch 维度：`data[np.newaxis, ...]`。

## 6. Trial/Epoch 数据组织

- 离线：`X (n_trials, n_channels, n_samples)`，`y (n_trials,)`。
- 在线：`Marker` 按 trigger 缓存并倒计时返回完整 trial；`patch_size` 支持动态停止。

## 7. 可复用与需改造

| 可直接复用 | 需改造 |
|---|---|
| `FBSCCA/FBTRCA/FBTDCA` 及 `generate_*` 工具 | `brainstim/paradigm.py` 依赖 PsychoPy，PyQt 需自行实现闪烁渲染 |
| `BaseParadigm` + `SSVEP` paradigm | `brainstim/framework.py` 替换为 PyQt 主窗口/多屏管理 |
| `Wang2016/BETA` 频率相位定义 | GUI 组件用 PyQt 重写 |
| `Marker` + `RingBuffer` | 根据 eego/LSL 修改 `recv` 与 trigger 列解析 |
| `ssvep_online_analyzer.py` | `Online_ssvep.py` 的 LSL 反馈替换为 eego 接口 |

## 8. 与 eego 数据对接注意事项

- 数据流最后一列通常为 trigger/event；eego 最后两列为 `trigger, counter`。
- `ch_ind` 不应包含 trigger/counter 列。
- eego 常见采样率 512/1024 Hz，算法目标采样率建议固定为 256 Hz。
- 在线高频率 trial 时需注意 `Marker` 的 `new_key` 唯一化。

## 9. PyQt 控制台对接点

`services/stimulus_config.py` 已按 Wang2016 前 26 组实现 A–Z 映射。后续真实后端可替换为直接读取 `metabci.brainda.datasets.tsinghua.Wang2016` 的频率/相位接口。

