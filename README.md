# EEGO + MetaBCI SSVEP 在线识别

基于 PsyTech eego EE225 和 MetaBCI 的 SSVEP 在线识别程序。

```text
SSVEP刺激 → EEGO采集64导脑电 → 提取有效数据
          → MetaBCI FBSCCA识别 → 界面显示并保存结果
```

当前版本已经完成最小双进程闭环和 Mock 验证，下一步是 EE225 实机与真实被试验收。

## 当前状态

- 12个积极图片刺激目标；
- 刺激进程与采集识别进程分离；
- 刺激开始发送 `START(2)`，停止发送 `STOP(1)`；
- 1000 Hz采集，跳过140 ms视觉延迟，截取2秒数据；
- 9个枕区通道重采样到250 Hz；
- 使用 MetaBCI `FBSCCA`、5次谐波完成识别；
- 界面显示最近10条结果，磁盘保存全部结果；
- 已通过18项自动测试和11轮Mock双进程测试；
- 尚未完成 EE225 实机、真实被试和硬件TTL验证。

真实结果来源应为 `EEGO_METABCI_FBSCCA`。`MOCK_METABCI_FBSCCA` 只表示模拟数据。

## 快速开始

要求：Windows 64位、Python 3.11。实机运行还需要 EE225（序列号 `300068`）及可用的 eego SDK。

```powershell
# 在项目根目录打开PowerShell
py -3.11 -m venv .venv
.\tools\setup.ps1
```

先运行测试和Mock模式：

```powershell
.\tools\test.ps1
.\tools\run_mock.ps1 --windowed --trials 2
```

连接EEGO后运行：

```powershell
.\tools\run.ps1
```

常用参数：

```powershell
.\tools\run.ps1 --screen 1
.\tools\run.ps1 --windowed --trials 12
```

默认持续运行，按 `ESC` 或 `Q` 正常退出并保存数据。脚本不依赖固定盘符，项目移动后只需重新创建虚拟环境。

## 程序结构

当前正式入口是 `apps/ssvep_online`：

| 文件 | 作用 |
|---|---|
| `main.py` | 启动两个进程，管理参数和退出 |
| `stimulus.py` | 显示SSVEP范式和最近10条结果 |
| `worker.py` | EEGO采集、事件对齐、数据截取和识别 |
| `algorithm.py` | MetaBCI FBSCCA封装 |
| `config.py` | 频率、相位、时间和通道配置 |
| `protocol.py` | 两个进程之间的消息格式 |
| `storage.py` | HDF5、事件、结果和会话保存 |
| `smoke.py` | 无界面双进程检查 |
| `tests/` | 自动化测试 |

固定分类通道：PZ=46、PO5=52、PO3=53、POZ=54、PO4=55、PO6=56、O1=58、OZ=59、O2=60。

### 旧积极刺激脚本

`apps/ssvep_console/scripts/run_positive_stimulus_random.py` 是旧的独立刺激演示，主要用于检查图片布局、随机提示、频率相位、多显示器和刷新率。

它没有连接EEGO，也没有运行脑电识别算法，顶部内容是模拟反馈，不是真实预测。正式实验必须使用 `tools/run.ps1`。

新程序目前仍复用旧目录下的积极图片，因此暂时不能删除整个 `apps/ssvep_console`：

```text
apps/ssvep_console/assets/stimuli/positive/
```

## 数据保存

```text
data/sessions/online/<session_id>/
├── raw_eeg.hdf5   # EEG、软件事件、硬件trigger、counter和时间
├── events.jsonl   # 完整START/STOP事件
├── results.jsonl  # 全部识别结果和无效试次
└── session.json   # 配置、设备和运行统计
```

`raw_eeg.hdf5` 中只有 EEG 转换为 µV；hardware trigger 和 counter 保持整数。运行数据默认被 Git 忽略。

详细字段和实机检查方法见 [在线闭环说明](docs/SSVEP_ONLINE.md)。

## 开发说明

修改代码时按职责定位：

| 修改内容 | 文件 |
|---|---|
| 刺激参数和通道 | `config.py` |
| 界面和图片布局 | `stimulus.py` |
| EEGO采集和事件对齐 | `worker.py` |
| 算法和滤波器组 | `algorithm.py` |
| 进程消息 | `protocol.py` |
| 保存格式 | `storage.py` |

新增功能时，在 `apps/ssvep_online` 创建职责单一的模块，并在 `apps/ssvep_online/tests` 创建对应测试。不要写死绝对路径，不要混合EEG与trigger/counter的单位，不要把EEGO和PsychoPy放入同一个进程。

提交修改前运行：

```powershell
.\tools\test.ps1
.\.venv\Scripts\python.exe -m apps.ssvep_online.smoke --trials 11
```

## 下一步

1. **EE225采集验收**：确认64导、1000 Hz、通道顺序、EEG单位和counter连续。
2. **单目标真实识别**：固定一个目标测试10至20轮，确认每轮只有一个真实预测。
3. **12目标连续测试**：运行至少60轮，统计准确率和混淆情况。
4. **结构整理**：把积极图片迁入 `ssvep_online/assets`，增加会话检查和数据回放。
5. **科研级同步**：闭环稳定后再接TTL并优化算法。

现阶段不增加波形显示、复杂设置页面、多范式、无人机控制或在线训练，优先保证真实脑电闭环稳定。
