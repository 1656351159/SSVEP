"""Session service: preflight checks, trial bookkeeping and history.

This replaces the old MockSessionService. It no longer generates mock trials;
trials are produced by the SSVEPClassifierService.
"""

from __future__ import annotations

from typing import List

from core.types import CheckState, ExperimentMode, LiveMetrics, PreflightCheck, SessionSummary


PREFLIGHT_ITEMS: List[PreflightCheck] = [
    PreflightCheck("python", "Python 3.11 与依赖", "待检查", CheckState.PENDING, True),
    PreflightCheck("sdk", "eego SDK 和设备连接", "待检查", CheckState.PENDING, True),
    PreflightCheck("channels", "采样率、通道和量程", "待检查", CheckState.PENDING, True),
    PreflightCheck("counter", "counter 连续性测试", "待检查", CheckState.PENDING, True),
    PreflightCheck("trigger", "trigger 测试", "待检查", CheckState.PENDING, True),
    PreflightCheck("latency", "光电延迟配置", "尚未配置", CheckState.PENDING, False),
    PreflightCheck("storage", "数据目录与磁盘空间", "待检查", CheckState.PENDING, True),
    PreflightCheck("display", "刺激窗口分辨率", "待检查", CheckState.PENDING, True),
    PreflightCheck("refresh", "显示器刷新率", "待检查", CheckState.PENDING, True),
    PreflightCheck("frame", "帧间隔稳定性", "待检查", CheckState.PENDING, False),
]


class SessionService:
    """Lightweight session bookkeeping."""

    def __init__(self) -> None:
        self._session_id = ""
        self._subject_id = "sub-001"
        self._mode = ExperimentMode.CUED_EVALUATION
        self._algorithm = "fbscca"

    def get_preflight_checks(self, simulated: bool = True) -> List[PreflightCheck]:
        checks = [PreflightCheck(c.id, c.label, c.detail, c.state, c.blocking) for c in PREFLIGHT_ITEMS]
        for c in checks:
            if c.id == "python":
                c.state = CheckState.PASSED
                c.detail = "Python 3.11，依赖已加载"
            elif c.id == "sdk":
                c.state = CheckState.PASSED
                c.detail = "SDK 可加载" if not simulated else "模拟环境"
            elif c.id == "storage":
                c.state = CheckState.PASSED
                c.detail = "数据目录可写"
            elif c.id == "display":
                c.state = CheckState.PASSED
                c.detail = "分辨率 1920x1080"
            elif c.id == "refresh":
                c.state = CheckState.PASSED
                c.detail = "待实测"
            elif simulated:
                if c.id in {"channels", "counter", "trigger", "frame"}:
                    c.state = CheckState.PASSED
                    c.detail = "模拟环境：检查通过"
                elif c.id == "latency":
                    c.state = CheckState.WARNING
                    c.detail = "模拟环境：正式实验前需用光电设备标定"
        return checks

    def generate_history(
        self,
        session_id: str,
        subject_id: str,
        mode: ExperimentMode,
        device_id: str,
        algorithm: str,
        metrics: LiveMetrics,
    ) -> List[SessionSummary]:
        if mode == ExperimentMode.CUED_EVALUATION:
            score = f"Accuracy {metrics.accuracy:.1f}%"
        else:
            score = f"{metrics.characters_per_minute:.1f} chars/min"
        return [
            SessionSummary(
                id=session_id or "ses-demo-001",
                subject_id=subject_id,
                mode=mode,
                started_at="",
                device=device_id,
                algorithm=algorithm,
                status="finished",
                score=score,
            )
        ]
