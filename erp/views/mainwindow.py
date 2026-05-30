"""
主窗口
"""
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QStackedWidget,
    QMenuBar, QMenu, QStatusBar, QLabel, QFrame,
    QPushButton, QVBoxLayout, QListWidget, QListWidgetItem
)
from PySide6.QtGui import QAction
from PySide6.QtCore import Qt, QSize, QSettings

from erp.views.panels.dicom_convert import DicomConvertPanel
from erp.views.panels.file_manager import FileManagerPanel
from erp.views.panels.structural import StructuralPanel
from erp.views.panels.functional import FunctionalPanel
from erp.views.panels.transform import TransformPanel

class MainWindow(QMainWindow):
    """主窗口"""

    def __init__(self, config):
        super().__init__()
        self.config = config
        self.current_panel = None

        self._init_ui()
        self._init_menu()
        self._load_config()

    def _init_ui(self):
        """初始化界面"""
        self.setWindowTitle("Easy-R-Images-Processer")
        self.setMinimumSize(1200, 800)

        # 中央控件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 左侧导航栏
        self.nav_panel = self._create_nav_panel()
        main_layout.addWidget(self.nav_panel)

        # 分隔线
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setStyleSheet("background-color: #3e3e3e;")
        main_layout.addWidget(line)

        # 右侧内容区
        self.content_stack = QStackedWidget()
        main_layout.addWidget(self.content_stack)

        # 设置右侧内容区的拉伸因子,使其占据主要空间
        main_layout.setStretch(0, 0)  # 导航栏固定宽度
        main_layout.setStretch(1, 0)  # 分隔线固定宽度
        main_layout.setStretch(2, 1)  # 内容区可扩展

        # 创建功能面板
        self._create_panels()

    def _create_nav_panel(self):
        """创建导航面板"""
        widget = QWidget()
        widget.setMaximumWidth(200)
        widget.setMinimumWidth(180)
        widget.setStyleSheet("""
            QWidget {
                background-color: #252526;
            }
        """)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 20, 10, 10)
        layout.setSpacing(5)

        # 标题
        title = QLabel("Easy-R")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #4a9eff; padding: 10px;")
        layout.addWidget(title)

        # 导航列表
        self.nav_list = QListWidget()
        self.nav_list.setStyleSheet("""
            QListWidget {
                background-color: #252526;
                color: #d4d4d4;
                border: none;
                font-size: 13px;
            }
            QListWidget::item {
                padding: 12px 10px;
                border-radius: 4px;
                margin: 2px 0;
            }
            QListWidget::item:hover {
                background-color: #3e3e3e;
            }
            QListWidget::item:selected {
                background-color: #4a9eff;
                color: white;
            }
        """)

        nav_items = [
            "1. DICOM 转换",
            "2. 文件管理",
            "3. 结构像处理",
            "4. 功能像处理",
            "5. 变换与合并"
        ]

        for item in nav_items:
            list_item = QListWidgetItem(item)
            list_item.setSizeHint(QSize(180, 40))
            self.nav_list.addItem(list_item)

        self.nav_list.currentRowChanged.connect(self._on_nav_changed)
        layout.addWidget(self.nav_list)

        layout.addStretch()

        # 版本信息
        from erp import __version__
        version_label = QLabel(f"v{__version__}")
        version_label.setStyleSheet("color: #666; font-size: 11px;")
        version_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(version_label)

        return widget

    def _create_panels(self):
        """创建功能面板"""
        # 先断开旧连接(如果存在)
        if hasattr(self, 'file_panel'):
            try:
                self.file_panel.file_selected.disconnect(self.structural_panel.set_file)
                self.file_panel.file_selected.disconnect(self.functional_panel.set_file)
            except:
                pass  # 没有连接也不报错

        self.dicom_panel = DicomConvertPanel(self.config)
        self.file_panel = FileManagerPanel(self.config, with_preview=True)
        self.structural_panel = StructuralPanel(self.config, with_preview=True)
        self.functional_panel = FunctionalPanel(self.config, with_preview=True)
        self.transform_panel = TransformPanel(self.config, with_preview=True)

        # 建立面板间通信
        self.dicom_panel.file_manager = self.file_panel
        self.file_panel.file_selected.connect(self.structural_panel.set_file)
        self.file_panel.file_selected.connect(self.functional_panel.set_file)  # ← 功能像面板也接收文件

        # 添加到堆栈
        self.content_stack.addWidget(self.dicom_panel)
        self.content_stack.addWidget(self.file_panel)
        self.content_stack.addWidget(self.structural_panel)
        self.content_stack.addWidget(self.functional_panel)
        self.content_stack.addWidget(self.transform_panel)

    def _on_nav_changed(self, index):
        """导航切换"""
        self.content_stack.setCurrentIndex(index)

        # 更新导航项样式
        for i in range(self.nav_list.count()):
            item = self.nav_list.item(i)
            if i == index:
                item.setSelected(True)
            else:
                item.setSelected(False)

    def _init_menu(self):
        """初始化菜单栏"""
        menubar = self.menuBar()

        # 文件菜单
        file_menu = menubar.addMenu("文件 (&F)")

        set_dcm2niix_action = QAction("设置 dcm2niix 路径...", self)
        set_dcm2niix_action.triggered.connect(self._set_dcm2niix_path)
        file_menu.addAction(set_dcm2niix_action)

        file_menu.addSeparator()

        # BIDS 组织导出
        bids_export_action = QAction("📦 导出为 BIDS 结构...", self)
        bids_export_action.triggered.connect(self._export_bids)
        file_menu.addAction(bids_export_action)

        file_menu.addSeparator()

        exit_action = QAction("退出", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # 显示菜单
        display_menu = menubar.addMenu("显示 (&V)")

        appearance_action = QAction("🎨 窗口外观...", self)
        appearance_action.triggered.connect(self._show_appearance_settings)
        display_menu.addAction(appearance_action)

        # 工具菜单
        tool_menu = menubar.addMenu("工具 (&T)")

        clear_config_action = QAction("重置配置", self)
        clear_config_action.triggered.connect(self._reset_config)
        tool_menu.addAction(clear_config_action)

        # 帮助菜单
        help_menu = menubar.addMenu("帮助 (&H)")

        about_action = QAction("关于", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _load_config(self):
        """加载配置"""
        if self.config.dcm2niix_path:
            self.dicom_panel.converter = None  # 会在首次转换时初始化

    def _set_dcm2niix_path(self):
        """设置 dcm2niix 路径"""
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择 dcm2niix 可执行文件", "",
            "Executable Files (*.exe);;All Files (*)"
        )

        if file_path:
            self.config.dcm2niix_path = file_path
            QMessageBox.information(self, "成功", f"dcm2niix 路径已设置")

    def _reset_config(self):
        """重置配置"""
        from PySide6.QtWidgets import QMessageBox

        reply = QMessageBox.question(
            self, "确认", "确定要重置所有配置吗?",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self.config.settings = self.config.get_default_config()
            self.config.save()
            QMessageBox.information(self, "成功", "配置已重置")

    def _export_bids(self):
        """导出 BIDS 结构"""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel
        from PySide6.QtWidgets import QPushButton, QLineEdit, QFileDialog, QProgressBar
        from PySide6.QtCore import Qt
        from erp.utils.bids_organizer import BIDSOrganizer
        from erp.utils.file_registry import FileRegistry

        # 创建对话框
        dialog = QDialog(self)
        dialog.setWindowTitle("导出为 BIDS 结构")
        dialog.setMinimumSize(500, 300)

        layout = QVBoxLayout(dialog)

        # 说明
        info_label = QLabel(
            "将文件管理器中的文件按 BIDS 结构组织并导出到指定目录\n"
            "（仅复制文件，不删除原文件）"
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #888; padding: 10px;")
        layout.addWidget(info_label)

        # 输出目录选择
        dir_layout = QHBoxLayout()
        dir_layout.addWidget(QLabel("输出目录:"))
        output_edit = QLineEdit()
        output_edit.setPlaceholderText("选择输出目录...")
        dir_layout.addWidget(output_edit)
        dir_btn = QPushButton("浏览")
        dir_btn.clicked.connect(lambda: self._select_bids_output_dir(output_edit))
        dir_layout.addWidget(dir_btn)
        layout.addLayout(dir_layout)

        # 进度条
        progress_bar = QProgressBar()
        progress_bar.setValue(0)
        layout.addWidget(progress_bar)

        progress_label = QLabel("就绪")
        progress_label.setStyleSheet("color: #888; font-size: 11px;")
        layout.addWidget(progress_label)

        # 按钮
        btn_layout = QHBoxLayout()
        export_btn = QPushButton("开始导出")
        export_btn.setStyleSheet("""
            QPushButton {
                background-color: #4a9eff;
                color: white;
                padding: 8px 16px;
                border-radius: 3px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3a8eef;
            }
        """)
        btn_layout.addWidget(export_btn)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(cancel_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        def on_progress(current, total, text):
            progress_bar.setValue(int(current / total * 100))
            progress_label.setText(f"{text} ({current}/{total})")

        def on_export():
            output_dir = output_edit.text().strip()
            if not output_dir:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(dialog, "警告", "请选择输出目录")
                return

            export_btn.setEnabled(False)
            dir_btn.setEnabled(False)

            try:
                registry = FileRegistry()
                result = BIDSOrganizer.export_to_bids(
                    registry,
                    output_dir,
                    progress_callback=on_progress
                )

                progress_label.setText(f"✅ 完成！共导出 {len(result)} 个文件")
                progress_bar.setValue(100)

                from PySide6.QtWidgets import QMessageBox
                QMessageBox.information(
                    dialog,
                    "导出完成",
                    f"成功导出 {len(result)} 个文件到 BIDS 结构\n\n{output_dir}"
                )
            except Exception as e:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.critical(dialog, "错误", f"导出失败:\n{str(e)}")
            finally:
                export_btn.setEnabled(True)
                dir_btn.setEnabled(True)

        export_btn.clicked.connect(on_export)

        dialog.exec_()

    def _select_bids_output_dir(self, line_edit):
        """选择 BIDS 输出目录"""
        from PySide6.QtWidgets import QFileDialog
        dir_path = QFileDialog.getExistingDirectory(self, "选择 BIDS 输出目录")
        if dir_path:
            line_edit.setText(dir_path)

    def _show_appearance_settings(self):
        """显示外观设置对话框"""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QRadioButton
        from PySide6.QtWidgets import QButtonGroup, QPushButton, QMessageBox
        from PySide6.QtCore import QSettings

        dialog = QDialog(self)
        dialog.setWindowTitle("窗口外观设置")
        dialog.setMinimumWidth(400)

        layout = QVBoxLayout(dialog)

        # 标题
        title_label = QLabel("选择窗口外观风格：")
        title_label.setStyleSheet("font-size: 14px; font-weight: bold; padding: 10px;")
        layout.addWidget(title_label)

        # 主题选择
        theme_group = QButtonGroup(dialog)

        # 获取当前主题
        settings = QSettings("EasyR", "Appearance")
        current_theme = settings.value("theme", "dark", type=str)

        themes = [
            ("dark", " 深色主题", "深色背景，适合长时间工作"),
            ("light", "️ 浅色主题", "浅色背景，清晰明亮"),
            ("system", "💻 跟随系统", "根据系统设置自动切换"),
        ]

        for value, label, desc in themes:
            h_layout = QHBoxLayout()
            radio = QRadioButton(label)
            radio.setChecked(value == current_theme)
            h_layout.addWidget(radio)
            h_layout.addStretch()
            layout.addLayout(h_layout)
            theme_group.addButton(radio, len(themes))

            desc_label = QLabel(f"   {desc}")
            desc_label.setStyleSheet("color: #888; font-size: 11px;")
            layout.addWidget(desc_label)

            # 保存映射
            radio.setProperty("theme_value", value)

        layout.addSpacing(15)

        # 提示
        hint_label = QLabel("💡 提示：更改主题后需要重启应用才能生效")
        hint_label.setStyleSheet(
            "color: #ffa500; font-size: 11px; padding: 10px; background-color: rgba(255, 165, 0, 0.1); border-radius: 3px;")
        layout.addWidget(hint_label)

        layout.addSpacing(10)

        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(cancel_btn)
        ok_btn = QPushButton("确定")
        ok_btn.setDefault(True)
        ok_btn.setStyleSheet("""
            QPushButton {
                background-color: #4a9eff;
                color: white;
                padding: 6px 16px;
                border-radius: 3px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3a8eef;
            }
        """)

        def on_ok():
            selected_theme = None
            for btn in theme_group.buttons():
                if btn.isChecked():
                    selected_theme = btn.property("theme_value")
                    break

            if selected_theme:
                settings.setValue("theme", selected_theme)
                QMessageBox.information(
                    dialog,
                    "设置已保存",
                    "外观设置已保存，重启应用后生效。"
                )
                dialog.accept()

        ok_btn.clicked.connect(on_ok)
        btn_layout.addWidget(ok_btn)
        layout.addLayout(btn_layout)

        dialog.exec_()

    def _show_about(self):
        """显示关于"""
        from PySide6.QtWidgets import QMessageBox
        from erp import __version__

        QMessageBox.about(
            self, "关于",
            f"<h2>Easy-R-Images-Processer</h2>"
            f"<p>版本:{__version__}</p>"
            f"<p>小鼠/兔子脑 MRI 序列管理与后处理工具</p>"
        )
