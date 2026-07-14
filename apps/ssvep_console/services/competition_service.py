"""Competition-mode task definitions and scoring helpers.

Targets the World Robot Conference BCI Brain-Controlled Robot Contest
(WRC-BCI) SSVEP spelling track and similar self-proposed application tracks.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from core.types import CompetitionTask, TrialResult


@dataclass
class CompetitionResult:
    """Serializable result for one competition run."""

    task_id: str
    task_name: str
    target_sequence: List[str]
    predicted_sequence: List[str]
    accuracy: float = 0.0
    itr: float = 0.0
    fpr: float = 0.0
    score: float = 0.0
    total_time_seconds: float = 0.0
    average_decision_seconds: float = 0.0
    notes: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> Dict:
        return asdict(self)

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


class CompetitionTaskManager:
    """Manage built-in and custom competition tasks."""

    BUILTIN = {
        "wrc_ssvep_spelling_36": CompetitionTask(
            task_id="wrc_ssvep_spelling_36",
            name="WRC SSVEP 36-class spelling",
            target_sequence=list("HELLOBCI"),
            max_time_seconds=300.0,
            instructions="依次拼写 HELLOBCI，使用 36 目标 A-Z + 0-9 键盘。",
        ),
        "wrc_ssvep_spelling_40": CompetitionTask(
            task_id="wrc_ssvep_spelling_40",
            name="WRC SSVEP 40-class spelling",
            target_sequence=list("HELLOBCI2025"),
            max_time_seconds=300.0,
            instructions="依次拼写 HELLOBCI2025，使用 40 目标键盘。",
        ),
        "robot_command_basic": CompetitionTask(
            task_id="robot_command_basic",
            name="Robot command basic",
            target_sequence=["F", "L", "R", "S"],
            max_time_seconds=120.0,
            instructions="依次发出前进/左转/右转/停止命令。",
        ),
    }

    def __init__(self, base_dir: Path | str = "competition_tasks") -> None:
        self._base_dir = Path(base_dir)
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def list_tasks(self) -> List[CompetitionTask]:
        tasks = list(self.BUILTIN.values())
        for p in sorted(self._base_dir.glob("*.json")):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                tasks.append(CompetitionTask(**data))
            except Exception:
                continue
        return tasks

    def get_task(self, task_id: str) -> Optional[CompetitionTask]:
        if task_id in self.BUILTIN:
            return self.BUILTIN[task_id]
        path = self._base_dir / f"{task_id}.json"
        if path.exists():
            return CompetitionTask(**json.loads(path.read_text(encoding="utf-8")))
        return None

    def save_task(self, task: CompetitionTask) -> None:
        path = self._base_dir / f"{task.task_id}.json"
        path.write_text(json.dumps(asdict(task), ensure_ascii=False, indent=2), encoding="utf-8")


class CompetitionScorer:
    """Score a competition run according to WRC-BCI style rules.

    Key rules (from public WRC-BCI SSVEP spelling track summaries):
    - ITR is the primary score when FPR <= 0.1.
    - If average FPR > 0.1, the run is invalid (score = 0).
    - Average trial time excludes simulated rest periods.
    """

    @staticmethod
    def compute_itr(n_classes: int, accuracy: float, avg_decision_seconds: float) -> float:
        if avg_decision_seconds <= 0 or accuracy < 0 or accuracy > 1:
            return 0.0
        p = accuracy
        if p >= 1.0:
            bits_per_trial = math.log2(n_classes)
        elif p <= 0.0:
            bits_per_trial = 0.0
        else:
            bits_per_trial = (
                math.log2(n_classes)
                + p * math.log2(p)
                + (1 - p) * math.log2((1 - p) / (n_classes - 1))
            )
        return bits_per_trial * 60.0 / avg_decision_seconds

    @staticmethod
    def compute_fpr(rest_trials: List[TrialResult]) -> float:
        """False positive rate during rest (no target) periods."""
        if not rest_trials:
            return 0.0
        fp = sum(1 for t in rest_trials if t.predicted is not None)
        return fp / len(rest_trials)

    @staticmethod
    def score(
        target_sequence: List[str],
        trials: List[TrialResult],
        n_classes: int,
        total_time_seconds: float,
        rest_trials: Optional[List[TrialResult]] = None,
    ) -> CompetitionResult:
        """Score a completed task.

        Args:
            target_sequence: ground-truth sequence to spell/command.
            trials: accepted TrialResults produced during the run.
            n_classes: number of stimulus classes in the keyboard.
            total_time_seconds: wall-clock time of the run (excluding idle/rest if possible).
            rest_trials: optional trials collected during rest periods for FPR.
        """
        predicted = [t.predicted for t in trials if t.predicted is not None]
        # Align with target sequence by taking the first N predictions
        aligned = predicted[: len(target_sequence)]
        correct = sum(1 for a, b in zip(aligned, target_sequence) if a == b)
        accuracy = correct / len(target_sequence) if target_sequence else 0.0

        accepted_trials = [t for t in trials if t.accepted]
        avg_decision = (
            sum(t.decision_ms for t in accepted_trials) / len(accepted_trials) / 1000.0
            if accepted_trials
            else 0.0
        )
        itr = CompetitionScorer.compute_itr(n_classes, accuracy, avg_decision)
        fpr = CompetitionScorer.compute_fpr(rest_trials or [])

        # WRC-BCI rule: invalid if FPR > 0.1
        if fpr > 0.1:
            score = 0.0
            notes = f"FPR {fpr:.2%} exceeds 10%; run invalid."
        else:
            score = itr
            notes = f"Valid run. Accuracy {accuracy:.1%}, ITR {itr:.1f} bits/min."

        return CompetitionResult(
            task_id="",
            task_name="",
            target_sequence=target_sequence,
            predicted_sequence=aligned,
            accuracy=round(accuracy * 100, 1),
            itr=round(itr, 1),
            fpr=round(fpr * 100, 1),
            score=round(score, 1),
            total_time_seconds=round(total_time_seconds, 2),
            average_decision_seconds=round(avg_decision, 3),
            notes=notes,
        )
