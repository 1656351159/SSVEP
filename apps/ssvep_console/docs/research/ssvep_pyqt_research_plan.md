# 002ssvepPyqt 现状调研与 eego 接入执行方案

> 日期：2026-07-10  
> 目标：把 002ssvepPyqt 从 Mock/UI 原型改造成能读取真实 PsyTech eego（序列号 300068）并完成在线 SSVEP 字母识别的科研控制台。  
> 范围：只读调研，未修改源码，未运行代码。  

---

## 一、核心结论（TL;DR）

当前 `002ssvepPyqt` 是一个**可用的 UI/状态机/Mock 骨架**，但**不能用于真实实验**。

| 维度 | 当前状态 | 是否可用 |
|------|----------|----------|
| PyQt 控制台、状态机、页面跳转 | 已实现 | 可用 |
| 刺激映射（Wang2016 前 26 组 A–Z） | 已实现 | 可用 |
| PsychoPy 刺激脚本 | 已写出，未经验证 | 待验证/修改 |
| 真实 eego 读取 | 纯 Mock | **必须重写** |
| 在线分类算法 | 随机生成 | **必须重写** |
| 刺激/EEG/trigger 同步 | 各自独立运行 | **必须打通** |
| 自由拼写闭环 | 随机字符 | **必须重写** |

`timeflux_eego-master` 已经提供了可用的 eego Python binding、实机采集示例和连续 SSVEP 分析原型，这是本次真实信号接入的最直接依据。

---

## 二、002ssvepPyqt 现状审计

### 2.1 文件结构

```text
002ssvepPyqt/
├── core/                    # 类型定义、状态机
│   ├── types.py             # ConsoleState, ExperimentConfig, TrialResult 等
│   ├── state_machine.py     # 实验生命周期状态机
│   └── channels.py          # 64 导电极定义（复制自 eego_online_viewer）
├── services/                # 服务层（当前几乎全是 Mock）
│   ├── mock_device.py       # Mock 设备发现/连接/质量
│   ├── mock_eeg.py          # Mock 波形（QThread 用法有误）
│   ├── mock_session.py      # Mock trial + 随机预测/拼写
│   ├── app_controller.py    # 控制器：状态、定时器、PsychoPy 客户端
│   ├── psychopy_client.py   # HTTP 客户端控制独立 PsychoPy 进程
│   ├── psychopy_runner.py   # 已废弃占位
│   ├── stimulus_config.py   # Wang2016 A–Z 映射
│   ├── backend_client.py    # 可选 FastAPI 后端客户端
│   └── persistence.py       # JSON 状态持久化
├── stimulus/
│   └── psychopy_stimulus.py # 独立 PsychoPy 刺激进程 + HTTP 控制
├── backend/                 # FastAPI Mock 后端
│   ├── main.py
│   ├── models.py
│   └── services.py
├── ui/                      # PySide6 页面与组件
└── tests/test_basic.py      # 仅覆盖状态机/Mock
```

### 2.2 已可用部分

1. **类型与状态机**：`core/types.py` 和 `state_machine.py` 定义清晰，可直接复用。
2. **刺激映射**：`stimulus_config.py` 的 Wang2016 前 26 组映射正确。
3. **UI 框架**：5 个页面、波形、电极图、混淆矩阵已实现，适合科研控制台。
4. **PsychoPy 独立进程思路**：`psychopy_client.py` + `stimulus/psychopy_stimulus.py` 架构正确，但实现细节需大修。
5. **FastAPI 后端接口雏形**：`backend/` 目录可作为真实后端 API 的骨架。

### 2.3 不可用/需重写部分

| 文件 | 问题 | 处理方式 |
|------|------|----------|
| `mock_device.py` | 写死 Mock，无真实 eego | 替换为 `EegoDeviceService` |
| `mock_eeg.py` | 随机正弦，且 `QThread.start()` 被覆盖，实际在主线程跑 | 替换为真实采集订阅 |
| `mock_session.py` | `tick()` 随机生成 trial 和预测 | 替换为事件驱动 + 真实分类器 |
| `psychopy_stimulus.py` | 刷新率硬编码 60；试次结构固定；自由拼写无目标更新；暂停逻辑会跳过事件 | 重写刺激主循环 |
| `app_controller.py` | 1.5s 定时器与刺激不同步；target 只配置一次 | 重写调度逻辑 |
| `backend/services.py` | 仍是 Mock | 替换为真实设备/算法服务 |

---

## 三、MetaBCI 在线 SSVEP 可复用能力

### 3.1 刺激范式

- `metabci/brainstim/paradigm.py`：`sinusoidal_sample(freqs, phases, srate, frames, stim_color)` 生成逐帧颜色。
- `demos/brainstim_demos/stim_demo.py`：标准 PsychoPy 刺激流程。
- `001ssvep/stimulus/runner.py`：更接近本项目需求，已区分 cue/rest/stimulation/feedback，使用 `callOnFlip` 首帧 trigger。

### 3.2 分类算法

MetaBCI 算法接口统一为 sklearn 风格：

```python
from metabci.brainda.algorithms.decomposition import (
    FBSCCA, FBTRCA, FBTDCA, generate_filterbank, generate_cca_references
)
from mne.filter import resample

# 训练
freqs = [m.frequency_hz for m in mapping]  # 26 个频率
phases = [m.phase_pi for m in mapping]
Yf = generate_cca_references(freqs, srate=256, T=0.5, phases=phases, n_harmonics=5)
model = FBSCCA(filterbank, filterweights=filterweights)
model.fit(X_train, y_train, Yf=Yf)

# 在线预测
X = data[np.newaxis, :, :]          # (1, n_channels, n_samples)
X = resample(X, up=256, down=srate) # 重采样到 256 Hz
X = X - np.mean(X, axis=-1, keepdims=True)
X = X / np.std(X, axis=(-1, -2), keepdims=True)
pred = model.predict(X)[0]
```

- `FBSCCA` 无需训练数据，适合首版快速打通。
- `FBTRCA/FBTDCA` 需要校准数据，准确率更高，后续迭代加入。

### 3.3 在线示例

`demos/brainflow_demos/Online_ssvep.py`：

- 使用 `BaseAmplifier` + `ProcessWorker` + `Marker`。
- 按 trigger 事件切片，调用 `model_predict`。
- 通过 LSL 输出预测结果。

但 `BaseAmplifier` 默认取样本最后一列作为事件，而 eego 最后两列为 `trigger, counter`（trigger 是倒数第二列），因此**不能直接继承**，需自己实现事件切片。

---

## 四、eego SDK 与硬件接入路径

### 4.1 设备信息

- 型号：Psytech eego
- 品牌：PsyTech
- 序列号：300068
- SDK：`eego-SDK.dll`（Windows 64bit）
- Python binding：`timeflux_eego-master/eego/glue.cp311-win_amd64.pyd`
- 推荐 Python：3.11（已有对应 pyd）

### 4.2 可用型号与通道

`timeflux_eego-master/eego/sdk.py` 定义：

```python
EegoAmplifiers = {
    "EE211": (n_ref=64, n_bip=0),
    "EE212": (n_ref=32, n_bip=0),
    "EE213": (n_ref=16, n_bip=0),
    "EE214": (n_ref=32, n_bip=24),
    "EE215": (n_ref=64, n_bip=24),
    "EE221": (n_ref=16, n_bip=0),
    "EE222": (n_ref=32, n_bip=0),
    "EE223": (n_ref=32, n_bip=24),
    "EE224": (n_ref=64, n_bip=0),
    "EE225": (n_ref=64, n_bip=24),
    "EE410": (n_ref=8,  n_bip=0),
    "EE411": (n_ref=8,  n_bip=0),
    "EE430": (n_ref=8,  n_bip=0),
}
```

实际通道数和采样率需通过 SDK 实机枚举。

### 4.3 数据流格式

```text
[reference_channels] + [bipolar_channels] + [trigger] + [sample_counter]
```

- EEG 单位：Volt，显示时转 μV（×1e6）。
- trigger：事件编号，**不能和 EEG 一起做单位缩放**。
- counter：设备样本计数，用于检测丢样/重复/回绕。

### 4.4 可直接复用的代码

| 文件 | 复用内容 |
|------|----------|
| `eego/sdk.py` | DLL 路径查找、放大器型号配置、mask 生成 |
| `eego_record.py` | 连接、打开 stream、`get_data()` 读取模式 |
| `eego_online_viewer.py` | 64 导名称/坐标、9 通道 SSVEP 默认选择、模拟/真机切换 |
| `ssvep_online_analyzer.py` | 连续滑窗 FBSCCA 接口，可作为分类服务起点 |

---

## 五、推荐架构

```text
┌──────────────────────────────────────────────┐
│           PySide6 科研控制台                  │
│  设备连接 · 被试配置 · 波形 · 准确率 · 拼写    │
└──────────────┬───────────────────────────────┘
               │ Qt Signals / FastAPI WebSocket
┌──────────────▼───────────────────────────────┐
│           AppController / Backend            │
│  状态机 · 会话管理 · 数据记录 · 指标统计       │
└───────┬──────────────────────┬───────────────┘
        │                      │
┌───────▼──────┐      ┌────────▼────────┐
│ eego 采集线程 │      │ PsychoPy 刺激进程 │
│ 读取/缓冲/质控 │      │ 全屏闪烁 · trigger  │
└───────┬──────┘      └────────┬────────┘
        │                       │
        └───────┬───────────────┘
                │
        ┌───────▼────────┐
        │ 事件切片/分类器 │
        │ FBSCCA/FBTRCA/FBTDCA
        └───────┬────────┘
                │
        ┌───────▼────────┐
        │  预测结果回调    │
        │  拼写/统计/存储  │
        └────────────────┘
```

---

## 六、执行方案与任务拆分

### 阶段 0：环境固定与实机枚举（建议立刻做）

目标：确认 Python、DLL、pyd、MetaBCI 能连上真实 eego。

1. **固定 Python 3.11 环境**
   - 在 `002ssvepPyqt` 下新建 `.venv` 或复用已有环境。
   - 安装依赖：
     ```powershell
     py -3.11 -m venv .venv
     .venv\Scripts\Activate.ps1
     py -m pip install --upgrade pip
     py -m pip install -r requirements.txt
     py -m pip install -e ../..        # MetaBCI editable
     py -m pip install frozendict       # eego binding 需要
     ```
2. **实机枚举脚本**
   - 写一个最小脚本 `scripts/00_probe_eego.py`，输出：
     - 放大器型号、序列号、固件版本
     - 支持的采样率列表
     - reference/bipolar 通道数
     - 可用量程
   - 运行并记录结果。

验收标准：能在控制台看到型号和序列号 300068，确认采样率可用 512/1000/1024 等。

### 阶段 1：真实 eego 设备服务

目标：替换 `MockDeviceService`，实现真实设备发现/连接/读取。

新增/修改文件：

```text
services/
├── device_adapter.py        # 抽象接口
├── eego_device_service.py   # 真实 eego 实现
└── mock_device_service.py   # 保留，用于无设备调试
```

关键行为：

- `discover()`：枚举放大器，返回 `DeviceCapabilities`（含真实型号、序列号、采样率、通道数、量程）。
- `connect(cap)`：配置 mask、量程，打开 stream，返回 `DeviceQuality`。
- `read_chunk()`：非阻塞读取当前可用样本，拆分为 EEG/trigger/counter。
- `disconnect()`：关闭 stream，释放资源。
- counter 质控：检测 gap、duplicate、回绕。

### 阶段 2：真实 EEG 流与波形

目标：替换 `MockEEGService`，让波形来自真实设备。

- 把采集放到独立 `QThread`（真正使用 `QThread.run()` 事件循环，不要覆盖 `start()`）。
- 每读取一 chunk，按 display_rate（如 100 Hz）降采样后通过 Signal 发给 UI。
- 同时把原始数据推入 ring buffer，供分类器使用。

### 阶段 3：刺激主循环重构

目标：让 PsychoPy 刺激与试次状态机统一。

修改 `stimulus/psychopy_stimulus.py`：

- 启动时实测 `win.getActualFrameRate()`，据此生成刺激帧。
- 支持两种模式：
  - **cued_evaluation**：每试次随机目标，cue → rest → flicker → feedback。
  - **free_spelling**：无 cue，持续 flicker，等待外部输入确认。
- 首帧 `callOnFlip` 发送硬件 trigger（code = target_id + 1 或 30）。
- 暂停时保持窗口但停止 flicker，不退出进程。
- 记录每帧间隔、掉帧数、实际刷新率到日志文件。

### 阶段 4：事件切片与分类服务

目标：用 trigger 切 epoch，调用 MetaBCI 算法。

新增 `services/classifier_service.py`：

- 监听 trigger 事件（来自 eego 数据流）。
- 检测 trigger 上升沿，按视觉延迟截取 epoch。
- 通道选择、降采样、去均值、归一化。
- 调用 `FBSCCA` 预测，返回 label / confidence / decision_ms。
- 低置信度时拒识（rejection）。

### 阶段 5：自由拼写闭环

目标：把分类结果接入拼写状态。

- 拼写模式不显示 accuracy/bAcc，只显示字符/分钟、拒识率。
- 每个 accepted 字符写入 `spelled_text`。
- 保留空格、删除、清空、确认按钮。
- 拼写 trial 不生成 correct 标记。

### 阶段 6：数据记录

目标：保存可复现的科研数据。

- 保存原始 EEG（含 trigger/counter）。
- 保存刺激日志（frame_intervals, events, mapping）。
- 保存 trial 结果（target, predicted, confidence, accepted, timestamp）。
- 建议格式：
  - EEG + trigger/counter：`*.fif`（MNE）或 BDF
  - 事件/结果：`*.json`/`*.csv`

### 阶段 7：后端替换（可选但推荐）

目标：让 `backend/` 真正接入 eego/分类器。

- `backend/services.py` 中 `DeviceService`/`SessionService`/`WaveformService` 不再调用 Mock。
- 通过 WebSocket 推送真实波形和状态。
- UI 默认走 backend_client（可用本地 FastAPI），也保留本地直连模式。

---

## 七、第一步立即执行的命令清单

以下命令用于阶段 0，确认环境能连上 eego：

```powershell
# 1. 切换到项目目录
Set-Location D:\300_konwledge\code\032MetaBCI-master\MetaBCI-master\002ssvepPyqt

# 2. 创建 Python 3.11 环境
py -3.11 -m venv .venv

# 3. 激活
.venv\Scripts\Activate.ps1

# 4. 升级 pip
py -m pip install --upgrade pip

# 5. 安装 PyQt 控制台已有依赖
py -m pip install -r requirements.txt

# 6. 安装 MetaBCI（editable，从项目根）
py -m pip install -e ..

# 7. 安装 eego binding 需要的 frozendict
py -m pip install frozendict

# 8. 安装算法依赖
py -m pip install numpy scipy scikit-learn mne joblib

# 9. 验证 eego 枚举
py -c "import eego; print(eego.sdk.default_dll()); f = eego.glue.factory(eego.sdk.default_dll(), None); print([str(a) for a in f.amplifiers])"
```

如果第 9 步能看到放大器列表，说明硬件接入路径已通。

---

## 八、风险与依赖

| 风险 | 影响 | 缓解措施 |
|------|------|----------|
| Python 3.14 无对应 eego pyd | 无法导入 eego | 固定 Python 3.11 |
| trigger 接入方式未知 | 刺激与 EEG 无法同步 | 联系设备管理员确认 trigger 输入硬件 |
| 刷新率不是 60 Hz | 刺激频率偏差 | 实测 `getActualFrameRate()` 并动态生成帧 |
| 模型未校准 | 识别准确率低 | 先跑 FBSCCA 无训练方案，再采集校准数据训练 FBTRCA/FBTDCA |
| PySide6 与 PsychoPy 窗口冲突 | 两者可能抢 GPU/屏幕 | PsychoPy 作为独立子进程，通过 HTTP 控制 |
| 环境依赖复杂 | 后续迁移困难 | 固定 requirements.txt + 记录 Python/库版本 |

---

## 九、验收标准（最终目标）

1. 能发现型号 Psytech eego、序列号 300068。
2. 能读取真实 EEG 并在 UI 显示波形。
3. PsychoPy 刺激能按 Wang2016 前 26 组频率/相位全屏闪烁。
4. 每个刺激试次首帧发送 trigger，eego 数据流中能看到对应 trigger 事件。
5. 按 trigger 切片后，FBSCCA 输出 26 类预测结果。
6. 指定目标评测模式能计算 accuracy / balanced accuracy / ITR。
7. 自由拼写模式能把预测字符写入文本区。
8. 实验数据（EEG + trigger/counter + 刺激日志 + trial 结果）可保存。

---

## 十、相关文件绝对路径

- PyQt 项目：`D:\300_konwledge\code\032MetaBCI-master\MetaBCI-master\002ssvepPyqt`
- MetaBCI 主库：`D:\300_konwledge\code\032MetaBCI-master\MetaBCI-master`
- timeflux_eego：`D:\300_konwledge\code\032MetaBCI-master\MetaBCI-master\timeflux_eego-master`
- eego SDK Python binding：`D:\300_konwledge\code\032MetaBCI-master\MetaBCI-master\timeflux_eego-master\eego`
- 师哥实机采集示例：`D:\300_konwledge\code\032MetaBCI-master\MetaBCI-master\timeflux_eego-master\eego_record.py`
- 师哥在线 viewer：`D:\300_konwledge\code\032MetaBCI-master\MetaBCI-master\timeflux_eego-master\eego_online_viewer.py`
- 师哥 SSVEP 分析器：`D:\300_konwledge\code\032MetaBCI-master\MetaBCI-master\timeflux_eego-master\ssvep_online_analyzer.py`
- 本调研报告：`D:\300_konwledge\code\032MetaBCI-master\MetaBCI-master\002ssvepPyqt\docs\research\ssvep_pyqt_research_plan.md`
