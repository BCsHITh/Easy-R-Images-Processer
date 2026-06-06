import logging
import gc
import os

import shutil
import time
import hashlib
import tempfile
import numpy as np
import antspymm
import nibabel as nib
from ants import registration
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

    def _standardize_orientation(self, bold_path: str, space_path: str ,output_path: str) -> str:
        """
        空间方向编码统一
        Args:   prim_bold: 原始 bold 文件
                space: 用于参考的标准模板

        Returns:standardize_orientation: 方向矫正
                motion_corrected_bold: 头动矫正
                mean_bold:取时间轴 [0:5] 平均
        """
        prim_bold = ants.image_read(bold_path)
        space = ants.image_read(space_path)
        prim_bold.set_origin(space.origin)
        prim_bold.set_direction(space.direction)
        _prim_bold = ants.image_write(prim_bold, f"{output_path}reorient_bold.nii.gz")#file_1: reorient_bold.nii.gz

        motion_corrected_bold = ants.motion_correct(prim_bold)
        _motion_corrected_bold = ants.image_write(motion_corrected_bold, f"{output_path}motion_corrected_bold.nii.gz")#file_2: motion_corrected_bold.nii.gz

        motion_corrected_bold_np = motion_corrected_bold.numpy().copy()
        mean_bold_np = np.mean(motion_corrected_bold_np[:,:,:,0:5], axis=3)
        mean_bold = ants.from_numpy(mean_bold_np)
        _mean_bold = ants.image_write(mean_bold, f"{output_path}mean_bold.nii.gz")#file_3: mean_bold.nii.gz

        global _mean_bold_path
        _mean_bold_path = os.path.join(output_path, "mean_bold.nii.gz")#using global variable to deliver the file path
        _motion_corrected_bold_path = os.path.join(output_path, "motion_corrected_bold.nii.gz")
        return _motion_corrected_bold_path


    def _get_mask_from_BOLD(self, t1w_path: str,output_path: str, mean_bold_path=_mean_bold_path) :
        """
        获取 BOLD 文件的掩码
        """
        try:
            mean_bold = ants.image_read(mean_bold_path)
            prim_mask = ants.get_mask(mean_bold)
            _prim_mask = ants.image_write(prim_mask ,f"{output_path}prim_bold_mask.nii.gz")#file_4: prim_bold_mask.nii.gz
            return _prim_mask
        except:
            self.logger.error(f"  无法从 {mean_bold_path} 获取掩码，尝试从 {t1w_path} 生成")
            prim_mask = ants.get_mask(ants.image_read(t1w_path))
            _prim_mask = ants.image_write(prim_mask ,f"{output_path}prim_bold_mask.nii.gz")#file_4: prim_bold_mask.nii.gz

            _prim_mask_path = os.path.join(output_path, "prim_bold_mask.nii.gz")
            return _prim_mask_path


    def _create_accurate_mask(self, prim_mask_path: str, space_path: str, atlas_path: str, output_path: str):
        """
        创建一个更准确、更精确的掩码
        """

        atlas = ants.image_read(atlas_path)
        atlas_mask = atlas.numpy().copy()
        atlas_mask[atlas_mask > 0] = 1
        try:
            try:
                self.logger.info(f"  正在创建精确掩膜")
                # t1 = ants.image_read(t1w_path)
                # t1_mask = ants.get_mask(t1)
                # ac_mask = mask * t1_mask
                space = ants.image_read(space_path)
                ac_template = atlas_mask * space
                # _ac_template = ants.image_write(ac_template, f"{output_path}accurate_mask.nii.gz")

            except FileNotFoundError:
                self.logger.error(f"  无法从 {space_path} 获取掩码，尝试使用bold掩膜")
                prim_mask = ants.image_read(prim_mask_path)
                ac_template = atlas_mask * prim_mask
            _ac_template = ants.image_write(ac_template, f"{output_path}accurate_mask.nii.gz")#file_6: accurate_mask.nii.gz
            _ac_template_path = os.path.join(output_path, "accurate_mask.nii.gz")
            return _ac_template_path
        except:
            self.logger.error(f"  无法创建精确掩膜")
            return None

    # def TR_correction(self, motion_corrected_bold_path: str,prim_mask_path: str ,output_path: str) -> str:
    #     """
    #     TR 矫正
    #     """
    #     try:
    #         motion_corrected_bold = ants.image_read(motion_corrected_bold_path)
    #         TR_corrected = antspymm.time.slice_timing_correction(motion_corrected_bold, TR = 4)
    #         _TR_corrected = ants.image_write(TR_corrected, f"{output_path}TR_corrected.nii.gz")#file_7: TR_corrected.nii.gz
    #         _TR_corrected_path = os.path.join(output_path, "TR_corrected.nii.gz")
    #         return _TR_corrected_path
    #     except:
    #         self.logger.error(f"  无法对 {motion_corrected_bold_path} 进行 TR 矫正")
    #         return None

    def EPI_correction(self, _motion_corrected_bold_path: str, prim_mask_path: str, output_path: str) -> str:
        """
        EPI 矫正
        """
        try:
            TR_corrected = ants.image_read(_motion_corrected_bold_path)
            prim_mask = ants.image_read(prim_mask_path)
            EPI_corrected = ants.n4_bias_field_correction(TR_corrected, prim_mask)
            _EPI_corrected = ants.image_write(EPI_corrected, f"{output_path}EPI_corrected.nii.gz")#file_8: EPI_corrected.nii.gz
            _EPI_corrected_path = os.path.join(output_path, "EPI_corrected.nii.gz")
            return _EPI_corrected_path
        except:
            self.logger.error(f"  无法对 {_motion_corrected_bold_path} 进行 EPI 矫正")
            return None

    def _apply_mask_to_BOLD(self, _EPI_corrected_path: str, prim_mask_path: str,_ac_template_path: str , output_path: str) :
        """
        将掩码应用到 BOLD 文件
        """
        try:
            brain = ants.apply_mask(ants.image_read(_EPI_corrected_path), ants.image_read(prim_mask_path))
            _brain = ants.image_write(brain, f"{output_path}applied_mask_bold.nii.gz")#file_5: applied_mask_bold.nii.gz
            # _brain_path = os.path.join(output_path, "applied_mask_bold.nii.gz")
            # return _brain_path
            _brain_path = os.path.join(output_path, "applied_mask_bold.nii.gz")
            return _brain_path
        except:
            self.logger.error(f"  无法将掩码应用到 {_EPI_corrected_path}")
            return None


    def apply_bold_to_t1w(self, brain_path: str ,space_path: str, output_path: str, _ac_template_path: str) -> str:
        """
        将 BOLD 文件应用到 T1w 文件
        """
        try:
            self.logger.info(f"  正在应用 {brain_path} ")
            brain = ants.image_read(brain_path)
            space = ants.apply_mask(ants.image_read(space_path),ants.image_read(_ac_template_path))

            bold_registration = ants.registration(fixed=space,
                                                  moving=brain,
                                                  type_of_transform='SyNBold',
                                                  syn_metric="CC",
                                                  reg_iterations=(40,20,0),
                                                  total_sigma=0.5)
            ants.image_write(bold_registration['warpedmovout'], f"{output_path}bold_warpedmovout.nii.gz")
            apply_warp = ants.apply_transforms(fixed=space,
                                               moving=brain,
                                               transformlist=bold_registration['fwdtransforms'],
                                               interpolator='lanczosWindowedSinc',
                                               imagetype=3)
            ants.image_write(apply_warp, f"{output_path}apply_warp.nii.gz")

            return apply_warp

        except:
            self.logger.error(f"  无法将 {brain_path} 应用")
            return None

    # def apply_bold_to_space(self, ac_mask_path: str, bold_path: str ,space_path: str ,t1w_affine_path: str ,t1w_mat_path: str ,output_path: str) -> str:
    #     """
    #     将 BOLD 文件应用到 标准模板 文件
    #     """
    #     try:
    #
    #     except:
    #         return None







