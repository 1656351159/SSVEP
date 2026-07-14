# MetaBCI 与 002ssvepPyqt 逐文件小白指南

> 本文目标是回答“这个文件为什么存在、输入输出是什么、现在要不要读”。“逐文件”覆盖仓库中有学习价值的源码、配置、Demo和测试；缓存、日志、图片、HDF5等生成物按类别说明。

## 1. 先用一句话理解整个项目

MetaBCI把脑机接口拆成三块：`brainda`负责数据和算法，`brainstim`负责给人看刺激，`brainflow`负责实时接收并传递EEG。`002ssvepPyqt`是你的应用，把刺激、eego、分类、记录和界面组合起来。

```text
                       ┌─ datasets：公开EEG怎么读
EEG文件/设备 → brainda ├─ paradigms：怎样切成trial
                       └─ algorithms：怎样预测目标
                                  ↓ prediction
brainstim：显示刺激 ← trial控制 → 002ssvepPyqt：界面与业务
                                  ↑ EEG流
                              brainflow/eego
```

## 2. 根目录文件

| 文件 | 作用 | 小白是否先读 |
|---|---|---|
| `README.md` | 项目首页，介绍三大模块、安装方式、支持的数据集和算法 | 第一个读 |
| `CLAUDE.md` | 给AI/开发者的仓库结构和命令说明，不参与程序运行 | 可作为地图 |
| `pyproject.toml` | 包名、版本、Python版本、依赖分组和构建规则 | 先知道用途 |
| `setup.py` | 兼容旧安装方式，实际配置主要在`pyproject.toml` | 暂不细读 |
| `requirements.txt` | 常规运行依赖列表 | 安装出错时读 |
| `requirements-dev.txt` | 测试、格式检查和文档开发依赖 | 开发时读 |
| `environment.yml` | Conda环境定义 | 用Conda才读 |
| `LICENSE` | GPLv2开源许可证 | 发布/分发前必须了解 |
| `.gitignore` | 告诉Git忽略缓存、环境和生成数据 | 知道即可 |
| `.readthedocs.yaml` | 在线文档构建配置 | 暂不读 |

## 3. `metabci/brainda`：数据与算法

### 3.1 包入口

| 文件 | 作用 |
|---|---|
| `metabci/__init__.py` | MetaBCI Python包的最外层入口 |
| `metabci/brainda/__init__.py` | brainda子包入口 |
| 各目录的`__init__.py` | 把常用类重新导出，允许使用较短的import；通常没有核心算法 |

### 3.2 `datasets`：把不同公开数据变成统一格式

所有具体数据集类都继承`BaseDataset`。共同输出通常是MNE `Raw`，之后交给Paradigm切段。

| 文件 | 对应内容/职责 |
|---|---|
| `datasets/base.py` | 最重要的父类；定义subjects、events、channels、srate以及统一`get_data()`流程 |
| `datasets/tsinghua.py` | 清华Wang2016与BETA SSVEP；当前贯穿案例的核心文件 |
| `datasets/nakanishi2015.py` | 12类SSVEP数据集，目标较少，可作为第二套验证数据 |
| `datasets/xu2018_minavep.py` | 天津大学mVEP/AVEP相关数据 |
| `datasets/alex_mi.py` | Alex运动想象数据 |
| `datasets/bnci.py` | 多个BNCI Horizon公开数据集适配器 |
| `datasets/cho2017.py` | Cho 2017运动想象数据 |
| `datasets/munich2009.py` | 慕尼黑运动想象数据 |
| `datasets/physionet.py` | PhysioNet运动想象/运动执行数据 |
| `datasets/schirrmeister2017.py` | High-Gamma运动数据 |
| `datasets/zhou2016.py` | Zhou 2016运动想象数据 |
| `datasets/cbcic.py` | 中国脑机接口竞赛数据适配器 |
| `datasets/cattan_P300.py` | P300数据集 |
| `datasets/tunerl.py` | TU Berlin ERP/P300相关数据 |
| `datasets/bids.py` | 读取遵循BIDS标准组织的脑电数据 |

学习顺序：`base.py → tsinghua.py`。其他文件先看类名、采样率、事件和`_get_single_subject_data()`即可。

### 3.3 `paradigms`：选择“用哪些数据做什么任务”

Dataset回答“文件里有什么”，Paradigm回答“这次实验取哪些通道、事件和时间段”。

| 文件 | 作用 |
|---|---|
| `paradigms/base.py` | 核心管线：检查数据集、挑通道/事件、切Epoch，并运行hook |
| `paradigms/ssvep.py` | SSVEP任务兼容性定义；当前案例使用 |
| `paradigms/p300.py` | P300/ERP任务 |
| `paradigms/imagery.py` | 运动想象任务 |
| `paradigms/movement_intention.py` | 运动意图相关任务 |
| `paradigms/avep.py` | AVEP视觉范式 |

`get_data()`常见输出：`X[trial, channel, time]`、`y[trial]`和`metadata`表格。

### 3.4 `algorithms/decomposition`：传统BCI算法主力

| 文件 | 作用 | 与当前SSVEP关系 |
|---|---|---|
| `decomposition/base.py` | 滤波器组、参考信号、基础数学工具 | 必读 |
| `decomposition/cca.py` | CCA、SCCA、eCCA、MsetCCA、TRCA等SSVEP方法及滤波器组包装 | 核心必读 |
| `decomposition/tdca.py` | TDCA时延嵌入分类 | 后续比较 |
| `decomposition/sceTRCA.py` | 特定TRCA扩展 | 后续比较 |
| `decomposition/sscor.py` | SSCOR空间滤波 | 了解 |
| `decomposition/dsp.py` | 判别空间模式DSP | 了解 |
| `decomposition/csp.py` | CSP/FBCSP，主要用于运动想象 | 当前跳过 |
| `decomposition/SKLDA.py` | 空间知识LDA相关实现 | 当前跳过 |
| `decomposition/STDA.py` | 时空判别分析 | 当前跳过 |

### 3.5 `algorithms/dynamic_stopping`

| 文件 | 作用 |
|---|---|
| `dynamic_stopping/bayes.py` | 用贝叶斯概率判断是否可以提前结束识别 |
| `dynamic_stopping/ce.py` | 基于分类器输出/置信证据的停止策略 |
| `dynamic_stopping/lda.py` | 基于LDA的动态停止判断 |

它们解决的是EEG识别窗口长度，不是界面随屏幕缩放。当前先做固定窗口，再研究动态停止。

### 3.6 `algorithms/deep_learning`

| 文件 | 作用 |
|---|---|
| `deep_learning/base.py` | 深度网络的共同训练/包装基础 |
| `deep_learning/eegnet.py` | 轻量通用EEGNet |
| `deep_learning/shallownet.py` | ShallowConvNet |
| `deep_learning/deepnet.py` | 更深的EEG卷积网络 |
| `deep_learning/convca.py` | 面向SSVEP的ConvCA |
| `deep_learning/guney_net.py` | Guney SSVEP深度模型 |
| `deep_learning/pretraining.py` | 跨数据/预训练流程 |

这些需要PyTorch、训练集和更多数学基础，两周贯穿案例暂不使用。

### 3.7 其他算法目录

| 文件 | 作用 |
|---|---|
| `manifold/riemann.py` | 协方差矩阵的黎曼几何运算 |
| `manifold/rpa.py` | Riemannian Procrustes Analysis对齐 |
| `transfer_learning/base.py` | 迁移学习共同接口 |
| `transfer_learning/lst.py` | Least-Squares Transformation |
| `transfer_learning/mekt.py` | MEKT跨被试迁移 |
| `transfer_learning/same.py` | SAME人工扩增SSVEP模板 |
| `feature_analysis/time_analysis.py` | 时域特征分析 |
| `feature_analysis/freq_analysis.py` | 频域特征分析 |
| `feature_analysis/time_freq_analysis.py` | 时频分析 |
| `utils/covariance.py` | 协方差估计工具 |
| `utils/model_selection.py` | 留一法、K折索引和随机种子；防止训练测试混淆 |

### 3.8 `brainda/utils`

| 文件 | 作用 |
|---|---|
| `utils/download.py` | 下载数据、缓存路径和代理处理 |
| `utils/io.py` | MATLAB等文件读取帮助函数 |
| `utils/channels.py` | 通道名匹配与选择 |
| `utils/performance.py` | 准确率、ITR等性能计算 |
| `utils/64-channels.loc` | 64导联空间位置数据，不是Python代码 |

## 4. `metabci/brainstim`：刺激显示

| 文件 | 作用 |
|---|---|
| `brainstim/framework.py` | `Experiment`窗口与范式注册/启动框架 |
| `brainstim/paradigm.py` | SSVEP、P300、MI、AVEP刺激对象和逐帧绘制逻辑；当前重点 |
| `brainstim/utils.py` | 刺激布局、事件和辅助工具 |
| `brainstim/inpout32.dll` | Windows并口触发支持的二进制库，不能当源码读 |
| `brainstim/textures/*.png` | 十字、左右手、圆环等范式素材 |

阅读重点是：窗口如何创建、对象如何`draw()`、何时`flip()`、trigger怎样与第一刺激帧同步。

## 5. `metabci/brainflow`：实时数据流

| 文件 | 作用 |
|---|---|
| `brainflow/amplifiers.py` | 放大器/LSL接收、RingBuffer、Marker截取trial |
| `brainflow/workers.py` | 多进程工作器；`pre/consume/post`组成在线算法生命周期 |
| `brainflow/logger.py` | 在线进程统一日志 |
| `brainflow/README.md` | 模块用法说明 |

当前只需理解概念；接eego时再逐行读。

## 6. `demos`：官方示例逐文件索引

### SSVEP重点

| 文件 | 演示内容 |
|---|---|
| `ssvep_demo.py` | Wang2016上比较FBSCCA、FBECCA、DSP、TRCA、TDCA；贯穿案例起点 |
| `FBeCCA.py` | FBECCA及交叉验证 |
| `FBMsCCA.py` | 滤波器组多刺激CCA |
| `FBTRCA.py` | 滤波器组TRCA |
| `FBTDCA.py` | 滤波器组TDCA |
| `sceTRCA.py` | sc-eTRCA |
| `SAME.py` | SAME数据增强 |
| `msSAME_eTRCA.py` | 多刺激SAME与eTRCA组合 |
| `msSAME_TDCA.py` | 多刺激SAME与TDCA组合 |
| `LST.py` | SSVEP跨域LST |
| `performance_demo.py` | 性能评估流程 |

### 动态停止

| 文件 | 演示内容 |
|---|---|
| `dynamic_stopping_demos/bayes_demo.py` | 贝叶斯停止 |
| `dynamic_stopping_demos/ce_demo.py` | CE停止 |
| `dynamic_stopping_demos/lda_demo.py` | LDA停止 |

### 其他范式/算法

| 文件 | 演示内容 |
|---|---|
| `P300_demo.py` | P300分类 |
| `FBCSP.py`、`FBmultiCSP.py` | 运动想象CSP |
| `DCPM.py`、`LDA.py` | ERP/传统分类 |
| `MDRM.py`、`RPA.py` | 黎曼几何 |
| `MEKT.py` | 迁移学习 |
| `deep_learning.py`、`pretraining.py` | 深度学习训练 |

### `brainflow_demos`

| 文件 | 作用 |
|---|---|
| `datasets.py` | 在线Demo使用的数据与常量 |
| `Offline_ssvep.py`、`Offline_mi.py`、`Offline_p300.py` | 各范式离线准备模型 |
| `Online_ssvep.py`、`Online_mi.py`、`Online_p300.py` | 在线工作器和实时预测 |
| `Online_HT.py` | 特定在线处理示例 |
| `tester.py` | 流程测试辅助 |

`brainstim_demos/stim_demo.py`负责演示如何注册并启动刺激范式。

## 7. 根目录测试与文档

| 文件/目录 | 作用 |
|---|---|
| `tests/base_tmpl.py` | 测试模板/共同基类 |
| `tests/test_demo.py` | 基础示例测试 |
| `tests/test_download.py` | 下载逻辑测试 |
| `docs/source/conf.py` | Sphinx文档配置 |
| `docs/source/*.rst` | 模块文档目录页 |
| `docs/source/python_apis/*.rst` | 自动API引用页，本身不实现算法 |
| `docs/Makefile`、`make.bat` | 构建HTML文档 |

## 8. `002ssvepPyqt`：你的执行项目

### 8.1 入口和配置

| 文件 | 作用 |
|---|---|
| `main.py` | 应用入口：发现eego，失败则Mock，创建Controller和主窗口 |
| `requirements.txt` | 002应用依赖 |
| `pyproject.toml` | 002代码格式和类型检查配置 |
| `README.md` | 启动方式和当前边界 |
| `config/app_state.json` | 最近一次界面配置；是运行状态，不是固定源码 |

### 8.2 `core`：共同语言

| 文件 | 作用 |
|---|---|
| `core/types.py` | 全项目的数据类和枚举：设备、实验、trial、刺激项、控制台状态 |
| `core/state_machine.py` | IDLE→DEVICE_READY→SESSION_READY→RUNNING等合法状态转换 |
| `core/channels.py` | eego通道与标准EEG通道名称映射 |

### 8.3 `services`：实际业务

| 文件 | 作用 |
|---|---|
| `services/app_controller.py` | 总协调器，连接UI、设备、EEG、刺激、分类和会话；最大但不是第一阅读入口 |
| `services/stimulus_config.py` | Wang2016频率—相位及刺激映射 |
| `services/stimulus_pages.py` | 12固定槽位的英文/数字页面定义；本轮新增 |
| `services/spelling_state.py` | 当前页面、累积文本、删除/空格/确认等状态；本轮扩展 |
| `services/psychopy_client.py` | 以独立进程启动PsychoPy，通过HTTP配置/控制 |
| `services/classifier_service.py` | FBSCCA、参考信号、置信度和动态停止 |
| `services/eeg_stream_service.py` | 连续接收EEG并放入缓冲区 |
| `services/eego_device_service.py` | 对接ANT Neuro eego SDK |
| `services/mock_device_service.py` | 没设备时生成模拟EEG，必须明确标Mock |
| `services/device_adapter.py` | 把不同设备服务统一成相同接口 |
| `services/recording_service.py` | 保存原始EEG、counter和时间戳 |
| `services/calibration_service.py` | 保存校准trial并训练/生成校准摘要 |
| `services/session_service.py` | 管理实验会话、trial记录和结果 |
| `services/competition_service.py` | 比赛任务流程和计分相关逻辑 |
| `services/persistence.py` | JSON等状态持久化 |
| `services/backend_client.py` | 与可选FastAPI后端通信 |

### 8.4 `stimulus`

| 文件 | 作用 |
|---|---|
| `stimulus/psychopy_stimulus.py` | 正式独立刺激进程：HTTP状态、窗口、自适应布局、逐帧闪烁、cue和trigger |
| `stimulus/__init__.py` | 包标记 |

### 8.5 独立脚本

| 文件 | 作用 |
|---|---|
| `scripts/00_probe_eego.py` | 只探测eego型号、采样率、通道和量程 |
| `01_mock_end_to_end.py` | Mock完整链路冒烟测试 |
| `02_test_stimulus.py` | 从外部进程测试刺激HTTP控制 |
| `02_test_stimulus_inproc.py` | 同进程刺激测试，便于看异常 |
| `03_test_recording.py` | 通过Controller测试记录 |
| `03b_test_recording_standalone.py` | 不依赖完整UI的记录测试 |
| `04_test_calibration.py` | 校准数据保存/训练测试 |
| `05_eego_stream_test.py` | 真实eego数据流和文件保存 |
| `06_alpha_check.py` | 检查真实EEG是否出现合理Alpha频谱 |
| `07_pseudoonline_ssvep.py` | 真实设备采集后的伪在线草稿；不是公开数据回放 |
| `eeg_channel_map.py` | 标准通道与eego编号帮助 |
| `generate_emoji_assets.py` | 生成emoji图片素材 |
| `generate_positive_stimuli.py` | 生成12张积极图片 |
| `run_positive_stimulus.py` | 简单积极图片窗口 |
| `run_positive_stimulus_random.py` | 当前标准trial独立范式入口 |
| `probe_result.json`、`stimulus_status.json` | 脚本输出状态，不是核心源码 |

### 8.6 UI

| 文件 | 作用 |
|---|---|
| `ui/main_window.py` | 主窗口、导航和页面切换 |
| `ui/styles.py` | 全局Qt样式 |
| `ui/pages/home_page.py` | 首页概况 |
| `ui/pages/setup_page.py` | 实验配置与启动 |
| `ui/pages/preflight_page.py` | 启动前设备/刷新率检查 |
| `ui/pages/run_page.py` | 实验运行状态、波形和结果 |
| `ui/pages/result_page.py` | 最终指标和结果展示 |
| `ui/components/common.py` | 通用卡片、标签等控件 |
| `ui/components/waveform_view.py` | EEG波形绘制 |
| `ui/components/electrode_map.py` | 电极状态图 |
| `ui/components/confusion_matrix.py` | 混淆矩阵显示 |

### 8.7 后端

| 文件 | 作用 |
|---|---|
| `backend/main.py` | 可选FastAPI入口 |
| `backend/models.py` | API请求/响应的数据模型 |
| `backend/services.py` | 后端包装本地服务的业务层 |

当前桌面应用可直接运行，不需要先理解后端。

### 8.8 002测试

| 文件 | 作用 |
|---|---|
| `tests/test_basic.py` | 类型、状态机等基础测试 |
| `tests/test_mock_session.py` | Mock会话链路 |
| `tests/test_fbscca_validation.py` | 分类器有效性验证 |
| `tests/verify_real_eeg.py` | 检查真实记录数据 |
| `tests/test_stimulus_pages.py` | 页面、命令和拼写状态测试；本轮新增 |

## 9. 哪些文件不要逐行读

- `__pycache__/*.pyc`：Python缓存，可删除后自动生成；
- `.venv/`、`.eggs/`：第三方依赖和安装缓存；
- `*.log`：运行日志，只在排错时读；
- `assets/**/*.png`、`brainstim/textures/*`：视觉素材，用图片查看器检查；
- `sessions_test/**/*.hdf5`、`calibrations/**/*.hdf5`：EEG二进制数据，要用h5py读取结构；
- `meta.json`、`events.json`、`summary.json`：某次实验的元数据，不是程序逻辑；
- 异常出现的`%SystemDrive%/...SogouInput...bin`：第三方输入法残留路径，不属于MetaBCI业务代码，不应学习或依赖。

## 10. 真正可行的阅读顺序

```text
README.md
→ demos/ssvep_demo.py
→ datasets/base.py + datasets/tsinghua.py
→ paradigms/base.py + ssvep.py
→ decomposition/base.py + cca.py
→ brainstim/paradigm.py + framework.py
→ brainflow/amplifiers.py + workers.py
→ 002/core/types.py + state_machine.py
→ 002/services/stimulus_config.py + stimulus_pages.py + spelling_state.py
→ 002/stimulus/psychopy_stimulus.py
→ 002/services/classifier_service.py
→ 最后读app_controller.py和UI
```

“理解每个文件”不是从第一行硬读到最后一行，而是先知道它在链路中的责任，再跟一个真实案例进入需要的函数。贯穿案例始终使用：Wang2016前12类 → SSVEP Paradigm → FBSCCA → 伪在线结果 → 积极图片窗口。
