# # """
# # 功能像处理面板 (fMRI BOLD)
# # 严格对齐 structural.py 布局，对接 RabbitFunctionalProcessor 流式核心
# # """
# # from PySide6.QtWidgets import (
# #     QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
# #     QPushButton, QLineEdit, QFileDialog, QComboBox,
# #     QProgressBar, QLabel, QMessageBox, QListWidget, QListWidgetItem,
# #     QScrollArea, QDoubleSpinBox
# # )
# # from PySide6.QtCore import Qt, QThread, Signal, QUrl
# # from PySide6.QtGui import QDesktopServices
# # from erp.views.panels.base_panel import BasePanel
# # from pathlib import Path
# # import os
# #
# # class FunctionalWorker(QThread):
# #     """功能像处理工作线程（对接新版流式核心）"""
# #     progress = Signal(int, str)
# #     finished = Signal(object)
# #     error = Signal(str)
# #
# #     def __init__(self, params):
# #         super().__init__()
# #         self.params = params
# #
# #     def run(self):
# #         try:
# #             # 动态导入，避免阻塞主线程
# #             from erp.core.functional import RabbitFunctionalProcessor
# #
# #             processor = RabbitFunctionalProcessor()
# #             result = processor.process_bold_pipeline(
# #                 bold_path=self.params['bold_path'],
# #                 t1w_path=self.params['t1w_path'],
# #                 mask_path=self.params['mask_path'],
# #                 template_path=self.params['template_path'],
# #                 t1_to_template_transforms=self.params['t1_to_template_transforms'],
# #                 output_dir=self.params['output_dir'],
# #                 tr=self.params.get('tr', 2.0),
# #                 slice_order=self.params.get('slice_order', 'ascending'),
# #                 progress_callback=lambda v, t: self.progress.emit(v, t)
# #             )
# #             self.finished.emit(result)
# #         except Exception as e:
# #             self.error.emit(str(e))
# #
# #
# # class FunctionalPanel(BasePanel):
# #     """功能像处理面板"""
# #
# #     def __init__(self, config, parent=None, with_preview=True):
# #         self.config = config
# #         self.current_worker = None
# #         super().__init__("4. 功能像处理", parent, with_preview)
# #
# #     def _create_tool_panel(self):
# #         """创建工具面板（带滚动区域，严格对齐 structural.py）"""
# #         scroll_area = QScrollArea()
# #         scroll_area.setWidgetResizable(True)
# #         scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
# #         scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
# #         scroll_area.setStyleSheet("""
# #             QScrollArea {
# #                 background-color: transparent;
# #                 border: none;
# #             }
# #             QScrollArea > QWidget > QWidget {
# #                 background-color: transparent;
# #             }
# #         """)
# #
# #         scroll_content = QWidget()
# #         layout = QVBoxLayout(scroll_content)
# #         layout.setContentsMargins(5, 5, 5, 5)
# #         layout.setSpacing(8)
# #         layout.setAlignment(Qt.AlignTop)
# #
# #         # ========== 1. 输入文件组 ==========
# #         input_group = QGroupBox("📁 输入文件")
# #         input_layout = QVBoxLayout()
# #         input_layout.setSpacing(5)
# #
# #         # BOLD
# #         self.bold_edit = self._create_file_input(input_layout, "BOLD 4D 序列:", "BOLD")
# #         # T1w
# #         self.t1w_edit = self._create_file_input(input_layout, "T1w 结构像:", "T1w")
# #         # Mask
# #         self.mask_edit = self._create_file_input(input_layout, "脑掩膜 (Mask):", "Mask")
# #         # Template
# #         self.template_edit = self._create_file_input(input_layout, "标准模板:", "Template")
# #
# #         # 变换文件 (Warp & Affine)
# #         self.warp_edit = self._create_file_input(input_layout, "T1->模板 Warp:", "Warp", filter_str="NIfTI Files (*.nii *.nii.gz)")
# #         self.affine_edit = self._create_file_input(input_layout, "T1->模板 Affine:", "Affine", filter_str="Transform Files (*.mat *.txt)")
# #
# #         input_group.setLayout(input_layout)
# #         layout.addWidget(input_group)
# #
# #         # ========== 2. 采集参数组 ==========
# #         param_group = QGroupBox("⚙️ 采集参数")
# #         param_layout = QHBoxLayout()
# #
# #         param_layout.addWidget(QLabel("TR (重复时间):"))
# #         self.tr_spin = QDoubleSpinBox()
# #         self.tr_spin.setRange(0.1, 10.0)
# #         self.tr_spin.setValue(2.0)
# #         self.tr_spin.setSingleStep(0.1)
# #         self.tr_spin.setSuffix(" s")
# #         param_layout.addWidget(self.tr_spin)
# #
# #         param_layout.addSpacing(15)
# #         param_layout.addWidget(QLabel("切片顺序:"))
# #         self.slice_combo = QComboBox()
# #         self.slice_combo.addItems(["ascending (顺序)", "descending (逆序)", "interleaved (间隔)"])
# #         param_layout.addWidget(self.slice_combo)
# #
# #         param_layout.addStretch()
# #         param_group.setLayout(param_layout)
# #         layout.addWidget(param_group)
# #
# #         # ========== 3. 输出目录 ==========
# #         output_group = QGroupBox("📂 输出目录")
# #         output_layout = QHBoxLayout()
# #         self.output_edit = QLineEdit()
# #         self.output_edit.setPlaceholderText("选择输出目录...")
# #         self.output_edit.setReadOnly(True)
# #         output_btn = QPushButton("浏览")
# #         output_btn.setFixedWidth(60)
# #         output_btn.clicked.connect(self._select_output_dir)
# #
# #         self.open_dir_btn = QPushButton("📂")
# #         self.open_dir_btn.setFixedWidth(40)
# #         self.open_dir_btn.setToolTip("打开输出目录")
# #         self.open_dir_btn.clicked.connect(self._open_output_directory)
# #         self.open_dir_btn.setEnabled(False)
# #
# #         output_layout.addWidget(self.output_edit)
# #         output_layout.addWidget(output_btn)
# #         output_layout.addWidget(self.open_dir_btn)
# #         output_group.setLayout(output_layout)
# #         layout.addWidget(output_group)
# #
# #         # ========== 4. 进度 ==========
# #         progress_group = QGroupBox("📊 进度")
# #         progress_layout = QVBoxLayout()
# #         self.progress_bar = QProgressBar()
# #         self.progress_bar.setValue(0)
# #         self.progress_bar.setFixedHeight(25)
# #         progress_layout.addWidget(self.progress_bar)
# #         self.progress_label = QLabel("就绪")
# #         self.progress_label.setStyleSheet("color: #888; font-size: 11px;")
# #         progress_layout.addWidget(self.progress_label)
# #         progress_group.setLayout(progress_layout)
# #         layout.addWidget(progress_group)
# #
# #         # ========== 5. 输出文件列表 ==========
# #         output_file_group = QGroupBox("📄 输出文件列表 (点击预览)")
# #         output_file_layout = QVBoxLayout()
# #         self.output_file_list = QListWidget()
# #         self.output_file_list.setMinimumHeight(100)
# #         self.output_file_list.itemClicked.connect(self._on_output_file_selected)
# #         output_file_layout.addWidget(self.output_file_list)
# #         output_file_group.setLayout(output_file_layout)
# #         layout.addWidget(output_file_group)
# #
# #         # ========== 6. 执行按钮 ==========
# #         self.run_btn = QPushButton("▶ 开始处理")
# #         self.run_btn.setFixedHeight(45)
# #         self.run_btn.clicked.connect(self._start_processing)
# #         self.run_btn.setStyleSheet("""
# #             QPushButton {
# #                 background-color: #4a9eff;
# #                 color: white;
# #                 font-size: 14px;
# #                 font-weight: bold;
# #                 border-radius: 5px;
# #             }
# #             QPushButton:hover {
# #                 background-color: #3a8eef;
# #             }
# #             QPushButton:disabled {
# #                 background-color: #666;
# #             }
# #         """)
# #         layout.addWidget(self.run_btn)
# #
# #         layout.addStretch()
# #         scroll_area.setWidget(scroll_content)
# #         return scroll_area
# #
# #     # ==========================================
# #     # UI 辅助构建方法
# #     # ==========================================
# #     def _create_file_input(self, parent_layout, label_text, file_type, filter_str="NIfTI Files (*.nii *.nii.gz)"):
# #         """统一创建文件选择行"""
# #         row_layout = QHBoxLayout()
# #         row_layout.setContentsMargins(0, 0, 0, 0)
# #         lbl = QLabel(label_text)
# #         lbl.setFixedWidth(110)
# #         lbl.setStyleSheet("font-weight: bold;")
# #         row_layout.addWidget(lbl)
# #
# #         edit = QLineEdit()
# #         edit.setPlaceholderText(f"选择{file_type}文件...")
# #         edit.setReadOnly(True)
# #         row_layout.addWidget(edit)
# #
# #         btn = QPushButton("浏览")
# #         btn.setFixedWidth(60)
# #         btn.clicked.connect(lambda: self._select_file(edit, file_type, filter_str))
# #         row_layout.addWidget(btn)
# #
# #         parent_layout.addLayout(row_layout)
# #         return edit
# #
# #     # ==========================================
# #     # 事件与交互逻辑
# #     # ==========================================
# #     def _select_file(self, line_edit, file_type, filter_str="NIfTI Files (*.nii *.nii.gz)"):
# #         file_path, _ = QFileDialog.getOpenFileName(self, f"选择{file_type}文件", "", filter_str)
# #         if file_path:
# #             line_edit.setText(file_path)
# #             self.log(f"已选择 {file_type}: {Path(file_path).name}")
# #             # ✅ 如果是 BOLD 文件，自动读取 TR
# #             if file_type == "BOLD":
# #                 self._auto_detect_tr(file_path)
# #
# #
# #
# #     def _select_output_dir(self):
# #         dir_path = QFileDialog.getExistingDirectory(self, "选择输出目录")
# #         if dir_path:
# #             self.output_edit.setText(dir_path)
# #             self.open_dir_btn.setEnabled(True)
# #
# #     def _open_output_directory(self):
# #         dir_path = self.output_edit.text().strip()
# #         if dir_path and os.path.exists(dir_path):
# #             QDesktopServices.openUrl(QUrl.fromLocalFile(dir_path))
# #         else:
# #             QMessageBox.warning(self, "警告", "输出目录不存在或未设置")
# #
# #     def _on_output_file_selected(self, item):
# #         file_path = item.data(Qt.UserRole)
# #         if file_path and hasattr(self, 'image_viewer'):
# #             self.image_viewer.load_image(file_path, "输出文件")
# #             self.log(f"预览文件：{Path(file_path).name}")
# #
# #     # ==========================================
# #     # 外部接口 (兼容 mainwindow.py 信号绑定)
# #     # ==========================================
# #     def set_file(self, file_path: str, file_type: str):
# #         """从文件管理器或上游面板接收文件路径"""
# #         if file_type == "BOLD":
# #             self.bold_edit.setText(file_path)
# #             self._auto_detect_tr(file_path)  # ✅ 自动读取
# #         elif file_type == "T1w":
# #             self.t1w_edit.setText(file_path)
# #         elif file_type in ["Mask", "mask"]:
# #             self.mask_edit.setText(file_path)
# #         elif file_type in ["Template", "template"]:
# #             self.template_edit.setText(file_path)
# #         self.log(f"✅ 已接收外部文件 [{file_type}]: {Path(file_path).name}")
# #
# #     def set_t1_to_template_transforms(self, transform_files: list):
# #         """接收上游（结构像面板）传递的 T1->模板 变换文件并自动填入"""
# #         if not transform_files:
# #             self.log("⚠️ 未接收到 T1->模板变换文件")
# #             return
# #
# #         self.log(f"✅ 已接收上游 T1->模板变换文件：{len(transform_files)} 个")
# #         for tf in transform_files:
# #             tf_name = Path(tf).name.lower()
# #             if 'warp' in tf_name or tf_name.endswith('.nii.gz'):
# #                 self.warp_edit.setText(tf)
# #                 self.log(f"  - 自动填入 Warp: {Path(tf).name}")
# #             elif 'affine' in tf_name or tf_name.endswith('.mat'):
# #                 self.affine_edit.setText(tf)
# #                 self.log(f"  - 自动填入 Affine: {Path(tf).name}")
# #
# #     # ==========================================
# #     # 核心执行逻辑
# #     # ==========================================
# #     def _start_processing(self):
# #         bold_path = self.bold_edit.text().strip()
# #         t1w_path = self.t1w_edit.text().strip()
# #         mask_path = self.mask_edit.text().strip()
# #         template_path = self.template_edit.text().strip()
# #         warp_path = self.warp_edit.text().strip()
# #         affine_path = self.affine_edit.text().strip()
# #         output_dir = self.output_edit.text().strip()
# #
# #         # 必填项校验
# #         if not all([bold_path, t1w_path, mask_path, output_dir]):
# #             QMessageBox.warning(self, "参数缺失", "BOLD、T1w、Mask 和 输出目录 为必填项！")
# #             return
# #
# #         if not template_path or not warp_path or not affine_path:
# #             QMessageBox.warning(self, "参数缺失", "模板空间映射需要完整的 Template、Warp 和 Affine 文件！")
# #             return
# #
# #         # 组装变换链 (严格顺序: Warp -> Affine)
# #         t1_to_template_transforms = [warp_path, affine_path]
# #
# #         params = {
# #             'bold_path': bold_path,
# #             't1w_path': t1w_path,
# #             'mask_path': mask_path,
# #             'template_path': template_path,
# #             't1_to_template_transforms': t1_to_template_transforms,
# #             'output_dir': output_dir,
# #             'tr': self.tr_spin.value(),
# #             'slice_order': self.slice_combo.currentText().split(" ")[0]
# #         }
# #
# #         self.run_btn.setEnabled(False)
# #         self.progress_bar.setValue(0)
# #         self.output_file_list.clear()
# #
# #         self.current_worker = FunctionalWorker(params)
# #         self.current_worker.progress.connect(self._on_progress)
# #         self.current_worker.finished.connect(self._on_finished)
# #         self.current_worker.error.connect(self._on_error)
# #         self.current_worker.start()
# #
# #         self.log(f"🚀 开始流式处理：{Path(bold_path).name}")
# #
# #     def _on_progress(self, value, text):
# #         self.progress_bar.setValue(value)
# #         self.progress_label.setText(text)
# #         # 避免日志刷屏，仅记录关键节点或错误
# #         if "步骤" in text or "完成" in text or "失败" in text:
# #             self.log(text)
# #
# #     def _on_finished(self, result):
# #         self.run_btn.setEnabled(True)
# #         if result.get("success"):
# #             steps = result.get("steps_completed", [])
# #             outputs = result.get("outputs", {})
# #             self.log(f"✅ 功能像处理完成！共执行 {len(steps)} 个步骤", "SUCCESS")
# #             self._scan_output_files()
# #
# #             # 自动加载最终结果到右侧预览器
# #             if "bold_in_template" in outputs and hasattr(self, 'image_viewer'):
# #                 self.image_viewer.load_image(outputs["bold_in_template"], "模板空间 BOLD")
# #
# #             QMessageBox.information(
# #                 self, "处理完成",
# #                 f"流水线执行成功！\n\n输出目录：\n{self.output_edit.text()}"
# #             )
# #         else:
# #             error = result.get("error", "未知错误")
# #             self.log(f"❌ 处理失败：{error}", "ERROR")
# #             QMessageBox.critical(self, "错误", f"处理失败：\n{error}")
# #
# #     def _scan_output_files(self):
# #         output_dir = self.output_edit.text().strip()
# #         if not os.path.exists(output_dir):
# #             return
# #         self.output_file_list.clear()
# #         extensions = ['.nii', '.nii.gz', '.mat', '.txt']
# #         count = 0
# #         for root, dirs, files in os.walk(output_dir):
# #             for file in files:
# #                 if any(file.endswith(ext) for ext in extensions):
# #                     full_path = os.path.join(root, file)
# #                     item = QListWidgetItem(file)
# #                     item.setData(Qt.UserRole, full_path)
# #                     item.setToolTip(full_path)
# #                     self.output_file_list.addItem(item)
# #                     count += 1
# #         if count > 0:
# #             self.log(f"📂 发现 {count} 个输出文件")
# #
# #     def _auto_detect_tr(self, bold_path):
# #         """自动检测 BOLD 文件的 TR 并更新 UI"""
# #         try:
# #             import nibabel as nib
# #             import gc
# #             nii = nib.load(bold_path)
# #             zooms = nii.header.get_zooms()
# #             if len(zooms) >= 4 and zooms[3] > 0:
# #                 tr = float(zooms[3])
# #                 if tr > 10.0:
# #                     tr /= 1000.0  # 毫秒转秒
# #                 self.tr_spin.setValue(tr)
# #                 self.log(f"🔍 自动检测到该序列 TR: {tr:.3f} s")
# #             if hasattr(nii, '_dataobj') and nii._dataobj is not None:
# #                 del nii._dataobj
# #             gc.collect()
# #         except Exception as e:
# #             self.log(f"⚠️ 自动检测 TR 失败: {e}")
# #
# #     def _on_error(self, error_msg):
# #         self.run_btn.setEnabled(True)
# #         self.log(f"❌ 线程异常: {error_msg}", "ERROR")
# #         QMessageBox.critical(self, "错误", error_msg)
#
# """
# 功能像处理面板 (fMRI BOLD)
# 参考 structural.py 布局风格，对接 FunctionalProcessorV2 核心
# """
# from PySide6.QtWidgets import (
#     QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
#     QPushButton, QLineEdit, QFileDialog, QComboBox,
#     QProgressBar, QLabel, QMessageBox, QListWidget, QListWidgetItem,
#     QScrollArea, QDoubleSpinBox, QCheckBox, QFormLayout
# )
# from PySide6.QtCore import Qt, QThread, Signal, QUrl
# from PySide6.QtGui import QDesktopServices
# from erp.views.panels.base_panel import BasePanel
# from pathlib import Path
# import os
# import logging
#
#
# class FunctionalWorkerV2(QThread):
#     """功能像处理工作线程（对接 FunctionalProcessorV2）"""
#     progress = Signal(int, str)
#     finished = Signal(object)
#     error = Signal(str)
#
#     def __init__(self, params):
#         super().__init__()
#         self.params = params
#         self.logger = logging.getLogger("ERP.FunctionalWorker")
#
#     def run(self):
#         try:
#             from erp.core.functional_v2 import FunctionalProcessorV2
#
#             processor = FunctionalProcessorV2()
#             output_dir = Path(self.params['output_dir'])
#
#             # 确保输出目录存在
#             output_dir.mkdir(parents=True, exist_ok=True)
#
#             # ========== 执行各处理步骤 ==========
#             steps_completed = []
#             outputs = {}
#
#             # 步骤 1: 空间方向统一 + 头动校正
#             self.progress.emit(10, "步骤 1/5: 空间方向统一与头动校正...")
#             motion_corrected_path = processor._standardize_orientation(
#                 bold_path=self.params['bold_path'],
#                 space_path=self.params['space_path'],
#                 output_path=str(output_dir) + "/"
#             )
#             if motion_corrected_path:
#                 steps_completed.append("motion_corrected")
#                 outputs["motion_corrected"] = motion_corrected_path
#                 self.logger.info(f"头动校正完成: {motion_corrected_path}")
#
#             # 步骤 2: 获取掩码
#             self.progress.emit(30, "步骤 2/5: 获取脑掩码...")
#             reorient_mean_bold_path = os.path.join(str(output_dir), "reorient_mean_bold.nii.gz")
#             prim_mask_path = processor._get_mask_from_BOLD(
#                 t1w_path=self.params['t1w_path'],
#                 output_path=str(output_dir) + "/",
#                 _reorient_mean_bold_path=reorient_mean_bold_path
#             )
#             if prim_mask_path:
#                 steps_completed.append("mask_created")
#                 outputs["prim_mask"] = prim_mask_path
#                 self.logger.info(f"掩码创建完成: {prim_mask_path}")
#
#             # 步骤 3: 创建精确掩码
#             self.progress.emit(50, "步骤 3/5: 创建精确掩码...")
#             ac_template_path = processor._create_accurate_mask(
#                 t1w_path=self.params['t1w_path'],
#                 prim_mask_path=prim_mask_path,
#                 space_path=self.params['space_path'],
#                 atlas_path=self.params['atlas_path'],
#                 output_path=str(output_dir) + "/"
#             )
#             if ac_template_path:
#                 steps_completed.append("accurate_mask")
#                 outputs["accurate_mask"] = ac_template_path
#                 self.logger.info(f"精确掩码创建完成: {ac_template_path}")
#
#             # 步骤 4: EPI 校正
#             self.progress.emit(70, "步骤 4/5: EPI 偏置场校正...")
#             epi_corrected_path = processor.EPI_correction(
#                 _reorient_mean_bold_path=reorient_mean_bold_path,
#                 prim_mask_path=prim_mask_path,
#                 output_path=str(output_dir) + "/"
#             )
#             if epi_corrected_path:
#                 steps_completed.append("epi_corrected")
#                 outputs["epi_corrected"] = epi_corrected_path
#                 self.logger.info(f"EPI校正完成: {epi_corrected_path}")
#
#             # 步骤 5: 应用掩码到 BOLD
#             self.progress.emit(85, "步骤 5/6: 应用掩码到 BOLD...")
#             brain_path = processor._apply_mask_to_BOLD(
#                 _EPI_corrected_path=epi_corrected_path,
#                 prim_mask_path=prim_mask_path,
#                 _ac_template_path=ac_template_path,
#                 output_path=str(output_dir) + "/"
#             )
#             if brain_path:
#                 steps_completed.append("mask_applied")
#                 outputs["masked_bold"] = brain_path
#                 self.logger.info(f"掩码应用完成: {brain_path}")
#
#             # 步骤 6: BOLD 配准到 T1w 空间
#             self.progress.emit(95, "步骤 6/6: BOLD 配准到结构像空间...")
#             bold_in_t1w = processor.apply_bold_to_t1w(
#                 t1w_path = self.params['t1w_path'],
#                 brain_path=brain_path,
#                 space_path=self.params['space_path'],
#                 output_path=str(output_dir) + "/",
#                 _ac_template_path=ac_template_path
#             )
#             if bold_in_t1w is not None:
#                 steps_completed.append("bold_registered_to_t1w")
#                 outputs["bold_in_t1w"] = str(output_dir) + "/apply_warp.nii.gz"
#                 self.logger.info(f"BOLD配准完成: {bold_in_t1w}")
#
#             self.progress.emit(100, "处理完成！")
#
#             result = {
#                 "success": True,
#                 "steps_completed": steps_completed,
#                 "outputs": outputs,
#                 "output_dir": str(output_dir)
#             }
#             self.finished.emit(result)
#
#         except Exception as e:
#             self.logger.error(f"处理失败: {str(e)}", exc_info=True)
#             self.error.emit(str(e))
#
#
# class FunctionalPanel(BasePanel):
#     """功能像处理面板（参考 structural.py 布局）"""
#
#     def __init__(self, config, parent=None, with_preview=True):
#         self.config = config
#         self.current_worker = None
#         super().__init__("4. 功能像处理", parent, with_preview)
#
#     def _create_tool_panel(self):
#         """创建工具面板（带滚动区域）"""
#         scroll_area = QScrollArea()
#         scroll_area.setWidgetResizable(True)
#         scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
#         scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
#         scroll_area.setStyleSheet("""
#             QScrollArea {
#                 background-color: transparent;
#                 border: none;
#             }
#             QScrollArea > QWidget > QWidget {
#                 background-color: transparent;
#             }
#         """)
#
#         scroll_content = QWidget()
#         layout = QVBoxLayout(scroll_content)
#         layout.setContentsMargins(5, 5, 5, 5)
#         layout.setSpacing(8)
#         layout.setAlignment(Qt.AlignTop)
#
#         # ========== 1. 实验对象筛选 ==========
#         subject_group = QGroupBox("🧪 实验对象筛选")
#         subject_layout = QHBoxLayout()
#         subject_label = QLabel("实验编号:")
#         subject_label.setStyleSheet("font-weight: bold;")
#         subject_layout.addWidget(subject_label)
#         self.subject_combo = QComboBox()
#         self.subject_combo.setMinimumWidth(150)
#         self.subject_combo.currentTextChanged.connect(self._on_subject_changed)
#         subject_layout.addWidget(self.subject_combo)
#         refresh_btn = QPushButton("🔄")
#         refresh_btn.setFixedWidth(40)
#         refresh_btn.setToolTip("刷新实验编号列表")
#         refresh_btn.clicked.connect(self._refresh_subjects)
#         subject_layout.addWidget(refresh_btn)
#         subject_layout.addStretch()
#         subject_group.setLayout(subject_layout)
#         layout.addWidget(subject_group)
#
#         # ========== 2. 输入文件组 ==========
#         input_group = QGroupBox("📁 输入文件")
#         input_layout = QFormLayout()
#         input_layout.setSpacing(8)
#
#         # BOLD 文件
#         self.bold_widget = QWidget()
#         bold_layout = QHBoxLayout(self.bold_widget)
#         bold_layout.setContentsMargins(0, 0, 0, 0)
#         self.bold_edit = QLineEdit()
#         self.bold_edit.setPlaceholderText("选择 BOLD 4D 序列文件...")
#         self.bold_edit.setReadOnly(True)
#         bold_btn = QPushButton("浏览")
#         bold_btn.setFixedWidth(60)
#         bold_btn.clicked.connect(lambda: self._select_file(self.bold_edit, "BOLD"))
#         bold_layout.addWidget(self.bold_edit)
#         bold_layout.addWidget(bold_btn)
#         input_layout.addRow("BOLD 4D 序列:", self.bold_widget)
#
#         # T1w 结构像
#         self.t1w_widget = QWidget()
#         t1w_layout = QHBoxLayout(self.t1w_widget)
#         t1w_layout.setContentsMargins(0, 0, 0, 0)
#         self.t1w_edit = QLineEdit()
#         self.t1w_edit.setPlaceholderText("选择 T1w 结构像文件...")
#         self.t1w_edit.setReadOnly(True)
#         t1w_btn = QPushButton("浏览")
#         t1w_btn.setFixedWidth(60)
#         t1w_btn.clicked.connect(lambda: self._select_file(self.t1w_edit, "T1w"))
#         t1w_layout.addWidget(self.t1w_edit)
#         t1w_layout.addWidget(t1w_btn)
#         input_layout.addRow("T1w 结构像:", self.t1w_widget)
#
#         # 空间参考模板
#         self.space_widget = QWidget()
#         space_layout = QHBoxLayout(self.space_widget)
#         space_layout.setContentsMargins(0, 0, 0, 0)
#         self.space_edit = QLineEdit()
#         self.space_edit.setPlaceholderText("选择空间参考模板...")
#         self.space_edit.setReadOnly(True)
#         space_btn = QPushButton("浏览")
#         space_btn.setFixedWidth(60)
#         space_btn.clicked.connect(lambda: self._select_file(self.space_edit, "空间模板"))
#         space_layout.addWidget(self.space_edit)
#         space_layout.addWidget(space_btn)
#         input_layout.addRow("空间参考模板:", self.space_widget)
#
#         # 图谱路径
#         self.atlas_widget = QWidget()
#         atlas_layout = QHBoxLayout(self.atlas_widget)
#         atlas_layout.setContentsMargins(0, 0, 0, 0)
#         self.atlas_edit = QLineEdit()
#         self.atlas_edit.setPlaceholderText("选择图谱文件...")
#         self.atlas_edit.setReadOnly(True)
#         atlas_btn = QPushButton("浏览")
#         atlas_btn.setFixedWidth(60)
#         atlas_btn.clicked.connect(lambda: self._select_file(self.atlas_edit, "图谱"))
#         atlas_layout.addWidget(self.atlas_edit)
#         atlas_layout.addWidget(atlas_btn)
#         input_layout.addRow("图谱文件:", self.atlas_widget)
#
#         input_group.setLayout(input_layout)
#         layout.addWidget(input_group)
#
#         # ========== 3. 采集参数组 ==========
#         param_group = QGroupBox("⚙️ 采集参数")
#         param_layout = QFormLayout()
#         param_layout.setSpacing(8)
#
#         self.tr_spin = QDoubleSpinBox()
#         self.tr_spin.setRange(0.1, 10.0)
#         self.tr_spin.setValue(2.0)
#         self.tr_spin.setSingleStep(0.1)
#         self.tr_spin.setSuffix(" 秒")
#         param_layout.addRow("TR (重复时间):", self.tr_spin)
#
#         self.slice_combo = QComboBox()
#         self.slice_combo.addItems(["ascending (顺序)", "descending (逆序)", "interleaved (间隔)"])
#         param_layout.addRow("切片顺序:", self.slice_combo)
#
#         param_group.setLayout(param_layout)
#         layout.addWidget(param_group)
#
#         # ========== 4. 可选处理选项 ==========
#         option_group = QGroupBox("🔧 处理选项")
#         option_layout = QVBoxLayout()
#         option_layout.setSpacing(5)
#
#         self.skip_motion_correction = QCheckBox("跳过运动校正（仅用于已校正数据）")
#         self.skip_motion_correction.setChecked(False)
#         option_layout.addWidget(self.skip_motion_correction)
#
#         self.use_existing_mask = QCheckBox("使用现有掩码文件")
#         self.use_existing_mask.setChecked(False)
#         self.use_existing_mask.toggled.connect(self._on_mask_option_toggled)
#         option_layout.addWidget(self.use_existing_mask)
#
#         # 现有掩码选择（默认隐藏）
#         self.existing_mask_widget = QWidget()
#         mask_layout = QHBoxLayout(self.existing_mask_widget)
#         mask_layout.setContentsMargins(20, 0, 0, 0)
#         self.existing_mask_edit = QLineEdit()
#         self.existing_mask_edit.setPlaceholderText("选择现有掩码文件...")
#         self.existing_mask_edit.setReadOnly(True)
#         mask_btn = QPushButton("浏览")
#         mask_btn.setFixedWidth(60)
#         mask_btn.clicked.connect(lambda: self._select_file(self.existing_mask_edit, "掩码"))
#         mask_layout.addWidget(self.existing_mask_edit)
#         mask_layout.addWidget(mask_btn)
#         option_layout.addWidget(self.existing_mask_widget)
#         self.existing_mask_widget.setVisible(False)
#
#         option_group.setLayout(option_layout)
#         layout.addWidget(option_group)
#
#         # ========== 5. 输出目录 ==========
#         output_group = QGroupBox("📂 输出目录")
#         output_layout = QHBoxLayout()
#         self.output_edit = QLineEdit()
#         self.output_edit.setPlaceholderText("选择输出目录...")
#         self.output_edit.setReadOnly(True)
#         output_btn = QPushButton("浏览")
#         output_btn.setFixedWidth(60)
#         output_btn.clicked.connect(self._select_output_dir)
#
#         self.open_dir_btn = QPushButton("📂")
#         self.open_dir_btn.setFixedWidth(40)
#         self.open_dir_btn.setToolTip("打开输出目录")
#         self.open_dir_btn.clicked.connect(self._open_output_directory)
#         self.open_dir_btn.setEnabled(False)
#
#         output_layout.addWidget(self.output_edit)
#         output_layout.addWidget(output_btn)
#         output_layout.addWidget(self.open_dir_btn)
#         output_group.setLayout(output_layout)
#         layout.addWidget(output_group)
#
#         # ========== 6. 进度 ==========
#         progress_group = QGroupBox("📊 进度")
#         progress_layout = QVBoxLayout()
#         self.progress_bar = QProgressBar()
#         self.progress_bar.setValue(0)
#         self.progress_bar.setFixedHeight(25)
#         progress_layout.addWidget(self.progress_bar)
#         self.progress_label = QLabel("就绪")
#         self.progress_label.setStyleSheet("color: #888; font-size: 11px;")
#         progress_layout.addWidget(self.progress_label)
#         progress_group.setLayout(progress_layout)
#         layout.addWidget(progress_group)
#
#         # ========== 7. 输出文件列表 ==========
#         output_file_group = QGroupBox("📄 输出文件列表 (点击预览)")
#         output_file_layout = QVBoxLayout()
#         self.output_file_list = QListWidget()
#         self.output_file_list.setMinimumHeight(100)
#         self.output_file_list.itemClicked.connect(self._on_output_file_selected)
#         output_file_layout.addWidget(self.output_file_list)
#         output_file_group.setLayout(output_file_layout)
#         layout.addWidget(output_file_group)
#
#         # ========== 8. 执行按钮 ==========
#         self.run_btn = QPushButton("▶ 开始处理")
#         self.run_btn.setFixedHeight(45)
#         self.run_btn.clicked.connect(self._start_processing)
#         self.run_btn.setStyleSheet("""
#             QPushButton {
#                 background-color: #4a9eff;
#                 color: white;
#                 font-size: 14px;
#                 font-weight: bold;
#                 border-radius: 5px;
#             }
#             QPushButton:hover {
#                 background-color: #3a8eef;
#             }
#             QPushButton:disabled {
#                 background-color: #666;
#             }
#         """)
#         layout.addWidget(self.run_btn)
#
#         layout.addStretch()
#         scroll_area.setWidget(scroll_content)
#         return scroll_area
#
#     # ==========================================
#     # 辅助方法
#     # ==========================================
#     def _refresh_subjects(self):
#         """刷新实验编号列表"""
#         try:
#             from erp.utils.file_registry import FileRegistry
#             registry = FileRegistry()
#             subjects = registry.get_all_subjects()
#             self.subject_combo.blockSignals(True)
#             self.subject_combo.clear()
#             self.subject_combo.addItem("全部", "")
#             for s in subjects:
#                 self.subject_combo.addItem(f"🧪 {s}", s)
#             self.subject_combo.blockSignals(False)
#         except Exception as e:
#             self.log(f"刷新实验列表失败: {e}")
#
#     def _on_subject_changed(self, text):
#         """实验编号变化时的处理"""
#         subject_id = self.subject_combo.currentData()
#         if subject_id:
#             self.log(f"当前筛选实验: {subject_id}")
#
#     def _on_mask_option_toggled(self, checked):
#         """掩码选项切换"""
#         self.existing_mask_widget.setVisible(checked)
#         if not checked:
#             self.existing_mask_edit.clear()
#
#     def _select_file(self, line_edit, file_type):
#         """选择文件"""
#         filter_str = "NIfTI Files (*.nii *.nii.gz)"
#         file_path, _ = QFileDialog.getOpenFileName(
#             self, f"选择{file_type}文件", "", filter_str
#         )
#         if file_path:
#             line_edit.setText(file_path)
#             self.log(f"已选择 {file_type}: {Path(file_path).name}")
#
#             # 如果是 BOLD 文件，自动读取 TR
#             if file_type == "BOLD":
#                 self._auto_detect_tr(file_path)
#
#     def _select_output_dir(self):
#         """选择输出目录"""
#         dir_path = QFileDialog.getExistingDirectory(self, "选择输出目录")
#         if dir_path:
#             self.output_edit.setText(dir_path)
#             self.open_dir_btn.setEnabled(True)
#
#     def _open_output_directory(self):
#         """打开输出目录"""
#         dir_path = self.output_edit.text().strip()
#         if dir_path and os.path.exists(dir_path):
#             QDesktopServices.openUrl(QUrl.fromLocalFile(dir_path))
#         else:
#             QMessageBox.warning(self, "警告", "输出目录不存在或未设置")
#
#     def _on_output_file_selected(self, item):
#         """选中输出文件进行预览"""
#         file_path = item.data(Qt.UserRole)
#         if file_path and hasattr(self, 'image_viewer'):
#             self.image_viewer.load_image(file_path, "输出文件")
#             self.log(f"预览文件：{Path(file_path).name}")
#
#     def _auto_detect_tr(self, bold_path):
#         """自动检测 BOLD 文件的 TR 并更新 UI"""
#         try:
#             import nibabel as nib
#             import gc
#             nii = nib.load(bold_path)
#             zooms = nii.header.get_zooms()
#             if len(zooms) >= 4 and zooms[3] > 0:
#                 tr = float(zooms[3])
#                 if tr > 10.0:
#                     tr /= 1000.0
#                 self.tr_spin.setValue(tr)
#                 self.log(f"🔍 自动检测到该序列 TR: {tr:.3f} s")
#             if hasattr(nii, '_dataobj') and nii._dataobj is not None:
#                 del nii._dataobj
#             gc.collect()
#         except Exception as e:
#             self.log(f"⚠️ 自动检测 TR 失败: {e}")
#
#     def _scan_output_files(self):
#         """扫描输出目录并填充列表"""
#         output_dir = self.output_edit.text().strip()
#         if not os.path.exists(output_dir):
#             return
#         self.output_file_list.clear()
#         extensions = ['.nii', '.nii.gz']
#         count = 0
#         for root, dirs, files in os.walk(output_dir):
#             for file in files:
#                 if any(file.endswith(ext) for ext in extensions):
#                     full_path = os.path.join(root, file)
#                     item = QListWidgetItem(file)
#                     item.setData(Qt.UserRole, full_path)
#                     item.setToolTip(full_path)
#                     self.output_file_list.addItem(item)
#                     count += 1
#         if count > 0:
#             self.log(f"📂 发现 {count} 个输出文件")
#
#     # ==========================================
#     # 外部接口
#     # ==========================================
#     def set_file(self, file_path: str, file_type: str):
#         """从文件管理器或上游面板接收文件路径"""
#         if file_type == "BOLD":
#             self.bold_edit.setText(file_path)
#             self._auto_detect_tr(file_path)
#         elif file_type == "T1w":
#             self.t1w_edit.setText(file_path)
#         elif file_type in ["Mask", "mask"]:
#             self.existing_mask_edit.setText(file_path)
#             self.use_existing_mask.setChecked(True)
#         elif file_type in ["Template", "space", "Space"]:
#             self.space_edit.setText(file_path)
#         self.log(f"✅ 已接收外部文件 [{file_type}]: {Path(file_path).name}")
#
#     # ==========================================
#     # 核心执行逻辑
#     # ==========================================
#     def _start_processing(self):
#         """开始处理"""
#         bold_path = self.bold_edit.text().strip()
#         t1w_path = self.t1w_edit.text().strip()
#         space_path = self.space_edit.text().strip()
#         atlas_path = self.atlas_edit.text().strip()
#         output_dir = self.output_edit.text().strip()
#
#         # 必填项校验
#         missing_fields = []
#         if not bold_path:
#             missing_fields.append("BOLD 4D 序列")
#         if not t1w_path:
#             missing_fields.append("T1w 结构像")
#         if not space_path:
#             missing_fields.append("空间参考模板")
#         if not atlas_path:
#             missing_fields.append("图谱文件")
#         if not output_dir:
#             missing_fields.append("输出目录")
#
#         if missing_fields:
#             QMessageBox.warning(
#                 self, "参数缺失",
#                 f"请填写以下必填项：\n" + "\n".join(f"  • {f}" for f in missing_fields)
#             )
#             return
#
#         # 文件存在性校验
#         for path, name in [(bold_path, "BOLD"), (t1w_path, "T1w"),
#                            (space_path, "空间模板"), (atlas_path, "图谱")]:
#             if not os.path.exists(path):
#                 QMessageBox.critical(self, "文件错误", f"{name} 文件不存在：\n{path}")
#                 return
#
#         params = {
#             'bold_path': bold_path,
#             't1w_path': t1w_path,
#             'space_path': space_path,
#             'atlas_path': atlas_path,
#             'output_dir': output_dir,
#             'tr': self.tr_spin.value(),
#             'slice_order': self.slice_combo.currentText().split(" ")[0],
#             'skip_motion_correction': self.skip_motion_correction.isChecked(),
#             'use_existing_mask': self.use_existing_mask.isChecked(),
#             'existing_mask_path': self.existing_mask_edit.text().strip() if self.use_existing_mask.isChecked() else None
#         }
#
#         self.run_btn.setEnabled(False)
#         self.progress_bar.setValue(0)
#         self.output_file_list.clear()
#         self.log(f"🚀 开始处理：{Path(bold_path).name}")
#
#         self.current_worker = FunctionalWorkerV2(params)
#         self.current_worker.progress.connect(self._on_progress)
#         self.current_worker.finished.connect(self._on_finished)
#         self.current_worker.error.connect(self._on_error)
#         self.current_worker.start()
#
#     def _on_progress(self, value, text):
#         """进度更新"""
#         self.progress_bar.setValue(value)
#         self.progress_label.setText(text)
#         if "完成" in text or "步骤" in text:
#             self.log(text)
#
#     def _on_finished(self, result):
#         """处理完成"""
#         self.run_btn.setEnabled(True)
#         if result.get("success"):
#             steps = result.get("steps_completed", [])
#             outputs = result.get("outputs", {})
#             self.log(f"✅ 功能像处理完成！共执行 {len(steps)} 个步骤", "SUCCESS")
#             self._scan_output_files()
#
#             # 自动加载最终结果到右侧预览器
#             if "bold_in_t1w" in outputs and hasattr(self, 'image_viewer'):
#                 bold_path = outputs["bold_in_t1w"]
#                 if os.path.exists(bold_path):
#                     self.image_viewer.load_image(bold_path, "配准到T1w的BOLD")
#
#             QMessageBox.information(
#                 self, "处理完成",
#                 f"流水线执行成功！\n\n"
#                 f"已完成步骤：{', '.join(steps)}\n\n"
#                 f"输出目录：\n{self.output_edit.text()}"
#             )
#         else:
#             error = result.get("error", "未知错误")
#             self.log(f"❌ 处理失败：{error}", "ERROR")
#             QMessageBox.critical(self, "错误", f"处理失败：\n{error}")
#
#     def _on_error(self, error_msg):
#         """处理错误"""
#         self.run_btn.setEnabled(True)
#         self.log(f"❌ 线程异常: {error_msg}", "ERROR")
#         QMessageBox.critical(self, "错误", error_msg)
#
#     def reset(self):
#         """重置面板"""
#         super().reset()
#         self.bold_edit.clear()
#         self.t1w_edit.clear()
#         self.space_edit.clear()
#         self.atlas_edit.clear()
#         self.existing_mask_edit.clear()
#         self.output_edit.clear()
#         self.progress_bar.setValue(0)
#         self.progress_label.setText("就绪")
#         self.output_file_list.clear()
#         self.tr_spin.setValue(2.0)
#         self.slice_combo.setCurrentIndex(0)
#         self.skip_motion_correction.setChecked(False)
#         self.use_existing_mask.setChecked(False)
#         self.open_dir_btn.setEnabled(False)
"""
功能像处理面板 (fMRI BOLD)
严格对齐 functional_v2.py 核心处理流程
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QPushButton, QLineEdit, QFileDialog, QComboBox,
    QProgressBar, QLabel, QMessageBox, QListWidget, QListWidgetItem,
    QScrollArea, QFormLayout
)
from PySide6.QtCore import Qt, QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from erp.views.panels.base_panel import BasePanel
from pathlib import Path
import os
import logging

class FunctionalWorker(QThread):
    """功能像处理工作线程（对接 FunctionalProcessorV2）"""
    progress = Signal(int, str)
    finished = Signal(object)
    error = Signal(str)

    def __init__(self, params):
        super().__init__()
        self.params = params
        self.logger = logging.getLogger("ERP.FunctionalWorker")

    def run(self):
        try:
            from erp.core.functional_v2 import FunctionalProcessorV2

            processor = FunctionalProcessorV2()
            output_dir = Path(self.params['output_dir'])

            # 确保输出目录存在
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = str(output_dir) + "/"

            # ========== 执行各处理步骤 (严格对齐 functional_v2.py run 方法) ==========
            steps_completed = []
            outputs = {}

            # 步骤 1: 空间方向统一 + 头动校正 + 时间平均
            # 对应 functional_v2.py: _standardize_orientation
            self.progress.emit(10, "步骤 1/5: 空间方向统一与头动校正...")
            reorient_mean_bold_path = processor._standardize_orientation(
                bold_path=self.params['bold_path'],
                space_path=self.params['space_path'],
                output_path=output_path
            )
            if reorient_mean_bold_path:
                steps_completed.append("standardize_orientation")
                outputs["reorient_mean_bold"] = reorient_mean_bold_path
                self.logger.info(f"方向统一完成：{reorient_mean_bold_path}")

            # 步骤 2: 获取 BOLD 掩码
            # 对应 functional_v2.py: _get_mask_from_BOLD
            self.progress.emit(30, "步骤 2/5: 获取脑掩码...")
            prim_mask_path = processor._get_mask_from_BOLD(
                t1w_path=self.params['t1w_path'],
                output_path=output_path,
                _reorient_mean_bold_path=reorient_mean_bold_path
            )
            if prim_mask_path:
                steps_completed.append("mask_created")
                outputs["prim_mask"] = prim_mask_path
                self.logger.info(f"掩码创建完成：{prim_mask_path}")

            # 步骤 3: 创建精确掩码
            # 对应 functional_v2.py: _create_accurate_mask
            self.progress.emit(50, "步骤 3/5: 创建精确掩码...")
            accurate_mask_path = processor._create_accurate_mask(
                t1w_path=self.params['t1w_path'],
                prim_mask_path=prim_mask_path,
                space_path=self.params['space_path'],
                atlas_path=self.params['atlas_path'],
                output_path=output_path
            )
            if accurate_mask_path:
                steps_completed.append("accurate_mask")
                outputs["accurate_mask"] = accurate_mask_path
                self.logger.info(f"精确掩码创建完成：{accurate_mask_path}")

            # 步骤 4: 应用掩码到 BOLD
            # 对应 functional_v2.py: _apply_mask_to_BOLD
            # 注意：functional_v2.py 中 EPI_correction 已注释，故跳过
            self.progress.emit(70, "步骤 4/5: 应用掩码到 BOLD...")
            applied_mask_bold_path = processor._apply_mask_to_BOLD(
                reorient_mean_bold_path=reorient_mean_bold_path,
                prim_mask_path=prim_mask_path,
                _ac_template_path=accurate_mask_path,
                output_path=output_path
            )
            if applied_mask_bold_path:
                steps_completed.append("mask_applied")
                outputs["masked_bold"] = applied_mask_bold_path
                self.logger.info(f"掩码应用完成：{applied_mask_bold_path}")

            # 步骤 5: BOLD 配准到 T1w 空间
            # 对应 functional_v2.py: apply_bold_to_t1w
            self.progress.emit(90, "步骤 5/5: BOLD 配准到结构像空间...")
            processor.apply_bold_to_t1w(
                t1w_path=self.params['t1w_path'],
                brain_path=applied_mask_bold_path,
                space_path=self.params['space_path'],
                output_path=output_path,
                _ac_template_path=accurate_mask_path
            )
            # 记录最终输出
            final_warp_path = os.path.join(output_path, "apply_warp.nii.gz")
            if os.path.exists(final_warp_path):
                steps_completed.append("bold_registered")
                outputs["bold_in_t1w"] = final_warp_path
                self.logger.info(f"BOLD 配准完成：{final_warp_path}")

            self.progress.emit(100, "处理完成！")

            result = {
                "success": True,
                "steps_completed": steps_completed,
                "outputs": outputs,
                "output_dir": str(output_dir)
            }
            self.finished.emit(result)

        except Exception as e:
            self.logger.error(f"处理失败：{str(e)}", exc_info=True)
            self.error.emit(str(e))

class FunctionalPanel(BasePanel):
    """功能像处理面板（对齐 functional_v2.py 流程）"""
    def __init__(self, config, parent=None, with_preview=True):
        self.config = config
        self.current_worker = None
        super().__init__("4. 功能像处理", parent, with_preview)

    def _create_tool_panel(self):
        """创建工具面板（带滚动区域）"""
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
        layout.setAlignment(Qt.AlignTop)

        # ========== 1. 输入文件组 ==========
        input_group = QGroupBox("📁 输入文件")
        input_layout = QFormLayout()
        input_layout.setSpacing(8)

        # BOLD 文件
        self.bold_widget = QWidget()
        bold_layout = QHBoxLayout(self.bold_widget)
        bold_layout.setContentsMargins(0, 0, 0, 0)
        self.bold_edit = QLineEdit()
        self.bold_edit.setPlaceholderText("选择 BOLD 4D 序列文件...")
        self.bold_edit.setReadOnly(True)
        bold_btn = QPushButton("浏览")
        bold_btn.setFixedWidth(60)
        bold_btn.clicked.connect(lambda: self._select_file(self.bold_edit, "BOLD"))
        bold_layout.addWidget(self.bold_edit)
        bold_layout.addWidget(bold_btn)
        input_layout.addRow("BOLD 4D 序列：", self.bold_widget)

        # T1w 结构像
        self.t1w_widget = QWidget()
        t1w_layout = QHBoxLayout(self.t1w_widget)
        t1w_layout.setContentsMargins(0, 0, 0, 0)
        self.t1w_edit = QLineEdit()
        self.t1w_edit.setPlaceholderText("选择 T1w 结构像文件...")
        self.t1w_edit.setReadOnly(True)
        t1w_btn = QPushButton("浏览")
        t1w_btn.setFixedWidth(60)
        t1w_btn.clicked.connect(lambda: self._select_file(self.t1w_edit, "T1w"))
        t1w_layout.addWidget(self.t1w_edit)
        t1w_layout.addWidget(t1w_btn)
        input_layout.addRow("T1w 结构像：", self.t1w_widget)

        # 空间参考模板
        self.space_widget = QWidget()
        space_layout = QHBoxLayout(self.space_widget)
        space_layout.setContentsMargins(0, 0, 0, 0)
        self.space_edit = QLineEdit()
        self.space_edit.setPlaceholderText("选择空间参考模板...")
        self.space_edit.setReadOnly(True)
        space_btn = QPushButton("浏览")
        space_btn.setFixedWidth(60)
        space_btn.clicked.connect(lambda: self._select_file(self.space_edit, "空间模板"))
        space_layout.addWidget(self.space_edit)
        space_layout.addWidget(space_btn)
        input_layout.addRow("空间参考模板：", self.space_widget)

        # 图谱路径 (functional_v2.py 必需)
        self.atlas_widget = QWidget()
        atlas_layout = QHBoxLayout(self.atlas_widget)
        atlas_layout.setContentsMargins(0, 0, 0, 0)
        self.atlas_edit = QLineEdit()
        self.atlas_edit.setPlaceholderText("选择图谱文件...")
        self.atlas_edit.setReadOnly(True)
        atlas_btn = QPushButton("浏览")
        atlas_btn.setFixedWidth(60)
        atlas_btn.clicked.connect(lambda: self._select_file(self.atlas_edit, "图谱"))
        atlas_layout.addWidget(self.atlas_edit)
        atlas_layout.addWidget(atlas_btn)
        input_layout.addRow("图谱文件：", self.atlas_widget)

        input_group.setLayout(input_layout)
        layout.addWidget(input_group)

        # ========== 2. 输出目录 ==========
        output_group = QGroupBox("📂 输出目录")
        output_layout = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("选择输出目录...")
        self.output_edit.setReadOnly(True)
        output_btn = QPushButton("浏览")
        output_btn.setFixedWidth(60)
        output_btn.clicked.connect(self._select_output_dir)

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

        # ========== 3. 进度 ==========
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

        # ========== 4. 输出文件列表 ==========
        output_file_group = QGroupBox("📄 输出文件列表 (点击预览)")
        output_file_layout = QVBoxLayout()
        self.output_file_list = QListWidget()
        self.output_file_list.setMinimumHeight(100)
        self.output_file_list.itemClicked.connect(self._on_output_file_selected)
        output_file_layout.addWidget(self.output_file_list)
        output_file_group.setLayout(output_file_layout)
        layout.addWidget(output_file_group)

        # ========== 5. 执行按钮 ==========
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

        layout.addStretch()
        scroll_area.setWidget(scroll_content)
        return scroll_area

    # ==========================================
    # 辅助方法
    # ==========================================
    def _select_file(self, line_edit, file_type):
        """选择文件"""
        filter_str = "NIfTI Files (*.nii *.nii.gz)"
        file_path, _ = QFileDialog.getOpenFileName(
            self, f"选择{file_type}文件", "", filter_str
        )
        if file_path:
            line_edit.setText(file_path)
            self.log(f"已选择 {file_type}: {Path(file_path).name}")

    def _select_output_dir(self):
        """选择输出目录"""
        dir_path = QFileDialog.getExistingDirectory(self, "选择输出目录")
        if dir_path:
            self.output_edit.setText(dir_path)
            self.open_dir_btn.setEnabled(True)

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
            self.log(f"预览文件：{Path(file_path).name}")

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
            self.log(f"📂 发现 {count} 个输出文件")

    # ==========================================
    # 外部接口
    # ==========================================
    def set_file(self, file_path: str, file_type: str):
        """从文件管理器或上游面板接收文件路径"""
        if file_type == "BOLD":
            self.bold_edit.setText(file_path)
        elif file_type == "T1w":
            self.t1w_edit.setText(file_path)
        elif file_type in ["Template", "space", "Space"]:
            self.space_edit.setText(file_path)
        elif file_type in ["Atlas", "atlas"]:
            self.atlas_edit.setText(file_path)
        self.log(f"✅ 已接收外部文件 [{file_type}]: {Path(file_path).name}")

    # ==========================================
    # 核心执行逻辑
    # ==========================================
    def _start_processing(self):
        """开始处理"""
        bold_path = self.bold_edit.text().strip()
        t1w_path = self.t1w_edit.text().strip()
        space_path = self.space_edit.text().strip()
        atlas_path = self.atlas_edit.text().strip()
        output_dir = self.output_edit.text().strip()

        # 必填项校验 (对齐 functional_v2.py 输入需求)
        missing_fields = []
        if not bold_path:
            missing_fields.append("BOLD 4D 序列")
        if not t1w_path:
            missing_fields.append("T1w 结构像")
        if not space_path:
            missing_fields.append("空间参考模板")
        if not atlas_path:
            missing_fields.append("图谱文件")
        if not output_dir:
            missing_fields.append("输出目录")

        if missing_fields:
            QMessageBox.warning(
                self, "参数缺失",
                f"请填写以下必填项：\n" + "\n".join(f"  • {f}" for f in missing_fields)
            )
            return

        # 文件存在性校验
        for path, name in [(bold_path, "BOLD"), (t1w_path, "T1w"),
                           (space_path, "空间模板"), (atlas_path, "图谱")]:
            if not os.path.exists(path):
                QMessageBox.critical(self, "文件错误", f"{name} 文件不存在：\n{path}")
                return

        params = {
            'bold_path': bold_path,
            't1w_path': t1w_path,
            'space_path': space_path,
            'atlas_path': atlas_path,
            'output_dir': output_dir
        }

        self.run_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.output_file_list.clear()
        self.log(f"🚀 开始处理：{Path(bold_path).name}")

        self.current_worker = FunctionalWorker(params)
        self.current_worker.progress.connect(self._on_progress)
        self.current_worker.finished.connect(self._on_finished)
        self.current_worker.error.connect(self._on_error)
        self.current_worker.start()

    def _on_progress(self, value, text):
        """进度更新"""
        self.progress_bar.setValue(value)
        self.progress_label.setText(text)
        if "完成" in text or "步骤" in text:
            self.log(text)

    def _on_finished(self, result):
        """处理完成"""
        self.run_btn.setEnabled(True)
        if result.get("success"):
            steps = result.get("steps_completed", [])
            outputs = result.get("outputs", {})
            self.log(f"✅ 功能像处理完成！共执行 {len(steps)} 个步骤", "SUCCESS")
            self._scan_output_files()

            # 自动加载最终结果到右侧预览器
            if "bold_in_t1w" in outputs and hasattr(self, 'image_viewer'):
                bold_path = outputs["bold_in_t1w"]
                if os.path.exists(bold_path):
                    self.image_viewer.load_image(bold_path, "配准到 T1w 的 BOLD")

            QMessageBox.information(
                self, "处理完成",
                f"流水线执行成功！\n\n"
                f"已完成步骤：{', '.join(steps)}\n\n"
                f"输出目录：\n{self.output_edit.text()}"
            )
        else:
            error = result.get("error", "未知错误")
            self.log(f"❌ 处理失败：{error}", "ERROR")
            QMessageBox.critical(self, "错误", f"处理失败：\n{error}")

    def _on_error(self, error_msg):
        """处理错误"""
        self.run_btn.setEnabled(True)
        self.log(f"❌ 线程异常：{error_msg}", "ERROR")
        QMessageBox.critical(self, "错误", error_msg)

    def reset(self):
        """重置面板"""
        super().reset()
        self.bold_edit.clear()
        self.t1w_edit.clear()
        self.space_edit.clear()
        self.atlas_edit.clear()
        self.output_edit.clear()
        self.progress_bar.setValue(0)
        self.progress_label.setText("就绪")
        self.output_file_list.clear()
        self.open_dir_btn.setEnabled(False)