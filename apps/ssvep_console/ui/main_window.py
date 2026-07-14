"""Main application window and page navigation."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.types import SystemState
from services.app_controller import AppController
from ui.components.common import SimulatedBanner, StatusBadge
from ui.pages.home_page import HomePage
from ui.pages.preflight_page import PreflightPage
from ui.pages.result_page import ResultPage
from ui.pages.run_page import RunPage
from ui.pages.setup_page import SetupPage
from ui.styles import COLORS, HEADER_FONT_SIZE, TITLE_FONT_SIZE, base_stylesheet


class StepButton(QPushButton):
    def __init__(self, number: str, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(8, 10, 8, 10)
        self._layout.setSpacing(2)
        self._num = QLabel(number)
        self._num.setStyleSheet(
            f"color: {COLORS['accent']}; font-size: 20px; font-weight: bold;"
        )
        self._num.setAlignment(Qt.AlignCenter)
        self._lbl = QLabel(label)
        self._lbl.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: 13px;")
        self._lbl.setAlignment(Qt.AlignCenter)
        self._lbl.setWordWrap(True)
        self._layout.addWidget(self._num)
        self._layout.addWidget(self._lbl)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(80)
        self.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {COLORS['surface_1']};
                border: none;
                border-left: 3px solid {COLORS['surface_1']};
                text-align: left;
            }}
            QPushButton:hover {{ background-color: {COLORS['surface_2']}; }}
            QPushButton:checked {{
                background-color: {COLORS['surface_2']};
                border-left: 3px solid {COLORS['accent']};
            }}
        """
        )
        self.setCheckable(True)

    def set_label_visible(self, visible: bool) -> None:
        self._lbl.setVisible(visible)


class MainWindow(QMainWindow):
    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self._controller = controller
        self.setWindowTitle("SSVEP 科研实验控制台 (PyQt)")
        self.setMinimumSize(720, 540)
        self.resize(1440, 900)
        self.setStyleSheet(base_stylesheet())

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # small screen warning banner
        self._size_warning = QFrame()
        self._size_warning.setFixedHeight(0)
        self._size_warning.setStyleSheet(
            f"background-color: {COLORS['danger']}; color: {COLORS['surface_0']}; font-weight: bold;"
        )
        sw_layout = QHBoxLayout(self._size_warning)
        sw_layout.setContentsMargins(12, 6, 12, 6)
        self._size_warning_label = QLabel("窗口宽度不足 800px，仅允许查看和配置，禁止开始正式实验")
        self._size_warning_label.setStyleSheet(
            f"background-color: {COLORS['danger']}; color: {COLORS['surface_0']}; font-size: {TITLE_FONT_SIZE}px;"
        )
        sw_layout.addWidget(self._size_warning_label)
        main_layout.addWidget(self._size_warning)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        # left rail
        self._rail = QFrame()
        self._rail.setFixedWidth(180)
        self._rail.setStyleSheet(f"background-color: {COLORS['surface_1']};")
        rail_layout = QVBoxLayout(self._rail)
        rail_layout.setContentsMargins(0, 0, 0, 0)
        rail_layout.setSpacing(4)

        self._logo = QLabel("SSVEP\n控制台")
        self._logo.setStyleSheet(
            f"color: {COLORS['accent']}; font-weight: bold; font-size: {HEADER_FONT_SIZE}px; padding: 16px;"
        )
        self._logo.setAlignment(Qt.AlignCenter)
        rail_layout.addWidget(self._logo)

        self._step_buttons: list[StepButton] = []
        steps = [
            ("00", "首页"),
            ("01", "设备与设置"),
            ("02", "实验前检查"),
            ("03", "实时控制台"),
            ("04", "结果与导出"),
        ]
        for i, (num, label) in enumerate(steps):
            btn = StepButton(num, label)
            btn.clicked.connect(lambda checked, index=i: self._navigate(index))
            self._step_buttons.append(btn)
            rail_layout.addWidget(btn)
        rail_layout.addStretch()

        self._sim_banner_rail = SimulatedBanner()
        rail_layout.addWidget(self._sim_banner_rail)

        body.addWidget(self._rail)

        # content area
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)

        # top status bar
        self._top_bar = QFrame()
        self._top_bar.setFixedHeight(64)
        self._top_bar.setStyleSheet(
            f"background-color: {COLORS['surface_1']}; border-bottom: 1px solid {COLORS['line']};"
        )
        top_layout = QHBoxLayout(self._top_bar)
        top_layout.setContentsMargins(16, 0, 16, 0)
        self._title = QLabel("项目首页")
        self._title.setStyleSheet(f"font-size: {HEADER_FONT_SIZE}px; font-weight: bold;")
        top_layout.addWidget(self._title)
        top_layout.addStretch()
        self._status_badge = StatusBadge("系统空闲", "muted")
        top_layout.addWidget(self._status_badge)
        top_layout.addSpacing(16)
        self._rec_badge = StatusBadge("未记录", "muted")
        top_layout.addWidget(self._rec_badge)
        right.addWidget(self._top_bar)

        # page stack
        self._stack = QStackedWidget()
        self._pages = [
            HomePage(controller),
            SetupPage(controller),
            PreflightPage(controller),
            RunPage(controller),
            ResultPage(controller),
        ]
        for page in self._pages:
            self._stack.addWidget(page)
        right.addWidget(self._stack, 1)

        # bottom footer
        self._footer = QFrame()
        self._footer.setFixedHeight(36)
        self._footer.setStyleSheet(
            f"background-color: {COLORS['surface_1']}; border-top: 1px solid {COLORS['line']};"
        )
        footer_layout = QHBoxLayout(self._footer)
        footer_layout.setContentsMargins(16, 0, 16, 0)
        self._footer_msg = QLabel("就绪")
        self._footer_msg.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 12px;")
        footer_layout.addWidget(self._footer_msg)
        footer_layout.addStretch()
        self._footer_size = QLabel("1440 × 900")
        self._footer_size.setStyleSheet(
            f"color: {COLORS['text_muted']}; font-size: 12px; font-family: monospace;"
        )
        footer_layout.addWidget(self._footer_size)
        right.addWidget(self._footer)

        body.addLayout(right, 1)
        main_layout.addLayout(body, 1)

        # signals
        controller.state_changed.connect(self._on_state_change)
        controller.log_message.connect(self._on_log_message)
        controller.quality_changed.connect(self._on_quality_change)
        controller.device_changed.connect(self._on_device_changed)

        self._navigate(0)
        controller.load_history()

        # set initial simulated banner state
        self._update_sim_banner()

        # responsive check
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.timeout.connect(self._apply_responsive)

        self._too_small = False
        self._apply_responsive()

    def _navigate(self, index: int) -> None:
        for i, btn in enumerate(self._step_buttons):
            btn.setChecked(i == index)
        self._stack.setCurrentIndex(index)
        titles = ["项目首页", "设备与实验设置", "实验前检查", "实时实验控制台", "会话结果与导出"]
        self._title.setText(titles[index])

    def navigate(self, index: int) -> None:
        """Public navigation used by child pages."""
        self._navigate(index)

    def _on_device_changed(self, device) -> None:
        self._update_sim_banner()

    def _update_sim_banner(self) -> None:
        if self._controller.state.device and not self._controller.state.simulated:
            self._sim_banner_rail.set_real_device(self._controller.state.device.model or "EEG")
        else:
            self._sim_banner_rail.set_simulated()

    def _on_state_change(self, old: SystemState, new: SystemState) -> None:
        self._status_badge.set_state(new.name, "info")
        if new == SystemState.RUNNING:
            self._rec_badge.set_state("记录中", "danger")
            self._navigate(3)
        elif new == SystemState.FINISHED:
            self._rec_badge.set_state("已停止", "muted")
            self._navigate(4)
        elif new == SystemState.IDLE:
            self._rec_badge.set_state("未记录", "muted")

    def _on_log_message(self, message: str, severity: str) -> None:
        self._footer_msg.setText(message)
        color = COLORS.get(severity, COLORS["text_primary"])
        self._footer_msg.setStyleSheet(f"color: {color}; font-size: 12px;")

    def _on_quality_change(self, quality) -> None:
        # kept simple for footer; detailed view is in RunPage
        pass

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._footer_size.setText(f"{self.width()} × {self.height()}")
        self._resize_timer.start(150)

    def _apply_responsive(self) -> None:
        width = self.width()
        if width < 800:
            self._too_small = True
            self._rail.setFixedWidth(0)
            self._size_warning.setFixedHeight(42)
        elif width < 1100:
            self._too_small = False
            self._rail.setFixedWidth(64)
            self._size_warning.setFixedHeight(0)
            for btn in self._step_buttons:
                btn.set_label_visible(False)
        else:
            self._too_small = False
            self._rail.setFixedWidth(180)
            self._size_warning.setFixedHeight(0)
            for btn in self._step_buttons:
                btn.set_label_visible(True)
        self._broadcast_size_constraint()

    def _broadcast_size_constraint(self) -> None:
        for page in self._pages:
            if hasattr(page, "set_size_constraint"):
                page.set_size_constraint(self._too_small)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._controller.save()
        event.accept()


def main() -> None:
    app = QApplication(sys.argv)

    controller = AppController()
    window = MainWindow(controller)
    window.show()

    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()
