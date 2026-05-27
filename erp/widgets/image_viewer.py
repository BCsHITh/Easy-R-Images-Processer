"""
医学影像预览控件(2x2 网格布局)
支持 3D 和 4D 数据,滚轮控制切片
"""
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QGridLayout, QSizePolicy
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
import numpy as np
import os


class ImageViewer(QWidget):
    """影像预览器(2x2 网格布局)"""
    slice_changed = Signal(int, int, int)  # x, y, z 索引

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image_data = None
        self.current_slices = [0, 0, 0]  # 轴状、冠状、矢状
        self.current_frame = 0
        self.image_shape = (0, 0, 0)
        self.is_4d = False
        self.spacing = [1.0, 1.0, 1.0]
        self.tr = 2.0
        self.current_file_path = ""  # 存储当前文件完整路径
        self.current_viewport = None  # 当前鼠标所在的视图

        self._init_ui()

    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        # 标题 (显示完整路径)
        self.title_label = QLabel("未加载图像")
        self.title_label.setStyleSheet(
            "font-weight: bold; font-size: 12px; color: #4a9eff; background-color: #222; padding: 5px;")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)

        # 2x2 网格布局
        grid_layout = QGridLayout()
        grid_layout.setSpacing(5)

        # 轴状面 (Axial) - 左上
        self.axial_widget = self._create_viewport("轴状面 (Axial)", 0)
        grid_layout.addWidget(self.axial_widget, 0, 0)

        # 冠状面 (Coronal) - 右上
        self.coronal_widget = self._create_viewport("冠状面 (Coronal)", 1)
        grid_layout.addWidget(self.coronal_widget, 0, 1)

        # 矢状面 (Sagittal) - 左下
        self.sagittal_widget = self._create_viewport("矢状面 (Sagittal)", 2)
        grid_layout.addWidget(self.sagittal_widget, 1, 0)

        # 3D 重建 (预留) - 右下
        self.viewer3d_widget = self._create_3d_viewport()
        grid_layout.addWidget(self.viewer3d_widget, 1, 1)

        # 设置网格行列的拉伸因子,使四个象限等比例缩放
        grid_layout.setRowStretch(0, 1)
        grid_layout.setRowStretch(1, 1)
        grid_layout.setColumnStretch(0, 1)
        grid_layout.setColumnStretch(1, 1)

        layout.addLayout(grid_layout)

        # 全局坐标显示
        self.coord_label = QLabel("X: 0.00  Y: 0.00  Z: 0.00  (mm)")
        self.coord_label.setStyleSheet(
            "color: #888; font-size: 11px; font-family: Consolas; background-color: #222; padding: 2px;")
        self.coord_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.coord_label)

    def _create_viewport(self, title, view_axis):
        """创建视图窗口"""
        widget = QWidget()
        widget.setStyleSheet("background-color: #000; border: 1px solid #3e3e3e;")
        widget.setMinimumSize(150, 150)
        # 允许viewport随窗口扩展
        widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 图像标签
        image_label = QLabel()
        image_label.setAlignment(Qt.AlignCenter)
        image_label.setStyleSheet("background-color: #000;")
        image_label.setMouseTracking(True)
        image_label.installEventFilter(self)
        # 允许标签随窗口缩放
        image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        # 坐标信息标签
        coord_label = QLabel("X: 0.00  Y: 0.00  Z: 0.00")
        coord_label.setStyleSheet("color: #666; font-size: 10px; font-family: Consolas; background-color: #111;")
        coord_label.setAlignment(Qt.AlignCenter)
        coord_label.setFixedHeight(20)

        layout.addWidget(image_label)
        layout.addWidget(coord_label)

        # 存储引用
        widget.image_label = image_label
        widget.coord_label = coord_label
        widget.view_axis = view_axis
        widget.title = title

        return widget

    def _create_3d_viewport(self):
        """创建 3D 视图窗口(预留接口)"""
        widget = QWidget()
        widget.setStyleSheet("background-color: #0a0a0a; border: 1px solid #3e3e3e;")
        widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        widget.setMinimumSize(150, 150)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 占位标签
        placeholder = QLabel("3D 重建\n(暂未实现)")
        placeholder.setAlignment(Qt.AlignCenter)
        placeholder.setStyleSheet("color: #444; font-size: 14px; background-color: #0a0a0a;")
        placeholder.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(placeholder)

        # 坐标信息
        coord_label = QLabel("—")
        coord_label.setStyleSheet("color: #444; font-size: 10px; font-family: Consolas; background-color: #111;")
        coord_label.setAlignment(Qt.AlignCenter)
        coord_label.setFixedHeight(20)
        layout.addWidget(coord_label)

        widget.placeholder = placeholder
        widget.coord_label = coord_label

        return widget

    def eventFilter(self, obj, event):
        """事件过滤器 - 处理滚轮和鼠标移动"""
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QWheelEvent, QMouseEvent

        # 处理鼠标移动,跟踪当前视图
        if event.type() == QEvent.Enter:
            # 找到是哪个viewport
            for viewport in [self.axial_widget, self.coronal_widget, self.sagittal_widget]:
                if obj == viewport.image_label:
                    self.current_viewport = viewport
                    break
        elif event.type() == QEvent.Leave:
            if obj in [self.axial_widget.image_label, self.coronal_widget.image_label,
                       self.sagittal_widget.image_label]:
                self.current_viewport = None

        # 处理滚轮 - 只拦截滚轮事件,不影响其他事件传播
        if event.type() == QEvent.Wheel:
            if isinstance(event, QWheelEvent):
                # 确定哪个视图接收滚轮事件
                target_viewport = None
                for viewport in [self.axial_widget, self.coronal_widget, self.sagittal_widget]:
                    if obj == viewport.image_label:
                        target_viewport = viewport
                        break

                if target_viewport:
                    delta = event.angleDelta().y()
                    view_axis = target_viewport.view_axis

                    if delta > 0:
                        self._next_slice(view_axis)
                    else:
                        self._prev_slice(view_axis)
                    # 返回true表示事件已处理,不再传播
                    return True

        return super().eventFilter(obj, event)

    def _next_slice(self, view_axis=None):
        """下一切片"""
        if self.image_data is None:
            return

        if view_axis is None:
            # 默认使用当前viewport的axis
            if self.current_viewport:
                view_axis = self.current_viewport.view_axis
            else:
                view_axis = 2  # 默认轴向

        # 根据视图类型增加对应的切片索引
        if view_axis == 0:  # 轴状面 - 控制Z轴
            self.current_slices[2] = min(self.current_slices[2] + 1, self.image_shape[2] - 1)
        elif view_axis == 1:  # 冠状面 - 控制Y轴
            self.current_slices[1] = min(self.current_slices[1] + 1, self.image_shape[1] - 1)
        elif view_axis == 2:  # 矢状面 - 控制X轴
            self.current_slices[0] = min(self.current_slices[0] + 1, self.image_shape[0] - 1)

        self._update_all_views()

    def _prev_slice(self, view_axis=None):
        """上一切片"""
        if self.image_data is None:
            return

        if view_axis is None:
            # 默认使用当前viewport的axis
            if self.current_viewport:
                view_axis = self.current_viewport.view_axis
            else:
                view_axis = 2  # 默认轴向

        # 根据视图类型减少对应的切片索引
        if view_axis == 0:  # 轴状面 - 控制Z轴
            self.current_slices[2] = max(self.current_slices[2] - 1, 0)
        elif view_axis == 1:  # 冠状面 - 控制Y轴
            self.current_slices[1] = max(self.current_slices[1] - 1, 0)
        elif view_axis == 2:  # 矢状面 - 控制X轴
            self.current_slices[0] = max(self.current_slices[0] - 1, 0)

        self._update_all_views()

    def load_image(self, nii_path, title=None):
        """加载 NIfTI 图像(支持 3D 和 4D)"""
        try:
            import nibabel as nib

            img = nib.load(nii_path)
            data = img.get_fdata()
            self.image_shape = data.shape
            self.current_file_path = os.path.abspath(nii_path)  # 保存完整路径

            # 获取间距信息
            if img.header.get_zooms():
                self.spacing = list(img.header.get_zooms()[:3])
                if len(img.header.get_zooms()) >= 4:
                    self.tr = img.header.get_zooms()[3]

            # 判断是否是 4D 数据
            if len(data.shape) == 4:
                self.is_4d = True
                self.image_data = data
                self.current_frame = 0
                # 显示完整路径
                display_title = self.current_file_path
                if title:
                    display_title = f"{title} - {display_title}"
                self.title_label.setText(f"{display_title} [4D: {data.shape[3]} 帧]")
            else:
                self.is_4d = False
                self.image_data = data
                display_title = self.current_file_path
                if title:
                    display_title = f"{title} - {display_title}"
                self.title_label.setText(display_title)

            # 初始化切片位置(居中)
            self.current_slices = [
                self.image_shape[0] // 2,
                self.image_shape[1] // 2,
                self.image_shape[2] // 2
            ]

            # 更新所有视图
            self._update_all_views()
            self._update_coord_display()

        except Exception as e:
            self.title_label.setText(f"加载失败:{str(e)}")
            self.current_file_path = ""

    def _update_all_views(self):
        """更新所有视图"""
        if self.image_data is None:
            return

        # 获取当前帧的数据
        if self.is_4d:
            data_3d = self.image_data[:, :, :, self.current_frame]
        else:
            data_3d = self.image_data

        # 轴状面 (XY 平面,固定 Z)
        z = self.current_slices[2]
        if z < data_3d.shape[2]:
            axial_slice = data_3d[:, :, z]
            self._display_slice(self.axial_widget, axial_slice, 'axial')
            # 更新轴状面的坐标显示
            self.axial_widget.coord_label.setText(
                f"X: {self.current_slices[0]:d}  Y: {self.current_slices[1]:d}  Z: {z:d}"
            )

        # 冠状面 (XZ 平面,固定 Y)
        y = self.current_slices[1]
        if y < data_3d.shape[1]:
            coronal_slice = data_3d[:, y, :]
            self._display_slice(self.coronal_widget, coronal_slice, 'coronal')
            # 更新冠状面的坐标显示
            self.coronal_widget.coord_label.setText(
                f"X: {self.current_slices[0]:d}  Y: {y:d}  Z: {self.current_slices[2]:d}"
            )

        # 矢状面 (YZ 平面,固定 X)
        x = self.current_slices[0]
        if x < data_3d.shape[0]:
            sagittal_slice = data_3d[x, :, :]
            self._display_slice(self.sagittal_widget, sagittal_slice, 'sagittal')
            # 更新矢状面的坐标显示
            self.sagittal_widget.coord_label.setText(
                f"X: {x:d}  Y: {self.current_slices[1]:d}  Z: {self.current_slices[2]:d}"
            )

        # 更新坐标显示
        self._update_coord_display()

    def _display_slice(self, viewport, data, view_type):
        """显示切片"""
        if data is None or data.size == 0:
            return

        # 1. 方向修正:上下翻转 (flipud) 以匹配 QImage 坐标系与医学影像习惯
        if view_type == 'axial':
            data = np.flipud(np.fliplr(data))
        else:
            data = np.flipud(data)

        # 2. 对比度优化:放宽百分位范围 (0.5%-99.5%),避免过度拉伸
        data_min = np.percentile(data, 0.5)
        data_max = np.percentile(data, 99.5)

        if data_max > data_min:
            data = np.clip(data, data_min, data_max)
            data = (data - data_min) / (data_max - data_min) * 255
        else:
            data = np.zeros_like(data, dtype=np.uint8)

        data = data.astype(np.uint8)

        # 确保 C-contiguous
        data = np.ascontiguousarray(data)

        # 创建 QImage
        h, w = data.shape
        image = QImage(data.data, w, h, w, QImage.Format_Grayscale8)
        pixmap = QPixmap.fromImage(image)

        # 使用固定尺寸缩放 - 关键修复点
        viewport.image_label.setPixmap(pixmap.scaled(
            viewport.image_label.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        ))

    def _update_coord_display(self):
        """更新坐标显示"""
        if self.image_data is None:
            return

        x_mm = self.current_slices[0] * self.spacing[0]
        y_mm = self.current_slices[1] * self.spacing[1]
        z_mm = self.current_slices[2] * self.spacing[2]

        if self.is_4d:
            time_sec = self.current_frame * self.tr
            self.coord_label.setText(
                f"X: {x_mm:.2f}  Y: {y_mm:.2f}  Z: {z_mm:.2f}  (mm)  |  T: {time_sec:.2f}s"
            )
        else:
            self.coord_label.setText(f"X: {x_mm:.2f}  Y: {y_mm:.2f}  Z: {z_mm:.2f}  (mm)")

    def clear(self):
        """清空显示"""
        self.image_data = None
        self.is_4d = False
        self.current_file_path = ""
        self.title_label.setText("未加载图像")
        self.coord_label.setText("X: 0.00  Y: 0.00  Z: 0.00  (mm)")

        for viewport in [self.axial_widget, self.coronal_widget, self.sagittal_widget]:
            viewport.image_label.clear()
            viewport.coord_label.setText("X: 0.00  Y: 0.00  Z: 0.00")

    def resizeEvent(self, event):
        """窗口大小改变时重新渲染图像"""
        super().resizeEvent(event)
        # 如果有图像数据,重新更新所有视图以适应新尺寸
        if self.image_data is not None:
            self._update_all_views()
