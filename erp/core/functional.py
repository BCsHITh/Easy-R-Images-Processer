"""
功能像 fMRI 处理核心模块
方向一致性彻底修复版（LIP 标准）
"""
import logging
from pathlib import Path
from typing import Callable, Optional, List, Dict
from enum import Enum
import numpy as np
import gc
import time
import os
import shutil

try:
    import ants
except ImportError:
    ants = None
    logging.warning("ANTsPy 未安装，功能像处理功能将不可用")

try:
    import nibabel as nib
    from nibabel import orientations
except ImportError:
    nib = None
    orientations = None
    logging.warning("nibabel 未安装，部分功能将不可用")

try:
    from scipy.ndimage import zoom
except ImportError:
    zoom = None
    logging.warning("scipy.ndimage.zoom 未安装，模板重采样功能将不可用")


class ProcessingMode(Enum):
    """处理模式 - 针对实验动物优化"""
    FAST = "fast"          # 快速模式：0.5mm 分辨率 (小鼠/大鼠)
    STANDARD = "standard"  # 标准模式：0.3mm 分辨率
    HIGH_QUALITY = "high"  # 高质量：0.1mm 分辨率


class FunctionalProcessor:
    """功能像处理器（方向一致性修复版）"""

    def __init__(self, target_direction: str = "LIP"):
        """
        Args:
            target_direction: 目标标准方向，默认 "LIP"（与您的数据一致）
        """
        self.logger = logging.getLogger("ERP.Functional")
        self._check_ants()
        self._check_nibabel()
        self.target_direction = target_direction.upper().strip()
        self.logger.info(f"目标方向标准：{self.target_direction}")

    def _check_ants(self):
        """检查 ANTsPy 是否可用"""
        if ants is None:
            raise ImportError("ANTsPy 未安装！")

    def _check_nibabel(self):
        """检查 nibabel 是否可用"""
        if nib is None:
            raise ImportError("nibabel 未安装！")

    def _cleanup_ants_image(self, img):
        """显式清理 ANTs 图像对象"""
        if img is not None:
            try:
                # ✅ 尝试释放 numpy 数组
                if hasattr(img, '_numpy_array'):
                    del img._numpy_array
                # ✅ 删除对象
                del img
                # ✅ 强制垃圾回收
                gc.collect()
            except:
                pass

    def _close_nibabel_file(self, nii):
        """显式关闭 nibabel 文件句柄"""
        if nii is not None:
            try:
                if hasattr(nii, 'close'):
                    nii.close()
                if hasattr(nii, '_dataobj') and nii._dataobj is not None:
                    del nii._dataobj
            except:
                pass
            gc.collect()

    def _get_orientation_code(self, nii_or_path) -> str:
        """获取 NIfTI 图像的方向编码（如 'LIP'）"""
        if isinstance(nii_or_path, str):
            nii = nib.load(nii_or_path)
        else:
            nii = nii_or_path
        code = ''.join(nib.orientations.aff2axcodes(nii.affine))
        if isinstance(nii_or_path, str):
            self._close_nibabel_file(nii)
        return code.strip()

    def _get_direction_3x3_from_nibabel(self, nii):
        """
        从 nibabel NIfTI 提取 3x3 方向矩阵

        ✅ 修复：移除 SVD 正交化，保留原始方向信息
        """
        affine = nii.affine
        zooms = nii.header.get_zooms()[:3]
        rotation = affine[:3, :3].copy()

        # 用 zooms 归一化（关键：不修改原始方向关系）
        for i in range(3):
            if zooms[i] > 1e-10:
                rotation[:, i] /= zooms[i]

        # ✅ 修复：移除 SVD 正交化！保留原始方向信息
        # U, _, Vt = np.linalg.svd(rotation)
        # rotation = np.dot(U, Vt)

        return rotation

    def _save_nifti_with_correct_header(self, data, affine, output_path,
                                        reference_header=None):
        """
        保存 NIfTI 时正确设置 qform/sform

        ✅ 关键修复：确保方向信息正确写入头文件
        """
        header = nib.Nifti1Header()
        if reference_header is not None:
            header = reference_header.copy()

        header.set_data_dtype(np.float32)

        # 设置 pixdim
        zooms = np.sqrt(np.sum(affine[:3, :3]**2, axis=0))
        header['pixdim'][1:4] = zooms

        nii = nib.Nifti1Image(data.astype(np.float32), affine, header=header)

        # ✅ 关键：设置 qform 和 sform
        nii.header.set_qform(affine, code=1)  # 1 = NIFTI_XFORM_SCANNER_ANAT
        nii.header.set_sform(affine, code=1)

        nib.save(nii, output_path)

        # 验证
        verify_nii = nib.load(output_path)
        verify_code = self._get_orientation_code(verify_nii)
        self._close_nibabel_file(verify_nii)

        self.logger.info(f"  保存完成：{output_path}")
        self.logger.info(f"  验证方向：{verify_code}")

        return verify_code

    # def _check_and_reorient_to_target(self, nii_path: str, output_path: str,
    #                                   target_orientation: str) -> tuple:
    #     """
    #     检查并统一方向到目标方向（动态）
    #     """
    #     nii = nib.load(nii_path)
    #     current_orientation = self._get_orientation_code(nii)
    #     self._close_nibabel_file(nii)
    #
    #     self.logger.info(f"检查方向：{nii_path}")
    #     self.logger.info(f"  当前方向：{current_orientation}")
    #     self.logger.info(f"  目标方向：{target_orientation}")
    #
    #     # ✅ 修复：比较时确保无空格
    #     if current_orientation.strip() == target_orientation.strip():
    #         self.logger.info(f"  方向一致，直接复制")
    #         shutil.copy(nii_path, output_path)
    #         return output_path, False, current_orientation
    #
    #     # 需要重定向
    #     self.logger.info(f"  需要重定向到 {target_orientation}")
    #     # 调用内部重定向函数，传入目标方向
    #     return self._reorient_to_target(nii_path, output_path, target_orientation), True, current_orientation

        # ... existing code ...
    def _check_and_reorient_to_target(self, nii_path: str, output_path: str,
                                      target_orientation: str) -> tuple:
        """
        检查并统一方向到目标方向（动态）
        """
        nii = nib.load(nii_path)
        current_orientation = self._get_orientation_code(nii)
        self._close_nibabel_file(nii)

        self.logger.info(f"检查方向：{nii_path}")
        self.logger.info(f"  当前方向：{current_orientation}")
        self.logger.info(f"  目标方向：{target_orientation}")

        # ✅ 修复：比较时确保无空格
        if current_orientation.strip() == target_orientation.strip():
            self.logger.info(f"  方向一致，直接复制")
            shutil.copy(nii_path, output_path)
            return output_path, False, current_orientation

        # 需要重定向
        self.logger.info(f"  需要重定向到 {target_orientation}")
        # 调用内部重定向函数，传入目标方向
        reoriented_path = self._reorient_to_target(nii_path, output_path, target_orientation)
        return reoriented_path, True, current_orientation

    # ... existing code ...

    # def _reorient_to_target(self, nii_path: str, output_path: str,
    #                        target_orientation: str) -> str:
    #     """
    #     将图像重定向到目标方向
    #     """
    #     self.logger.info(f"重定向到 {target_orientation}: {nii_path}")
    #
    #     nii = nib.load(nii_path)
    #     data = np.asanyarray(nii.dataobj).astype(np.float32)
    #     original_affine = nii.affine.copy()
    #     original_header = nii.header.copy()
    #
    #     current_orientation = self._get_orientation_code(nii)
    #
    #     # ✅ 修复：去除空格，避免 axcodes2ornt 报错
    #     current_ornt = orientations.axcodes2ornt(current_orientation.strip())
    #     target_ornt = orientations.axcodes2ornt(target_orientation.strip())
    #
    #     transform = orientations.ornt_transform(current_ornt, target_ornt)
    #
    #     # 应用方向变换
    #     reoriented_data = orientations.apply_orientation(data, transform)
    #
    #     # 计算新的 affine
    #     new_affine = orientations.inv_ornt_aff(transform, data.shape) @ original_affine
    #
    #     # 创建新的 NIfTI 图像
    #     new_nii = nib.Nifti1Image(
    #         reoriented_data,
    #         new_affine,
    #         header=original_header
    #     )
    #
    #     # 设置 qform 和 sform
    #     new_nii.header.set_qform(new_affine, code=1)
    #     new_nii.header.set_sform(new_affine, code=1)
    #     new_nii.header.set_data_dtype(np.float32)
    #
    #     # 保存
    #     nib.save(new_nii, output_path)
    #
    #     # 验证
    #     verify_nii = nib.load(output_path)
    #     verify_orientation = self._get_orientation_code(verify_nii)
    #     self._close_nibabel_file(verify_nii)
    #
    #     if verify_orientation.strip() != target_orientation.strip():
    #         self.logger.warning(f"  ⚠️ 方向验证失败：期望 {target_orientation}, 实际 {verify_orientation}")
    #     else:
    #         self.logger.info(f"  ✅ 方向重定向完成")
    #
    #     return output_path

    # ... existing code ...
    # def _reorient_to_target(self, nii_path: str, output_path: str,
    #                         target_orientation: str, template_path: str = None) -> str:
    #     """
    #     将图像重定向到目标方向
    #     使用numpy的transpose功能作为核心进行方向变换
    #     """
    #     self.logger.info(f"重定向到 {target_orientation}: {nii_path}")
    #
    #     # 使用 ANTs 读取图像到 numpy
    #     input_img = ants.image_read(nii_path)
    #     input_data = input_img.numpy()
    #
    #     # 应用 transpose 变换 [2,0,1] - 根据您的测试参数
    #     transposed_data = np.transpose(input_data, axes=[2, 0, 1])
    #
    #     # 如果提供了模板，则使用模板的头部信息
    #     if template_path and Path(template_path).exists():
    #         template_img = ants.image_read(template_path)
    #
    #         # 使用模板的空间信息创建新图像
    #         reoriented_img = ants.from_numpy(
    #             transposed_data,
    #             origin=template_img.origin,
    #             spacing=template_img.spacing,
    #             direction=template_img.direction
    #         )
    #
    #         # 清理模板图像对象
    #         self._cleanup_ants_image(template_img)
    #     else:
    #         # 使用原始图像的空间信息创建新图像
    #         # 但保留转置后的数据
    #         reoriented_img = ants.from_numpy(
    #             transposed_data,
    #             origin=input_img.origin,
    #             spacing=input_img.spacing,
    #             direction=input_img.direction
    #         )
    #
    #     # 使用 ANTs 写入图像
    #     ants.image_write(reoriented_img, output_path)
    #
    #     # 清理图像对象
    #     self._cleanup_ants_image(input_img)
    #     self._cleanup_ants_image(reoriented_img)
    #
    #     # 验证结果 - 需要重新加载保存的图像进行验证
    #     verify_img = ants.image_read(output_path)
    #     # 由于 _get_orientation_code 可能不支持 ANTs 对象，我们需要用 nibabel 来验证
    #     verify_nii = nib.load(output_path)
    #     verify_orientation = self._get_orientation_code(verify_nii)
    #     self._close_nibabel_file(verify_nii)
    #
    #     if verify_orientation.strip() != target_orientation.strip():
    #         self.logger.warning(f"  ⚠️ 方向验证失败：期望 {target_orientation}, 实际 {verify_orientation}")
    #     else:
    #         self.logger.info(f"  ✅ 方向重定向完成")
    #
    #     return output_path

    def _reorient_to_target(self, nii_path: str, output_path: str,
                            target_orientation: str) -> str:
        """
        将图像重定向到目标方向
        使用numpy的transpose功能作为核心进行方向变换
        """
        self.logger.info(f"重定向到 {target_orientation}: {nii_path}")

        # 使用 ANTs 读取图像到 numpy
        input_img = ants.image_read(nii_path)
        input_data = input_img.numpy()

        # 检查数据维度
        original_shape = input_data.shape
        self.logger.info(f"  原始形状：{original_shape}")

        n_dims = len(original_shape)

        # 根据数据维度确定转置轴
        if n_dims < 3:
            # 如果维度小于3，无法进行有意义的 [2,0,1] 转置，直接返回原数据
            self.logger.warning(f"  数据维度 {n_dims} 小于3，跳过转置操作")
            transposed_data = input_data
        else:
            # 对于3D或更高维度的数据，我们只需要对前3个空间维度进行转置
            if n_dims == 3:
                # 3D情况：(x,y,z) -> (z,x,y) 使用 [2,0,1] 轴
                if len(original_shape) >= 3:
                    transposed_data = np.transpose(input_data, axes=[2, 0, 1])
                else:
                    transposed_data = input_data
            else:  # n_dims >= 4
                # 4D+情况：对前3个维度进行转置，保持其余维度不变
                # 例如对于(x,y,z,t)，转置为(z,x,y,t)，轴顺序为[2,0,1,3,4...]
                transpose_axes = [2, 0, 1] + list(range(3, n_dims))
                transposed_data = np.transpose(input_data, axes=transpose_axes)

        self.logger.info(f"  转置后形状：{transposed_data.shape}")

        # 使用原始图像的空间信息创建新图像
        reoriented_img = ants.from_numpy(
            transposed_data,
            origin=input_img.origin,
            spacing=input_img.spacing,
            direction=input_img.direction
        )

        # 使用 ANTs 写入图像
        ants.image_write(reoriented_img, output_path)

        # 清理图像对象
        self._cleanup_ants_image(input_img)
        self._cleanup_ants_image(reoriented_img)

        # 验证结果 - 需要重新加载保存的图像进行验证
        verify_nii = nib.load(output_path)
        verify_orientation = self._get_orientation_code(verify_nii)
        self._close_nibabel_file(verify_nii)

        if verify_orientation.strip() != target_orientation.strip():
            self.logger.warning(f"  ⚠️ 方向验证失败：期望 {target_orientation}, 实际 {verify_orientation}")
        else:
            self.logger.info(f"  ✅ 方向重定向完成")

        return output_path

    def _verify_direction_consistency(self, path1: str, path2: str,
                                      path1_name: str = "文件 1",
                                      path2_name: str = "文件 2") -> bool:
        """验证两个文件的方向一致性"""
        orient1 = self._get_orientation_code(path1)
        orient2 = self._get_orientation_code(path2)

        consistent = (orient1 == orient2)

        if not consistent:
            self.logger.warning(f"⚠️ {path1_name}({orient1}) 与 {path2_name}({orient2}) 方向不一致！")
        else:
            self.logger.info(f"✅ {path1_name} 与 {path2_name} 方向一致：{orient1}")

        return consistent

    def _resample_template(
            self,
            template_path: str,
            target_resolution: float,
            output_path: str,
            progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> str:
        """重采样模板到目标分辨率（保持方向一致性）"""
        self.logger.info(f"重采样模板：{target_resolution}mm 各向同性")

        try:
            if progress_callback:
                progress_callback(0, "重采样模板...")

            template_path = str(Path(template_path).absolute())
            output_path = str(Path(output_path).absolute())

            # 读取模板
            nii = nib.load(template_path)
            data = np.asanyarray(nii.dataobj)
            original_affine = nii.affine.copy()
            original_header = nii.header.copy()
            original_zooms = nii.header.get_zooms()[:3]
            original_orientation = self._get_orientation_code(nii)

            self.logger.info(f"  原始形状：{data.shape}")
            self.logger.info(f"  原始分辨率：{original_zooms}")
            self.logger.info(f"  原始方向：{original_orientation}")
            self._close_nibabel_file(nii)

            target_res = float(target_resolution)

            # 计算缩放因子
            scale_factors = tuple(float(z) / target_res for z in original_zooms)
            self.logger.info(f"  缩放因子：{scale_factors}")

            # 重采样
            if progress_callback:
                progress_callback(30, "执行重采样...")

            resampled_data = zoom(data, scale_factors, order=1)
            self.logger.info(f"  重采样后形状：{resampled_data.shape}")

            # ✅ 修复：构建新 Affine（移除 SVD 正交化）
            translation = original_affine[:3, 3].copy()
            rotation = original_affine[:3, :3].copy()

            # 归一化 rotation 矩阵的列向量
            for i in range(3):
                norm = np.linalg.norm(rotation[:, i])
                if norm > 1e-10:
                    rotation[:, i] /= norm

            # ✅ 不再做 SVD 正交化，保留原始方向关系

            new_zoom_matrix = np.diag([target_res, target_res, target_res])
            new_affine = np.eye(4)
            new_affine[:3, :3] = np.dot(rotation, new_zoom_matrix)
            new_affine[:3, 3] = translation

            # 创建新 NIfTI
            if progress_callback:
                progress_callback(80, "保存重采样模板...")

            # ✅ 使用修复后的保存函数
            verify_code = self._save_nifti_with_correct_header(
                resampled_data, new_affine, output_path, original_header)

            self.logger.info(f"  验证形状：{resampled_data.shape}")
            self.logger.info(f"  验证方向：{verify_code}")

            if progress_callback:
                progress_callback(100, "模板重采样完成")

            self.logger.info(f"  ✅ 模板重采样完成")
            return output_path

        except Exception as e:
            self.logger.error(f"  ❌ 重采样失败：{e}", exc_info=True)
            raise

    # def apply_transform_to_bold(
    #         self,
    #         bold_path: str,
    #         transform_prefix: str,
    #         template_path: str,
    #         output_path: str,
    #         target_resolution: Optional[float] = None,
    #         secondary_transforms: Optional[List[str]] = None,
    #         progress_callback: Optional[Callable[[int, str], None]] = None
    # ) -> Dict:
    #     """应用变换到 4D BOLD 数据（内存优化终极版）"""
    #     self.logger.info(f"应用变换到 4D BOLD: {bold_path}")
    #
    #     # 提前定义所有资源变量
    #     bold_nii = None
    #     template_nii = None
    #     template = None
    #     transformed_mm = None
    #     temp_output_path = None
    #     volume_img = None
    #     transformed_img = None
    #     bold_dataobj = None
    #
    #     try:
    #         # ========== 1. 标准化路径 ==========
    #         bold_path = str(Path(bold_path).absolute())
    #         template_path = str(Path(template_path).absolute())
    #         output_path = str(Path(output_path).absolute())
    #         transform_prefix = str(Path(transform_prefix).absolute())
    #
    #         if secondary_transforms is None:
    #             secondary_transforms = []
    #
    #         # ========== 2. 加载模板元数据（立即关闭） ==========
    #         if progress_callback:
    #             progress_callback(0, "加载模板元数据...")
    #
    #         template_nii = nib.load(template_path)
    #         template_zooms = template_nii.header.get_zooms()[:3]
    #         template_affine = template_nii.affine.copy()
    #         template_shape = template_nii.shape[:3]
    #         template_orientation = self._get_orientation_code(template_nii)
    #
    #         self.logger.info(f"  模板方向：{template_orientation}")
    #         self.logger.info(f"  目标空间形状：{template_shape}")
    #         self.logger.info(f"  目标分辨率：{template_zooms}")
    #
    #         # ✅ 关键：立即关闭 nibabel 文件句柄
    #         self._close_nibabel_file(template_nii)
    #         template_nii = None
    #
    #         actual_template_path = template_path
    #
    #         # 如果需要重采样模板（逻辑保持不变）
    #         if target_resolution and secondary_transforms is None:
    #             current_resolution = min(template_zooms)
    #             if current_resolution < target_resolution * 0.8:
    #                 self.logger.info(f"  模板分辨率 ({current_resolution:.2f}mm) 高于目标 ({target_resolution}mm)")
    #                 self.logger.info(f"  正在重采样模板...")
    #
    #                 template_dir = Path(template_path).parent
    #                 resampled_name = f"template_{target_resolution:.1f}mm.nii.gz"
    #                 temp_resampled_path = str(template_dir / resampled_name)
    #
    #                 if not Path(temp_resampled_path).exists():
    #                     self._resample_template(
    #                         template_path,
    #                         float(target_resolution),
    #                         temp_resampled_path,
    #                         progress_callback=lambda v, t: progress_callback(int(v * 5 / 100),
    #                                                                          t) if progress_callback else None
    #                     )
    #
    #                 actual_template_path = temp_resampled_path
    #                 # 更新模板信息
    #                 template_nii_check = nib.load(temp_resampled_path)
    #                 template_zooms = template_nii_check.header.get_zooms()[:3]
    #                 template_affine = template_nii_check.affine.copy()
    #                 template_shape = template_nii_check.shape[:3]
    #                 self._close_nibabel_file(template_nii_check)
    #                 template_nii_check = None
    #
    #         # ✅ 关键：延迟加载 ANTs 模板，直到真正需要
    #         # 先不加载 template = ants.image_read(...)
    #
    #         # ========== 3. 加载 BOLD 元数据（立即关闭） ==========
    #         if progress_callback:
    #             progress_callback(8, "加载 BOLD 元数据...")
    #
    #         bold_nii = nib.load(bold_path)
    #         bold_dataobj = bold_nii.dataobj
    #         n_timepoints = bold_dataobj.shape[3]
    #         bold_orientation = self._get_orientation_code(bold_nii)
    #
    #         self.logger.info(f"  BOLD 方向：{bold_orientation}")
    #         self.logger.info(f"  BOLD 形状：{bold_dataobj.shape}")
    #         self.logger.info(f"  时间点数：{n_timepoints}")
    #
    #         # 提前获取几何信息
    #         origin_3d = list(bold_nii.header.get_best_affine()[:3, 3])
    #         spacing_3d = list(bold_nii.header.get_zooms()[:3])
    #         direction_3d = self._get_direction_3x3_from_nibabel(bold_nii)
    #
    #         # ✅ 关键：立即关闭 nibabel 文件句柄（dataobj 仍可用）
    #         self._close_nibabel_file(bold_nii)
    #         bold_nii = None
    #
    #         # ✅ 强制垃圾回收
    #         gc.collect()
    #
    #         # ========== 4. 验证并构建变换链 ==========
    #         transform_files = []
    #
    #         for suffix in ['_affine.mat', '_warp.nii.gz']:
    #             tf = f"{transform_prefix}{suffix}"
    #             if Path(tf).exists():
    #                 transform_files.append(str(Path(tf).absolute()))
    #                 self.logger.info(f"  ✅ BOLD->T1 变换：{transform_files[-1]}")
    #
    #         if secondary_transforms:
    #             for tf in secondary_transforms:
    #                 if Path(tf).exists():
    #                     transform_files.append(str(Path(tf).absolute()))
    #                     self.logger.info(f"  ✅ T1->模板变换：{transform_files[-1]}")
    #
    #         if not transform_files:
    #             raise ValueError(f"未找到任何变换文件：{transform_prefix}*")
    #
    #         # ✅ 强制垃圾回收
    #         gc.collect()
    #
    #         # ========== 5. 创建内存映射文件 ==========
    #         temp_output_path = output_path.replace('.nii.gz', '_temp.nii')
    #         if temp_output_path == output_path:
    #             temp_output_path = output_path + '.temp'
    #
    #         self.logger.info(f"  创建内存映射文件：{temp_output_path}")
    #         self.logger.info(f"  预计大小：{np.prod(template_shape + (n_timepoints,)) * 4 / (1024 ** 2):.2f} MB")
    #
    #         transformed_mm = np.memmap(
    #             temp_output_path,
    #             dtype=np.float32,
    #             mode='w+',
    #             shape=(template_shape[0], template_shape[1], template_shape[2], n_timepoints)
    #         )
    #
    #         # ✅ 关键：现在才加载 ANTs 模板（在 memmap 创建后）
    #         if progress_callback:
    #             progress_callback(9, "加载 ANTs 模板...")
    #
    #         template = ants.image_read(actual_template_path)
    #         gc.collect()
    #
    #         # ========== 6. 流式处理循环（严格内存控制） ==========
    #         self.logger.info("  开始流式处理...")
    #
    #         import psutil
    #         process = psutil.Process()
    #
    #         for i in range(n_timepoints):
    #             if progress_callback:
    #                 progress_callback(10 + int(80 * i / n_timepoints),
    #                                   f"变换时间点 {i + 1}/{n_timepoints}...")
    #
    #             volume_data = None
    #             volume_img = None
    #             transformed_img = None
    #
    #             try:
    #                 # ✅ 逐帧加载数据
    #                 volume_data = np.asarray(bold_dataobj[:, :, :, i]).astype(np.float32)
    #
    #                 # ✅ 创建 ANTs 图像
    #                 volume_img = ants.from_numpy(
    #                     volume_data,
    #                     origin=origin_3d,
    #                     spacing=spacing_3d,
    #                     direction=direction_3d
    #                 )
    #
    #                 # ✅ 立即删除 numpy 数组
    #                 del volume_data
    #                 volume_data = None
    #
    #                 # ✅ 应用变换
    #                 transformed_img = ants.apply_transforms(
    #                     fixed=template,
    #                     moving=volume_img,
    #                     transformlist=transform_files,
    #                     interpolator='linear',
    #                     verbose=False
    #                 )
    #
    #                 # ✅ 写入内存映射
    #                 transformed_mm[:, :, :, i] = transformed_img.numpy()
    #
    #                 # ✅ 立即清理 ANTs 对象
    #                 if volume_img is not None:
    #                     self._cleanup_ants_image(volume_img)
    #                     volume_img = None
    #
    #                 if transformed_img is not None:
    #                     self._cleanup_ants_image(transformed_img)
    #                     transformed_img = None
    #
    #                 # ✅ 定期刷新和垃圾回收（更频繁）
    #                 if i % 10 == 0 or i == n_timepoints - 1:
    #                     transformed_mm.flush()
    #                     gc.collect()
    #
    #                     # ✅ 打印内存使用情况
    #                     if i % 20 == 0:
    #                         mem_mb = process.memory_info().rss / 1024 / 1024
    #                         self.logger.info(f"    时间点 {i}/{n_timepoints}, 内存：{mem_mb:.0f} MB")
    #
    #             except Exception as e:
    #                 self.logger.error(f"  时间点 {i} 变换失败：{e}")
    #                 transformed_mm[:, :, :, i] = 0
    #
    #                 # ✅ 异常时也要清理
    #                 if volume_img is not None:
    #                     self._cleanup_ants_image(volume_img)
    #                     volume_img = None
    #                 if transformed_img is not None:
    #                     self._cleanup_ants_image(transformed_img)
    #                     transformed_img = None
    #
    #                 gc.collect()
    #                 raise
    #
    #         # ✅ 最终刷新
    #         if transformed_mm is not None:
    #             transformed_mm.flush()
    #
    #         # ✅ 立即删除 memmap 引用
    #         del transformed_mm
    #         transformed_mm = None
    #
    #         gc.collect()
    #         self.logger.info("  ✅ 流式写入完成")
    #
    #         # ========== 7. 写入 NIfTI 头信息 ==========
    #         self.logger.info("  写入 NIfTI 头信息...")
    #
    #         # ✅ 重新打开内存映射用于读取
    #         readonly_mm = np.memmap(
    #             temp_output_path,
    #             dtype=np.float32,
    #             mode='r',
    #             shape=(template_shape[0], template_shape[1], template_shape[2], n_timepoints)
    #         )
    #
    #         output_header = nib.Nifti1Header()
    #         output_header.set_data_dtype(np.float32)
    #         output_header['pixdim'][1:4] = template_zooms
    #
    #         output_img = nib.Nifti1Image(
    #             readonly_mm,
    #             template_affine,
    #             header=output_header
    #         )
    #
    #         output_img.header.set_qform(template_affine, code=1)
    #         output_img.header.set_sform(template_affine, code=1)
    #
    #         nib.save(output_img, output_path)
    #
    #         # ✅ 清理
    #         del readonly_mm
    #         readonly_mm = None
    #         del output_img
    #         output_img = None
    #
    #         gc.collect()
    #
    #         # ✅ 验证输出方向
    #         output_orientation = self._get_orientation_code(output_path)
    #         self.logger.info(f"  输出方向：{output_orientation}")
    #
    #         if progress_callback:
    #             progress_callback(100, "变换应用完成")
    #
    #         self.logger.info(f"  完成：{output_path}")
    #
    #         return {
    #             "success": True,
    #             "output_path": output_path,
    #             "n_timepoints": n_timepoints,
    #             "output_orientation": output_orientation,
    #             "template_orientation": template_orientation
    #         }
    #
    #     except Exception as e:
    #         self.logger.error(f"  ❌ 处理过程中断：{e}", exc_info=True)
    #         raise
    #
    #     finally:
    #         self.logger.info("  清理资源...")
    #
    #         # ✅ 清理所有资源
    #         if transformed_mm is not None:
    #             try:
    #                 transformed_mm.flush()
    #                 del transformed_mm
    #             except:
    #                 pass
    #             transformed_mm = None
    #
    #         if template is not None:
    #             self._cleanup_ants_image(template)
    #             template = None
    #
    #         if bold_nii is not None:
    #             self._close_nibabel_file(bold_nii)
    #             bold_nii = None
    #
    #         if template_nii is not None:
    #             self._close_nibabel_file(template_nii)
    #             template_nii = None
    #
    #         # ✅ 清理临时文件
    #         if temp_output_path and os.path.exists(temp_output_path):
    #             try:
    #                 os.remove(temp_output_path)
    #                 self.logger.info(f"  清理临时文件：{temp_output_path}")
    #             except Exception as e:
    #                 self.logger.warning(f"  清理临时文件失败：{e}")
    #
    #         # ✅ 强制垃圾回收
    #         gc.collect()
    #
    #         if 'psutil' in globals() or 'psutil' in locals():
    #             import psutil
    #             process = psutil.Process()
    #             mem_mb = process.memory_info().rss / 1024 / 1024
    #             self.logger.info(f"  资源清理完成，当前内存：{mem_mb:.0f} MB")

    def apply_transform_to_bold(
            self,
            bold_path: str,
            transform_prefix: str,
            template_path: str,
            output_path: str,
            target_resolution: Optional[float] = None,
            secondary_transforms: Optional[List[str]] = None,
            progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict:
        """应用变换到 4D BOLD 数据（内存优化终极版）"""
        self.logger.info(f"应用变换到 4D BOLD: {bold_path}")

        # 提前定义所有资源变量
        bold_nii = None
        template_nii = None
        template = None
        transformed_mm = None
        temp_output_path = None
        volume_img = None
        transformed_img = None
        bold_dataobj = None

        try:
            # ========== 1. 标准化路径 ==========
            bold_path = str(Path(bold_path).absolute())
            template_path = str(Path(template_path).absolute())
            output_path = str(Path(output_path).absolute())
            transform_prefix = str(Path(transform_prefix).absolute())

            if secondary_transforms is None:
                secondary_transforms = []

            # ========== 2. 加载模板元数据（立即关闭） ==========
            if progress_callback:
                progress_callback(0, "加载模板元数据...")

            template_nii = nib.load(template_path)
            template_zooms = template_nii.header.get_zooms()[:3]
            template_affine = template_nii.affine.copy()
            template_shape = template_nii.shape[:3]
            template_orientation = self._get_orientation_code(template_nii)

            self.logger.info(f"  模板方向：{template_orientation}")
            self.logger.info(f"  目标空间形状：{template_shape}")
            self.logger.info(f"  目标分辨率：{template_zooms}")

            # ✅ 关键：立即关闭 nibabel 文件句柄
            self._close_nibabel_file(template_nii)
            template_nii = None

            actual_template_path = template_path

            # 如果需要重采样模板（逻辑保持不变）
            if target_resolution and secondary_transforms is None:
                current_resolution = min(template_zooms)
                if current_resolution < target_resolution * 0.8:
                    self.logger.info(f"  模板分辨率 ({current_resolution:.2f}mm) 高于目标 ({target_resolution}mm)")
                    self.logger.info(f"  正在重采样模板...")

                    template_dir = Path(template_path).parent
                    resampled_name = f"template_{target_resolution:.1f}mm.nii.gz"
                    temp_resampled_path = str(template_dir / resampled_name)

                    if not Path(temp_resampled_path).exists():
                        self._resample_template(
                            template_path,
                            float(target_resolution),
                            temp_resampled_path,
                            progress_callback=lambda v, t: progress_callback(int(v * 5 / 100),
                                                                             t) if progress_callback else None
                        )

                    actual_template_path = temp_resampled_path
                    # 更新模板信息
                    template_nii_check = nib.load(temp_resampled_path)
                    template_zooms = template_nii_check.header.get_zooms()[:3]
                    template_affine = template_nii_check.affine.copy()
                    template_shape = template_nii_check.shape[:3]
                    self._close_nibabel_file(template_nii_check)
                    template_nii_check = None

            # ========== 3. 加载 BOLD 元数据（立即关闭） ==========
            if progress_callback:
                progress_callback(8, "加载 BOLD 元数据...")

            bold_nii = nib.load(bold_path)
            bold_dataobj = bold_nii.dataobj
            n_timepoints = bold_dataobj.shape[3]
            bold_orientation = self._get_orientation_code(bold_nii)

            self.logger.info(f"  BOLD 方向：{bold_orientation}")
            self.logger.info(f"  BOLD 形状：{bold_dataobj.shape}")
            self.logger.info(f"  时间点数：{n_timepoints}")

            # 提前获取几何信息
            origin_3d = list(bold_nii.header.get_best_affine()[:3, 3])
            spacing_3d = list(bold_nii.header.get_zooms()[:3])
            direction_3d = self._get_direction_3x3_from_nibabel(bold_nii)

            # ✅ 关键：立即关闭 nibabel 文件句柄（dataobj 仍可用）
            self._close_nibabel_file(bold_nii)
            bold_nii = None

            # ✅ 强制垃圾回收
            gc.collect()

            # ========== 4. 验证并构建变换链 ==========
            transform_files = []

            for suffix in ['_affine.mat', '_warp.nii.gz']:
                tf = f"{transform_prefix}{suffix}"
                if Path(tf).exists():
                    transform_files.append(str(Path(tf).absolute()))
                    self.logger.info(f"  ✅ BOLD->T1 变换：{transform_files[-1]}")

            if secondary_transforms:
                for tf in secondary_transforms:
                    if Path(tf).exists():
                        transform_files.append(str(Path(tf).absolute()))
                        self.logger.info(f"  ✅ T1->模板变换：{transform_files[-1]}")

            if not transform_files:
                raise ValueError(f"未找到任何变换文件：{transform_prefix}*")

            # ✅ 强制垃圾回收
            gc.collect()

            # ========== 5. 创建内存映射文件 ==========
            temp_output_path = output_path.replace('.nii.gz', '_temp.nii')
            if temp_output_path == output_path:
                temp_output_path = output_path + '.temp'

            self.logger.info(f"  创建内存映射文件：{temp_output_path}")
            self.logger.info(f"  预计大小：{np.prod(template_shape + (n_timepoints,)) * 4 / (1024 ** 2):.2f} MB")

            transformed_mm = np.memmap(
                temp_output_path,
                dtype=np.float32,
                mode='w+',
                shape=(template_shape[0], template_shape[1], template_shape[2], n_timepoints)
            )

            # ========== 6. 流式处理循环（严格内存控制） ==========
            self.logger.info("  开始流式处理...")

            import psutil
            process = psutil.Process()

            # ✅ 预加载模板以避免重复加载
            template = ants.image_read(actual_template_path)

            for i in range(n_timepoints):
                if progress_callback:
                    progress_callback(10 + int(80 * i / n_timepoints),
                                      f"变换时间点 {i + 1}/{n_timepoints}...")

                volume_data = None
                volume_img = None
                transformed_img = None

                try:
                    # ✅ 逐帧加载数据
                    volume_data = np.asarray(bold_dataobj[:, :, :, i]).astype(np.float32)

                    # ✅ 创建 ANTs 图像
                    volume_img = ants.from_numpy(
                        volume_data,
                        origin=origin_3d,
                        spacing=spacing_3d,
                        direction=direction_3d
                    )

                    # ✅ 立即删除 numpy 数组
                    del volume_data
                    volume_data = None

                    # ✅ 应用变换
                    transformed_img = ants.apply_transforms(
                        fixed=template,
                        moving=volume_img,
                        transformlist=transform_files,
                        interpolator='linear',
                        verbose=False
                    )

                    # ✅ 写入内存映射
                    transformed_mm[:, :, :, i] = transformed_img.numpy()

                    # ✅ 立即清理 ANTs 对象
                    if volume_img is not None:
                        self._cleanup_ants_image(volume_img)
                        volume_img = None

                    if transformed_img is not None:
                        self._cleanup_ants_image(transformed_img)
                        transformed_img = None

                    # ✅ 定期刷新和垃圾回收（更频繁）
                    if i % 10 == 0 or i == n_timepoints - 1:
                        transformed_mm.flush()
                        gc.collect()

                        # ✅ 打印内存使用情况
                        if i % 20 == 0:
                            mem_mb = process.memory_info().rss / 1024 / 1024
                            self.logger.info(f"    时间点 {i}/{n_timepoints}, 内存：{mem_mb:.0f} MB")

                except Exception as e:
                    self.logger.error(f"  时间点 {i} 变换失败：{e}")
                    transformed_mm[:, :, :, i] = 0

                    # ✅ 异常时也要清理
                    if volume_img is not None:
                        self._cleanup_ants_image(volume_img)
                        volume_img = None
                    if transformed_img is not None:
                        self._cleanup_ants_image(transformed_img)
                        transformed_img = None

                    gc.collect()
                    raise

            # ✅ 最终刷新
            if transformed_mm is not None:
                transformed_mm.flush()

            # ✅ 立即删除 memmap 引用
            del transformed_mm
            transformed_mm = None

            gc.collect()
            self.logger.info("  ✅ 流式写入完成")

            # ========== 7. 写入 NIfTI 头信息 ==========
            self.logger.info("  写入 NIfTI 头信息...")

            # ✅ 重新打开内存映射用于读取
            readonly_mm = np.memmap(
                temp_output_path,
                dtype=np.float32,
                mode='r',
                shape=(template_shape[0], template_shape[1], template_shape[2], n_timepoints)
            )

            output_header = nib.Nifti1Header()
            output_header.set_data_dtype(np.float32)
            output_header['pixdim'][1:4] = template_zooms

            output_img = nib.Nifti1Image(
                readonly_mm,
                template_affine,
                header=output_header
            )

            output_img.header.set_qform(template_affine, code=1)
            output_img.header.set_sform(template_affine, code=1)

            nib.save(output_img, output_path)

            # ✅ 清理
            del readonly_mm
            readonly_mm = None
            del output_img
            output_img = None

            gc.collect()

            # ✅ 验证输出方向
            output_orientation = self._get_orientation_code(output_path)
            self.logger.info(f"  输出方向：{output_orientation}")

            if progress_callback:
                progress_callback(100, "变换应用完成")

            self.logger.info(f"  完成：{output_path}")

            return {
                "success": True,
                "output_path": output_path,
                "n_timepoints": n_timepoints,
                "output_orientation": output_orientation,
                "template_orientation": template_orientation
            }

        except Exception as e:
            self.logger.error(f"  ❌ 处理过程中断：{e}", exc_info=True)
            raise

        finally:
            self.logger.info("  清理资源...")

            # ✅ 清理所有资源
            if transformed_mm is not None:
                try:
                    transformed_mm.flush()
                    del transformed_mm
                except:
                    pass
                transformed_mm = None

            if template is not None:
                self._cleanup_ants_image(template)
                template = None

            if bold_nii is not None:
                self._close_nibabel_file(bold_nii)
                bold_nii = None

            if template_nii is not None:
                self._close_nibabel_file(template_nii)
                template_nii = None

            # ✅ 清理临时文件
            if temp_output_path and os.path.exists(temp_output_path):
                try:
                    os.remove(temp_output_path)
                    self.logger.info(f"  清理临时文件：{temp_output_path}")
                except Exception as e:
                    self.logger.warning(f"  清理临时文件失败：{e}")

            # ✅ 强制垃圾回收
            gc.collect()

            if 'psutil' in globals() or 'psutil' in locals():
                import psutil
                process = psutil.Process()
                mem_mb = process.memory_info().rss / 1024 / 1024
                self.logger.info(f"  资源清理完成，当前内存：{mem_mb:.0f} MB")


    def motion_correction(
            self,
            bold_path: str,
            output_path: str,
            reference_volume: int = 0,
            progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict:
        """运动校正（方向一致性修复版）"""
        self.logger.info(f"运动校正：{bold_path}")

        bold_nii = None
        reference_img = None
        volume_img = None
        corrected_mm = None
        temp_output_path = None
        volume_data = None

        try:
            # ========== 1. 加载 BOLD ==========
            bold_nii = nib.load(bold_path)
            bold_dataobj = bold_nii.dataobj

            if len(bold_dataobj.shape) != 4:
                raise ValueError(f"BOLD 数据必须是 4D，当前形状：{bold_dataobj.shape}")

            n_timepoints = bold_dataobj.shape[3]
            bold_orientation = self._get_orientation_code(bold_nii)

            self.logger.info(f"  时间点数：{n_timepoints}")
            self.logger.info(f"  原始形状：{bold_dataobj.shape}")
            self.logger.info(f"  原始方向：{bold_orientation}")

            # 获取几何信息
            origin_3d = list(bold_nii.header.get_best_affine()[:3, 3])
            spacing_3d = list(bold_nii.header.get_zooms()[:3])
            direction_3d = self._get_direction_3x3_from_nibabel(bold_nii)
            original_affine = bold_nii.affine.copy()
            original_header = bold_nii.header.copy()

            # ========== 2. 提取参考体积 ==========
            if progress_callback:
                progress_callback(10, f"提取参考体积 (时间点 {reference_volume})...")

            reference_data = np.asarray(bold_dataobj[:, :, :, reference_volume]).astype(np.float32)
            reference_img = ants.from_numpy(
                reference_data,
                origin=origin_3d,
                spacing=spacing_3d,
                direction=direction_3d
            )
            del reference_data
            reference_data = None
            gc.collect()

            # ========== 3. 创建内存映射输出文件 ==========
            temp_output_path = output_path.replace('.nii.gz', '_temp.nii')
            if temp_output_path == output_path:
                temp_output_path = output_path + '.temp'

            self.logger.info(f"  创建内存映射文件：{temp_output_path}")

            corrected_mm = np.memmap(
                temp_output_path,
                dtype=np.float32,
                mode='w+',
                shape=bold_dataobj.shape
            )

            # ========== 4. 逐帧配准 ==========
            for i in range(n_timepoints):
                if progress_callback:
                    progress_callback(10 + int(80 * i / n_timepoints),
                                      f"校正时间点 {i + 1}/{n_timepoints}...")

                try:
                    volume_data = np.asarray(bold_dataobj[:, :, :, i]).astype(np.float32)
                    volume_img = ants.from_numpy(
                        volume_data,
                        origin=origin_3d,
                        spacing=spacing_3d,
                        direction=direction_3d
                    )
                    del volume_data
                    volume_data = None

                    if i == reference_volume:
                        corrected_mm[:, :, :, i] = volume_img.numpy()
                    else:
                        reg = ants.registration(
                            fixed=reference_img,
                            moving=volume_img,
                            type_of_transform='Rigid',
                            metric='CC',
                            verbose=False
                        )
                        corrected_mm[:, :, :, i] = reg['warpedmovout'].numpy()
                        self._cleanup_ants_image(reg.get('warpedmovout'))
                        reg = None

                    if volume_img is not None:
                        self._cleanup_ants_image(volume_img)
                        volume_img = None

                    if i % 50 == 0:
                        corrected_mm.flush()
                        gc.collect()

                except Exception as e:
                    self.logger.warning(f"  时间点 {i} 配准失败：{e}，使用原始数据")
                    if volume_data is None:
                        volume_data = np.asarray(bold_dataobj[:, :, :, i]).astype(np.float32)
                    corrected_mm[:, :, :, i] = volume_data
                    if volume_data is not None:
                        del volume_data
                        volume_data = None

                    if volume_img is not None:
                        self._cleanup_ants_image(volume_img)
                        volume_img = None

            if corrected_mm is not None:
                corrected_mm.flush()

            # ========== 5. 保存结果 ==========
            self.logger.info(f"  保存结果...")

            output_header = nib.Nifti1Header()
            output_header.set_data_dtype(np.float32)
            output_header['pixdim'][1:4] = list(bold_nii.header.get_zooms()[:3])

            del corrected_mm
            corrected_mm = None
            gc.collect()

            readonly_mm = np.memmap(
                temp_output_path,
                dtype=np.float32,
                mode='r',
                shape=bold_dataobj.shape
            )

            # ✅ 修复：使用正确的方法保存，设置 qform/sform
            output_img = nib.Nifti1Image(
                readonly_mm,
                original_affine,
                header=original_header
            )

            # ✅ 关键：设置 qform/sform
            output_img.header.set_qform(original_affine, code=1)
            output_img.header.set_sform(original_affine, code=1)

            nib.save(output_img, output_path)

            del readonly_mm
            readonly_mm = None
            gc.collect()

            # ✅ 验证输出方向
            output_orientation = self._get_orientation_code(output_path)
            self.logger.info(f"  输出方向：{output_orientation}")
            self.logger.info(f"  输入方向：{bold_orientation}")

            if output_orientation != bold_orientation:
                self.logger.warning(f"  ⚠️ 输出方向与输入不一致！")

            if progress_callback:
                progress_callback(100, "运动校正完成")

            self.logger.info(f"  运动校正完成：{output_path}")

            return {
                "success": True,
                "output_path": output_path,
                "n_timepoints": n_timepoints,
                "reference_volume": reference_volume,
                "orientation": output_orientation
            }

        except Exception as e:
            self.logger.error(f"  ❌ 运动校正失败：{e}", exc_info=True)
            raise

        finally:
            if corrected_mm is not None:
                try:
                    corrected_mm.flush()
                except:
                    pass
                try:
                    del corrected_mm
                except:
                    pass
                corrected_mm = None

            if temp_output_path and os.path.exists(temp_output_path):
                try:
                    os.remove(temp_output_path)
                    self.logger.info(f"  清理临时文件：{temp_output_path}")
                except:
                    pass

            if reference_img is not None:
                self._cleanup_ants_image(reference_img)
                reference_img = None
            if volume_img is not None:
                self._cleanup_ants_image(volume_img)
                volume_img = None
            if volume_data is not None:
                del volume_data
                volume_data = None
            if bold_nii is not None:
                self._close_nibabel_file(bold_nii)
                bold_nii = None

            gc.collect()

    def bold_mean(
            self,
            bold_path: str,
            output_path: str,
            progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict:
        """BOLD 平均化（方向一致性修复版）"""
        self.logger.info(f"BOLD 平均化：{bold_path}")

        bold_nii = None
        mean_img = None

        try:
            if progress_callback:
                progress_callback(0, "加载 4D BOLD 数据...")

            bold_nii = nib.load(bold_path)
            bold_dataobj = bold_nii.dataobj
            bold_orientation = self._get_orientation_code(bold_nii)

            if len(bold_dataobj.shape) != 4:
                raise ValueError(f"BOLD 数据必须是 4D，当前形状：{bold_dataobj.shape}")

            n_timepoints = bold_dataobj.shape[3]
            self.logger.info(f"  时间点数：{n_timepoints}")
            self.logger.info(f"  输入方向：{bold_orientation}")

            if progress_callback:
                progress_callback(30, f"计算平均图像 ({n_timepoints} 时间点)...")

            # 使用分块计算避免全量加载
            shape_3d = bold_dataobj.shape[:3]
            mean_data = np.zeros(shape_3d, dtype=np.float64)

            chunk_size = 10
            for start in range(0, n_timepoints, chunk_size):
                end = min(start + chunk_size, n_timepoints)
                chunk = np.asarray(bold_dataobj[:, :, :, start:end]).astype(np.float64)
                mean_data += np.sum(chunk, axis=3)
                del chunk
                gc.collect()

                if progress_callback:
                    pct = 30 + int(40 * end / n_timepoints)
                    progress_callback(pct, f"计算平均图像 ({end}/{n_timepoints})...")

            mean_data /= n_timepoints
            mean_data = mean_data.astype(np.float32)

            origin_3d = list(bold_nii.header.get_best_affine()[:3, 3])
            spacing_3d = list(bold_nii.header.get_zooms()[:3])
            direction_3d = self._get_direction_3x3_from_nibabel(bold_nii)
            original_affine = bold_nii.affine.copy()
            original_header = bold_nii.header.copy()

            if progress_callback:
                progress_callback(80, "保存平均图像...")

            # ✅ 修复：使用 nibabel 保存，设置正确的 qform/sform
            self._save_nifti_with_correct_header(
                mean_data,
                original_affine,
                output_path,
                original_header
            )

            if progress_callback:
                progress_callback(100, "BOLD 平均化完成")

            # ✅ 验证输出方向
            output_orientation = self._get_orientation_code(output_path)
            self.logger.info(f"  输出方向：{output_orientation}")
            self.logger.info(f"  输入方向：{bold_orientation}")

            if output_orientation != bold_orientation:
                self.logger.warning(f"  ⚠️ 输出方向与输入不一致！")

            self.logger.info(f"  BOLD 平均化完成：{output_path}")

            return {
                "success": True,
                "output_path": output_path,
                "n_timepoints": n_timepoints,
                "orientation": output_orientation
            }

        finally:
            if mean_img is not None:
                self._cleanup_ants_image(mean_img)
                mean_img = None
            if bold_nii is not None:
                self._close_nibabel_file(bold_nii)
                bold_nii = None
            gc.collect()

    # def bold_to_t1_registration(
    #         self,
    #         bold_mean_path: str,
    #         t1w_path: str,
    #         output_path: str,
    #         output_transform_prefix: str,
    #         progress_callback: Optional[Callable[[int, str], None]] = None
    # ) -> Dict:
    #     """BOLD 到 T1w 配准（方向一致性修复版）"""
    #     self.logger.info(f"BOLD 到 T1w 配准：{bold_mean_path} → {t1w_path}")
    #
    #     bold_img = None
    #     t1w_img = None
    #     reg = None
    #
    #     try:
    #         # ✅ 检查方向一致性
    #         bold_nii_check = nib.load(bold_mean_path)
    #         t1w_nii_check = nib.load(t1w_path)
    #
    #         bold_orientation = self._get_orientation_code(bold_nii_check)
    #         t1w_orientation = self._get_orientation_code(t1w_nii_check)
    #
    #         # 保存 T1w affine 用于后续设置
    #         t1w_affine = t1w_nii_check.affine.copy()
    #         t1w_header = t1w_nii_check.header.copy()
    #
    #         self.logger.info(f"  BOLD 方向：{bold_orientation}")
    #         self.logger.info(f"  T1w 方向：{t1w_orientation}")
    #
    #         self._close_nibabel_file(bold_nii_check)
    #         self._close_nibabel_file(t1w_nii_check)
    #
    #         if bold_orientation != t1w_orientation:
    #             self.logger.warning(f"  ⚠️ BOLD 和 T1w 方向不一致！建议预处理时统一方向")
    #
    #         if progress_callback:
    #             progress_callback(0, "加载图像...")
    #
    #         bold_img = ants.image_read(bold_mean_path)
    #         t1w_img = ants.image_read(t1w_path)
    #
    #         if progress_callback:
    #             progress_callback(10, "执行刚性配准...")
    #
    #         reg = ants.registration(
    #             fixed=t1w_img,
    #             moving=bold_img,
    #             type_of_transform='Affine',
    #             metric='CC',
    #             verbose=False
    #         )
    #
    #         if progress_callback:
    #             progress_callback(80, "保存结果...")
    #
    #         # ✅ 修复：使用 nibabel 保存，设置正确的 qform/sform
    #         warped_data = reg['warpedmovout'].numpy()
    #         self._save_nifti_with_correct_header(
    #             warped_data,
    #             t1w_affine,
    #             output_path,
    #             t1w_header
    #         )
    #
    #         self._cleanup_ants_image(reg.get('warpedmovout'))
    #
    #         # ✅ 验证输出方向
    #         output_orientation = self._get_orientation_code(output_path)
    #         self.logger.info(f"  输出方向：{output_orientation}")
    #         self.logger.info(f"  T1w 方向：{t1w_orientation}")
    #
    #         # 保存变换场
    #         transform_paths = []
    #
    #         transforms_list = reg.get('fwdtransforms', [])
    #         if not isinstance(transforms_list, list):
    #             transforms_list = [transforms_list]
    #
    #         for i, transform_source in enumerate(transforms_list):
    #             if transform_source is None:
    #                 continue
    #
    #             transform_str = str(transform_source)
    #
    #             if not Path(transform_str).exists():
    #                 self.logger.warning(f"  变换源文件不存在：{transform_str}")
    #                 continue
    #
    #             if transform_str.endswith('.nii.gz'):
    #                 target_path = f"{output_transform_prefix}_warp.nii.gz"
    #             else:
    #                 target_path = f"{output_transform_prefix}_affine.mat"
    #
    #             try:
    #                 target_path_abs = str(Path(target_path).absolute())
    #                 shutil.copy(str(transform_str), target_path_abs)
    #
    #                 if Path(target_path_abs).exists():
    #                     with open(target_path_abs, 'rb') as f:
    #                         f.read(8)
    #                     transform_paths.append(target_path_abs)
    #                     self.logger.info(f"  ✅ 变换文件保存成功：{target_path_abs}")
    #
    #             except Exception as e:
    #                 self.logger.error(f"  ❌ 保存变换文件失败：{target_path} - {e}")
    #
    #         if not transform_paths:
    #             self.logger.error(f"  ❌ 未能保存任何变换文件")
    #             raise ValueError(f"变换文件保存失败：{output_transform_prefix}*")
    #
    #         if progress_callback:
    #             progress_callback(100, "BOLD-T1 配准完成")
    #
    #         self.logger.info(f"  BOLD-T1 配准完成：{output_path}")
    #         self.logger.info(f"  变换文件：{transform_paths}")
    #
    #         return {
    #             "success": True,
    #             "output_path": output_path,
    #             "transform_paths": transform_paths,
    #             "metric_value": reg.get('metric_value'),
    #             "orientation": output_orientation
    #         }
    #
    #     finally:
    #         self._cleanup_ants_image(bold_img)
    #         self._cleanup_ants_image(t1w_img)
    #         self._cleanup_ants_image(reg.get('warpedmovout') if reg else None)
    #         gc.collect()
        # ... existing code ...
    def bold_to_t1_registration(
            self,
            bold_mean_path: str,
            t1w_path: str,
            output_path: str,
            output_transform_prefix: str,
            progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict:
        """BOLD 到 T1w 配准（内存优化版）"""
        self.logger.info(f"BOLD 到 T1w 配准：{bold_mean_path} → {t1w_path}")

        bold_img = None
        t1w_img = None
        reg = None
        bold_nii_check = None
        t1w_nii_check = None

        try:
            # ✅ 检查方向一致性
            bold_nii_check = nib.load(bold_mean_path)
            t1w_nii_check = nib.load(t1w_path)

            bold_orientation = self._get_orientation_code(bold_nii_check)
            t1w_orientation = self._get_orientation_code(t1w_nii_check)

            # 保存 T1w affine 用于后续设置
            t1w_affine = t1w_nii_check.affine.copy()
            t1w_header = t1w_nii_check.header.copy()

            self.logger.info(f"  BOLD 方向：{bold_orientation}")
            self.logger.info(f"  T1w 方向：{t1w_orientation}")

            # ✅ 立即关闭文件
            self._close_nibabel_file(bold_nii_check)
            self._close_nibabel_file(t1w_nii_check)
            bold_nii_check = None
            t1w_nii_check = None

            if bold_orientation != t1w_orientation:
                self.logger.warning(f"  ⚠️ BOLD 和 T1w 方向不一致！建议预处理时统一方向")

            if progress_callback:
                progress_callback(0, "加载图像...")

            # ✅ 加载图像
            bold_img = ants.image_read(bold_mean_path)
            t1w_img = ants.image_read(t1w_path)

            if progress_callback:
                progress_callback(10, "执行刚性配准...")

            # ✅ 执行配准
            reg = ants.registration(
                fixed=t1w_img,
                moving=bold_img,
                type_of_transform='Affine',
                metric='CC',
                verbose=False
            )

            if progress_callback:
                progress_callback(80, "保存结果...")

            # ✅ 修复：使用 nibabel 保存，设置正确的 qform/sform
            warped_data = reg['warpedmovout'].numpy()
            self._save_nifti_with_correct_header(
                warped_data,
                t1w_affine,
                output_path,
                t1w_header
            )

            # ✅ 清理配准结果中的图像对象
            if reg.get('warpedmovout') is not None:
                self._cleanup_ants_image(reg['warpedmovout'])

            # ✅ 验证输出方向
            output_orientation = self._get_orientation_code(output_path)
            self.logger.info(f"  输出方向：{output_orientation}")
            self.logger.info(f"  T1w 方向：{t1w_orientation}")

            # 保存变换场
            transform_paths = []

            transforms_list = reg.get('fwdtransforms', [])
            if not isinstance(transforms_list, list):
                transforms_list = [transforms_list]

            for i, transform_source in enumerate(transforms_list):
                if transform_source is None:
                    continue

                transform_str = str(transform_source)

                if not Path(transform_str).exists():
                    self.logger.warning(f"  变换源文件不存在：{transform_str}")
                    continue

                if transform_str.endswith('.nii.gz'):
                    target_path = f"{output_transform_prefix}_warp.nii.gz"
                else:
                    target_path = f"{output_transform_prefix}_affine.mat"

                try:
                    target_path_abs = str(Path(target_path).absolute())
                    shutil.copy(str(transform_str), target_path_abs)

                    if Path(target_path_abs).exists():
                        with open(target_path_abs, 'rb') as f:
                            f.read(8)
                        transform_paths.append(target_path_abs)
                        self.logger.info(f"  ✅ 变换文件保存成功：{target_path_abs}")

                except Exception as e:
                    self.logger.error(f"  ❌ 保存变换文件失败：{target_path} - {e}")

            if not transform_paths:
                self.logger.error(f"  ❌ 未能保存任何变换文件")
                raise ValueError(f"变换文件保存失败：{output_transform_prefix}*")

            if progress_callback:
                progress_callback(100, "BOLD-T1 配准完成")

            self.logger.info(f"  BOLD-T1 配准完成：{output_path}")
            self.logger.info(f"  变换文件：{transform_paths}")

            return {
                "success": True,
                "output_path": output_path,
                "transform_paths": transform_paths,
                "metric_value": reg.get('metric_value'),
                "orientation": output_orientation
            }

        finally:
            # ✅ 清理所有资源
            if bold_img is not None:
                self._cleanup_ants_image(bold_img)
                bold_img = None
            if t1w_img is not None:
                self._cleanup_ants_image(t1w_img)
                t1w_img = None
            if reg is not None:
                # 清理注册结果中的图像
                if 'warpedmovout' in reg and reg['warpedmovout'] is not None:
                    self._cleanup_ants_image(reg['warpedmovout'])
                reg = None
            if bold_nii_check is not None:
                self._close_nibabel_file(bold_nii_check)
                bold_nii_check = None
            if t1w_nii_check is not None:
                self._close_nibabel_file(t1w_nii_check)
                t1w_nii_check = None
            gc.collect()

    # ... existing code ...

    # def process_functional(
    #         self,
    #         bold_path: str,
    #         t1w_path: str,
    #         output_dir: str,
    #         template_path: Optional[str] = None,
    #         processing_mode: str = "fast",
    #         target_resolution: Optional[float] = None,
    #         do_motion_correction: bool = True,
    #         do_bold_mean: bool = True,
    #         do_bold_to_t1: bool = True,
    #         do_map_to_template: bool = True,
    #         t1_to_template_transforms: Optional[List[str]] = None,
    #         progress_callback: Optional[Callable[[int, str], None]] = None
    # ) -> Dict:
    #     """完整的功能像处理流程（修复版：以模板方向为基准）"""
    #     output_dir = Path(output_dir)
    #     output_dir.mkdir(parents=True, exist_ok=True)
    #
    #     if target_resolution is None:
    #         if processing_mode == "fast":
    #             target_resolution = 0.5
    #         elif processing_mode == "standard":
    #             target_resolution = 0.3
    #         elif processing_mode == "high":
    #             target_resolution = 0.1
    #         else:
    #             target_resolution = 0.5
    #
    #     self.logger.info(f"处理模式：{processing_mode} ({target_resolution}mm)")
    #
    #     # ✅ 修改点 1: 确定目标方向 (优先使用模板方向，而不是硬编码 LIP)
    #     target_orientation = self.target_direction  # 默认 fallback
    #     if template_path:
    #         try:
    #             temp_nii = nib.load(template_path)
    #             target_orientation = self._get_orientation_code(temp_nii)
    #             self._close_nibabel_file(temp_nii)
    #             self.logger.info(f"检测到模板方向：{target_orientation}，将以此为标准统一所有图像")
    #         except Exception as e:
    #             self.logger.warning(f"无法读取模板方向，使用默认目标方向 {self.target_direction}: {e}")
    #     else:
    #         self.logger.info(f"无模板，使用默认目标方向：{self.target_direction}")
    #
    #     results = {
    #         "success": True,
    #         "outputs": {},
    #         "steps_completed": [],
    #         "input_bold": bold_path,
    #         "input_t1w": t1w_path,
    #         "processing_mode": processing_mode,
    #         "target_resolution": target_resolution,
    #         "direction_info": {"target_orientation": target_orientation}
    #     }
    #
    #     temp_files = []
    #
    #     try:
    #         # ✅ 修改点 2: 统一 BOLD 和 T1 到 target_orientation (不再统一模板)
    #         self.logger.info("=== 预处理：统一图像方向 ===")
    #
    #         # 统一 BOLD 方向
    #         bold_standard_path = str(output_dir / f"bold_{target_orientation}.nii.gz")
    #         # 注意：这里需要调用修复后的辅助函数，支持传入 target_orientation
    #         bold_path, bold_reoriented, bold_orig_orient = self._check_and_reorient_to_target(
    #             bold_path, bold_standard_path, target_orientation)
    #         if bold_reoriented and bold_standard_path != bold_path:
    #             temp_files.append(bold_standard_path)
    #         results["direction_info"]["bold"] = {
    #             "original": bold_orig_orient,
    #             "after_preprocess": self._get_orientation_code(bold_path)
    #         }
    #
    #         # 统一 T1w 方向
    #         t1w_standard_path = str(output_dir / f"t1w_{target_orientation}.nii.gz")
    #         t1w_path, t1w_reoriented, t1w_orig_orient = self._check_and_reorient_to_target(
    #             t1w_path, t1w_standard_path, target_orientation)
    #         if t1w_reoriented and t1w_standard_path != t1w_path:
    #             temp_files.append(t1w_standard_path)
    #         results["direction_info"]["t1w"] = {
    #             "original": t1w_orig_orient,
    #             "after_preprocess": self._get_orientation_code(t1w_path)
    #         }
    #
    #         # ✅ 修改点 3: 删除模板重定向代码！
    #         # 模板必须保持原始状态，否则外部变换场 (t1_to_template_transforms) 会失效
    #         if template_path:
    #             results["direction_info"]["template"] = {
    #                 "original": target_orientation,
    #                 "after_preprocess": target_orientation  # 模板不变
    #             }
    #             self.logger.info("模板保持原始方向，以确保变换场兼容")
    #
    #         # ✅ 验证方向一致性
    #         self.logger.info("=== 验证方向一致性 ===")
    #         bold_orient = self._get_orientation_code(bold_path)
    #         t1w_orient = self._get_orientation_code(t1w_path)
    #         results["direction_info"]["bold_t1w_consistent"] = (bold_orient == t1w_orient)
    #
    #         if template_path:
    #             template_orient = self._get_orientation_code(template_path)
    #             results["direction_info"]["bold_template_consistent"] = (bold_orient == template_orient)
    #             self._verify_direction_consistency(bold_path, template_path, "BOLD", "模板")
    #
    #         self._verify_direction_consistency(bold_path, t1w_path, "BOLD", "T1w")
    #
    #         # 步骤 1: 运动校正
    #         if do_motion_correction:
    #             if progress_callback:
    #                 progress_callback(0, "步骤 1/4: 运动校正...")
    #
    #             mc_output = str(output_dir / "bold_motion_corrected.nii.gz")
    #             mc_result = self.motion_correction(
    #                 bold_path, mc_output,
    #                 progress_callback=lambda v, t: progress_callback(int(v * 25 / 100),
    #                                                                   t) if progress_callback else None
    #             )
    #             bold_for_mean = mc_output
    #             results["outputs"]["motion_corrected"] = mc_output
    #             results["steps_completed"].append("motion_correction")
    #             results["direction_info"]["motion_corrected"] = mc_result.get("orientation")
    #         else:
    #             bold_for_mean = bold_path
    #
    #         # 步骤 2: BOLD 平均化
    #         if do_bold_mean:
    #             if progress_callback:
    #                 progress_callback(25, "步骤 2/4: BOLD 平均化...")
    #
    #             mean_output = str(output_dir / "bold_mean.nii.gz")
    #             mean_result = self.bold_mean(
    #                 bold_for_mean, mean_output,
    #                 progress_callback=lambda v, t: progress_callback(int(25 + v * 25 / 100),
    #                                                                   t) if progress_callback else None
    #             )
    #             results["outputs"]["bold_mean"] = mean_output
    #             results["steps_completed"].append("bold_mean")
    #             results["direction_info"]["bold_mean"] = mean_result.get("orientation")
    #
    #         # 步骤 3: BOLD 到 T1w 配准
    #         if do_bold_to_t1:
    #             if progress_callback:
    #                 progress_callback(50, "步骤 3/4: BOLD-T1 配准...")
    #
    #             reg_output = str(output_dir / "bold_mean_to_t1w.nii.gz")
    #             transform_prefix = str(output_dir / "bold_to_t1w")
    #
    #             reg_result = self.bold_to_t1_registration(
    #                 mean_output, t1w_path, reg_output, transform_prefix,
    #                 progress_callback=lambda v, t: progress_callback(int(50 + v * 25 / 100),
    #                                                                   t) if progress_callback else None
    #             )
    #             results["outputs"]["bold_to_t1w"] = reg_output
    #             results["outputs"]["bold_to_t1w_transform"] = transform_prefix
    #             results["steps_completed"].append("bold_to_t1_registration")
    #             results["direction_info"]["bold_to_t1w"] = reg_result.get("orientation")
    #
    #             time.sleep(1.0)
    #
    #         # 步骤 4: 映射到模板空间
    #         if do_map_to_template and template_path:
    #             if progress_callback:
    #                 progress_callback(75, "步骤 4/4: 映射到模板空间...")
    #
    #             template_output = str(output_dir / "bold_in_template_space.nii.gz")
    #
    #             # 注意：这里传入的 template_path 是原始模板路径，未被重定向
    #             template_result = self.apply_transform_to_bold(
    #                 mc_output,
    #                 results["outputs"]["bold_to_t1w_transform"],
    #                 template_path,  # 使用原始模板路径
    #                 template_output,
    #                 target_resolution=target_resolution,
    #                 secondary_transforms=t1_to_template_transforms,
    #                 progress_callback=lambda v, t: progress_callback(int(75 + v * 25 / 100),
    #                                                                   t) if progress_callback else None
    #             )
    #             results["outputs"]["bold_in_template"] = template_output
    #             results["steps_completed"].append("map_to_template")
    #             results["direction_info"]["bold_in_template"] = template_result.get("output_orientation")
    #
    #         if progress_callback:
    #             progress_callback(100, "功能像处理完成")
    #
    #         self.logger.info(f"功能像处理完成：{results['steps_completed']}")
    #
    #         # ✅ 最终方向验证
    #         self.logger.info("=== 最终方向验证 ===")
    #         for step, orient in results["direction_info"].items():
    #             if isinstance(orient, str):
    #                 self.logger.info(f"  {step}: {orient}")
    #
    #     except Exception as e:
    #         results["success"] = False
    #         results["error"] = str(e)
    #         self.logger.error(f"功能像处理失败：{e}", exc_info=True)
    #         if progress_callback:
    #             progress_callback(100, f"处理失败：{e}")
    #
    #     finally:
    #         # 清理临时文件
    #         for temp_file in temp_files:
    #             try:
    #                 if os.path.exists(temp_file):
    #                     os.remove(temp_file)
    #                     self.logger.info(f"  清理临时文件：{temp_file}")
    #             except:
    #                 pass
    #
    #         gc.collect()
    #
    #     return results

        # ... existing code ...
    def process_functional(
            self,
            bold_path: str,
            t1w_path: str,
            output_dir: str,
            template_path: Optional[str] = None,
            processing_mode: str = "fast",
            target_resolution: Optional[float] = None,
            do_motion_correction: bool = True,
            do_bold_mean: bool = True,
            do_bold_to_t1: bool = True,
            do_map_to_template: bool = True,
            t1_to_template_transforms: Optional[List[str]] = None,
            progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict:
        """完整的功能像处理流程（修复版：以模板方向为基准）"""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        if target_resolution is None:
            if processing_mode == "fast":
                target_resolution = 0.5
            elif processing_mode == "standard":
                target_resolution = 0.3
            elif processing_mode == "high":
                target_resolution = 0.1
            else:
                target_resolution = 0.5

        self.logger.info(f"处理模式：{processing_mode} ({target_resolution}mm)")

        # ✅ 修改点 1: 确定目标方向 (优先使用模板方向，而不是硬编码 LIP)
        target_orientation = self.target_direction  # 默认 fallback
        if template_path:
            try:
                temp_nii = nib.load(template_path)
                target_orientation = self._get_orientation_code(temp_nii)
                self._close_nibabel_file(temp_nii)
                self.logger.info(f"检测到模板方向：{target_orientation}，将以此为标准统一所有图像")
            except Exception as e:
                self.logger.warning(f"无法读取模板方向，使用默认目标方向 {self.target_direction}: {e}")
        else:
            self.logger.info(f"无模板，使用默认目标方向：{self.target_direction}")

        results = {
            "success": True,
            "outputs": {},
            "steps_completed": [],
            "input_bold": bold_path,
            "input_t1w": t1w_path,
            "processing_mode": processing_mode,
            "target_resolution": target_resolution,
            "direction_info": {"target_orientation": target_orientation}
        }

        temp_files = []

        try:
            # ✅ 修改点 2: 统一 BOLD 和 T1 到 target_orientation (不再统一模板)
            self.logger.info("=== 预处理：统一图像方向 ===")

            # 统一 BOLD 方向
            bold_standard_path = str(output_dir / f"bold_{target_orientation}.nii.gz")
            bold_path, bold_reoriented, bold_orig_orient = self._check_and_reorient_to_target(
                bold_path, bold_standard_path, target_orientation)
            if bold_reoriented and bold_standard_path != bold_path:
                temp_files.append(bold_standard_path)
            results["direction_info"]["bold"] = {
                "original": bold_orig_orient,
                "after_preprocess": self._get_orientation_code(bold_path)
            }

            # 统一 T1w 方向
            t1w_standard_path = str(output_dir / f"t1w_{target_orientation}.nii.gz")
            t1w_path, t1w_reoriented, t1w_orig_orient = self._check_and_reorient_to_target(
                t1w_path, t1w_standard_path, target_orientation)
            if t1w_reoriented and t1w_standard_path != t1w_path:
                temp_files.append(t1w_standard_path)
            results["direction_info"]["t1w"] = {
                "original": t1w_orig_orient,
                "after_preprocess": self._get_orientation_code(t1w_path)
            }

            # ✅ 修改点 3: 删除模板重定向代码！
            # 模板必须保持原始状态，否则外部变换场 (t1_to_template_transforms) 会失效
            if template_path:
                results["direction_info"]["template"] = {
                    "original": target_orientation,
                    "after_preprocess": target_orientation  # 模板不变
                }
                self.logger.info("模板保持原始方向，以确保变换场兼容")

            # ✅ 验证方向一致性
            self.logger.info("=== 验证方向一致性 ===")
            bold_orient = self._get_orientation_code(bold_path)
            t1w_orient = self._get_orientation_code(t1w_path)
            results["direction_info"]["bold_t1w_consistent"] = (bold_orient == t1w_orient)

            if template_path:
                template_orient = self._get_orientation_code(template_path)
                results["direction_info"]["bold_template_consistent"] = (bold_orient == template_orient)
                self._verify_direction_consistency(bold_path, template_path, "BOLD", "模板")

            self._verify_direction_consistency(bold_path, t1w_path, "BOLD", "T1w")

            # 步骤 1: 运动校正
            if do_motion_correction:
                if progress_callback:
                    progress_callback(0, "步骤 1/4: 运动校正...")

                mc_output = str(output_dir / "bold_motion_corrected.nii.gz")
                mc_result = self.motion_correction(
                    bold_path, mc_output,
                    progress_callback=lambda v, t: progress_callback(int(v * 25 / 100),
                                                                     t) if progress_callback else None
                )
                bold_for_mean = mc_output
                results["outputs"]["motion_corrected"] = mc_output
                results["steps_completed"].append("motion_correction")
                results["direction_info"]["motion_corrected"] = mc_result.get("orientation")

                # ✅ 内存清理
                gc.collect()
            else:
                bold_for_mean = bold_path

            # 步骤 2: BOLD 平均化
            if do_bold_mean:
                if progress_callback:
                    progress_callback(25, "步骤 2/4: BOLD 平均化...")

                mean_output = str(output_dir / "bold_mean.nii.gz")
                mean_result = self.bold_mean(
                    bold_for_mean, mean_output,
                    progress_callback=lambda v, t: progress_callback(int(25 + v * 25 / 100),
                                                                     t) if progress_callback else None
                )
                results["outputs"]["bold_mean"] = mean_output
                results["steps_completed"].append("bold_mean")
                results["direction_info"]["bold_mean"] = mean_result.get("orientation")

                # ✅ 内存清理
                gc.collect()
            # 步骤 3: BOLD 到 T1w 配准
            if do_bold_to_t1:
                if progress_callback:
                    progress_callback(50, "步骤 3/4: BOLD-T1 配准...")

                reg_output = str(output_dir / "bold_mean_to_t1w.nii.gz")
                transform_prefix = str(output_dir / "bold_to_t1w")

                reg_result = self.bold_to_t1_registration(
                    mean_output, t1w_path, reg_output, transform_prefix,
                    progress_callback=lambda v, t: progress_callback(int(50 + v * 25 / 100),
                                                                     t) if progress_callback else None
                )
                results["outputs"]["bold_to_t1w"] = reg_output
                results["outputs"]["bold_to_t1w_transform"] = transform_prefix
                results["steps_completed"].append("bold_to_t1_registration")
                results["direction_info"]["bold_to_t1w"] = reg_result.get("orientation")

                # ✅ 等待一小段时间让系统清理资源
                time.sleep(1.0)

                # ✅ 内存清理
                gc.collect()

            # 步骤 4: 映射到模板空间
            if do_map_to_template and template_path:
                if progress_callback:
                    progress_callback(75, "步骤 4/4: 映射到模板空间...")

                template_output = str(output_dir / "bold_in_template_space.nii.gz")

                # 注意：这里传入的 template_path 是原始模板路径，未被重定向
                template_result = self.apply_transform_to_bold(
                    bold_for_mean,  # 使用原始或运动校正后的 BOLD，而不是中间结果
                    results["outputs"]["bold_to_t1w_transform"],
                    template_path,  # 使用原始模板路径
                    template_output,
                    target_resolution=target_resolution,
                    secondary_transforms=t1_to_template_transforms,
                    progress_callback=lambda v, t: progress_callback(int(75 + v * 25 / 100),
                                                                     t) if progress_callback else None
                )
                results["outputs"]["bold_in_template"] = template_output
                results["steps_completed"].append("map_to_template")
                results["direction_info"]["bold_in_template"] = template_result.get("output_orientation")

                # ✅ 内存清理
                gc.collect()

            if progress_callback:
                progress_callback(100, "功能像处理完成")

            self.logger.info(f"功能像处理完成：{results['steps_completed']}")

            # ✅ 最终方向验证
            self.logger.info("=== 最终方向验证 ===")
            for step, orient in results["direction_info"].items():
                if isinstance(orient, str):
                    self.logger.info(f"  {step}: {orient}")

        except Exception as e:
            results["success"] = False
            results["error"] = str(e)
            self.logger.error(f"功能像处理失败：{e}", exc_info=True)
            if progress_callback:
                progress_callback(100, f"处理失败：{e}")

        finally:
            # 清理临时文件
            for temp_file in temp_files:
                try:
                    if os.path.exists(temp_file):
                        os.remove(temp_file)
                        self.logger.info(f"  清理临时文件：{temp_file}")
                except:
                    pass

            # ✅ 最终内存清理
            gc.collect()

        return results
    # ... existing code ...
