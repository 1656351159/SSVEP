# SSVEP PyQt 控制台

基于 PySide6 + PsychoPy 的 SSVEP 刺激与实验控制台，支持积极图片刺激、静态标签定位、顶部输出框与 Mock/真实 EEG 设备。

## 技术栈

- Python 3.11+
- PySide6（主控制台 UI）
- PsychoPy（独立刺激窗口）
- NumPy / SciPy / scikit-learn / MNE
- MetaBCI（FBSCCA / FBTRCA / FBTDCA 分类器）

## 安装依赖

```powershell
# 在工作区根目录（包含 tools/ 文件夹）打开 PowerShell 后执行：
py -3.11 -m venv .venv
.\tools\setup.ps1
```

> 若使用本地 MetaBCI 源码，请根据实际路径调整 `requirements.txt` 中的 `-e` 安装项。

## 启动方式

```powershell
# 无硬件模拟运行
.\tools\run_mock.ps1

# 自动连接 eego，未发现设备时回退到模拟模式
.\tools\run.ps1
```

在“设备与设置”页：
1. 选择刺激类型为“图片文件夹”。
2. 图片目录填入 `assets/stimuli/positive/`。
3. 点击“跳过检查，直接开始”即可进入刺激范式预览。

## 项目结构

```text
.
├── main.py                  # 入口
├── requirements.txt
├── pyproject.toml           # black / isort / mypy 配置
├── assets/                  # 刺激图片（积极图片、emoji）
├── backend/                 # FastAPI 后端（可选，用于真实后端模式）
├── config/                  # 运行时状态持久化（不提交）
├── core/                    # 类型、状态机、通道数据
├── docs/                    # 调研与方案文档
├── scripts/                 # 工具脚本（生成图片、测试、伪在线等）
├── services/                # 设备、EEG、会话、PsychoPy 控制
├── stimulus/                # PsychoPy 刺激渲染
├── tests/                   # 单元与集成测试
└── ui/                      # PySide6 窗口、页面、组件
```

## 当前功能

- 积极图片（笑脸、太阳、爱心、奖杯等）以 SSVEP 频率闪烁。
- 每个刺激下方显示静态 A/B/C/D... 标签，用于定位。
- 顶部输出框实时显示解码结果。
- 支持 Mock 数据运行，无需真实脑电设备即可预览范式。
- 状态机：IDLE → DEVICE_READY → SESSION_READY → RUNNING → PAUSED → FINISHED。

## 模拟数据标识

窗口左上角、设备卡片和状态栏持续显示「模拟数据」标识，避免误将 Mock 数据当作科研真值。

## 与 MetaBCI 的关系

- 不修改 `dependencies/metabci` 和 `dependencies/timeflux_eego` 中的原有代码。
- 算法侧直接复用 MetaBCI 的 `FBSCCA/FBTRCA/FBTDCA`、`generate_filterbank`、`generate_cca_references` 以及 Wang2016 40 目标频率/相位配置。

## 窗口尺寸规则

- 主窗口默认 1440×900，支持最大化。
- 宽度 ≥ 1100：左侧导航完整显示。
- 宽度 800–1099：左侧导航缩为图标。
- 宽度 < 800：仅允许查看配置和历史，禁止开始正式实验。
