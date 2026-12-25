import sys
import sqlite3
import html
import tempfile
from pathlib import Path
from datetime import datetime

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QThread, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QApplication,
    QFrame,
    QFileDialog,
    QComboBox,
    QGridLayout,
    QGraphicsOpacityEffect,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QTextBrowser,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from technical_trace.url_validation import validate_public_url
from technical_trace.fetcher import FetchResult, fetch_public_page
from technical_trace.analyzer import analyze_html
from technical_trace.database import HistoryDatabase
from technical_trace.demo_data import DEMO_URL, build_demo_report
from technical_trace.methodology import methodology_text
from technical_trace.image_analysis import analyze_image
from technical_trace.image_models import ImageExposureReport
from technical_trace.image_report import format_image_report
from technical_trace.link_safety import LinkSafetyReport, assess_link_safety, format_link_safety_report
from technical_trace.models import AnalysisReport
from technical_trace.report_export import format_filtered_findings, format_report, save_report
from technical_trace.scoring import CATEGORY_CAPS
from technical_trace import __version__


class FetchWorker(QThread):
    completed = Signal(object)

    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    def run(self) -> None:
        self.completed.emit(fetch_public_page(self.url))


class ImageAnalysisWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, path: str) -> None:
        super().__init__()
        self.path = path

    def run(self) -> None:
        try:
            self.completed.emit(analyze_image(self.path))
        except (OSError, ValueError) as error:
            self.failed.emit(str(error))


class TechnicalTraceWindow(QMainWindow):
    def __init__(self, history_database: HistoryDatabase | None = None) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setWindowTitle("Technical Trace")
        self.resize(1180, 820)
        self.setMinimumSize(900, 650)
        self.history_database = history_database or HistoryDatabase()
        self.current_report: AnalysisReport | None = None
        self.current_report_url: str | None = None
        self.current_link_report: LinkSafetyReport | None = None
        self.current_image_report: ImageExposureReport | None = None
        self.current_image_path: str | None = None
        self._active_animations: list[QPropertyAnimation] = []
        self._build_ui()
        self._configure_smooth_scrolling()
        self._build_menus()
        self._apply_style()
        self._native_frame_checked = False

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("mainRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(24, 18, 24, 18)

        self.landing_panel = QFrame()
        self.landing_panel.setObjectName("landingPanel")
        landing_layout = QVBoxLayout(self.landing_panel)
        landing_layout.setContentsMargins(36, 34, 36, 40)
        landing_layout.setSpacing(18)
        landing_controls = QHBoxLayout()
        landing_controls.addStretch(1)
        self.landing_minimize_button = QPushButton("—")
        self.landing_minimize_button.setObjectName("windowControlButton")
        self.landing_minimize_button.setToolTip("Minimize")
        self.landing_minimize_button.setAccessibleName("Minimize window")
        self.landing_minimize_button.clicked.connect(self.showMinimized)
        self.landing_maximize_button = QPushButton("□")
        self.landing_maximize_button.setObjectName("windowControlButton")
        self.landing_maximize_button.setToolTip("Maximize or restore")
        self.landing_maximize_button.setAccessibleName("Maximize or restore window")
        self.landing_maximize_button.clicked.connect(self._toggle_maximize_restore)
        self.landing_close_button = QPushButton("×")
        self.landing_close_button.setObjectName("closeButton")
        self.landing_close_button.setToolTip("Close")
        self.landing_close_button.setAccessibleName("Close window")
        self.landing_close_button.clicked.connect(self.close)
        landing_controls.addWidget(self.landing_minimize_button)
        landing_controls.addWidget(self.landing_maximize_button)
        landing_controls.addWidget(self.landing_close_button)
        landing_layout.addLayout(landing_controls)
        landing_badge = QLabel("PRIVACY AWARENESS TOOLKIT")
        landing_badge.setObjectName("landingBadge")
        landing_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        landing_title = QLabel("Technical Trace")
        landing_title.setObjectName("landingTitle")
        landing_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        landing_intro = QLabel("Understand a link before opening it — and see what an image may reveal.")
        landing_intro.setObjectName("landingIntro")
        landing_intro.setAlignment(Qt.AlignmentFlag.AlignCenter)
        landing_intro.setWordWrap(True)
        choices = QHBoxLayout()
        choices.setSpacing(22)
        self.website_choice_button = QPushButton(
            "WEBSITE & LINK CHECK\n\nCheck a URL for warning signs\nbefore deciding whether to open it.\n\nOPEN CHECKER  →"
        )
        self.website_choice_button.setObjectName("choiceCard")
        self.website_choice_button.clicked.connect(self._open_web_checker)
        self.image_choice_button = QPushButton(
            "IMAGE PRIVACY SCANNER\n\nScan a photo or screenshot for\nreadable clues and supported metadata.\n\nOPEN SCANNER  →"
        )
        self.image_choice_button.setObjectName("choiceCard")
        self.image_choice_button.clicked.connect(self._open_image_scanner)
        for button in (self.website_choice_button, self.image_choice_button):
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        choices.addWidget(self.website_choice_button)
        choices.addWidget(self.image_choice_button)
        landing_privacy = QLabel("Local-first • No account required • Images stay on your computer")
        landing_privacy.setObjectName("landingPrivacy")
        landing_privacy.setAlignment(Qt.AlignmentFlag.AlignCenter)
        landing_layout.addStretch(1)
        landing_layout.addWidget(landing_badge, 0, Qt.AlignmentFlag.AlignHCenter)
        landing_layout.addWidget(landing_title)
        landing_layout.addWidget(landing_intro)
        landing_layout.addSpacing(18)
        landing_layout.addLayout(choices)
        landing_layout.addWidget(landing_privacy, 0, Qt.AlignmentFlag.AlignHCenter)
        landing_layout.addStretch(2)

        self.workspace = QWidget()
        self.workspace.setObjectName("workspace")
        layout = QVBoxLayout(self.workspace)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(12)

        title_row = QHBoxLayout()
        title = QLabel("Technical Trace")
        title.setObjectName("title")
        title.setFont(QFont("Segoe UI", 25, QFont.Weight.Bold))
        self.about_button = QPushButton("About")
        self.about_button.setObjectName("secondaryButton")
        self.about_button.clicked.connect(self._show_about)
        self.home_button = QPushButton("← Start screen")
        self.home_button.setObjectName("secondaryButton")
        self.home_button.clicked.connect(self._show_home)
        self.minimize_button = QPushButton("—")
        self.minimize_button.setObjectName("windowControlButton")
        self.minimize_button.setToolTip("Minimize")
        self.minimize_button.setAccessibleName("Minimize window")
        self.minimize_button.clicked.connect(self.showMinimized)
        self.maximize_button = QPushButton("□")
        self.maximize_button.setObjectName("windowControlButton")
        self.maximize_button.setToolTip("Maximize or restore")
        self.maximize_button.setAccessibleName("Maximize or restore window")
        self.maximize_button.clicked.connect(self._toggle_maximize_restore)
        self.close_button = QPushButton("×")
        self.close_button.setObjectName("closeButton")
        self.close_button.setToolTip("Close")
        self.close_button.setAccessibleName("Close window")
        self.close_button.clicked.connect(self.close)
        title_row.addWidget(title)
        title_row.addStretch(1)
        title_row.addWidget(self.home_button)
        title_row.addWidget(self.about_button)
        title_row.addWidget(self.minimize_button)
        title_row.addWidget(self.maximize_button)
        title_row.addWidget(self.close_button)
        subtitle = QLabel("See what a public webpage, profile screenshot, or photo may reveal.")
        subtitle.setObjectName("subtitle")
        self.subtitle_label = subtitle

        scope = QFrame()
        scope.setObjectName("scopeCard")
        self.scope_card = scope
        scope_layout = QVBoxLayout(scope)
        scope_title = QLabel("Local link warning-sign check")
        scope_title.setObjectName("scopeTitle")
        scope_text = QLabel(
            "Technical Trace checks the supplied public link without logging in or bypassing access controls. "
            "It looks for common warning signs and safely tests public reachability. A result is guidance, "
            "not a guarantee that a website is harmless."
        )
        scope_text.setWordWrap(True)
        scope_layout.addWidget(scope_title)
        scope_layout.addWidget(scope_text)

        input_label = QLabel("Webpage URL")
        input_label.setObjectName("fieldLabel")
        self.input_label = input_label
        input_row = QHBoxLayout()
        input_row.setSpacing(10)
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://example.com/public-profile")
        self.url_input.setAccessibleName("Public webpage URL")
        self.url_input.setAccessibleDescription("Enter one publicly accessible HTTP or HTTPS webpage URL.")
        self.url_input.setClearButtonEnabled(True)
        self.url_input.textChanged.connect(self._validate_input)
        self.scan_button = QPushButton("Check link safety")
        self.scan_button.setEnabled(False)
        self.scan_button.setAccessibleName("Check link safety")
        self.scan_button.clicked.connect(self._start_fetch)
        self.demo_button = QPushButton("Try suspicious-link demo")
        self.demo_button.setObjectName("secondaryButton")
        self.demo_button.setToolTip("Analyze fixed fictional data without contacting a website.")
        self.demo_button.setAccessibleDescription("Runs a clearly labelled fictional demonstration without network access.")
        self.demo_button.clicked.connect(self._run_demo)
        self.upload_image_button = QPushButton("Upload image")
        self.upload_image_button.setObjectName("secondaryButton")
        self.upload_image_button.clicked.connect(self._choose_image)
        self.paste_image_button = QPushButton("Paste image")
        self.paste_image_button.setObjectName("secondaryButton")
        self.paste_image_button.setToolTip("Analyze an image currently copied to the clipboard")
        self.paste_image_button.clicked.connect(self._paste_image)
        input_row.addWidget(self.url_input, 1)
        input_row.addWidget(self.scan_button)
        source_actions = QHBoxLayout()
        self.image_source_label = QLabel("Image input:")
        source_actions.addWidget(self.image_source_label)
        source_actions.addWidget(self.upload_image_button)
        source_actions.addWidget(self.paste_image_button)
        source_actions.addStretch(1)
        source_actions.addWidget(self.demo_button)

        self.validation_label = QLabel("Enter a public webpage URL.")
        self.validation_label.setObjectName("validationLabel")
        self.validation_label.setProperty("state", "neutral")

        tabs = QTabWidget()
        self.tabs = tabs
        tabs.setMinimumHeight(390)
        tabs.currentChanged.connect(self._animate_current_tab)
        analysis_page = QWidget()
        analysis_layout = QVBoxLayout(analysis_page)
        analysis_layout.setContentsMargins(10, 10, 10, 10)
        analysis_layout.setSpacing(8)
        self.analysis_heading = QLabel("No link checked yet")
        self.analysis_heading.setObjectName("emptyHeading")
        self.analysis_heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.analysis_detail = QLabel("Enter a URL to check whether it appears safe to open.")
        self.analysis_detail.setObjectName("emptyText")
        self.analysis_detail.setWordWrap(True)
        self.analysis_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        analysis_layout.addWidget(self.analysis_heading)
        analysis_layout.addWidget(self.analysis_detail)
        self.score_panel = QFrame()
        self.score_panel.setObjectName("scorePanel")
        score_layout = QGridLayout(self.score_panel)
        self.category_bars: dict[str, QProgressBar] = {}
        for index, (category, cap) in enumerate(CATEGORY_CAPS.items()):
            row = index % 3
            column = (index // 3) * 2
            label = QLabel(category)
            label.setObjectName("scoreLabel")
            bar = QProgressBar()
            bar.setRange(0, cap)
            bar.setValue(0)
            bar.setFormat(f"0/{cap}")
            bar.setMinimumWidth(180)
            score_layout.addWidget(label, row, column)
            score_layout.addWidget(bar, row, column + 1)
            self.category_bars[category] = bar
        self.score_panel.setMinimumHeight(112)
        self.score_panel.setMaximumHeight(140)
        self.score_panel.setVisible(False)
        analysis_layout.addWidget(self.score_panel)
        filter_row = QHBoxLayout()
        filter_label = QLabel("Show findings")
        filter_label.setObjectName("fieldLabel")
        self.category_filter = QComboBox()
        self.category_filter.addItem("All categories", None)
        for category in CATEGORY_CAPS:
            self.category_filter.addItem(category, category)
        self.category_filter.currentIndexChanged.connect(self._apply_category_filter)
        self.category_filter.setVisible(False)
        filter_label.setVisible(False)
        self.category_filter_label = filter_label
        filter_row.addWidget(filter_label)
        filter_row.addWidget(self.category_filter)
        filter_row.addStretch(1)
        analysis_layout.addLayout(filter_row)
        self.report_view = QTextBrowser()
        self.report_view.setReadOnly(True)
        self.report_view.setVisible(False)
        self.report_view.setMinimumHeight(180)
        analysis_layout.addWidget(self.report_view, 1)
        report_actions = QHBoxLayout()
        report_actions.addStretch(1)
        self.copy_report_button = QPushButton("Copy report")
        self.copy_report_button.setObjectName("secondaryButton")
        self.copy_report_button.setEnabled(False)
        self.copy_report_button.setVisible(False)
        self.copy_report_button.clicked.connect(self._copy_report)
        self.export_report_button = QPushButton("Export report")
        self.export_report_button.setObjectName("secondaryButton")
        self.export_report_button.setEnabled(False)
        self.export_report_button.setVisible(False)
        self.export_report_button.clicked.connect(self._export_report)
        self.new_scan_button = QPushButton("New scan")
        self.new_scan_button.setObjectName("secondaryButton")
        self.new_scan_button.setVisible(False)
        self.new_scan_button.clicked.connect(self._reset_analysis)
        report_actions.addWidget(self.new_scan_button)
        report_actions.addWidget(self.copy_report_button)
        report_actions.addWidget(self.export_report_button)
        analysis_layout.addLayout(report_actions)
        tabs.addTab(analysis_page, "Link Check")

        image_page = QWidget()
        self.image_page = image_page
        image_layout = QVBoxLayout(image_page)
        image_layout.setContentsMargins(12, 12, 12, 12)
        image_layout.setSpacing(10)
        image_notice = QLabel(
            "Analyze a screenshot or photo locally. Technical Trace uses OCR and file metadata; "
            "it does not use face recognition, identify people, or guess a school from appearance alone."
        )
        image_notice.setWordWrap(True)
        image_notice.setObjectName("scopeTitle")
        image_layout.addWidget(image_notice)

        self.image_preview = QLabel("Choose or paste an image to preview it here")
        self.image_preview.setObjectName("imagePreview")
        self.image_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_preview.setMinimumHeight(300)
        self.image_preview.setMaximumHeight(430)
        self.image_preview.setWordWrap(True)
        image_layout.addWidget(self.image_preview)

        image_actions = QHBoxLayout()
        self.start_image_scan_button = QPushButton("Start searching for clues")
        self.start_image_scan_button.setObjectName("accentButton")
        self.start_image_scan_button.setEnabled(False)
        self.start_image_scan_button.clicked.connect(self._start_image_analysis)
        self.clear_image_button = QPushButton("Clear image")
        self.clear_image_button.setObjectName("secondaryButton")
        self.clear_image_button.setEnabled(False)
        self.clear_image_button.clicked.connect(self._clear_image_analysis)
        self.image_status_label = QLabel("No image selected.")
        self.image_status_label.setObjectName("emptyText")
        self.image_status_label.setWordWrap(True)
        image_actions.addWidget(self.start_image_scan_button)
        image_actions.addWidget(self.clear_image_button)
        image_actions.addWidget(self.image_status_label, 1)
        image_layout.addLayout(image_actions)

        self.image_score_panel = QFrame()
        self.image_score_panel.setObjectName("scorePanel")
        image_score_layout = QVBoxLayout(self.image_score_panel)
        image_score_heading = QHBoxLayout()
        image_score_label = QLabel("Overall image privacy exposure score")
        image_score_label.setObjectName("scoreLabel")
        self.image_details_button = QPushButton("⌄")
        self.image_details_button.setObjectName("expandButton")
        self.image_details_button.setToolTip("Show or hide individual category graphs")
        self.image_details_button.clicked.connect(self._toggle_image_details)
        image_score_heading.addWidget(image_score_label)
        image_score_heading.addStretch(1)
        image_score_heading.addWidget(self.image_details_button)
        self.image_overall_bar = QProgressBar()
        self.image_overall_bar.setRange(0, 100)
        self.image_overall_bar.setFormat("0/100")
        self.image_overall_bar.setMinimumHeight(28)
        image_score_layout.addLayout(image_score_heading)
        image_score_layout.addWidget(self.image_overall_bar)
        self.image_breakdown_panel = QFrame()
        self.image_breakdown_panel.setObjectName("scoreBreakdown")
        breakdown_layout = QGridLayout(self.image_breakdown_panel)
        self.image_category_bars: dict[str, QProgressBar] = {}
        for index, (category, cap) in enumerate(CATEGORY_CAPS.items()):
            row = index % 3
            column = (index // 3) * 2
            label = QLabel(category)
            label.setObjectName("scoreLabel")
            bar = QProgressBar()
            bar.setRange(0, cap)
            bar.setFormat(f"0/{cap}")
            breakdown_layout.addWidget(label, row, column)
            breakdown_layout.addWidget(bar, row, column + 1)
            self.image_category_bars[category] = bar
        self.image_breakdown_panel.setVisible(False)
        image_score_layout.addWidget(self.image_breakdown_panel)
        self.image_score_panel.setVisible(False)
        image_layout.addWidget(self.image_score_panel)

        self.image_result_view = QTextBrowser()
        self.image_result_view.setReadOnly(True)
        self.image_result_view.setPlaceholderText("Image privacy findings will appear here.")
        self.image_result_view.setMinimumHeight(320)
        self.image_result_view.setVisible(False)
        image_layout.addWidget(self.image_result_view, 1)

        image_report_actions = QHBoxLayout()
        image_report_actions.addStretch(1)
        self.copy_image_report_button = QPushButton("Copy image report")
        self.copy_image_report_button.setObjectName("secondaryButton")
        self.copy_image_report_button.setEnabled(False)
        self.copy_image_report_button.clicked.connect(self._copy_image_report)
        image_report_actions.addWidget(self.copy_image_report_button)
        image_layout.addLayout(image_report_actions)
        image_page.setVisible(False)
        analysis_layout.addWidget(image_page, 1)
        self.image_panel = image_page
        self.image_page = analysis_page

        history_page = QWidget()
        history_layout = QVBoxLayout(history_page)
        history_layout.setContentsMargins(16, 16, 16, 16)
        history_layout.setSpacing(12)
        history_top = QHBoxLayout()
        history_note = QLabel("Private, local history — only link-check summaries are stored on this computer.")
        history_note.setObjectName("emptyText")
        history_note.setWordWrap(True)
        self.history_count_label = QLabel("0 checks")
        self.history_count_label.setObjectName("historyCount")
        history_top.addWidget(history_note, 1)
        history_top.addWidget(self.history_count_label)
        history_actions = QHBoxLayout()
        self.history_search = QLineEdit()
        self.history_search.setPlaceholderText("Search by URL or verdict…")
        self.history_search.setClearButtonEnabled(True)
        self.history_search.textChanged.connect(self._apply_history_filter)
        self.clear_history_button = QPushButton("Clear history")
        self.clear_history_button.setObjectName("secondaryButton")
        self.clear_history_button.clicked.connect(self._clear_history)
        self.use_history_url_button = QPushButton("Use selected URL")
        self.use_history_url_button.setObjectName("secondaryButton")
        self.use_history_url_button.setEnabled(False)
        self.use_history_url_button.clicked.connect(self._use_selected_history_url)
        self.delete_history_button = QPushButton("Delete selected")
        self.delete_history_button.setObjectName("dangerButton")
        self.delete_history_button.setEnabled(False)
        self.delete_history_button.clicked.connect(self._delete_selected_history)
        history_actions.addWidget(self.history_search, 1)
        history_actions.addWidget(self.use_history_url_button)
        history_actions.addWidget(self.delete_history_button)
        history_actions.addWidget(self.clear_history_button)
        self.history_table = QTableWidget(0, 4)
        self.history_table.setHorizontalHeaderLabels(["Date", "URL", "Verdict", "Result"])
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.history_table.itemSelectionChanged.connect(self._update_history_actions)
        self.history_table.cellDoubleClicked.connect(self._show_history_detail)
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setShowGrid(False)
        self.history_table.setWordWrap(False)
        self.history_table.verticalHeader().setDefaultSectionSize(42)
        self.history_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.history_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        history_layout.addLayout(history_top)
        history_layout.addLayout(history_actions)
        history_layout.addWidget(self.history_table, 1)
        tabs.addTab(history_page, "History")

        methodology_page = QWidget()
        self.methodology_page = methodology_page
        methodology_layout = QVBoxLayout(methodology_page)
        methodology_view = QPlainTextEdit()
        methodology_view.setReadOnly(True)
        methodology_view.setPlainText(methodology_text())
        methodology_layout.addWidget(methodology_view)
        tabs.addTab(methodology_page, "Methodology")

        layout.addLayout(title_row)
        layout.addWidget(subtitle)
        layout.addWidget(scope)
        layout.addWidget(input_label)
        layout.addLayout(input_row)
        layout.addLayout(source_actions)
        layout.addWidget(self.validation_label)
        layout.addWidget(tabs, 1)
        root_layout.addWidget(self.landing_panel, 1)
        root_layout.addWidget(self.workspace, 1)
        self.workspace.setVisible(False)
        page_scroll = QScrollArea()
        page_scroll.setObjectName("pageScroll")
        page_scroll.setWidgetResizable(True)
        page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page_scroll.setWidget(root)
        self.page_scroll = page_scroll
        self.setCentralWidget(page_scroll)

    def _configure_smooth_scrolling(self) -> None:
        """Keep the main page responsive while nested views move more gently."""
        for view in self.findChildren(QAbstractItemView):
            view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        for area in self.findChildren(QAbstractScrollArea):
            is_main_page = area is self.page_scroll
            step = 16 if is_main_page else 6
            page_step = 120 if is_main_page else 64
            area.verticalScrollBar().setSingleStep(step)
            area.verticalScrollBar().setPageStep(page_step)
            area.horizontalScrollBar().setSingleStep(step)
        self._refresh_history()

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("File")
        new_action = QAction("New link check", self)
        new_action.setShortcut(QKeySequence.StandardKey.New)
        new_action.triggered.connect(self._reset_analysis)
        file_menu.addAction(new_action)

        demo_action = QAction("Try suspicious-link demo", self)
        demo_action.setShortcut(QKeySequence("Ctrl+D"))
        demo_action.triggered.connect(self._run_demo)
        file_menu.addAction(demo_action)
        image_action = QAction("Analyze screenshot or photo", self)
        image_action.setShortcut(QKeySequence("Ctrl+I"))
        image_action.triggered.connect(self._choose_image)
        file_menu.addAction(image_action)
        file_menu.addSeparator()

        copy_action = QAction("Copy report", self)
        copy_action.setShortcut(QKeySequence("Ctrl+Shift+C"))
        copy_action.triggered.connect(self._copy_report)
        file_menu.addAction(copy_action)

        export_action = QAction("Export report", self)
        export_action.setShortcut(QKeySequence("Ctrl+E"))
        export_action.triggered.connect(self._export_report)
        file_menu.addAction(export_action)
        file_menu.addSeparator()

        exit_action = QAction("Exit", self)
        exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        help_menu = self.menuBar().addMenu("Help")
        methodology_action = QAction("Methodology", self)
        methodology_action.setShortcut(QKeySequence("Ctrl+M"))
        methodology_action.triggered.connect(lambda: self.tabs.setCurrentWidget(self.methodology_page))
        help_menu.addAction(methodology_action)
        about_action = QAction("About Technical Trace", self)
        about_action.setShortcut(QKeySequence.StandardKey.HelpContents)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    @staticmethod
    def _empty_state(heading: str, detail: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label = QLabel(heading)
        label.setObjectName("emptyHeading")
        text = QLabel(detail)
        text.setObjectName("emptyText")
        text.setWordWrap(True)
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(text, alignment=Qt.AlignmentFlag.AlignCenter)
        return page

    def _validate_input(self, value: str) -> None:
        result = validate_public_url(value)
        self.scan_button.setEnabled(result.is_valid)
        message = "Link is ready to check." if result.is_valid else result.message
        self._set_status(message, "success" if result.is_valid else "neutral")

    def _set_status(self, message: str, state: str) -> None:
        self.validation_label.setText(message)
        self.validation_label.setProperty("state", state)
        self.validation_label.style().unpolish(self.validation_label)
        self.validation_label.style().polish(self.validation_label)

    def _start_fetch(self) -> None:
        result = validate_public_url(self.url_input.text())
        if not result.is_valid or result.normalized_url is None:
            return
        self._show_web_results()

        self.url_input.setEnabled(False)
        self.scan_button.setEnabled(False)
        self.scan_button.setText("Checking link…")
        self._set_status("Checking the supplied link without opening it in your browser…", "neutral")
        self.analysis_heading.setText("Checking link safety")
        self.analysis_detail.setText("Inspecting the address, redirects, encryption, and public response.")
        self.scope_card.setVisible(False)
        self.current_report = None
        self.current_report_url = None
        self.current_link_report = None
        self.export_report_button.setEnabled(False)
        self.export_report_button.setVisible(False)
        self.copy_report_button.setEnabled(False)
        self.copy_report_button.setVisible(False)
        self.score_panel.setVisible(False)
        self.category_filter.setVisible(False)
        self.category_filter_label.setVisible(False)
        self.new_scan_button.setVisible(False)
        self.report_view.clear()
        self.report_view.setVisible(False)
        self.demo_button.setEnabled(False)

        self.fetch_worker = FetchWorker(result.normalized_url)
        self.fetch_worker.completed.connect(self._fetch_finished)
        self.fetch_worker.start()

    def _fetch_finished(self, result: FetchResult) -> None:
        self.url_input.setEnabled(True)
        self.demo_button.setEnabled(True)
        self.scan_button.setText("Check link safety")
        self._validate_input(self.url_input.text())
        report = assess_link_safety(result.requested_url, result)
        self.current_link_report = report
        self.current_report = None
        self.current_report_url = None
        self.analysis_heading.setText(report.verdict)
        self.analysis_heading.setProperty("verdictTone", report.tone)
        self.analysis_heading.style().unpolish(self.analysis_heading)
        self.analysis_heading.style().polish(self.analysis_heading)
        self.analysis_detail.setText(report.summary)
        self.report_view.setHtml(self._link_report_html(report))
        self.report_view.moveCursor(QTextCursor.MoveOperation.Start)
        self.report_view.setVisible(True)
        self.score_panel.setVisible(False)
        self.category_filter.setVisible(False)
        self.category_filter_label.setVisible(False)
        self.new_scan_button.setVisible(True)
        self.copy_report_button.setEnabled(True)
        self.copy_report_button.setVisible(True)
        self.export_report_button.setEnabled(True)
        self.export_report_button.setVisible(True)
        status_state = "success" if report.tone == "safe" else "error" if report.tone == "danger" else "neutral"
        self._set_status("Link safety check complete.", status_state)
        self._store_history(
            requested_url=result.requested_url,
            final_url=result.final_url,
            status=report.verdict.title(),
            reason=report.summary,
        )
        self._refresh_history()

    def _show_analysis_failure(self, result: FetchResult, reason: str) -> None:
        self.analysis_heading.setText("Unanalyzed")
        self.analysis_detail.setText(f"{reason}\nThis does not mean the page or profile is safe.")
        self.report_view.clear()
        self.report_view.setVisible(False)
        self.score_panel.setVisible(False)
        self.current_report = None
        self.current_report_url = None
        self.copy_report_button.setVisible(False)
        self.export_report_button.setVisible(False)
        self.new_scan_button.setVisible(True)
        self._set_status("The page could not be analyzed.", "error")
        self._store_history(
            requested_url=result.requested_url,
            final_url=result.final_url,
            status="Unanalyzed",
            reason=reason,
        )
        self._refresh_history()

    def _store_history(self, **scan_summary) -> bool:
        try:
            self.history_database.add_scan(**scan_summary)
            return True
        except (sqlite3.Error, OSError):
            self._set_status(
                "Analysis finished, but its local history summary could not be saved.",
                "error",
            )
            return False

    def _run_demo(self) -> None:
        self._show_web_results()
        self.scope_card.setVisible(False)
        demo_url = "http://secure-account-verify.example.click/login?confirm=%41%42%43%44%45"
        fetch = FetchResult(
            "Unanalyzed",
            demo_url,
            final_url=demo_url,
            reason="Fictional demo destination was not contacted",
        )
        report = assess_link_safety(demo_url, fetch)
        self.current_link_report = report
        self.current_report = None
        self.current_report_url = None
        self.analysis_heading.setText(report.verdict)
        self.analysis_heading.setProperty("verdictTone", report.tone)
        self.analysis_heading.style().unpolish(self.analysis_heading)
        self.analysis_heading.style().polish(self.analysis_heading)
        self.analysis_detail.setText("Fictional demonstration only. No website was contacted.")
        self.report_view.setHtml(self._link_report_html(report))
        self.report_view.moveCursor(QTextCursor.MoveOperation.Start)
        self.report_view.setVisible(True)
        self.score_panel.setVisible(False)
        self.category_filter.setVisible(False)
        self.category_filter_label.setVisible(False)
        self.new_scan_button.setVisible(True)
        self.copy_report_button.setEnabled(True)
        self.copy_report_button.setVisible(True)
        self.export_report_button.setEnabled(True)
        self.export_report_button.setVisible(True)
        self._set_status("Suspicious-link demonstration loaded. It was not saved to history.", "neutral")

    def _choose_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a public screenshot or photo",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp);;All files (*)",
        )
        if not path:
            return
        self._prepare_image(path)

    def _paste_image(self) -> None:
        image = QApplication.clipboard().image()
        if image.isNull():
            self._set_status("The clipboard does not currently contain an image.", "error")
            return
        path = Path(tempfile.gettempdir()) / "technical-trace-clipboard.png"
        if not image.save(str(path), "PNG"):
            self._set_status("The clipboard image could not be prepared for analysis.", "error")
            return
        self._prepare_image(str(path))

    def _prepare_image(self, path: str) -> None:
        self._open_image_scanner()
        self.current_image_path = path
        self.current_image_report = None
        self.tabs.setCurrentWidget(self.image_page)
        self._show_image_results()
        self._render_image_preview(path)
        self.image_result_view.clear()
        self.image_result_view.setVisible(False)
        self.image_score_panel.setVisible(False)
        self.image_status_label.setText("Image ready. Select Start searching for clues.")
        self.start_image_scan_button.setEnabled(True)
        self.clear_image_button.setEnabled(True)
        self.copy_image_report_button.setEnabled(False)

    def _start_image_analysis(self) -> None:
        if not self.current_image_path:
            return
        path = self.current_image_path
        self.image_status_label.setText("Running local OCR and metadata checks…")
        self.start_image_scan_button.setEnabled(False)
        self.clear_image_button.setEnabled(False)
        self.copy_image_report_button.setEnabled(False)
        self.image_worker = ImageAnalysisWorker(path)
        self.image_worker.completed.connect(self._image_analysis_finished)
        self.image_worker.failed.connect(self._image_analysis_failed)
        self.image_worker.start()

    def _image_analysis_finished(self, report: ImageExposureReport) -> None:
        self.current_image_report = report
        self.start_image_scan_button.setEnabled(True)
        self.clear_image_button.setEnabled(True)
        self.copy_image_report_button.setEnabled(True)
        self.image_result_view.setHtml(self._image_report_html(report))
        self.image_result_view.setVisible(True)
        self.image_details_button.setText("⌄")
        self.image_result_view.moveCursor(QTextCursor.MoveOperation.Start)
        self.image_result_view.ensureCursorVisible()
        self.image_overall_bar.setValue(report.exposure_score)
        self.image_overall_bar.setFormat(f"{report.exposure_score}/100")
        for category, bar in self.image_category_bars.items():
            value = report.category_scores.get(category, 0)
            bar.setValue(value)
            bar.setFormat(f"{value}/{CATEGORY_CAPS[category]}")
        self.image_breakdown_panel.setVisible(False)
        self.image_score_panel.setVisible(True)
        if report.extracted_text.strip():
            self.image_status_label.setText(
                f"Image exposure score: {report.exposure_score}/100 · {len(report.evidence)} evidence item(s)"
            )
        else:
            self.image_status_label.setText(report.ocr_status)
        if self.current_image_path:
            self._render_image_preview(self.current_image_path, report)

    def _image_analysis_failed(self, message: str) -> None:
        self.current_image_report = None
        self.start_image_scan_button.setEnabled(True)
        self.clear_image_button.setEnabled(True)
        self.copy_image_report_button.setEnabled(False)
        self.image_status_label.setText("Image could not be analyzed.")
        self.image_result_view.setHtml(
            f"<h2>Unanalyzed</h2><p>{html.escape(message)}</p>"
            "<p><b>This does not prove that the image reveals no personal information.</b></p>"
        )
        self.image_result_view.setVisible(True)
        self.image_details_button.setText("⌄")

    def _render_image_preview(
        self,
        path: str,
        report: ImageExposureReport | None = None,
    ) -> None:
        pixmap = QPixmap(path)
        if pixmap.isNull():
            self.image_preview.setText("Preview unavailable")
            return
        if report:
            painter = QPainter(pixmap)
            pen = QPen(QColor("#d92d20"))
            pen.setWidth(max(3, round(pixmap.width() / 350)))
            painter.setPen(pen)
            for item in report.evidence:
                if item.box:
                    x, y, width, height = item.box
                    painter.drawRect(round(x), round(y), round(width), round(height))
            painter.end()
        scaled = pixmap.scaled(
            max(240, self.image_preview.width() - 20),
            max(220, self.image_preview.height() - 20),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        rounded = QPixmap(scaled.size())
        rounded.fill(Qt.GlobalColor.transparent)
        rounded_painter = QPainter(rounded)
        rounded_painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        clip_path = QPainterPath()
        clip_path.addRoundedRect(QRectF(rounded.rect()), 22, 22)
        rounded_painter.setClipPath(clip_path)
        rounded_painter.drawPixmap(0, 0, scaled)
        rounded_painter.end()
        self.image_preview.setPixmap(rounded)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.current_image_path and self.image_panel.isVisible():
            self._render_image_preview(self.current_image_path, self.current_image_report)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._native_frame_checked:
            return
        self._native_frame_checked = True
        self._restore_native_windows_frame()

    def _restore_native_windows_frame(self) -> bool:
        """Reapply the standard Windows caption controls if Qt loses the frame."""
        if sys.platform != "win32" or QApplication.platformName().casefold() == "offscreen":
            return False
        try:
            import ctypes

            user32 = ctypes.windll.user32
            hwnd = int(self.winId())
            style_index = -16  # GWL_STYLE
            required = (
                0x00C00000  # WS_CAPTION
                | 0x00080000  # WS_SYSMENU
                | 0x00040000  # WS_THICKFRAME
                | 0x00020000  # WS_MINIMIZEBOX
                | 0x00010000  # WS_MAXIMIZEBOX
            )
            get_style = user32.GetWindowLongPtrW
            set_style = user32.SetWindowLongPtrW
            get_style.restype = ctypes.c_ssize_t
            set_style.restype = ctypes.c_ssize_t
            current = get_style(hwnd, style_index)
            set_style(hwnd, style_index, current | required)
            user32.SetWindowPos(
                hwnd,
                0,
                0,
                0,
                0,
                0x0001 | 0x0002 | 0x0004 | 0x0020,  # no size/move/z-order + frame changed
            )
            return (get_style(hwnd, style_index) & required) == required
        except (AttributeError, OSError, ValueError):
            return False

    def _clear_image_analysis(self) -> None:
        self.current_image_path = None
        self.current_image_report = None
        self.image_preview.clear()
        self.image_preview.setText("Choose or paste an image to preview it here")
        self.image_result_view.clear()
        self.image_result_view.setVisible(False)
        self.image_breakdown_panel.setVisible(False)
        self.image_score_panel.setVisible(False)
        self.image_status_label.setText("No image selected.")
        self.clear_image_button.setEnabled(False)
        self.start_image_scan_button.setEnabled(False)
        self.copy_image_report_button.setEnabled(False)

    def _toggle_image_details(self) -> None:
        visible = self.image_breakdown_panel.isHidden()
        self.image_breakdown_panel.setVisible(visible)
        self.image_details_button.setText("⌃" if visible else "⌄")

    def _show_image_results(self) -> None:
        self.image_panel.setVisible(True)
        for widget in (self.analysis_heading, self.analysis_detail, self.score_panel, self.report_view,
                       self.category_filter, self.category_filter_label, self.new_scan_button,
                       self.copy_report_button, self.export_report_button):
            widget.setVisible(False)

    def _show_web_results(self) -> None:
        self.image_panel.setVisible(False)
        self.analysis_heading.setVisible(True)
        self.analysis_detail.setVisible(True)

    def _fade_in(self, widget: QWidget, duration: int = 240) -> None:
        """Apply a short, subtle entrance transition without changing layout."""
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(duration)
        animation.setStartValue(0.25)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._active_animations.append(animation)

        def finish() -> None:
            widget.setGraphicsEffect(None)
            if animation in self._active_animations:
                self._active_animations.remove(animation)

        animation.finished.connect(finish)
        animation.start()

    def _animate_current_tab(self, _index: int) -> None:
        current = self.tabs.currentWidget()
        if current is not None and self.workspace.isVisible():
            self._fade_in(current, 180)

    def _open_web_checker(self) -> None:
        self.landing_panel.setVisible(False)
        self.workspace.setVisible(True)
        self.scope_card.setVisible(True)
        self.input_label.setVisible(True)
        self.url_input.setVisible(True)
        self.scan_button.setVisible(True)
        self.demo_button.setVisible(True)
        self.image_source_label.setVisible(False)
        self.upload_image_button.setVisible(False)
        self.paste_image_button.setVisible(False)
        self.validation_label.setVisible(True)
        self.tabs.setCurrentIndex(0)
        self.tabs.setTabVisible(1, True)
        self._show_web_results()
        self.subtitle_label.setText("Check a URL for common warning signs before opening it.")
        self.url_input.setFocus()
        self._fade_in(self.workspace)

    def _open_image_scanner(self) -> None:
        self.landing_panel.setVisible(False)
        self.workspace.setVisible(True)
        self.scope_card.setVisible(False)
        self.input_label.setVisible(False)
        self.url_input.setVisible(False)
        self.scan_button.setVisible(False)
        self.demo_button.setVisible(False)
        self.image_source_label.setVisible(True)
        self.upload_image_button.setVisible(True)
        self.paste_image_button.setVisible(True)
        self.validation_label.setVisible(False)
        self.tabs.setCurrentIndex(0)
        self.tabs.setTabVisible(1, False)
        self._show_image_results()
        self.subtitle_label.setText("Scan a screenshot or photo locally for visible privacy clues.")
        self._fade_in(self.workspace)

    def _show_home(self) -> None:
        self.workspace.setVisible(False)
        self.landing_panel.setVisible(True)
        self._fade_in(self.landing_panel)

    def _image_report_html(self, report: ImageExposureReport) -> str:
        visible_items = []
        for item in report.evidence:
            confidence = f" ({item.confidence.lower()} confidence)" if item.confidence != "High" else ""
            visible_items.append(
                f"<li><b>{html.escape(item.kind.replace(' visible in image', '').title())}:</b> "
                f"{html.escape(item.value)}{html.escape(confidence)}</li>"
            )
        visible_html = "".join(visible_items) or (
            "<li>No supported readable clue was detected. This does not prove that the image reveals nothing.</li>"
        )
        risk_map = {
            "Identity": "The image may help someone connect this photo to a person, account, badge, or vehicle.",
            "Contact": "Visible contact details could invite unwanted messages, spam, scams, or impersonation attempts.",
            "Location": "Location clues may reveal a precise place, campus, regular route, or routine.",
            "Education & Work": "School, workplace, class, or club details may reveal where someone studies, works, or regularly attends.",
            "Personal": "IDs, schedules, dates, or personal details may support profiling or social-engineering attempts.",
            "Metadata": "Hidden file metadata may disclose device or creation details that are not obvious from the picture itself.",
        }
        present_categories = {item.category for item in report.evidence}
        risks = "".join(f"<li>{html.escape(text)}</li>" for category, text in risk_map.items() if category in present_categories)
        if not risks:
            risks = "<li>No supported risk was confirmed, but OCR can miss blurred, stylized, or very small text.</li>"
        actions = "".join(f"<li>{html.escape(text)}</li>" for text in report.recommendations)
        if not actions:
            actions = "<li>Inspect the image manually before posting it publicly.</li>"
        return self._report_css() + (
            "<h1>IMAGE PRIVACY REPORT</h1>"
            f"<div class='hero'><div class='score'>{report.exposure_score}</div><div><h2>Image exposure summary</h2>"
            f"<p>{len(report.evidence)} supported clue(s) were found. This score measures visible exposure—not the probability of harm.</p></div></div>"
            f"<h2>What is visible</h2><div class='card'><ul>{visible_html}</ul></div>"
            f"<h2>What this information could reveal</h2><div class='card'><ul>{risks}</ul></div>"
            f"<h2>Safer sharing suggestions</h2><div class='card'><ul>{actions}</ul></div>"
            f"<div class='note'><b>OCR check:</b> {html.escape(report.ocr_status)}</div>"
        )

    def _link_report_html(self, report: LinkSafetyReport) -> str:
        tone_colors = {
            "safe": ("#e2f2e5", "#2f6b3c"),
            "warning": ("#fff2cf", "#7a5700"),
            "danger": ("#f9dddd", "#9b2929"),
            "unknown": ("#eee8f8", "#5f547b"),
        }
        background, foreground = tone_colors.get(report.tone, tone_colors["unknown"])
        checks = "".join(f"<li>{html.escape(check)}</li>" for check in report.checks)
        return self._report_css() + (
            f"<div style='background:{background}; color:{foreground}; border-radius:18px; padding:22px;'>"
            f"<h1 style='color:{foreground}; margin:0;'>{html.escape(report.verdict)}</h1>"
            f"<p>{html.escape(report.summary)}</p></div>"
            "<h2>Link checked</h2>"
            f"<div class='card'><p class='value'>{html.escape(report.checked_url)}</p>"
            f"<p><b>Final destination:</b> {html.escape(report.final_url or 'Not verified')}</p></div>"
            f"<h2>Why Technical Trace gave this result</h2><div class='card'><ul>{checks}</ul></div>"
            f"<h2>What you should do</h2><div class='card'><p>{html.escape(report.recommendation)}</p></div>"
            "<div class='note'><b>Important:</b> This checks common warning signs and public reachability. "
            "It cannot guarantee that a website is harmless or detect every newly created threat.</div>"
        )

    def _web_report_html(self, report: AnalysisReport, category: str | None = None) -> str:
        findings = [item for item in report.findings if category is None or item.category == category]
        cards = []
        for item in findings:
            cards.append(
                "<div class='card'>"
                f"<div class='tag'>{html.escape(item.category)} · +{item.points} points</div>"
                f"<h3>{html.escape(item.kind.title())}</h3><p class='value'>{html.escape(item.value)}</p>"
                f"<p><b>Where found:</b> {html.escape(item.source)} · {html.escape(item.visibility)}</p>"
                f"<p><b>Why this matters:</b> {html.escape(item.explanation)}</p></div>"
            )
        cards_html = "".join(cards) or "<div class='card'><h3>No supported findings in this view</h3><p>This is not proof that the page is safe.</p></div>"
        recommendations = "".join(f"<li>{html.escape(text)}</li>" for text in report.recommendations)
        return self._report_css() + (
            f"<h1>{html.escape((category + ' findings').upper() if category else 'PUBLIC EXPOSURE REPORT')}</h1>"
            f"<div class='hero'><div class='score'>{report.exposure_score}</div><div><h2>{html.escape(report.page_title or 'Public page')}</h2>"
            "<p>Public exposure score out of 100. It summarizes supported signals—not danger.</p></div></div>"
            f"<h2>{html.escape(category or 'Supported findings')}</h2>{cards_html}"
            f"<h2>Practical next steps</h2><div class='card'><ul>{recommendations or '<li>Review the public page manually.</li>'}</ul></div>"
        )

    @staticmethod
    def _report_css() -> str:
        return """<style>
        body { color:#403b4d; font-family:'Segoe UI'; font-size:14px; }
        .hero { background:#eee8f8; border:1px solid #c6b7e2; border-radius:16px; padding:16px; }
        .score { float:left; background:#8f7abb; color:white; border-radius:34px; padding:15px; margin-right:16px; font-size:24px; font-weight:700; }
        .card { background:#fffefa; border:1px solid #ded4e8; border-radius:14px; padding:13px; margin:8px 0; }
        .tag { color:#6c5b93; font-weight:700; font-size:12px; }
        .value { background:#e8f2e8; padding:8px; border-radius:9px; font-weight:600; }
        .note { background:#f4e8f0; padding:12px; margin-top:12px; border-radius:12px; }
        h2,h3 { color:#5f547b; }
        </style>"""

    def _copy_image_report(self) -> None:
        if self.current_image_report is None:
            return
        QApplication.clipboard().setText(format_image_report(self.current_image_report))
        self.image_status_label.setText("Image report copied to the clipboard.")

    def _refresh_history(self) -> None:
        try:
            delete_legacy = getattr(self.history_database, "delete_legacy_scans", None)
            if callable(delete_legacy):
                delete_legacy()
            records = self.history_database.recent_scans()
        except (sqlite3.Error, OSError):
            records = ()
            self._set_status("Local history could not be read.", "error")
        self.history_records = records
        self.clear_history_button.setEnabled(bool(records))
        count = len(records)
        self.history_count_label.setText(f"{count} check{'s' if count != 1 else ''}")
        self._apply_history_filter()

    def _apply_history_filter(self) -> None:
        query = self.history_search.text().strip().casefold()
        self.visible_history_records = tuple(
            record
            for record in self.history_records
            if not query
            or query in record.requested_url.casefold()
            or query in record.status.casefold()
            or query in (record.page_title or "").casefold()
            or query in record.reason.casefold()
        )
        self.history_table.setRowCount(len(self.visible_history_records))
        for row, record in enumerate(self.visible_history_records):
            try:
                scanned_at = datetime.fromisoformat(record.scanned_at).astimezone().strftime("%d %b %Y, %H:%M")
            except ValueError:
                scanned_at = record.scanned_at
            values = (
                scanned_at,
                record.requested_url,
                record.status,
                record.reason or "Link check completed",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if record.reason:
                    item.setToolTip(record.reason)
                if column == 1:
                    item.setToolTip(record.requested_url)
                self.history_table.setItem(row, column, item)
        self._update_history_actions()

    def _selected_history_record(self):
        row = self.history_table.currentRow()
        if row < 0 or row >= len(self.visible_history_records):
            return None
        return self.visible_history_records[row]

    def _update_history_actions(self) -> None:
        has_selection = self._selected_history_record() is not None
        self.use_history_url_button.setEnabled(has_selection)
        self.delete_history_button.setEnabled(has_selection)

    def _use_selected_history_url(self) -> None:
        record = self._selected_history_record()
        if record is None:
            return
        self._reset_analysis()
        self.url_input.setText(record.requested_url)
        self.tabs.setCurrentIndex(0)
        self._set_status("Saved URL loaded. Select Check link safety when ready.", "neutral")

    def _delete_selected_history(self) -> None:
        record = self._selected_history_record()
        if record is None:
            return
        answer = QMessageBox.question(
            self,
            "Delete selected scan?",
            f"Remove the local history summary for:\n{record.requested_url}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self.history_database.delete_scan(record.record_id)
            except (sqlite3.Error, OSError):
                self._set_status("The selected history entry could not be deleted.", "error")
                return
            self._refresh_history()
            self._set_status("Selected history entry deleted.", "neutral")

    def _show_history_detail(self, row: int, _column: int) -> None:
        if row < 0 or row >= len(self.visible_history_records):
            return
        record = self.visible_history_records[row]
        reason = record.reason or "Analysis completed."
        if record.exposure_score is None:
            details = f"Result note: {reason}\n\nOnly the link-check summary is retained."
        else:
            scores = "\n".join(f"{category}: {score}" for category, score in record.category_scores.items()) or "No category scores were stored."
            details = f"Legacy exposure score: {record.exposure_score}/100\n\nCategory scores\n{scores}\n\nResult note: {reason}"
        QMessageBox.information(
            self,
            "Scan summary",
            f"URL: {record.requested_url}\n"
            f"Verdict: {record.status}\n"
            f"Final URL: {record.final_url or 'Not verified'}\n\n"
            f"{details}",
        )

    def _clear_history(self) -> None:
        answer = QMessageBox.question(
            self,
            "Clear scan history?",
            "This permanently removes all locally stored scan summaries. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self.history_database.clear_history()
            except (sqlite3.Error, OSError):
                self._set_status("Local scan history could not be cleared.", "error")
                return
            self._refresh_history()
            self._set_status("Local scan history cleared.", "neutral")

    def _show_category_scores(self, report: AnalysisReport) -> None:
        for category, bar in self.category_bars.items():
            value = report.category_scores.get(category, 0)
            cap = CATEGORY_CAPS[category]
            bar.setValue(value)
            bar.setFormat(f"{value}/{cap}")
        self.score_panel.setVisible(True)

    def _show_report_controls(self) -> None:
        self.category_filter.blockSignals(True)
        self.category_filter.setCurrentIndex(0)
        self.category_filter.blockSignals(False)
        self.category_filter.setVisible(True)
        self.category_filter_label.setVisible(True)
        self.new_scan_button.setVisible(True)

    def _apply_category_filter(self) -> None:
        if self.current_report is None or self.current_report_url is None:
            return
        category = self.category_filter.currentData()
        if category:
            text = format_filtered_findings(self.current_report, category)
        else:
            text = format_report(self.current_report, self.current_report_url)
        self._set_report_text(text)
        selected_label = category or "all categories"
        self._set_status(f"Showing findings from {selected_label}.", "neutral")

    def _set_report_text(self, text: str) -> None:
        if self.current_report is not None:
            self.report_view.setHtml(self._web_report_html(self.current_report, self.category_filter.currentData()))
        else:
            self.report_view.setHtml(f"<pre>{html.escape(text)}</pre>")
        self.report_view.moveCursor(QTextCursor.MoveOperation.Start)
        self.report_view.ensureCursorVisible()

    def _toggle_maximize_restore(self) -> None:
        if self.isMaximized():
            self.showNormal()
            self.maximize_button.setText("□")
            self.landing_maximize_button.setText("□")
            self.maximize_button.setToolTip("Maximize")
            self.landing_maximize_button.setToolTip("Maximize")
        else:
            self.showMaximized()
            self.maximize_button.setText("❐")
            self.landing_maximize_button.setText("❐")
            self.maximize_button.setToolTip("Restore")
            self.landing_maximize_button.setToolTip("Restore")

    def _reset_analysis(self) -> None:
        self._show_web_results()
        self.current_report = None
        self.current_report_url = None
        self.url_input.clear()
        self.url_input.setFocus()
        self.analysis_heading.setText("No link checked yet")
        self.analysis_heading.setProperty("verdictTone", "")
        self.analysis_detail.setText("Enter a URL to check whether it appears safe to open.")
        self.report_view.clear()
        self.report_view.setVisible(False)
        self.score_panel.setVisible(False)
        self.category_filter.setVisible(False)
        self.category_filter_label.setVisible(False)
        self.copy_report_button.setEnabled(False)
        self.copy_report_button.setVisible(False)
        self.export_report_button.setEnabled(False)
        self.export_report_button.setVisible(False)
        self.new_scan_button.setVisible(False)
        self.scope_card.setVisible(True)
        self._set_status("Enter a URL to check.", "neutral")

    def _show_about(self) -> None:
        QMessageBox.information(
            self,
            "About Technical Trace",
            f"Technical Trace {__version__}\n\n"
            "A Python and PySide6 privacy-awareness desktop project.\n\n"
            "It checks user-supplied links for common warning signs and public reachability, "
            "and scans user-supplied images locally for readable privacy clues.\n\n"
            "It does not bypass access controls. A link verdict is guidance based on supported "
            "local checks, not a guarantee that a website is harmless.",
        )

    def _copy_report(self) -> None:
        if self.current_link_report is not None:
            QApplication.clipboard().setText(format_link_safety_report(self.current_link_report))
            self._set_status("Link safety result copied to the clipboard.", "success")
            return
        if self.current_report is None or self.current_report_url is None:
            return
        QApplication.clipboard().setText(format_report(self.current_report, self.current_report_url))
        self._set_status("Report copied to the clipboard.", "success")

    def _export_report(self) -> None:
        if self.current_link_report is not None:
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Export link safety result",
                "technical-trace-link-check.txt",
                "Text files (*.txt)",
            )
            if not path:
                return
            try:
                Path(path).write_text(format_link_safety_report(self.current_link_report), encoding="utf-8")
            except OSError as error:
                QMessageBox.warning(self, "Result not saved", f"The result could not be saved:\n{error}")
                return
            self._set_status("Link safety result exported successfully.", "success")
            return
        if self.current_report is None or self.current_report_url is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Technical Trace report",
            "technical-trace-report.txt",
            "Text files (*.txt)",
        )
        if not path:
            return
        try:
            save_report(path, self.current_report, self.current_report_url)
        except OSError as error:
            QMessageBox.warning(self, "Report not saved", f"The report could not be saved:\n{error}")
            return
        self._set_status("Report exported successfully.", "success")

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget#mainRoot { background: #fbfaf5; color: #403b4d; font-family: 'Segoe UI'; font-size: 14px; }
            QScrollArea#pageScroll { background: #fbfaf5; border: none; }
            QScrollArea#pageScroll > QWidget { background: #fbfaf5; }
            QWidget { color: #403b4d; font-family: 'Segoe UI'; font-size: 14px; }
            QMenuBar { background: #fbfaf5; color: #403b4d; padding: 3px; }
            QMenuBar::item { background: transparent; color: #403b4d; padding: 5px 10px; border-radius: 7px; }
            QMenuBar::item:selected { background: #eee8f8; color: #51466e; }
            QMenu { background: #fffefa; color: #403b4d; border: 1px solid #cfc4dd; border-radius: 10px; padding: 6px; }
            QMenu::item { background: transparent; color: #403b4d; padding: 8px 34px 8px 12px; border-radius: 7px; }
            QMenu::item:selected { background: #e8f2e8; color: #403b4d; }
            QMenu::item:disabled { color: #9b96a3; background: transparent; }
            QMenu::separator { height: 1px; background: #ded4e8; margin: 5px 8px; }
            QLabel#title { color: #695b8f; }
            QFrame#landingPanel { background: #fbfaf5; border: none; }
            QLabel#landingBadge { background: #e8f2e8; color: #3e6548; border: 1px solid #bfd7c2; border-radius: 13px; padding: 6px 14px; font-size: 12px; font-weight: 800; }
            QLabel#landingTitle { color: #695b8f; font-size: 38px; font-weight: 800; }
            QLabel#landingIntro { color: #6f6979; font-size: 18px; padding-bottom: 5px; }
            QLabel#landingPrivacy { color: #6f7d70; background: transparent; padding: 10px; font-size: 13px; }
            QPushButton#choiceCard { background: #eee8f8; color: #51466e; border: 2px solid #c6b7e2; border-radius: 26px; padding: 32px 26px; min-height: 215px; font-size: 17px; font-weight: 700; text-align: center; }
            QPushButton#choiceCard:hover { background: #e5f1e6; border-color: #8fbb97; color: #385342; }
            QPushButton#choiceCard:pressed { background: #d8eadb; border-color: #78a982; padding-top: 34px; padding-bottom: 30px; }
            QLabel#subtitle, QLabel#emptyText { color: #756f7d; }
            QFrame#scopeCard { background: #e8f2e8; border: 1px solid #bfd7c2; border-radius: 16px; }
            QFrame#scorePanel { background: #f4e8f0; border: 1px solid #d9bfd0; border-radius: 17px; }
            QFrame#scoreBreakdown { background: #fffefa; border: 1px solid #ded4e8; border-radius: 13px; padding: 7px; }
            QFrame#scorePanel QLabel, QFrame#scoreBreakdown QLabel { background: transparent; }
            QLabel#scoreLabel { font-weight: 600; min-width: 130px; }
            QProgressBar { background: #e5f0e6; border: none; border-radius: 10px; height: 21px; text-align: center; color:#403b4d; }
            QProgressBar::chunk { background: #a996cf; border-radius: 10px; }
            QLabel#scopeTitle, QLabel#fieldLabel, QLabel#emptyHeading { font-weight: 700; color: #5f547b; }
            QLabel#emptyHeading[verdictTone="safe"] { color: #2f6b3c; font-size: 22px; }
            QLabel#emptyHeading[verdictTone="warning"] { color: #7a5700; font-size: 22px; }
            QLabel#emptyHeading[verdictTone="danger"] { color: #9b2929; font-size: 22px; }
            QLabel#emptyHeading[verdictTone="unknown"] { color: #5f547b; font-size: 22px; }
            QLineEdit { background: #fffefa; border: 1px solid #cfc4dd; border-radius: 14px; padding: 11px; }
            QLineEdit:focus { border: 2px solid #9d88c4; }
            QComboBox { background: #fffefa; border: 1px solid #cfc4dd; border-radius: 13px; padding: 7px 28px 7px 9px; }
            QPushButton { background: #8f7abb; color: white; border: none; border-radius: 15px; padding: 11px 18px; font-weight: 700; }
            QPushButton:hover { background: #7964a6; }
            QPushButton:disabled { background: #d8d1df; color: #f8f6fa; }
            QPushButton#accentButton { background: #92bd9a; color: #24382a; border: 1px solid #78a982; border-radius: 17px; padding: 12px 20px; }
            QPushButton#accentButton:hover { background: #80ae89; }
            QPushButton#secondaryButton { background: #f5e9f1; color: #65577f; border: 1px solid #d5bdd0; border-radius: 15px; }
            QPushButton#secondaryButton:hover { background: #eddae7; }
            QPushButton#secondaryButton:disabled { background: #f2f4f7; color: #98a2b3; border-color: #d0d5dd; }
            QPushButton#dangerButton { background: white; color: #b42318; border: 1px solid #f0b4ae; }
            QPushButton#dangerButton:hover { background: #fff1f0; }
            QPushButton#dangerButton:disabled { background: #f2f4f7; color: #98a2b3; border-color: #d0d5dd; }
            QPushButton#windowControlButton, QPushButton#closeButton { min-width: 36px; max-width: 36px; min-height: 30px; max-height: 30px; padding: 0; font-size: 17px; background: #fffefa; color: #5f547b; border: 1px solid #d8cee3; border-radius: 12px; }
            QPushButton#windowControlButton:hover { background: #eee8f8; color: #51466e; }
            QPushButton#closeButton:hover { background: #d92d20; color: white; border-color: #d92d20; }
            QPushButton#expandButton { min-width: 34px; max-width: 34px; min-height: 30px; max-height: 30px; padding: 0; border-radius: 15px; background: #d9cdef; color: #51466e; font-size: 18px; }
            QPushButton#expandButton:hover { background: #c7b7e2; }
            QLabel#validationLabel { color: #667085; }
            QLabel#validationLabel[state="success"] { color: #067647; }
            QLabel#validationLabel[state="error"] { color: #b42318; }
            QTabWidget::pane { background: #fbfaf5; border: 1px solid #ded4e8; border-top: none; border-bottom-left-radius: 16px; border-bottom-right-radius: 16px; }
            QTabBar::tab { padding: 10px 18px; margin-right: 4px; }
            QTabBar::tab { background: #f4e8f0; border-top-left-radius: 12px; border-top-right-radius: 12px; }
            QTabBar::tab:selected { color: #5f547b; font-weight: 700; background:#e8f2e8; }
            QPlainTextEdit, QTextBrowser { background: #fffefa; border: 1px solid #ded4e8; border-radius: 16px; padding: 12px; }
            QLabel#imagePreview { background: #e8f2e8; color: #5f547b; border: 2px solid #c9ddcb; border-radius: 20px; padding: 10px; }
            QLabel#historyCount { background: #e8f2e8; color: #396247; border: 1px solid #bfd7c2; border-radius: 12px; padding: 6px 12px; font-weight: 700; }
            QTableWidget { background: #fffefa; alternate-background-color: #f6f2fa; border: 1px solid #ded4e8; border-radius: 14px; gridline-color: transparent; selection-background-color: #dcecdc; selection-color: #2e4936; outline: none; }
            QTableWidget::item { padding: 8px; border-bottom: 1px solid #eee8f2; }
            QTableWidget::item:selected { background: #dcecdc; color: #2e4936; }
            QHeaderView::section { background: #e8f2e8; color: #4f4568; border: none; border-bottom: 1px solid #bfd7c2; padding: 10px 8px; font-weight: 700; }
            QScrollBar:vertical { background: #f3f5ef; width: 13px; margin: 3px; border: none; border-radius: 6px; }
            QScrollBar::handle:vertical { background: #9fc8a6; min-height: 34px; border-radius: 5px; }
            QScrollBar::handle:vertical:hover { background: #7fb18a; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; background: transparent; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
            QScrollBar:horizontal { background: #f3f5ef; height: 13px; margin: 3px; border: none; border-radius: 6px; }
            QScrollBar::handle:horizontal { background: #9fc8a6; min-width: 34px; border-radius: 5px; }
            QScrollBar::handle:horizontal:hover { background: #7fb18a; }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; background: transparent; }
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
            """
        )


def run(smoke_test: bool = False) -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Technical Trace")
    window = TechnicalTraceWindow()
    if smoke_test:
        window.show()
        app.processEvents()
        controls_missing = not window.landing_close_button.isVisible()
        window.close()
        return 2 if controls_missing else 0
    window.show()
    return app.exec()
