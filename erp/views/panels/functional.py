"""
功能像处理面板（最小化修改版）
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QCheckBox,
    QPushButton, QFormLayout, QLineEdit, QFileDialog, QComboBox,
    QProgressBar, QLabel, QMessageBox, QScrollArea, QDoubleSpinBox,
    QListWidget, QListWidgetItem  # ← 添加 QDesktopServices
)
from PySide6.QtCore import Qt, QThread, Signal, QUrl  # ← 添加 QUrl
from PySide6.QtGui import QDesktopServices
from pathlib import Path
from erp.views.panels.base_panel import BasePanel
import os  # ← 添加 os 模块

class FunctionalWorker(QThread):
    """功能像处理工作线程"""
    progress = Signal(int, str)
    finished = Signal(object)
    error = Signal(str)

    def __init__(self, processor, params):
        super().__init__()
        self.processor = processor
        self.params = params

    def run(self):
        try:
            processor = self.processor
            import psutil
            process = psutil.Process()
            mem_gb = process.memory_info().rss / 1024 / 1024 / 1024
            print(f"⚠️ 启动前内存使用：{mem_gb:.2f} GB")
            from erp.core.functional import FunctionalProcessor
            processor = FunctionalProcessor()
            result = processor.process_functional(
                bold_path=self.params['bold_path'],
                t1w_path=self.params['t1w_path'],
                output_dir=self.params['output_dir'],
                template_path=self.params.get('template_path'),
                processing_mode=self.params.get('processing_mode', 'fast'),
                target_resolution=self.params.get('target_resolution'),
                do_motion_correction=self.params.get('do_motion_correction', True),
                do_bold_mean=self.params.get('do_bold_mean', True),
                do_bold_to_t1=self.params.get('do_bold_to_t1', True),
                do_map_to_template=self.params.get('do_map_to_template', True),
                t1_to_template_transforms=self.params.get('t1_to_template_transforms'),
                progress_callback=lambda v, t: self.progress.emit(v, t)
            )
            mem_gb = process.memory_info().rss / 1024 / 1024 / 1024
            print(f"✅ 完成后内存使用：{mem_gb:.2f} GB")
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))

class FunctionalPanel(BasePanel):
    """功能像处理面板"""
    def __init__(self, config, parent=None, with_preview=True):
        self.config = config
        self.processor = None
        self.current_worker = None
        self.t1_to_template_transforms = None
        self.direction_combo = QComboBox()
        self.direction_combo.addItem("LIP (默认)", "LIP")
        self.direction_combo.addItem("RPI", "RPI")
        self.direction_combo.addItem("LAS", "LAS")
        super().__init__("4. 功能像处理 ", parent, with_preview)

    def _create_tool_panel(self):
        """创建工具面板"""
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll_area.setStyleSheet("""
            QScrollArea {
                background-color: transparent;
                border: none;
            }
            QScrollArea > QWidget > QWidget {
                background-color: transparent;
            }
        """)
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(8)
        # 确保内容顶部对齐
        layout.setAlignment(Qt.AlignTop)

        # ========== 1. BOLD 文件选择 ==========
        bold_group = QGroupBox("📁 BOLD 序列文件（4D）")
        bold_layout = QHBoxLayout()
        self.bold_edit = QLineEdit()
        self.bold_edit.setPlaceholderText("从文件管理器选择或浏览...")
        self.bold_edit.setReadOnly(True)
        bold_btn = QPushButton("浏览")
        bold_btn.setFixedWidth(60)
        bold_btn.clicked.connect(lambda: self._select_file(self.bold_edit, "BOLD"))
        bold_layout.addWidget(self.bold_edit)
        bold_layout.addWidget(bold_btn)
        bold_group.setLayout(bold_layout)
        layout.addWidget(bold_group)

        # ========== 2. T1w 参考文件 ==========
        t1w_group = QGroupBox("📁 T1w 结构像参考（已配准到模板）")
        t1w_layout = QHBoxLayout()
        self.t1w_edit = QLineEdit()
        self.t1w_edit.setPlaceholderText("从文件管理器选择或浏览...")
        self.t1w_edit.setReadOnly(True)
        t1w_btn = QPushButton("浏览")
        t1w_btn.setFixedWidth(60)
        t1w_btn.clicked.connect(lambda: self._select_file(self.t1w_edit, "T1w"))
        t1w_layout.addWidget(self.t1w_edit)
        t1w_layout.addWidget(t1w_btn)
        t1w_group.setLayout(t1w_layout)
        layout.addWidget(t1w_group)

        # ========== 3. 模板文件 ==========
        template_group = QGroupBox("📁 模板文件（可选）")
        template_layout = QHBoxLayout()
        self.template_edit = QLineEdit()
        self.template_edit.setPlaceholderText("选择模板文件...")
        template_btn = QPushButton("浏览")
        template_btn.setFixedWidth(60)
        template_btn.clicked.connect(lambda: self._select_file(self.template_edit, "模板"))
        template_layout.addWidget(self.template_edit)
        template_layout.addWidget(template_btn)
        template_group.setLayout(template_layout)
        layout.addWidget(template_group)
        self.template_info_label = QLabel("模板信息：未选择")
        self.template_info_label.setStyleSheet("color: #888; font-size: 10px;")
        self.template_info_label.setWordWrap(True)
        layout.addWidget(self.template_info_label)

        # ========== 4. 输出目录 ==========
        output_group = QGroupBox("📂 输出目录")
        output_layout = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("选择输出目录...")
        output_btn = QPushButton("浏览")
        output_btn.setFixedWidth(60)
        output_btn.clicked.connect(self._select_output_dir)

        # 打开目录按钮
        self.open_dir_btn = QPushButton("📂")
        self.open_dir_btn.setFixedWidth(40)
        self.open_dir_btn.setToolTip("打开输出目录")
        self.open_dir_btn.clicked.connect(self._open_output_directory)
        self.open_dir_btn.setEnabled(False)

        output_layout.addWidget(self.output_edit)
        output_layout.addWidget(output_btn)
        output_layout.addWidget(self.open_dir_btn)
        output_group.setLayout(output_layout)
        layout.addWidget(output_group)

        # ========== 5. 处理模式/分辨率选择 ==========
        mode_group = QGroupBox("️ 处理模式")
        mode_layout = QHBoxLayout()
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("🚀 快速模式 (0.5mm)", "fast")
        self.mode_combo.addItem("⚖️ 标准模式 (0.3mm)", "standard")
        self.mode_combo.addItem(" 高质量 (0.2mm)", "high")
        self.mode_combo.addItem("📐 自定义  ", "custom")
        self.mode_combo.setCurrentIndex(0)
        self.mode_combo.setToolTip("快速模式：内存占用低，速度快\n标准模式：平衡质量和速度\n高质量：最高分辨率，内存需求高")
        self.mode_combo.setMinimumWidth(180)
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)
        mode_layout.addWidget(QLabel("目标分辨率:"))
        mode_layout.addWidget(self.mode_combo)
        self.resolution_spin = QDoubleSpinBox()
        self.resolution_spin.setRange(0.1, 5.0)
        self.resolution_spin.setValue(0.5)
        self.resolution_spin.setSingleStep(0.1)
        self.resolution_spin.setSuffix(" mm")
        self.resolution_spin.setEnabled(False)
        self.resolution_spin.setMinimumWidth(100)
        mode_layout.addWidget(self.resolution_spin)
        mode_layout.addStretch()
        mode_group.setLayout(mode_layout)
        layout.addWidget(mode_group)
        direction_group = QGroupBox("🧭 目标空间方向")
        direction_layout = QHBoxLayout()
        direction_layout.addWidget(QLabel("统一重定向为："))
        direction_layout.addWidget(self.direction_combo)
        direction_group.setLayout(direction_layout)
        layout.addWidget(direction_group)

        # ========== 6. 处理流程 ==========
        process_group = QGroupBox("⚙️ 处理流程")
        process_layout = QVBoxLayout()
        process_layout.setSpacing(5)
        self.motion_check = QCheckBox("① 运动校正（所有时间点配准）")
        self.motion_check.setChecked(True)
        process_layout.addWidget(self.motion_check)
        self.mean_check = QCheckBox(" BOLD 平均化（生成 mean BOLD）")
        self.mean_check.setChecked(True)
        process_layout.addWidget(self.mean_check)
        self.reg_check = QCheckBox("③ BOLD 到 T1w 配准（仿射）")
        self.reg_check.setChecked(True)
        process_layout.addWidget(self.reg_check)
        self.template_check = QCheckBox("④ 映射到模板空间（需要模板文件）")
        self.template_check.setChecked(True)
        process_layout.addWidget(self.template_check)
        process_group.setLayout(process_layout)
        layout.addWidget(process_group)

        # ========== 7. 进度 ==========
        progress_group = QGroupBox("📊 进度")
        progress_layout = QVBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedHeight(25)
        progress_layout.addWidget(self.progress_bar)
        self.progress_label = QLabel("就绪")
        self.progress_label.setStyleSheet("color: #888; font-size: 11px;")
        progress_layout.addWidget(self.progress_label)
        progress_group.setLayout(progress_layout)
        layout.addWidget(progress_group)

        # ========== 8. 输出文件列表 ==========
        output_file_group = QGroupBox(" 输出文件列表 (点击预览)")
        output_file_layout = QVBoxLayout()
        self.output_file_list = QListWidget()
        self.output_file_list.setMinimumHeight(100)
        self.output_file_list.itemClicked.connect(self._on_output_file_selected)
        output_file_layout.addWidget(self.output_file_list)
        output_file_group.setLayout(output_file_layout)
        layout.addWidget(output_file_group)

        # ========== 9. 执行按钮 ==========
        self.run_btn = QPushButton("▶ 开始处理")
        self.run_btn.setFixedHeight(45)
        self.run_btn.clicked.connect(self._start_processing)
        self.run_btn.setStyleSheet("""
            QPushButton {
                background-color: #4a9eff;
                color: white;
                font-size: 14px;
                font-weight: bold;
                border-radius: 5px;  
            }
            QPushButton:hover {
                background-color: #3a8eef;
            }
            QPushButton:disabled {
                background-color: #666;
            }
        """)
        layout.addWidget(self.run_btn)
        # 底部添加弹性空间，使内容保持在顶部
        layout.addStretch()
        scroll_area.setWidget(scroll_content)
        return scroll_area

    def _open_output_directory(self):
        """打开输出目录"""
        dir_path = self.output_edit.text().strip()
        if dir_path and os.path.exists(dir_path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(dir_path))
        else:
            QMessageBox.warning(self, "警告", "输出目录不存在或未设置")

    def _on_output_file_selected(self, item):
        """选中输出文件进行预览"""
        file_path = item.data(Qt.UserRole)
        if file_path and hasattr(self, 'image_viewer'):
            self.image_viewer.load_image(file_path, "输出文件")
            self.log(f"预览文件：{file_path}")

    def _on_mode_changed(self, text):
        """模式变化时启用/禁用自定义输入"""
        if text == "📐 自定义  ":
            self.resolution_spin.setEnabled(True)
        else:
            self.resolution_spin.setEnabled(False)

    def _select_file(self, line_edit, file_type):
        """选择文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, f"选择{file_type}文件", "", "NIfTI Files (*.nii *.nii.gz)"
        )
        if file_path:
            line_edit.setText(file_path)
            if file_type == "模板":
                try:
                    import nibabel as nib
                    import numpy as np
                    import gc
                    nii = nib.load(file_path)
                    zooms = nii.header.get_zooms()[:3]
                    shape = nii.shape[:3]
                    size_gb = np.prod(shape) * 4 / (1024 ** 3)
                    self.template_info_label.setText(
                        f"模板信息：形状{shape}, 分辨率{zooms}, 大小{size_gb:.2f}GB"
                    )
                    if hasattr(nii, '_dataobj') and nii._dataobj is not None:
                        del nii._dataobj
                    gc.collect()
                except Exception as e:
                    self.template_info_label.setText(f"模板信息：无法读取 - {e}")

    def _select_output_dir(self):
        """选择输出目录"""
        dir_path = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if dir_path:
            self.output_edit.setText(dir_path)
            self.open_dir_btn.setEnabled(True)

    def set_file(self, file_path: str, file_type: str):
        """从文件管理器设置文件"""
        if file_type == "BOLD":
            self.bold_edit.setText(file_path)
            self.log(f"已设置 BOLD: {file_path}")
        elif file_type == "T1w":
            self.t1w_edit.setText(file_path)
            self.log(f"已设置 T1w 参考：{file_path}")

    def set_t1_to_template_transforms(self, transform_files: list):
        """设置 T1->模板的变换文件"""
        self.t1_to_template_transforms = transform_files
        if transform_files:
            self.log(f"✅ 已接收 T1->模板变换文件：{len(transform_files)} 个")
            for tf in transform_files:
                self.log(f"  - {Path(tf).name}")
        else:
            self.log("⚠️ 未提供 T1->模板变换文件，将仅执行 BOLD->T1 配准")

    def _start_processing(self):
        """开始处理"""
        bold_path = self.bold_edit.text().strip()
        t1w_path = self.t1w_edit.text().strip()
        output_dir = self.output_edit.text().strip()
        if not bold_path:
            QMessageBox.warning(self, "警告", "请选择 BOLD 序列文件")
            return
        if not t1w_path:
            QMessageBox.warning(self, "警告", "请选择 T1w 结构像参考")
            return
        if not output_dir:
            QMessageBox.warning(self, "警告", "请选择输出目录")
            return
        try:
            from erp.core.functional import FunctionalProcessor
            self.processor = FunctionalProcessor(target_direction="LIP")
        except ImportError as e:
            QMessageBox.critical(self, "错误", str(e))
            return
        mode_text = self.mode_combo.currentText()
        if mode_text == "📐 自定义  ":
            target_resolution = self.resolution_spin.value()
            processing_mode = "custom  "
        else:
            processing_mode = self.mode_combo.currentData()
            resolution_map = {"fast": 0.5, "standard": 0.3, "high": 0.2}
            target_resolution = resolution_map.get(processing_mode, 0.5)
        params = {
            'bold_path': bold_path,
            't1w_path': t1w_path,
            'output_dir': output_dir,
            'template_path': self.template_edit.text().strip() or None,
            'processing_mode': processing_mode,
            'target_resolution': target_resolution,
            'do_motion_correction': self.motion_check.isChecked(),
            'do_bold_mean': self.mean_check.isChecked(),
            'do_bold_to_t1': self.reg_check.isChecked(),
            'do_map_to_template': self.template_check.isChecked(),
            't1_to_template_transforms': self.t1_to_template_transforms or []
        }
        self.run_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.output_file_list.clear()
        self.current_worker = FunctionalWorker(self.processor, params)
        self.current_worker.progress.connect(self._on_progress)
        self.current_worker.finished.connect(self._on_finished)
        self.current_worker.error.connect(self._on_error)
        self.current_worker.start()
        self.log(f"开始功能像处理：{Path(bold_path).name}")
        self.log(f"目标分辨率：{target_resolution}mm")
        if self.t1_to_template_transforms:
            self.log(f"使用外部 T1->模板变换：{len(self.t1_to_template_transforms)} 个文件")

    def _on_progress(self, value, text):
        self.progress_bar.setValue(value)
        self.progress_label.setText(text)
        self.log(text)

    def _on_finished(self, result):
        self.run_btn.setEnabled(True)
        if result.get("success"):
            steps = result.get("steps_completed", [])
            outputs = result.get("outputs", {})
            self.log(f"✅ 功能像处理完成！", "SUCCESS")
            self.log(f"完成步骤：{', '.join(steps)}")
            self._scan_output_files()
            for step, path in outputs.items():
                if isinstance(path, str):
                    self.log(f"  {step}: {path}")
            if "bold_in_template" in outputs:
                if hasattr(self, 'image_viewer'):
                    self.image_viewer.load_image(outputs["bold_in_template"], "模板空间 BOLD")
            QMessageBox.information(
                self,
                "处理完成",
                f"完成 {len(steps)} 个步骤\n\n输出目录：\n{self.output_edit.text()}"
            )
        else:
            error = result.get("error", "未知错误")
            self.log(f"❌ 处理失败：{error}", "ERROR")
            QMessageBox.critical(self, "错误", f"处理失败：\n{error}")

    def _scan_output_files(self):
        """扫描输出目录并填充列表"""
        output_dir = self.output_edit.text().strip()
        if not os.path.exists(output_dir):
            return
        self.output_file_list.clear()
        extensions = ['.nii', '.nii.gz']
        count = 0
        for root, dirs, files in os.walk(output_dir):
            for file in files:
                if any(file.endswith(ext) for ext in extensions):
                    full_path = os.path.join(root, file)
                    item = QListWidgetItem(file)
                    item.setData(Qt.UserRole, full_path)
                    item.setToolTip(full_path)
                    self.output_file_list.addItem(item)
                    count += 1
        if count > 0:
            self.log(f"发现 {count} 个输出文件")
        else:
            self.log("未找到输出文件")

    def _on_error(self, error_msg):
        self.run_btn.setEnabled(True)
        self.log(error_msg, "ERROR")
        QMessageBox.critical(self, "错误", error_msg)
