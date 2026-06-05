import logging
import gc
import os

import shutil
import time
import hashlib
import tempfile
import numpy as np
import nibabel as nib
from scipy.ndimage import gaussian_filter
from nibabel import orientations
from pathlib import Path
from typing import List, Optional, Dict, Callable, Tuple, Union
from scipy.interpolate import interp1d

try:
    import ants
except ImportError:
    ants = None
    logging.warning("ANTsPy损坏，核心处理功能将不可用")

class FunctionalProcessorV2:
    def __init__(self):
        self.logger = logging.getLogger("ERP.Processor")
        self._check_ants()

    def _check_ants(self):
        """检查 ANTsPy 是否可用"""
        if ants is None:
            raise ImportError(
                "ANTsPy 未安装！\n"
                "请使用 conda 安装：conda install -c conda-forge antspyx"
            )

    def _standardize_orientation_stream(self, bold_path: str, t1w_path: str, output_path: str,
                                       flip_x: bool = False, flip_y: bool = False, flip_z: bool = False,
                                        orientmode: bool = False) -> str:
        """
        空间方向编码统一
        Args:

        Returns:
        """
        if orientmode:
            self.logger.info(f"[1/8] 统一方向编码 (流式): {bold_path} -> T1w 标准")
            self.logger.info(f"  应用翻转参数: flip_x={flip_x}, flip_y={flip_y}, flip_z={flip_z}")

            bold_nii = nib.load(bold_path)
            bold_shape = bold_nii.shape
            bold_header = bold_nii.header.copy()
            bold_spacing = np.array(bold_header.get_zooms()[:3])

            # 1. 获取 T1w 的完美方向矩阵 (彻底抛弃 BOLD 损坏的 Affine)
            t1w_nii = nib.load(t1w_path)
            t1w_affine = t1w_nii.affine.copy()
            self._close_nibabel_file(t1w_nii)

            # 提取 T1w 的纯方向矩阵 (Direction, 归一化，列向量模长为 1)
            t1w_dir = t1w_affine[:3, :3] / np.sqrt(np.sum(t1w_affine[:3, :3] ** 2, axis=0))

            # 2. 构建全新的 3x3 矩阵 (T1w 的方向 * BOLD 的 Spacing)
            original_3x3 = t1w_dir * bold_spacing
            new_3x3 = original_3x3.copy()

            # 3. 计算新的 Origin (物理原点)
            t1w_origin = t1w_affine[:3, 3].copy()
            new_origin = t1w_origin.copy()

            spatial_shape = bold_shape[:3]
            shift_voxels = np.zeros(3)
            if flip_x: shift_voxels[0] = spatial_shape[0] - 1
            if flip_y: shift_voxels[1] = spatial_shape[1] - 1
            if flip_z: shift_voxels[2] = spatial_shape[2] - 1

            # ✅ 核心数学修复：必须使用翻转前的方向矩阵 (original_3x3) 来计算 Origin 平移！
            new_origin += original_3x3 @ shift_voxels

            # ✅ 然后再翻转 Direction 列向量
            if flip_x: new_3x3[:, 0] = -new_3x3[:, 0]
            if flip_y: new_3x3[:, 1] = -new_3x3[:, 1]
            if flip_z: new_3x3[:, 2] = -new_3x3[:, 2]

            # 🚨 补全缺失的代码：组装最终的 4x4 Affine 矩阵 (千万别漏了这一步！)
            new_affine = np.eye(4)
            new_affine[:3, :3] = new_3x3
            new_affine[:3, 3] = new_origin

            # 4. 流式处理：逐帧 Flip (无 Transpose)
            n_timepoints = bold_shape[3] if len(bold_shape) == 4 else 1
            out_shape = spatial_shape + (n_timepoints,) if n_timepoints > 1 else spatial_shape

            mm, temp_raw = self._create_memmap(output_path, out_shape)
            dataobj = bold_nii.dataobj

            try:
                for t in range(n_timepoints):
                    vol = np.asarray(dataobj[:, :, :, t] if n_timepoints > 1 else dataobj).astype(np.float32)

                    # ✅ 仅执行 Flip，不执行 Transpose (因为内存排列已经是完美的 XYZ)
                    if flip_x: vol = np.flip(vol, axis=0)
                    if flip_y: vol = np.flip(vol, axis=1)
                    if flip_z: vol = np.flip(vol, axis=2)

                    vol = np.ascontiguousarray(vol)

                    if n_timepoints > 1:
                        mm[:, :, :, t] = vol
                    else:
                        mm[:] = vol
                    del vol
                    if t % 50 == 0: mm.flush(); gc.collect()
                mm.flush()
            finally:
                del mm;
                gc.collect();
                self._close_nibabel_file(bold_nii)

            # 5. 重建干净的 Header 并保存
            new_header = nib.Nifti1Header()
            new_header.set_data_dtype(np.float32)
            if n_timepoints > 1:
                new_header['dim'][0] = 4
                new_header['dim'][4] = n_timepoints
                if len(bold_header.get_zooms()) >= 4:
                    new_header['pixdim'][4] = bold_header.get_zooms()[3]
            else:
                new_header['dim'][0] = 3
            new_header['dim'][1:4] = spatial_shape
            new_header['pixdim'][1:4] = bold_spacing

            self._save_from_memmap(temp_raw, output_path, out_shape, new_affine, new_header)
            self.logger.info(f"  ✅ 方向统一完成，已严格克隆 T1w 物理空间")
            return output_path

        else:
            #TODO: rebuild 'reorient'
            pass






    def _get_mask_from_BOLD(self, bold_path: str, output_path: str) -> np.ndarray:
        """
        获取 BOLD 文件的掩码
        """
        try:
            prim_bold = ants.read_image(bold_path)
            motion_corrected_bold = ants.motion_correct(prim_bold)
            bold_to_np = motion_corrected_bold.numpy()
            ave_bold = np.mean(bold_to_np[:, :, :, 0:4], axis=3)
            prim_mask = ants.get_mask(ave_bold)

            ants.image_write(prim_mask,f"{output_path}prim_bold_mask.nii.gz")
            ants.image_write(ave_bold,f"{output_path}average_bold.nii.gz")
            ants.image_write(motion_corrected_bold,f"{output_path}motion_corrected_bold.nii.gz")

        except:
            self.logger.error(f"  无法从 {bold_path} 获取掩码")
            return None


    def _apply_mask_to_BOLD(self, bold_path: str, mask_path: str, output_path: str) -> str:
        """
        将掩码应用到 BOLD 文件
        """
        try:
            obtained_brain = ants.apply_mask(ants.image_read(bold_path), ants.image_read(mask_path))
            ants.image_write(obtained_brain, f"{output_path}applied_mask.nii.gz")

        except:
            self.logger.error(f"  无法将掩码应用到 {bold_path}")
            return None

    def 






