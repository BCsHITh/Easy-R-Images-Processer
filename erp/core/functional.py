# """
# 兔脑功能像 (fMRI BOLD) 处理核心模块 - 极限优化版
# 彻底解决：1. 方向错乱/空白  2. 77GB OOM 与 I/O 饱和
# """
# import logging
# import gc
# import os
# import shutil
# import time
# import hashlib
# import tempfile
# import numpy as np
# import nibabel as nib
# from scipy.ndimage import gaussian_filter
# from nibabel import orientations
# from pathlib import Path
# from typing import List, Optional, Dict, Callable, Tuple, Union
# from scipy.interpolate import interp1d
#
# try:
#     import ants
# except ImportError:
#     ants = None
#     logging.warning("ANTsPy 未安装，核心处理功能将不可用")
#
# class RabbitFunctionalProcessor:
#     """兔脑功能像处理器（极限内存优化 & 鲁棒空间对齐版）"""
#
#     def __init__(self):
#         self.logger = logging.getLogger("Rabbit.fMRI.Processor")
#         if ants is None:
#             raise ImportError("ANTsPy 未安装！请安装 ANTsPy 以继续。")
#
#     # ==========================================
#     # 辅助工具方法 (内存管理与文件 I/O)
#     # ==========================================
#
#     def _cleanup_ants_image(self, img):
#         if img is not None:
#             try:
#                 if hasattr(img, '_numpy_array'): del img._numpy_array
#                 del img
#                 gc.collect()
#             except Exception: pass
#
#     def _close_nibabel_file(self, nii):
#         if nii is not None:
#             try:
#                 if hasattr(nii, 'close'): nii.close()
#                 if hasattr(nii, '_dataobj') and nii._dataobj is not None: del nii._dataobj
#             except Exception: pass
#             gc.collect()
#
#     def _get_axcodes(self, nii_or_path) -> Tuple[str, ...]:
#         """获取 NIfTI 图像的方向编码，使用 get_best_affine 确保解析绝对准确"""
#         is_path = isinstance(nii_or_path, str)
#         nii = nib.load(nii_or_path) if is_path else nii_or_path
#
#         # ✅ 核心修复 3：使用 get_best_affine 防范 sform_code=0 的陷阱
#         affine = nii.header.get_best_affine()
#         code = nib.orientations.aff2axcodes(affine)
#
#         if is_path:
#             self._close_nibabel_file(nii)
#         return code
#
#     def _get_direction_3x3_from_nibabel(self, nii):
#         """从 nibabel 提取 3x3 方向矩阵 (用于构建 ANTs 图像)"""
#         affine = nii.affine
#         zooms = nii.header.get_zooms()[:3]
#         rotation = affine[:3, :3].copy()
#         for i in range(3):
#             if zooms[i] > 1e-10:
#                 rotation[:, i] /= zooms[i]
#         return rotation
#
#     def _get_content_bbox_and_com(self, data: np.ndarray, affine: np.ndarray) -> Tuple[
#         Tuple[np.ndarray, np.ndarray], np.ndarray]:
#         """
#         🚀 检验核心：计算图像非零内容的物理边界 (Bounding Box) 和物理质心 (Center of Mass)
#         完全基于 Numpy 和 Affine 矩阵计算，无视损坏的头文件 Origin
#         """
#         nonzero_idx = np.argwhere(data > 0)
#         if len(nonzero_idx) == 0:
#             # 退化兜底：使用图像几何中心
#             center_idx = np.array([s / 2.0 for s in data.shape[:3]] + [1.0])
#             com_phys = (affine @ center_idx)[:3]
#             return (com_phys, com_phys), com_phys
#
#         # 构建齐次坐标并批量计算物理坐标
#         homo_idx = np.hstack([nonzero_idx, np.ones((len(nonzero_idx), 1))])
#         phys_coords = (affine @ homo_idx.T).T[:, :3]
#
#         min_phys = phys_coords.min(axis=0)
#         max_phys = phys_coords.max(axis=0)
#         com_phys = phys_coords.mean(axis=0)
#
#         return (min_phys, max_phys), com_phys
#
#     def auto_detect_orientation(self, bold_path: str, t1w_path: str):
#         """
#         🚀 终极降维打击：48 方向自动盲搜标定器 (基于 3D 形态互信息)
#         彻底抛弃损坏的头文件，直接比较 BOLD 与 T1w 的大脑轮廓相似度！
#         """
#         self.logger.info("🚀 启动 48 方向自动盲搜标定器...")
#         import itertools
#         from scipy.ndimage import zoom as scipy_zoom
#
#         # 1. 读取数据 (仅读取 BOLD 第一帧)
#         bold_nii = nib.load(bold_path)
#         bold_data = np.asanyarray(
#             bold_nii.dataobj[:, :, :, 0] if len(bold_nii.shape) == 4 else bold_nii.dataobj).astype(np.float32)
#         self._close_nibabel_file(bold_nii)
#
#         t1w_nii = nib.load(t1w_path)
#         t1w_data = np.asanyarray(t1w_nii.dataobj).astype(np.float32)
#         self._close_nibabel_file(t1w_nii)
#
#         # 2. 将 T1w 粗略缩放到 BOLD 的 Shape，作为参考基准
#         scale_to_bold_shape = tuple(b / t for b, t in zip(bold_data.shape, t1w_data.shape))
#         t1w_resized = scipy_zoom(t1w_data, scale_to_bold_shape, order=1)
#
#         def normalize(img):
#             img = img - np.min(img)
#             if np.max(img) > 0: img = img / np.max(img)
#             return img
#
#         t1w_norm = normalize(t1w_resized)
#
#         best_score = -np.inf
#         best_axes = None
#         best_flips = None
#
#         # 3. 生成 6 种 Permutation 和 8 种 Flip (共 48 种)
#         perms = list(itertools.permutations([0, 1, 2]))
#         flips = list(itertools.product([False, True], repeat=3))
#
#         self.logger.info(f"  🔍 共需测试 {len(perms) * len(flips)} 种空间组合，请稍候...")
#
#         for axes in perms:
#             # 转置 BOLD
#             bold_transposed = np.transpose(bold_data, axes)
#
#             # 将转置后的 BOLD 缩放到 T1w_resized 的 shape，以便计算 MI
#             scale_for_mi = tuple(t / b for t, b in zip(t1w_resized.shape, bold_transposed.shape))
#             bold_resized = scipy_zoom(bold_transposed, scale_for_mi, order=1)
#
#             for flip_x, flip_y, flip_z in flips:
#                 test_vol = bold_resized.copy()
#                 if flip_x: test_vol = np.flip(test_vol, axis=0)
#                 if flip_y: test_vol = np.flip(test_vol, axis=1)
#                 if flip_z: test_vol = np.flip(test_vol, axis=2)
#
#                 test_norm = normalize(test_vol)
#
#                 # 计算互信息
#                 score = self._compute_mutual_information(test_norm, t1w_norm)
#
#                 if score > best_score:
#                     best_score = score
#                     best_axes = axes
#                     best_flips = (flip_x, flip_y, flip_z)
#
#         self.logger.info("🎉 自动标定完成！")
#         self.logger.info(f"  🏆 最佳 Permutation (axes): {best_axes}")
#         self.logger.info(f"  🏆 最佳 Flip (x,y,z): {best_flips}")
#         self.logger.info(f"  📊 最高互信息得分: {best_score:.4f}")
#         self.logger.info("💡 请将上述 axes 和 flips 告诉我，我将为您生成最终的量产代码！")
#
#         return best_axes, best_flips
#
#     def _compute_mutual_information(self, img1, img2, bins=32):
#         """计算两个 3D 图像的互信息 (Mutual Information)"""
#         i1 = img1.flatten()
#         i2 = img2.flatten()
#         c_xy = np.histogram2d(i1, i2, bins=bins)[0]
#         pxy = c_xy / float(np.sum(c_xy))
#         px = np.sum(pxy, axis=1)
#         py = np.sum(pxy, axis=0)
#         px_py = px[:, None] * py[None, :]
#         nzs = pxy > 0
#         # 防止 log(0)
#         return np.sum(pxy[nzs] * np.log(pxy[nzs] / px_py[nzs] + 1e-10))
#
#     def _compute_numpy_com(self, data: np.ndarray, affine: np.ndarray, threshold_ratio: float = 0.1) -> np.ndarray:
#         """
#         🚀 核心检验：基于图像真实信号内容计算物理质心 (COM)
#         彻底无视损坏的头文件 Origin，只看图像里“到底哪里有脑子”
#         """
#         # 对于 BOLD (连续)，使用最大值的 10% 作为背景阈值；对于 Mask (二值)，阈值就是 > 0
#         if np.max(data) > 1.5:
#             threshold = np.max(data) * threshold_ratio
#             valid_mask = data > threshold
#         else:
#             valid_mask = data > 0
#
#         nonzero_idx = np.argwhere(valid_mask)
#         if len(nonzero_idx) == 0:
#             # 兜底：使用几何中心
#             center_idx = np.array([s / 2.0 for s in data.shape[:3]] + [1.0])
#             return (affine @ center_idx)[:3]
#
#         # 批量计算物理坐标
#         homo_idx = np.hstack([nonzero_idx, np.ones((len(nonzero_idx), 1))])
#         phys_coords = (affine @ homo_idx.T).T[:, :3]
#         return phys_coords.mean(axis=0)
#
#     def _create_memmap(self, output_path: str, shape: tuple, dtype=np.float32) -> Tuple[np.memmap, str]:
#         temp_raw = output_path.replace('.nii.gz', '.raw')
#         if temp_raw == output_path: temp_raw += '.raw'
#         mm = np.memmap(temp_raw, dtype=dtype, mode='w+', shape=shape)
#         return mm, temp_raw
#
#     def _save_from_memmap(self, temp_raw: str, output_path: str, shape: tuple,
#                           affine: np.ndarray, header: nib.Nifti1Header, dtype=np.float32):
#         """从内存映射文件读取并保存为标准 NIfTI 格式，彻底修复方向与维度冲突"""
#         readonly_mm = np.memmap(temp_raw, dtype=dtype, mode='r', shape=shape)
#
#         # ✅ 彻底重建 Header，摒弃旧 Header 中的脏数据
#         new_header = nib.Nifti1Header()
#         new_header.set_data_dtype(dtype)
#
#         # ✅ 核心修复 4：统一时间维处理，避免 header 维数与数据形状冲突
#         if len(shape) == 4:
#             new_header['dim'][0] = 4
#             new_header['dim'][4] = shape[3]
#             if header is not None and len(header.get_zooms()) >= 4:
#                 new_header['pixdim'][4] = header.get_zooms()[3]  # 保留 TR
#         else:
#             new_header['dim'][0] = 3
#
#         new_header['dim'][1:4] = shape[:3]
#
#         # 强制从 Affine 计算真实的 Spacing (Zooms)
#         zooms = np.sqrt(np.sum(affine[:3, :3] ** 2, axis=0))
#         new_header['pixdim'][1:4] = zooms
#
#         nii_out = nib.Nifti1Image(readonly_mm, affine, header=new_header)
#
#         # ✅ 核心修复 2：显式调用 set_sform 和 set_qform 并强制设置 code=1
#         # 这能告诉 ITK-SNAP/FSLeyes：“请严格相信我提供的 Affine 矩阵，不要看内存排列！”
#         nii_out.header.set_qform(affine, code=1)
#         nii_out.header.set_sform(affine, code=1)
#
#         # 清除缩放因子，防止数据被错误缩放
#         nii_out.header['scl_slope'] = 0.0
#         nii_out.header['scl_inter'] = 0.0
#
#         nib.save(nii_out, output_path)
#
#         if hasattr(nii_out, 'uncache'):
#             nii_out.uncache()
#         del nii_out, readonly_mm
#
#         # Windows 环境下强制多次垃圾回收，等待底层文件句柄释放
#         for _ in range(3):
#             gc.collect()
#             time.sleep(0.1)
#
#         if os.path.exists(temp_raw):
#             try:
#                 os.remove(temp_raw)
#             except PermissionError:
#                 self.logger.warning(f"  ⚠️ 临时文件仍被系统占用: {os.path.basename(temp_raw)}")
#             except Exception as e:
#                 self.logger.warning(f"  ⚠️ 删除临时文件失败: {e}")
#
#     # ==========================================
#     # 核心处理步骤
#     # ==========================================
#
#     # def standardize_orientation_stream(self, bold_path: str, t1w_path: str, output_path: str) -> str:
#     #     """步骤 1: 空间方向编码统一 (严格数学闭环版)"""
#     #     self.logger.info(f"[1/8] 统一方向编码 (流式): {bold_path} -> T1w 标准")
#     #
#     #     t1w_axcodes = self._get_axcodes(t1w_path)
#     #     bold_nii = nib.load(bold_path)
#     #     bold_axcodes = self._get_axcodes(bold_nii)
#     #     bold_shape = bold_nii.shape
#     #
#     #     # 使用 get_best_affine 确保获取最可靠的物理仿射矩阵
#     #     bold_affine = bold_nii.header.get_best_affine().copy()
#     #     bold_header = bold_nii.header.copy()
#     #
#     #     if bold_axcodes == t1w_axcodes:
#     #         self.logger.info("  方向已一致，直接复制文件")
#     #         self._close_nibabel_file(bold_nii)
#     #         shutil.copy(bold_path, output_path)
#     #         return output_path
#     #
#     #     self.logger.info(f"  检测到方向不一致: BOLD {bold_axcodes} vs T1w {t1w_axcodes}")
#     #     start_ornt = orientations.axcodes2ornt(bold_axcodes)
#     #     end_ornt = orientations.axcodes2ornt(t1w_axcodes)
#     #
#     #     # 生成变换矩阵 (从 start 指向 end)
#     #     transform = orientations.ornt_transform(start_ornt, end_ornt)
#     #
#     #     spatial_shape = bold_shape[:3]
#     #     new_spatial_shape = tuple(spatial_shape[int(transform[i, 0])] for i in range(3))
#     #
#     #     # ✅ 核心修复 1：必须传入原始的 spatial_shape！
#     #     # 如果传入 new_spatial_shape，平移补偿量会算错，导致图像的物理原点 (Origin) 飞出视野。
#     #     new_affine = orientations.inv_ornt_aff(transform, spatial_shape) @ bold_affine
#     #
#     #     n_timepoints = bold_shape[3] if len(bold_shape) == 4 else 1
#     #     out_shape = new_spatial_shape + (n_timepoints,) if n_timepoints > 1 else new_spatial_shape
#     #
#     #     mm, temp_raw = self._create_memmap(output_path, out_shape)
#     #     dataobj = bold_nii.dataobj
#     #
#     #     try:
#     #         for t in range(n_timepoints):
#     #             vol = np.asarray(dataobj[:, :, :, t] if n_timepoints > 1 else dataobj).astype(np.float32)
#     #             # 强制 C-contiguous，防止 MemMap 写入时内存错乱
#     #             reoriented_vol = np.ascontiguousarray(orientations.apply_orientation(vol, transform))
#     #             if n_timepoints > 1:
#     #                 mm[:, :, :, t] = reoriented_vol
#     #             else:
#     #                 mm[:] = reoriented_vol
#     #             del vol, reoriented_vol
#     #             if t % 50 == 0:
#     #                 mm.flush()
#     #                 gc.collect()
#     #         mm.flush()
#     #     finally:
#     #         del mm
#     #         gc.collect()
#     #         self._close_nibabel_file(bold_nii)
#     #
#     #     # _save_from_memmap 内部会彻底重建 Header 并同步真实的 pixdim 与时间维
#     #     self._save_from_memmap(temp_raw, output_path, out_shape, new_affine, bold_header)
#     #     self.logger.info(f"  ✅ 方向统一完成，新方向: {t1w_axcodes}")
#     #     return output_path
#
#     # def standardize_orientation_stream(self, bold_path: str, t1w_path: str, output_path: str) -> str:
#     #     """
#     #     步骤 1: 空间方向编码统一 (NumPy [0, 2, 1] 轴变换测试版)
#     #     ✅ 核心：对前 3 个空间维度应用 [0, 2, 1] 转置 (Y和Z互换)，并同步重排物理元数据
#     #     """
#     #     self.logger.info(f"[1/8] 统一方向编码 (NumPy [0,2,1] 测试): {bold_path}")
#     #
#     #     # 1. 读取原始数据与空间元数据
#     #     nii = nib.load(bold_path)
#     #     data = np.asanyarray(nii.dataobj).astype(np.float32)
#     #
#     #     original_origin = list(nii.header.get_best_affine()[:3, 3])
#     #     original_spacing = list(nii.header.get_zooms()[:3])
#     #     original_direction = self._get_direction_3x3_from_nibabel(nii)
#     #
#     #     # 尝试获取 TR (用于 4D 数据的第 4 维 spacing)
#     #     zooms = nii.header.get_zooms()
#     #     tr = float(zooms[3]) if len(zooms) >= 4 and zooms[3] > 0 else 1.0
#     #
#     #     self._close_nibabel_file(nii)
#     #
#     #     # 2. NumPy 轴变换
#     #     self.logger.info(f"  🔄 原始形状: {data.shape}")
#     #     if data.ndim == 4:
#     #         # 4D 数据：前 3 维应用 [0, 2, 1]，第 4 维 (时间) 保持不变
#     #         axes = [0, 2, 1, 3]
#     #         data_transposed = np.transpose(data, axes=axes)
#     #         self.logger.info(f"  🔄 应用 4D 轴变换: {axes} (空间维 [0,2,1])")
#     #     elif data.ndim == 3:
#     #         axes = [0, 2, 1]
#     #         data_transposed = np.transpose(data, axes=axes)
#     #         self.logger.info(f"  🔄 应用 3D 轴变换: {axes}")
#     #     else:
#     #         raise ValueError(f"不支持的数据维度: {data.ndim}")
#     #
#     #     self.logger.info(f"  🔄 变换后形状: {data_transposed.shape}")
#     #
#     #     # 3. ✅ 核心：同步重排物理元数据 (Origin, Spacing, Direction)
#     #     # 因为新轴 0 = 旧轴 0, 新轴 1 = 旧轴 2, 新轴 2 = 旧轴 1
#     #     new_spacing = [original_spacing[0], original_spacing[2], original_spacing[1]]
#     #     new_origin = [original_origin[0], original_origin[2], original_origin[1]]
#     #
#     #     # Direction 矩阵的列向量代表 X, Y, Z 轴的方向，也需要跟着换
#     #     new_direction = np.zeros((3, 3))
#     #     new_direction[:, 0] = original_direction[:, 0]  # 新 X 轴方向 = 旧 X 轴方向
#     #     new_direction[:, 1] = original_direction[:, 2]  # 新 Y 轴方向 = 旧 Z 轴方向
#     #     new_direction[:, 2] = original_direction[:, 1]  # 新 Z 轴方向 = 旧 Y 轴方向
#     #
#     #     if data.ndim == 4:
#     #         # 补充第 4 维元数据以通过 ANTs 的维度校验
#     #         origin_4d = new_origin + [0.0]
#     #         spacing_4d = new_spacing + [tr]
#     #         direction_4d = np.eye(4)
#     #         direction_4d[:3, :3] = new_direction
#     #     else:
#     #         origin_4d = new_origin
#     #         spacing_4d = new_spacing
#     #         direction_4d = new_direction
#     #
#     #     # 4. 由 ANTs 重新组织并保存
#     #     self.logger.info("  📦 正在由 ANTs 重新组织并保存...")
#     #     data_transposed = np.ascontiguousarray(data_transposed)
#     #
#     #     ants_img = ants.from_numpy(
#     #         data_transposed,
#     #         origin=origin_4d,
#     #         spacing=spacing_4d,
#     #         direction=direction_4d
#     #     )
#     #
#     #     ants.image_write(ants_img, output_path)
#     #
#     #     # 5. 清理内存
#     #     del data, data_transposed
#     #     self._cleanup_ants_image(ants_img)
#     #     gc.collect()
#     #
#     #     self.logger.info(f"  ✅ NumPy [0,2,1] 轴变换测试完成，已保存至: {output_path}")
#     #     return output_path
#
#     # def standardize_orientation_stream(self, bold_path: str, t1w_path: str, output_path: str,
#     #                                    axes: Tuple[int, ...] = (1, 2, 0),
#     #                                    flip_z: bool = True) -> str:
#     #     """
#     #     步骤 1: 空间方向编码统一 (基于 48 方向盲搜标定的最终量产版)
#     #     ✅ 修复：移除了错误的 4D axes 转换，直接对 3D 帧应用 3D axes
#     #     """
#     #     self.logger.info(f"[1/8] 统一方向编码 (流式): {bold_path} -> T1w 标准")
#     #     self.logger.info(f"  🎯 应用盲搜标定参数: axes={axes}, flip_z={flip_z}")
#     #
#     #     bold_nii = nib.load(bold_path)
#     #     bold_shape = bold_nii.shape
#     #     bold_header = bold_nii.header.copy()
#     #     bold_old_spacing = bold_header.get_zooms()[:3]
#     #     bold_origin = bold_nii.affine[:3, 3].copy()
#     #
#     #     # 1. 获取 T1w 的完美方向矩阵 (彻底抛弃 BOLD 损坏的 Affine)
#     #     t1w_nii = nib.load(t1w_path)
#     #     t1w_affine = t1w_nii.affine.copy()
#     #     self._close_nibabel_file(t1w_nii)
#     #
#     #     # 提取 T1w 的纯方向矩阵 (Direction, 归一化)
#     #     t1w_dir = t1w_affine[:3, :3] / np.sqrt(np.sum(t1w_affine[:3, :3] ** 2, axis=0))
#     #
#     #     # 2. 计算 BOLD 转置后的新 Spacing
#     #     bold_new_spacing = np.array([bold_old_spacing[axes[0]],
#     #                                  bold_old_spacing[axes[1]],
#     #                                  bold_old_spacing[axes[2]]])
#     #
#     #     # 3. 构建全新的 Affine 矩阵
#     #     new_3x3 = t1w_dir * bold_new_spacing
#     #     new_affine = np.eye(4)
#     #     new_affine[:3, :3] = new_3x3
#     #     new_affine[:3, 3] = bold_origin
#     #
#     #     # 4. 计算新的空间 Shape
#     #     spatial_shape = bold_shape[:3]
#     #     new_spatial_shape = tuple(spatial_shape[i] for i in axes)
#     #     n_timepoints = bold_shape[3] if len(bold_shape) == 4 else 1
#     #     out_shape = new_spatial_shape + (n_timepoints,) if n_timepoints > 1 else new_spatial_shape
#     #
#     #     self.logger.info(f"  🔄 空间 Shape 变换: {spatial_shape} -> {new_spatial_shape}")
#     #
#     #     # 5. 流式处理：逐帧转置 + 翻转
#     #     mm, temp_raw = self._create_memmap(output_path, out_shape)
#     #     dataobj = bold_nii.dataobj
#     #
#     #     try:
#     #         for t in range(n_timepoints):
#     #             # ✅ 注意：这里提取出来的 vol 已经是 3D 的了！
#     #             vol = np.asarray(dataobj[:, :, :, t] if n_timepoints > 1 else dataobj).astype(np.float32)
#     #
#     #             # ✅ 核心修复：直接使用 3D 的 axes 进行转置
#     #             vol = np.transpose(vol, axes)
#     #
#     #             # 核心动作 2: Z 轴翻转 (axis=2 对应新的 Z 轴)
#     #             if flip_z:
#     #                 vol = np.flip(vol, axis=2)
#     #
#     #             # 强制 C-contiguous，防止 MemMap 写入时内存错乱
#     #             vol = np.ascontiguousarray(vol)
#     #
#     #             if n_timepoints > 1:
#     #                 mm[:, :, :, t] = vol
#     #             else:
#     #                 mm[:] = vol
#     #
#     #             del vol
#     #             if t % 50 == 0:
#     #                 mm.flush()
#     #                 gc.collect()
#     #         mm.flush()
#     #     finally:
#     #         del mm
#     #         gc.collect()
#     #         self._close_nibabel_file(bold_nii)
#     #
#     #     # 6. 重建干净的 Header 并保存
#     #     new_header = nib.Nifti1Header()
#     #     new_header.set_data_dtype(np.float32)
#     #
#     #     if n_timepoints > 1:
#     #         new_header['dim'][0] = 4
#     #         new_header['dim'][4] = n_timepoints
#     #         if len(bold_header.get_zooms()) >= 4:
#     #             new_header['pixdim'][4] = bold_header.get_zooms()[3]
#     #     else:
#     #         new_header['dim'][0] = 3
#     #
#     #     new_header['dim'][1:4] = new_spatial_shape
#     #     new_header['pixdim'][1:4] = bold_new_spacing
#     #
#     #     self._save_from_memmap(temp_raw, output_path, out_shape, new_affine, new_header)
#     #     self.logger.info(f"  ✅ 方向统一完成，已严格对齐 T1w 物理空间")
#     #     return output_path
#
#     def standardize_orientation_stream(self, bold_path: str, t1w_path: str, output_path: str,
#                                        flip_x: bool = False, flip_y: bool = False, flip_z: bool = False) -> str:
#         """
#         步骤 1: 空间方向编码统一 (绝对正交重建版)
#         ✅ 核心：放弃转置 (axes=0,1,2)，克隆 T1w 方向矩阵，严格同步 Flip 与 Origin 平移
#         """
#         self.logger.info(f"[1/8] 统一方向编码 (流式): {bold_path} -> T1w 标准")
#         self.logger.info(f"  🎯 应用翻转参数: flip_x={flip_x}, flip_y={flip_y}, flip_z={flip_z}")
#
#         bold_nii = nib.load(bold_path)
#         bold_shape = bold_nii.shape
#         bold_header = bold_nii.header.copy()
#         bold_spacing = np.array(bold_header.get_zooms()[:3])
#
#         # 1. 获取 T1w 的完美方向矩阵 (彻底抛弃 BOLD 损坏的 Affine)
#         t1w_nii = nib.load(t1w_path)
#         t1w_affine = t1w_nii.affine.copy()
#         self._close_nibabel_file(t1w_nii)
#
#         # 提取 T1w 的纯方向矩阵 (Direction, 归一化，列向量模长为 1)
#         t1w_dir = t1w_affine[:3, :3] / np.sqrt(np.sum(t1w_affine[:3, :3] ** 2, axis=0))
#
#         # 2. 构建全新的 3x3 矩阵 (T1w 的方向 * BOLD 的 Spacing)
#         original_3x3 = t1w_dir * bold_spacing
#         new_3x3 = original_3x3.copy()
#
#         # 3. 计算新的 Origin (物理原点)
#         t1w_origin = t1w_affine[:3, 3].copy()
#         new_origin = t1w_origin.copy()
#
#         spatial_shape = bold_shape[:3]
#         shift_voxels = np.zeros(3)
#         if flip_x: shift_voxels[0] = spatial_shape[0] - 1
#         if flip_y: shift_voxels[1] = spatial_shape[1] - 1
#         if flip_z: shift_voxels[2] = spatial_shape[2] - 1
#
#         # ✅ 核心数学修复：必须使用翻转前的方向矩阵 (original_3x3) 来计算 Origin 平移！
#         new_origin += original_3x3 @ shift_voxels
#
#         # ✅ 然后再翻转 Direction 列向量
#         if flip_x: new_3x3[:, 0] = -new_3x3[:, 0]
#         if flip_y: new_3x3[:, 1] = -new_3x3[:, 1]
#         if flip_z: new_3x3[:, 2] = -new_3x3[:, 2]
#
#         # 🚨 补全缺失的代码：组装最终的 4x4 Affine 矩阵 (千万别漏了这一步！)
#         new_affine = np.eye(4)
#         new_affine[:3, :3] = new_3x3
#         new_affine[:3, 3] = new_origin
#
#         # 4. 流式处理：逐帧 Flip (无 Transpose)
#         n_timepoints = bold_shape[3] if len(bold_shape) == 4 else 1
#         out_shape = spatial_shape + (n_timepoints,) if n_timepoints > 1 else spatial_shape
#
#         mm, temp_raw = self._create_memmap(output_path, out_shape)
#         dataobj = bold_nii.dataobj
#
#         try:
#             for t in range(n_timepoints):
#                 vol = np.asarray(dataobj[:, :, :, t] if n_timepoints > 1 else dataobj).astype(np.float32)
#
#                 # ✅ 仅执行 Flip，不执行 Transpose (因为内存排列已经是完美的 XYZ)
#                 if flip_x: vol = np.flip(vol, axis=0)
#                 if flip_y: vol = np.flip(vol, axis=1)
#                 if flip_z: vol = np.flip(vol, axis=2)
#
#                 vol = np.ascontiguousarray(vol)
#
#                 if n_timepoints > 1:
#                     mm[:, :, :, t] = vol
#                 else:
#                     mm[:] = vol
#                 del vol
#                 if t % 50 == 0: mm.flush(); gc.collect()
#             mm.flush()
#         finally:
#             del mm;
#             gc.collect();
#             self._close_nibabel_file(bold_nii)
#
#         # 5. 重建干净的 Header 并保存
#         new_header = nib.Nifti1Header()
#         new_header.set_data_dtype(np.float32)
#         if n_timepoints > 1:
#             new_header['dim'][0] = 4
#             new_header['dim'][4] = n_timepoints
#             if len(bold_header.get_zooms()) >= 4:
#                 new_header['pixdim'][4] = bold_header.get_zooms()[3]
#         else:
#             new_header['dim'][0] = 3
#         new_header['dim'][1:4] = spatial_shape
#         new_header['pixdim'][1:4] = bold_spacing
#
#         self._save_from_memmap(temp_raw, output_path, out_shape, new_affine, new_header)
#         self.logger.info(f"  ✅ 方向统一完成，已严格克隆 T1w 物理空间")
#         return output_path
#
#     def generate_orientation_variants(self, bold_path: str, t1w_path: str, output_dir: str):
#         """
#         生成 8 个方向变体，用于肉眼标定正确的 Flip 组合
#         """
#         self.logger.info(f"🔍 启动 8 方向枚举测试器...")
#         output_dir = Path(output_dir)
#         output_dir.mkdir(parents=True, exist_ok=True)
#
#         # 1. 读取 BOLD 第一帧 (为了速度，只测一帧)
#         bold_nii = nib.load(bold_path)
#         vol = np.asarray(bold_nii.dataobj[:, :, :, 0]).astype(np.float32)
#         self._close_nibabel_file(bold_nii)
#
#         # 2. 执行核心转置 [2, 0, 1] (解决切面错位)
#         vol_transposed = np.transpose(vol, [2, 0, 1])
#
#         # 3. 获取 T1w 的标准 3x3 方向矩阵 (彻底抛弃 BOLD 错误的 Affine)
#         t1w_nii = nib.load(t1w_path)
#         t1w_affine = t1w_nii.affine.copy()
#         t1w_dir_scale = t1w_affine[:3, :3]  # 包含方向和 Spacing
#         self._close_nibabel_file(t1w_nii)
#
#         # 构建一个纯净的、以原点为中心的测试 AffiPIPEne
#         test_affine = np.eye(4)
#         test_affine[:3, :3] = t1w_dir_scale
#         test_affine[:3, 3] = [0.0, 0.0, 0.0]  # 强制原点为 0，方便对比
#
#         # 4. 枚举 8 种 Flip 组合 (000 到 111)
#         self.logger.info("  📦 正在生成 8 个测试文件，请在 ITK-SNAP 中查看...")
#         for i in range(8):
#             flip_x = bool(i & 4)
#             flip_y = bool(i & 2)
#             flip_z = bool(i & 1)
#
#             vol_test = vol_transposed.copy()
#             if flip_x: vol_test = np.flip(vol_test, axis=0)
#             if flip_y: vol_test = np.flip(vol_test, axis=1)
#             if flip_z: vol_test = np.flip(vol_test, axis=2)
#
#             # 确保 C-contiguous
#             vol_test = np.ascontiguousarray(vol_test)
#
#             # 保存
#             out_path = output_dir / f"variant_{i}_flip_{int(flip_x)}{int(flip_y)}{int(flip_z)}.nii.gz"
#             test_nii = nib.Nifti1Image(vol_test, test_affine)
#             test_nii.header.set_qform(test_affine, code=1)
#             test_nii.header.set_sform(test_affine, code=1)
#             nib.save(test_nii, str(out_path))
#             self.logger.info(f"    ✅ 生成: {out_path.name}")
#
#         self.logger.info("🎉 测试文件生成完毕！请打开 output_dir 查看。")
#         self.logger.info("💡 找到脑组织朝向完美（无旋转、无左右镜像）的文件后，记下它的 flip 编号 (如 101)，然后告诉我！")
#
#     # def apply_mask_stream(self, bold_path: str, mask_path: str, output_path: str) -> str:
#     #     """步骤 2: 掩膜配对 (流式相乘，基于物理质心完美对齐)"""
#     #     self.logger.info(f"[2/8] 应用脑掩膜 (流式，物理质心对齐)")
#     #
#     #     bold_nii = nib.load(bold_path)
#     #     bold_shape = bold_nii.shape
#     #     bold_affine = bold_nii.affine.copy()
#     #     bold_header = bold_nii.header.copy()
#     #     spatial_shape = bold_shape[:3]
#     #
#     #     mask_nii = nib.load(mask_path)
#     #     mask_affine = mask_nii.affine.copy()
#     #     mask_header = mask_nii.header.copy()
#     #     mask_shape = mask_nii.shape[:3]
#     #
#     #     # ✅ 核心修复 1：精确计算物理质心 (Physical Center)
#     #     # 公式: Center_Phys = Affine @ Center_Voxel
#     #     bold_center_voxel = np.array([(s - 1) / 2.0 for s in spatial_shape] + [1.0])
#     #     bold_center_phys = bold_affine @ bold_center_voxel
#     #
#     #     mask_center_voxel = np.array([(s - 1) / 2.0 for s in mask_shape] + [1.0])
#     #     mask_center_phys = mask_affine @ mask_center_voxel
#     #
#     #     self.logger.info(f"  📍 BOLD 物理质心: {bold_center_phys[:3].round(2)} mm")
#     #     self.logger.info(f"  📍 Mask 原始物理质心: {mask_center_phys[:3].round(2)} mm")
#     #
#     #     # 计算平移向量 (Translation)
#     #     translation = bold_center_phys[:3] - mask_center_phys[:3]
#     #     self.logger.info(f"  🔄 计算平移向量: {translation.round(2)} mm")
#     #
#     #     # ✅ 核心修复 2：仅修正 Origin，绝对保留 Direction 和 Spacing！
#     #     corrected_mask_affine = mask_affine.copy()
#     #     corrected_mask_affine[:3, 3] += translation
#     #
#     #     corrected_center_phys = corrected_mask_affine @ mask_center_voxel
#     #     self.logger.info(f"  📍 Mask 修正后物理质心: {corrected_center_phys[:3].round(2)} mm")
#     #
#     #     # 保存修正后的 Mask 为临时文件 (让 ANTs 正确解析仿射矩阵)
#     #     temp_mask_path = output_path.replace('.nii.gz', '_temp_mask_aligned.nii.gz')
#     #     if temp_mask_path == output_path: temp_mask_path += '.temp.nii.gz'
#     #
#     #     # 使用 > 0 兼容未二值化的掩膜，并转为 uint8 节省空间
#     #     mask_data_np = np.asanyarray(mask_nii.dataobj) > 0
#     #     corrected_mask_nii = nib.Nifti1Image(mask_data_np.astype(np.uint8), corrected_mask_affine, header=mask_header)
#     #     nib.save(corrected_mask_nii, temp_mask_path)
#     #     self._close_nibabel_file(mask_nii)
#     #     del mask_data_np, corrected_mask_nii
#     #
#     #     # 构建 BOLD 的 3D Target Reference (避免 4D OOM)
#     #     temp_ref_path = output_path.replace('.nii.gz', '_temp_ref.nii.gz')
#     #     if temp_ref_path == output_path: temp_ref_path += '.temp.nii.gz'
#     #
#     #     dummy_data = np.ones(spatial_shape, dtype=np.uint8)
#     #
#     #     # ✅ 重建干净的 3D Header，确保 Spacing 与 Affine 绝对一致
#     #     ref_header = nib.Nifti1Header()
#     #     ref_header.set_data_dtype(np.uint8)
#     #     ref_header['dim'][0] = 3
#     #     ref_header['dim'][1:4] = spatial_shape
#     #     zooms = np.sqrt(np.sum(bold_affine[:3, :3] ** 2, axis=0))
#     #     ref_header['pixdim'][1:4] = zooms
#     #
#     #     temp_ref_nii = nib.Nifti1Image(dummy_data, bold_affine, header=ref_header)
#     #     temp_ref_nii.header.set_qform(bold_affine, code=1)
#     #     temp_ref_nii.header.set_sform(bold_affine, code=1)
#     #
#     #     nib.save(temp_ref_nii, temp_ref_path)
#     #     del dummy_data, temp_ref_nii
#     #
#     #     # 使用 ANTs 读取并重采样 (此时物理空间已完美重合，Direction 符号正确)
#     #     bold_ref_ants = ants.image_read(temp_ref_path)
#     #     mask_img_ants = ants.image_read(temp_mask_path)
#     #
#     #     resampled_mask_img = ants.resample_image_to_target(
#     #         mask_img_ants, bold_ref_ants, interp_type='nearestNeighbor'
#     #     )
#     #
#     #     mask_data = resampled_mask_img.numpy() > 0
#     #
#     #     self._cleanup_ants_image(resampled_mask_img)
#     #     self._cleanup_ants_image(bold_ref_ants)
#     #     self._cleanup_ants_image(mask_img_ants)
#     #
#     #     # 清理临时文件
#     #     for p in [temp_mask_path, temp_ref_path]:
#     #         if os.path.exists(p):
#     #             try:
#     #                 os.remove(p)
#     #             except:
#     #                 pass
#     #
#     #     # 诊断日志
#     #     mask_voxel_count = np.sum(mask_data)
#     #     total_voxels = mask_data.size
#     #     mask_ratio = mask_voxel_count / total_voxels
#     #     self.logger.info(f"  📊 Mask 脑组织覆盖率: {mask_ratio * 100:.2f}% (体素数: {mask_voxel_count}/{total_voxels})")
#     #
#     #     if mask_voxel_count == 0:
#     #         self.logger.error("  ❌ 严重错误: 重采样后的 Mask 依然全为 0！")
#     #         raise ValueError("Mask 重采样后全为 0，空间严重错位")
#     #
#     #     # 流式应用 Mask 到 4D BOLD
#     #     n_timepoints = bold_shape[3] if len(bold_shape) == 4 else 1
#     #     mm, temp_raw = self._create_memmap(output_path, bold_shape)
#     #     dataobj = bold_nii.dataobj
#     #
#     #     try:
#     #         for t in range(n_timepoints):
#     #             vol = np.asarray(dataobj[:, :, :, t] if n_timepoints > 1 else dataobj).astype(np.float32)
#     #             vol[~mask_data] = 0.0
#     #             if n_timepoints > 1:
#     #                 mm[:, :, :, t] = vol
#     #             else:
#     #                 mm[:] = vol
#     #             del vol
#     #             if t % 50 == 0: mm.flush(); gc.collect()
#     #         mm.flush()
#     #     finally:
#     #         del mm;
#     #         gc.collect();
#     #         self._close_nibabel_file(bold_nii)
#     #
#     #     self._save_from_memmap(temp_raw, output_path, bold_shape, bold_affine, bold_header)
#     #     self.logger.info("  ✅ 掩膜应用完成")
#     #     return output_path
#
#     def apply_mask_stream(self, bold_path: str, mask_path: str, output_path: str) -> str:
#         """步骤 2: 掩膜配对 (流式，三重装甲自适应对齐版)"""
#         self.logger.info(f"[2/8] 应用脑掩膜 (流式，三重装甲自适应版)")
#
#         # 1. 读取 BOLD 和 Mask 元数据
#         bold_nii = nib.load(bold_path)
#         bold_shape = bold_nii.shape
#         bold_affine = bold_nii.affine.copy()
#         bold_header = bold_nii.header.copy()
#         spatial_shape = bold_shape[:3]
#
#         mask_nii = nib.load(mask_path)
#         mask_data_np = np.asanyarray(mask_nii.dataobj) > 0
#         mask_affine = mask_nii.affine.copy()
#         mask_header = mask_nii.header.copy()
#         self._close_nibabel_file(mask_nii)
#
#         # 提取 BOLD 第一帧
#         first_frame = np.asarray(bold_nii.dataobj[:, :, :, 0] if len(bold_shape) == 4 else bold_nii.dataobj).astype(
#             np.float32)
#
#         # ==========================================
#         # 🛡️ 装甲 1：物理质心预对齐 (无视头文件 Origin)
#         # ==========================================
#         bold_com = self._compute_numpy_com(first_frame, bold_affine)
#         mask_com = self._compute_numpy_com(mask_data_np, mask_affine)
#
#         self.logger.info(f"  📍 BOLD 内容质心: {bold_com.round(1)} mm")
#         self.logger.info(f"  📍 Mask 内容质心: {mask_com.round(1)} mm")
#
#         translation_vec = bold_com - mask_com
#         self.logger.info(f"  🔄 强制质心对齐平移: {translation_vec.round(1)} mm")
#
#         # 修正 Mask 的 Affine (预对齐)
#         pre_aligned_mask_affine = mask_affine.copy()
#         pre_aligned_mask_affine[:3, 3] += translation_vec
#
#         # 准备临时文件
#         temp_ref_path = output_path.replace('.nii.gz', '_temp_bold_ref.nii.gz')
#         temp_mask_pre_path = output_path.replace('.nii.gz', '_temp_mask_pre.nii.gz')
#         if temp_ref_path == output_path: temp_ref_path += '.temp.nii.gz'
#         if temp_mask_pre_path == output_path: temp_mask_pre_path += '.temp.nii.gz'
#
#         # 保存 BOLD 参考帧
#         ref_nii = nib.Nifti1Image(first_frame, bold_affine)
#         ref_nii.header.set_qform(bold_affine, code=1)
#         ref_nii.header.set_sform(bold_affine, code=1)
#         nib.save(ref_nii, temp_ref_path)
#         del first_frame, ref_nii
#
#         # 保存预对齐的 Mask
#         mask_nii_out = nib.Nifti1Image(mask_data_np.astype(np.uint8), pre_aligned_mask_affine, header=mask_header)
#         mask_nii_out.header.set_qform(pre_aligned_mask_affine, code=1)
#         mask_nii_out.header.set_sform(pre_aligned_mask_affine, code=1)
#         nib.save(mask_nii_out, temp_mask_pre_path)
#         del mask_data_np, mask_nii_out
#
#         # 2. ANTs 读取
#         bold_ref_ants = ants.image_read(temp_ref_path)
#         mask_pre_ants = ants.image_read(temp_mask_pre_path)
#
#         # ==========================================
#         # 🛡️ 装甲 2：高斯模糊概率图 MI 配准 (赋予梯度，锁钥匹配)
#         # ==========================================
#         self.logger.info("  🧠 生成高斯模糊概率图，启动 MI 边缘锁定...")
#         mask_prob_np = mask_pre_ants.numpy().astype(np.float32)
#         mask_prob_np = gaussian_filter(mask_prob_np, sigma=2.0)  # 模糊边缘，恢复梯度
#
#         mask_prob_ants = ants.from_numpy(
#             mask_prob_np,
#             origin=mask_pre_ants.origin,
#             spacing=mask_pre_ants.spacing,
#             direction=mask_pre_ants.direction
#         )
#
#         try:
#             # 此时两者质心已重合，MI 只需微调旋转和 EPI 畸变，绝对不会跑飞
#             reg = ants.registration(
#                 fixed=bold_ref_ants,
#                 moving=mask_prob_ants,
#                 type_of_transform='Rigid',
#                 metric='MI',
#                 verbose=False
#             )
#
#             # 将变换应用到原始的二值 Mask 上
#             resampled_mask_img = ants.apply_transforms(
#                 fixed=bold_ref_ants,
#                 moving=mask_pre_ants,  # 使用预对齐后的二值图
#                 transformlist=reg['fwdtransforms'],
#                 interpolator='nearestNeighbor'
#             )
#             mask_data = resampled_mask_img.numpy() > 0
#
#             if 'warpedmovout' in reg and reg['warpedmovout'] is not None:
#                 self._cleanup_ants_image(reg['warpedmovout'])
#             self._cleanup_ants_image(resampled_mask_img)
#             self.logger.info("  ✅ MI 边缘锁定成功")
#         except Exception as e:
#             self.logger.warning(f"  ⚠️ MI 配准失败 ({e})，降级使用质心预对齐结果...")
#             mask_data = mask_pre_ants.numpy() > 0
#
#         self._cleanup_ants_image(bold_ref_ants)
#         self._cleanup_ants_image(mask_pre_ants)
#         self._cleanup_ants_image(mask_prob_ants)
#
#         # 清理临时文件
#         for p in [temp_ref_path, temp_mask_pre_path]:
#             if os.path.exists(p):
#                 try:
#                     os.remove(p)
#                 except:
#                     pass
#
#         # ==========================================
#         # 🛡️ 装甲 3：FOV 截断保护 (切除无效真空区域)
#         # ==========================================
#         self.logger.info("  ✂️ 启动 FOV 截断保护，切除 BOLD 视野外的无效 Mask...")
#         # 重新读取 BOLD 第一帧用于生成内容边界
#         bold_nii_reload = nib.load(bold_path)
#         bold_first = np.asarray(
#             bold_nii_reload.dataobj[:, :, :, 0] if len(bold_shape) == 4 else bold_nii_reload.dataobj).astype(np.float32)
#         self._close_nibabel_file(bold_nii_reload)
#
#         # 提取 BOLD 真实信号边界 (排除背景噪声)
#         non_zero_bold = bold_first[bold_first > 0]
#         if len(non_zero_bold) > 0:
#             bold_threshold = np.percentile(non_zero_bold, 10)
#             bold_content_mask = bold_first > bold_threshold
#         else:
#             bold_content_mask = bold_first > 0
#
#         # 取交集：确保最终 Mask 绝对不会超出 BOLD 实际有信号的区域
#         mask_data = mask_data & bold_content_mask
#
#         coverage = np.sum(mask_data) / mask_data.size
#         self.logger.info(f"  📊 最终 Mask 脑组织覆盖率: {coverage * 100:.2f}%")
#
#         if np.sum(mask_data) == 0:
#             self.logger.error("  ❌ 严重错误: 三重装甲对齐后 Mask 依然全为 0！")
#             raise ValueError("Mask 对齐后全为 0，请检查 BOLD 与 Mask 的模态差异")
#
#         # 3. 流式应用 Mask 到 4D BOLD
#         n_timepoints = bold_shape[3] if len(bold_shape) == 4 else 1
#         mm, temp_raw = self._create_memmap(output_path, bold_shape)
#         dataobj = bold_nii.dataobj
#
#         try:
#             for t in range(n_timepoints):
#                 vol = np.asarray(dataobj[:, :, :, t] if n_timepoints > 1 else dataobj).astype(np.float32)
#                 vol[~mask_data] = 0.0
#                 if n_timepoints > 1:
#                     mm[:, :, :, t] = vol
#                 else:
#                     mm[:] = vol
#                 del vol
#                 if t % 50 == 0: mm.flush(); gc.collect()
#             mm.flush()
#         finally:
#             del mm;
#             gc.collect();
#             self._close_nibabel_file(bold_nii)
#
#         self._save_from_memmap(temp_raw, output_path, bold_shape, bold_affine, bold_header)
#         self.logger.info("  ✅ 掩膜应用完成，三重装甲校验通过")
#         return output_path
#
#     def motion_correction_stream(self, bold_path: str, output_path: str, ref_idx: int = -1) -> str:
#         self.logger.info(f"[3/8] 头动矫正 (流式)")
#         bold_nii = nib.load(bold_path)
#         bold_shape = bold_nii.shape
#         bold_affine = bold_nii.affine.copy()
#         bold_header = bold_nii.header.copy()
#         n_timepoints = bold_shape[3]
#         dataobj = bold_nii.dataobj
#
#         if ref_idx < 0:
#             self.logger.info("  🔍 自动寻找最佳参考帧...")
#             max_mean, best_idx = -1, 0
#             for t in range(min(n_timepoints, 50)):
#                 vol = np.asarray(dataobj[:, :, :, t]).astype(np.float32)
#                 mean_val = np.mean(vol)
#                 if mean_val > max_mean: max_mean, best_idx = mean_val, t
#             ref_idx = best_idx
#             self.logger.info(f"  🎯 选定参考帧: {ref_idx}")
#
#         ref_data = np.asarray(dataobj[:, :, :, ref_idx]).astype(np.float32)
#         origin_3d = list(bold_header.get_best_affine()[:3, 3])
#         spacing_3d = list(bold_header.get_zooms()[:3])
#         direction_3d = self._get_direction_3x3_from_nibabel(bold_nii)
#
#         ref_img = ants.from_numpy(ref_data, origin=origin_3d, spacing=spacing_3d, direction=direction_3d)
#         del ref_data
#
#         mm, temp_raw = self._create_memmap(output_path, bold_shape)
#         try:
#             for t in range(n_timepoints):
#                 vol_data = np.asarray(dataobj[:, :, :, t]).astype(np.float32)
#                 if np.max(vol_data) == 0:
#                     if n_timepoints > 1: mm[:, :, :, t] = vol_data
#                     else: mm[:] = vol_data
#                     del vol_data; continue
#
#                 vol_img = ants.from_numpy(vol_data, origin=origin_3d, spacing=spacing_3d, direction=direction_3d)
#                 del vol_data
#
#                 if t == ref_idx: corrected_img = vol_img
#                 else:
#                     try:
#                         reg = ants.registration(fixed=ref_img, moving=vol_img, type_of_transform='Rigid', metric='MI', verbose=False)
#                         corrected_img = reg['warpedmovout']
#                         self._cleanup_ants_image(reg)
#                     except: corrected_img = vol_img
#
#                 if n_timepoints > 1: mm[:, :, :, t] = corrected_img.numpy()
#                 else: mm[:] = corrected_img.numpy()
#
#                 self._cleanup_ants_image(vol_img); self._cleanup_ants_image(corrected_img)
#                 if t % 20 == 0: mm.flush(); gc.collect()
#             mm.flush()
#         finally:
#             del mm; self._cleanup_ants_image(ref_img); self._close_nibabel_file(bold_nii); gc.collect()
#
#         self._save_from_memmap(temp_raw, output_path, bold_shape, bold_affine, bold_header)
#         return output_path
#
#     def slice_timing_correction_stream(self, bold_path: str, output_path: str, tr: float = None,
#                                        slice_order='ascending') -> str:
#         """步骤 4: 层间时间矫正 (STC, 自动提取真实 TR)"""
#         self.logger.info(f"[4/8] 层间时间矫正 (STC)")
#
#         bold_nii = nib.load(bold_path)
#         bold_shape = bold_nii.shape
#         bold_affine = bold_nii.affine.copy()
#         bold_header = bold_nii.header.copy()
#
#         # ✅ 核心升级：自动从 NIfTI 头文件提取真实 TR
#         if tr is None or tr <= 0:
#             zooms = bold_header.get_zooms()
#             if len(zooms) >= 4 and zooms[3] > 0:
#                 tr = float(zooms[3])
#                 # 兼容某些 DICOM 转换工具将 TR 存为毫秒的情况
#                 if tr > 10.0:
#                     tr = tr / 1000.0
#                 self.logger.info(f"  🔍 自动从 NIfTI 头文件读取 TR: {tr:.4f} 秒")
#             else:
#                 tr = 2.0
#                 self.logger.warning(f"  ⚠️ 无法从头文件读取 TR，使用安全默认值: {tr} 秒")
#         else:
#             self.logger.info(f"  ⚙️ 使用用户指定 TR: {tr:.4f} 秒")
#
#         n_slices, n_timepoints = bold_shape[2], bold_shape[3]
#         dataobj = bold_nii.dataobj
#
#         slice_times = np.arange(n_slices) * (tr / n_slices)
#         if slice_order == 'descending': slice_times = slice_times[::-1]
#         elif slice_order == 'interleaved':
#             slice_times[0::2] = np.arange(0, n_slices, 2) * (tr / n_slices)
#             slice_times[1::2] = np.arange(1, n_slices, 2) * (tr / n_slices)
#
#         target_times = np.arange(n_timepoints) * tr
#         mm, temp_raw = self._create_memmap(output_path, bold_shape)
#         try:
#             for z in range(n_slices):
#                 slice_data = np.asarray(dataobj[:, :, z, :]).astype(np.float32)
#                 xy_shape = slice_data.shape[:2]
#                 ts_data = slice_data.reshape(-1, n_timepoints)
#                 f = interp1d(target_times + slice_times[z], ts_data, axis=1, kind='cubic', fill_value='extrapolate')
#                 mm[:, :, z, :] = f(target_times).reshape(xy_shape[0], xy_shape[1], n_timepoints)
#                 del slice_data, ts_data
#                 if z % 10 == 0: mm.flush(); gc.collect()
#             mm.flush()
#         finally:
#             del mm; self._close_nibabel_file(bold_nii); gc.collect()
#         self._save_from_memmap(temp_raw, output_path, bold_shape, bold_affine, bold_header)
#         return output_path
#
#     def compute_mean_stream(self, bold_path: str, output_path: str) -> str:
#         self.logger.info(f"[5/8] BOLD 平均化")
#         bold_nii = nib.load(bold_path)
#         bold_affine = bold_nii.affine.copy()
#         bold_header = bold_nii.header.copy()
#         n_timepoints = bold_nii.shape[3]
#         dataobj = bold_nii.dataobj
#         mean_data = np.zeros(bold_nii.shape[:3], dtype=np.float64)
#         for t in range(n_timepoints):
#             mean_data += np.asarray(dataobj[:, :, :, t]).astype(np.float64)
#             if t % 50 == 0: gc.collect()
#         mean_data = (mean_data / n_timepoints).astype(np.float32)
#         self._close_nibabel_file(bold_nii)
#         mean_nii = nib.Nifti1Image(mean_data, bold_affine, header=bold_header)
#         mean_nii.header['scl_slope'] = 0.0; mean_nii.header['scl_inter'] = 0.0
#         nib.save(mean_nii, output_path)
#         return output_path
#
#     def bias_field_correction_stream(self, bold_path: str, mean_bold_path: str, output_path: str) -> str:
#         self.logger.info(f"[6/8] 偏磁场矫正 (N4)")
#         mean_img = ants.image_read(mean_bold_path)
#         n4_mean_img = ants.n4_bias_field_correction(mean_img, shrink_factor=2)
#         bias_field = mean_img.numpy() / (n4_mean_img.numpy() + 1e-6)
#         self._cleanup_ants_image(mean_img); self._cleanup_ants_image(n4_mean_img)
#
#         bold_nii = nib.load(bold_path)
#         bold_shape = bold_nii.shape
#         bold_affine = bold_nii.affine.copy()
#         bold_header = bold_nii.header.copy()
#         n_timepoints = bold_shape[3]
#         dataobj = bold_nii.dataobj
#         mm, temp_raw = self._create_memmap(output_path, bold_shape)
#         try:
#             for t in range(n_timepoints):
#                 vol = np.asarray(dataobj[:, :, :, t]).astype(np.float32)
#                 mm[:, :, :, t] = vol / (bias_field + 1e-6)
#                 del vol
#                 if t % 50 == 0: mm.flush(); gc.collect()
#             mm.flush()
#         finally:
#             del mm; self._close_nibabel_file(bold_nii); gc.collect()
#         self._save_from_memmap(temp_raw, output_path, bold_shape, bold_affine, bold_header)
#         return output_path
#
#     def register_bold_to_t1w(self, mean_bold_path: str, t1w_path: str, output_prefix: str) -> List[str]:
#         self.logger.info(f"[7/8] BOLD -> T1w 配准")
#         mean_img = ants.image_read(mean_bold_path)
#         t1w_img = ants.image_read(t1w_path)
#         reg = ants.registration(fixed=t1w_img, moving=mean_img, type_of_transform='Affine', verbose=False)
#         transform_paths = []
#         for tf in reg['fwdtransforms']:
#             if tf and Path(tf).exists():
#                 target_path = f"{output_prefix}_{Path(tf).name}"
#                 shutil.copy(tf, target_path)
#                 transform_paths.append(target_path)
#         self._cleanup_ants_image(mean_img); self._cleanup_ants_image(t1w_img); self._cleanup_ants_image(reg.get('warpedmovout'))
#         return transform_paths
#
#     # def apply_transforms_to_template_stream(self, bold_path: str, template_path: str,
#     #                                         transformlist: List[str], output_path: str) -> str:
#     #     """步骤 8: 映射至模板空间 (流式 & 防 ITK 内存泄漏优化)"""
#     #     self.logger.info(f"[8/8] 映射至模板空间 (流式 & 内存防泄漏优化)")
#     #
#     #     # 1. 校验变换文件是否存在 (修复 TypeError 的前提)
#     #     for tf in transformlist:
#     #         if not os.path.exists(tf):
#     #             raise FileNotFoundError(f"❌ 变换文件不存在: {tf}")
#     #
#     #     template_img = ants.image_read(template_path)
#     #
#     #     # ✅ 模板体积校验，防止异常 Header 导致 OOM
#     #     if np.prod(template_img.shape) > 800_000_000:
#     #         self.logger.error("  ❌ 模板图像体积过大 (>8亿体素)，可能存在 Header 错误！")
#     #         raise ValueError("模板图像体积过大，请检查模板文件")
#     #
#     #     bold_nii = nib.load(bold_path)
#     #     n_timepoints = bold_nii.shape[3]
#     #     dataobj = bold_nii.dataobj
#     #     out_shape = template_img.shape + (n_timepoints,)
#     #     mm, temp_raw = self._create_memmap(output_path, out_shape)
#     #
#     #     origin_3d = list(bold_nii.header.get_best_affine()[:3, 3])
#     #     spacing_3d = list(bold_nii.header.get_zooms()[:3])
#     #     direction_3d = self._get_direction_3x3_from_nibabel(bold_nii)
#     #
#     #     # ✅ 引入 psutil 进行内存监控
#     #     try:
#     #         import psutil
#     #         process = psutil.Process()
#     #         has_psutil = True
#     #     except ImportError:
#     #         has_psutil = False
#     #
#     #     try:
#     #         for t in range(n_timepoints):
#     #             vol_data = np.asarray(dataobj[:, :, :, t]).astype(np.float32)
#     #             vol_img = ants.from_numpy(vol_data, origin=origin_3d, spacing=spacing_3d, direction=direction_3d)
#     #             del vol_data
#     #
#     #             # ✅ 修复 TypeError：必须使用字符串路径列表！
#     #             warped_img = ants.apply_transforms(
#     #                 fixed=template_img, moving=vol_img,
#     #                 transformlist=transformlist, interpolator='linear', verbose=False
#     #             )
#     #
#     #             mm[:, :, :, t] = warped_img.numpy()
#     #
#     #             # ✅ 彻底清理 ANTs 对象
#     #             self._cleanup_ants_image(vol_img)
#     #             self._cleanup_ants_image(warped_img)
#     #
#     #             # ✅ 核心防泄漏机制：每 10 帧强制刷新并深度清理内存
#     #             if t % 10 == 0:
#     #                 mm.flush()
#     #                 gc.collect()
#     #
#     #                 if has_psutil:
#     #                     mem_gb = process.memory_info().rss / 1024 / 1024 / 1024
#     #                     self.logger.info(f"  📊 进度 {t + 1}/{n_timepoints}, 内存占用: {mem_gb:.2f} GB")
#     #
#     #                     # 🚨 熔断机制：如果内存超过 16GB，说明 ITK 发生严重泄漏，立即警告
#     #                     if mem_gb > 16.0:
#     #                         self.logger.warning(f"  ⚠️ 警告: 内存占用过高 ({mem_gb:.2f} GB)，ITK 可能存在内存泄漏！")
#     #
#     #         mm.flush()
#     #     finally:
#     #         del mm
#     #         self._cleanup_ants_image(template_img)
#     #         self._close_nibabel_file(bold_nii)
#     #         gc.collect()
#     #
#     #     header = nib.Nifti1Header()
#     #     header.set_data_dtype(np.float32)
#     #     header['pixdim'][1:4] = template_img.spacing
#     #     header['scl_slope'] = 0.0;
#     #     header['scl_inter'] = 0.0
#     #     self._save_from_memmap(temp_raw, output_path, out_shape, template_img.direction, header)
#     #     self.logger.info("  ✅ 映射至模板空间完成")
#     #     return output_path
#
#     def apply_transforms_to_template_native_4d(self, bold_path: str, template_path: str,
#                                                transformlist: List[str], output_path: str) -> str:
#         """步骤 8: 映射至模板空间 (ANTs 原生 4D 引擎驱动，彻底消灭 I/O 饱和)"""
#         self.logger.info(f"[8/8] 映射至模板空间 (ANTs 原生 4D 模式)")
#
#         # 1. 校验文件
#         for tf in transformlist:
#             if not os.path.exists(tf):
#                 raise FileNotFoundError(f"❌ 变换文件不存在: {tf}")
#
#         # 2. 读取 3D 模板 (Fixed)
#         template_img = ants.image_read(template_path)
#
#         # 3. ✅ 核心：直接读取完整的 4D BOLD (Moving)
#         # 注意：为了发挥最大性能，建议 bold_path 是未压缩的 .nii 格式
#         bold_4d_img = ants.image_read(bold_path)
#
#         self.logger.info(f"  🚀 启动 C++ 原生 4D 映射引擎 (imagetype=3: Time Series)...")
#         self.logger.info(f"  📦 4D BOLD 形状: {bold_4d_img.shape}, 帧数: {bold_4d_img.shape[3]}")
#
#         try:
#             # ✅ 核心调用：传入完整的 4D 图像，并显式指定 imagetype=3 (Time Series)
#             # 此时 Warp 场在 C++ 层仅加载 1 次，ITK 内部多线程处理所有时间帧！
#             warped_4d_img = ants.apply_transforms(
#                 fixed=template_img,
#                 moving=bold_4d_img,
#                 transformlist=transformlist,
#                 interpolator='linear',
#                 imagetype=3,# <--- 关键参数：告诉 ITK 这是 4D 时间序列
#                 verbose=False
#             )
#
#             self.logger.info("  ✅ C++ 引擎映射完成，正在写入硬盘...")
#
#             # 4. 保存结果
#             ants.image_write(warped_4d_img, output_path)
#
#         finally:
#             # 5. 集中清理 C++ 内存池
#             self._cleanup_ants_image(template_img)
#             self._cleanup_ants_image(bold_4d_img)
#             self._cleanup_ants_image(warped_4d_img)
#             gc.collect()
#
#         self.logger.info("  ✅ 映射至模板空间完成 (原生 4D)")
#         return output_path
#
#     # ==========================================
#     # 主控 Pipeline (保持不变)
#     # ==========================================
#     def process_bold_pipeline(self, bold_path, t1w_path, mask_path, template_path,
#                               t1_to_template_transforms, output_dir, tr=2.0, slice_order='ascending',
#                               progress_callback=None):
#
#         output_dir = Path(output_dir)
#         output_dir.mkdir(parents=True, exist_ok=True)
#         self.logger.info("="*40 + "\n启动兔脑 fMRI BOLD 严格流式处理流水线\n" + "="*40)
#         results = {"success": True, "outputs": {}, "steps_completed": []}
#         temp_files = []
#
#         try:
#             def cb(pct, msg):
#                 if progress_callback: progress_callback(pct, msg)
#
#             cb(5, "步骤 1/8: 统一方向编码...")
#             p_bold_reorient = str(output_dir / "01_bold_reoriented.nii.gz")
#             self.standardize_orientation_stream(bold_path, t1w_path, p_bold_reorient)
#             temp_files.append(p_bold_reorient); results["steps_completed"].append("orientation")
#
#
#             cb(15, "步骤 2/8: 掩膜配对...")
#             p_bold_masked = str(output_dir / "02_bold_masked.nii.gz")
#             self.apply_mask_stream(p_bold_reorient, mask_path, p_bold_masked)
#             temp_files.append(p_bold_masked); results["steps_completed"].append("masking")
#
#             cb(25, "步骤 3/8: 头动矫正...")
#             p_bold_mc = str(output_dir / "03_bold_mc.nii.gz")
#             self.motion_correction_stream(p_bold_masked, p_bold_mc)
#             temp_files.append(p_bold_mc); results["steps_completed"].append("motion_correction")
#
#             cb(40, "步骤 4/8: 层间时间矫正...")
#             p_bold_stc = str(output_dir / "04_bold_stc.nii.gz")
#             # ✅ 如果 GUI 没传 tr，就传 None 让底层自动读取
#             actual_tr = tr if tr and tr > 0 else None
#             self.slice_timing_correction_stream(p_bold_mc, p_bold_stc, actual_tr, slice_order)
#
#             cb(50, "步骤 5/8: 计算平均图...")
#             p_bold_mean = str(output_dir / "05_bold_mean.nii.gz")
#             self.compute_mean_stream(p_bold_stc, p_bold_mean)
#             results["outputs"]["mean_bold"] = p_bold_mean; results["steps_completed"].append("mean")
#
#             cb(60, "步骤 6/8: 偏磁场矫正 (N4)...")
#             p_bold_n4 = str(output_dir / "06_bold_n4.nii.gz")
#             self.bias_field_correction_stream(p_bold_stc, p_bold_mean, p_bold_n4)
#             temp_files.append(p_bold_n4); results["steps_completed"].append("n4")
#
#             cb(75, "步骤 7/8: BOLD 到 T1w 配准...")
#             transform_prefix = str(output_dir / "07_bold_to_t1w")
#             bold2t1w_transforms = self.register_bold_to_t1w(p_bold_mean, t1w_path, transform_prefix)
#             results["outputs"]["bold2t1w_transforms"] = bold2t1w_transforms; results["steps_completed"].append("registration")
#
#             cb(85, "步骤 8/8: 映射至模板空间...")
#             p_bold_template = str(output_dir / "08_bold_in_template_space.nii.gz")
#             full_transformlist = t1_to_template_transforms + bold2t1w_transforms
#             # self.apply_transforms_to_template_stream(p_bold_n4, template_path, full_transformlist, p_bold_template)#原函数调用
#             self.apply_transforms_to_template_native_4d(p_bold_n4, template_path, full_transformlist, p_bold_template)
#             results["outputs"]["bold_in_template"] = p_bold_template; results["steps_completed"].append("template_mapping")
#
#             cb(100, "处理完成"); self.logger.info("✅ 流水线执行成功")
#         except Exception as e:
#             results["success"] = False; results["error"] = str(e)
#             self.logger.error(f"❌ 流水线中断: {e}", exc_info=True)
#             if progress_callback: progress_callback(100, f"失败: {e}")
#         finally:
#             self.logger.info("清理中间临时文件...")
#             for tf in temp_files:
#                 if os.path.exists(tf):
#                     try: os.remove(tf)
#                     except: pass
#             gc.collect()
#         return results
#
# FunctionalProcessor = RabbitFunctionalProcessor