# MetaBCI 零基础两周贯穿式学习路线

## 最终成果

用一个案例贯穿整个 MetaBCI：读取清华 Wang2016 的一个受试者、取前 12 个 SSVEP 目标、完成分类，并把每轮真实算法预测显示到 12 目标刺激窗口顶部。这里的“真实”是指预测由公开 EEG 算出，不是随机 Mock；运行方式仍属于数据集伪在线回放，而不是现场采集。

```text
Wang2016 公开 EEG
  → brainda 数据集加载器
  → SSVEP Paradigm 切段
  → FBSCCA 识别
  → 逐 trial 回放
  → brainstim/PsychoPy 窗口显示结果
  → 002ssvepPyqt 负责最终集成
```

## 先认识整个仓库

| 部分 | 一句话作用 | 本案例中的任务 |
|---|---|---|
| `metabci/brainda/datasets` | 把各种公开数据集变成统一对象 | `Wang2016` 下载并读取 `.mat` |
| `metabci/brainda/paradigms` | 从原始 EEG 选择事件、通道和时间段 | `SSVEP` 生成 `X, y, metadata` |
| `metabci/brainda/algorithms` | 特征、分类、迁移学习和动态停止 | 先用 `FBSCCA`，以后比较 TRCA/TDCA |
| `metabci/brainstim` | PsychoPy 实验窗口和刺激范式 | 理解逐帧频率—相位刺激 |
| `metabci/brainflow` | 在线数据流、缓冲区和工作进程 | 最后理解怎样替换公开数据为 eego |
| `demos` | 官方最小用法 | 从 `ssvep_demo.py` 学标准写法 |
| `002ssvepPyqt` | 你的应用层 | 12目标图片、结果框和后续设备集成 |

## 每天三小时的固定方法

1. 45 分钟：读当天概念，只学必要部分；
2. 75 分钟：逐行跟踪当天指定文件；
3. 45 分钟：亲手运行或修改一个参数；
4. 15 分钟：写下“输入、处理、输出、仍不懂的问题”。

每天都必须留下一个可以验证的结果，禁止只看不运行。

## 第一周：看懂 MetaBCI 离线识别链路

### 第 1 天：Python 代码导航

学习列表、字典、函数、类、导入和数组形状。阅读根目录 `README.md`、`metabci/__init__.py` 和 `demos/ssvep_demo.py`，先圈出不懂的词，不钻算法公式。

验收：能指出 Demo 中数据集、范式和算法分别在哪一行创建。

### 第 2 天：NumPy 与 EEG 形状

理解 `shape`、切片、轴和均值。Wang2016 原文件的核心形状是：

```text
[64通道, 1500时间点, 40目标, 6个block]
```

MetaBCI 最后常将数据整理为：

```text
X = [trial, channel, time]
y = 每个 trial 的类别
metadata = 受试者/session/run 等说明
```

验收：能解释 `X[0, 2, :]` 代表什么。

### 第 3 天：Dataset 层

阅读 `metabci/brainda/datasets/base.py`，再读 `datasets/tsinghua.py` 中的 `Wang2016`。理解 `data_path()` 负责下载，`_get_single_subject_data()` 负责转换，`events` 保存类别与时间范围。

只下载 S1，不下载全部受试者。首次运行数据加载时预计下载约 106 MB，并解压到 MNE 数据目录。

验收：能说出采样率、通道数、目标数、每目标 trial 数和刺激时长。

### 第 4 天：Paradigm 层

阅读 `metabci/brainda/paradigms/base.py` 和 `paradigms/ssvep.py`。重点理解：选择九个枕区通道、前 12 个事件，以及刺激后视觉延迟对应的分析区间。

验收：打印 `X.shape`、`y` 的前十项和 metadata 的列名。

### 第 5 天：SSVEP 与 CCA

先理解参考信号包含目标频率的正弦、余弦及其谐波；CCA 比较 EEG 与每组参考信号的相关性。阅读 `algorithms/decomposition/cca.py` 中与 `FBSCCA`、`generate_cca_references` 有关的入口，不要求理解全部线性代数实现。

验收：能解释为什么 10 Hz 目标的参考信号还会包含 20 Hz、30 Hz 等谐波。

### 第 6 天：Filter Bank 与 FBSCCA

理解滤波器组将 EEG 分成多个频段，再加权组合分类分数。跟随 `demos/ssvep_demo.py` 运行一个受试者的 12 类版本。

验收：输出每个 trial 的真值、预测、正确与否，以及最终准确率。

### 第 7 天：训练/测试边界

理解为什么不能在训练数据上报告测试准确率，认识 block 交叉验证。把一个 block 作为测试，其余 block 用于需要训练的算法；FBSCCA 本身主要依赖人工参考信号，也仍应按 trial 顺序独立评估。

验收：生成 12×12 混淆矩阵，找出最容易混淆的频率对。

## 第二周：从离线算法走到刺激与伪在线

### 第 8 天：brainstim 框架

阅读 `metabci/brainstim/framework.py` 和 `brainstim/paradigm.py`。理解 PsychoPy 的 `draw()` 只是准备，`win.flip()` 才把一帧显示到屏幕。

验收：画出创建窗口、创建刺激对象、逐帧更新、翻屏、退出的调用顺序。

### 第 9 天：JFPM 与 60 Hz

跟踪 Wang2016 的前 12 对频率—相位，理解逐帧公式 `sin(2πft + πphase)`。对照 `002ssvepPyqt/services/stimulus_config.py` 与独立刺激脚本。

验收：能解释为什么 8.2 Hz 可由 60 Hz 屏幕上的正弦采样近似呈现，以及为什么仍需检查丢帧。

### 第 10 天：002 刺激窗口

阅读 `scripts/run_positive_stimulus_random.py` 和 `stimulus/psychopy_stimulus.py`。区分提示目标、刺激事件、真值和预测结果。

验收：独立运行窗口，指出 cue、stim、feedback、ITI 四阶段。

### 第 11 天：建立伪在线回放器

先在无窗口模式按 trial 顺序回放：每隔一小段时间取一段公开 EEG，调用模型预测并打印结果。回放器不能读取未来 trial 信息帮助当前预测。

验收：控制台逐轮出现 `trial / target / prediction / correct / processing_ms`。

### 第 12 天：接入顶部结果框

刺激窗口显示当前公开数据 trial 的目标，模型完成预测后才更新顶部框。界面持续显示“公开数据集伪在线”，不能标成真实设备在线实验。

验收：结果框来自模型返回值，不再由随机目标直接赋值。

### 第 13 天：动态窗口概念

用同一 trial 的 0.5、1.0、1.5、2.0 秒数据分别预测，观察准确率—时间权衡；再阅读 `metabci/brainda/algorithms/dynamic_stopping` 的三个 Demo。此阶段只研究，不立即套进正式范式。

验收：画出窗口长度与准确率的表，并能解释动态停止为何需要置信度和最大时限。

### 第 14 天：完整复现和口头讲解

从新终端开始独立完成一次流程，并讲清楚：Dataset 怎样读取、Paradigm 怎样切段、FBSCCA 怎样识别、brainstim 怎样闪烁、002 怎样集成、公开数据回放与真实 eego 在线的区别。

验收：形成一份运行记录，包含环境、参数、数据来源、准确率、失败案例和下一步。

## 实现顺序（必须保持）

1. `01_wang2016_inspect.py`：只加载 S1 前 12 类并打印结构；
2. `02_wang2016_fbscca.py`：离线预测与准确率；
3. `03_wang2016_replay_console.py`：控制台逐 trial 伪在线；
4. `04_wang2016_replay_stimulus.py`：刺激窗口和顶部算法结果；
5. 比较不同数据窗口；
6. 最后才研究 eego 替换公开数据源。

每一步通过后再进入下一步。这样出错时能准确知道问题在下载、切段、算法、回放还是界面。

## 公开数据回放的科学边界

- 它验证的是 MetaBCI 软件闭环和算法，不验证积极图片的诱发效果；
- EEG 真值来自 Wang2016 原始 JFPM 字符刺激，不是当前图片刺激；
- 当前窗口只是在时间上演示对应 trial，不能声称重新生成了该 EEG；
- 评价当前积极图片必须以后用同一范式重新采集真实受试者数据；
- 训练集和测试集必须分开，并记录受试者、block、通道、时间窗和随机种子。

## 第一阶段暂时不学的内容

深度学习、迁移学习、运动想象、P300、数据库、完整 PyQt 页面和真实设备驱动暂时跳过。两周的重点不是“看遍每个文件”，而是通过一个完整案例真正理解 MetaBCI 三个核心模块如何协作。
