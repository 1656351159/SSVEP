# SSVEP 在线闭环说明

## 固定流程

1. 主进程启动采集子进程，并等待 `READY`。
2. 提示目标0.5秒。
3. 闪烁首帧的 `callOnFlip` 回调发送 `START(2)` 和单调时钟时间。
4. 子进程把事件映射到“不早于翻帧时间”的最近 EEG 采样点。
5. 从该点后140 ms开始取2.0秒数据；窗口内 counter 必须逐点加1。
6. 9个枕区通道从1000 Hz重采样到250 Hz，由 MetaBCI FBSCCA 分类。
7. 2.5秒闪烁结束后的第一帧静态画面发送 `STOP(1)`。
8. 预测回传主进程；界面仅保留最近10条，`results.jsonl`保留全部结果。

## 通道与单位

EE225 打开64个参考通道且不打开双极通道。分类使用物理输入：PZ=46、PO5=52、PO3=53、POZ=54、PO4=55、PO6=56、O1=58、OZ=59、O2=60。只有 EEG 从 V 转成 µV；hardware trigger 和 counter 保持整数。

`raw_eeg.hdf5` 的五个数据集长度始终相同：`eeg_uv`、`software_event`、`hardware_trigger`、`counter`、`sample_time_ns`。

## Trigger 边界

当前 Python binding 只读取 EEGO 原生 trigger，没有向放大器写 trigger 的接口。因此第一版用同机软件事件完成闭环，并原样保存独立的 `hardware_trigger`。这能用于功能打通，但不等同于科研级 TTL 硬件同步。

## 实机检查

- `session.json` 中 model/serial 应为 `EE225` / `300068`，reference channel 数为64，bipolar mask为0。
- `counter_duplicates` 应为0，`counter_gaps` 应为0。
- `events.jsonl` 中每轮有按序出现的2和1，mapping error应为非负且通常接近一个采集缓冲区以内。
- 顶部预测来源必须为 `EEGO_METABCI_FBSCCA`；`MOCK_METABCI_FBSCCA` 只能用于无设备测试。
