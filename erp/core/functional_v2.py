import logging
import gc
import os

import shutil
import time
import hashlib
import tempfile
import numpy as np
from pathlib import Path
from typing import List, Optional, Dict, Callable, Tuple, Union
#from scipy.interpolate import interp1d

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

    def _file_and_dir_check(self, file_path: str, target_filename: Optional[str] = None) -> bool:
        """
        文件与目录完整性检查

        Args:
            file_path: 文件或目录的完整路径
            target_filename: 目标文件名（可选），如果提供则检查该文件是否存在于路径中

        Returns:
            bool: 检查通过返回 True，否则返回 False
        """
        try:
            # 1. 路径存在性检查
            if not file_path or not isinstance(file_path, str):
                self.logger.error("❌ 文件路径为空或无效")
                return False

            path = Path(file_path)

            # 2. 判断是文件还是目录
            if path.is_file():
                # 文件检查分支
                # 3. 文件可读性检查
                if not os.access(file_path, os.R_OK):
                    self.logger.error(f"❌ 文件不可读：{file_path}")
                    return False

                # 4. 文件类型检查（NIfTI 格式）
                valid_extensions = ['.nii', '.nii.gz']
                file_ext = ''.join(path.suffixes).lower()
                if file_ext not in valid_extensions:
                    self.logger.warning(f"⚠️ 文件格式可能不支持：{file_ext}（期望：{valid_extensions}）")

                # 5. 文件名检查（如果提供了目标文件名）
                if target_filename and path.name != target_filename:
                    self.logger.warning(f"⚠️ 文件名不匹配：期望 '{target_filename}'，实际 '{path.name}'")

                # 6. 文件大小检查（避免空文件）
                if path.stat().st_size == 0:
                    self.logger.error(f"❌ 文件大小为 0：{file_path}")
                    return False

                self.logger.info(f"✅ 文件检查通过：{path.name}")
                return True

            elif path.is_dir():
                # 目录检查分支
                # 3. 目录可读性检查
                if not os.access(file_path, os.R_OK):
                    self.logger.error(f"❌ 目录不可访问：{file_path}")
                    return False

                # 4. 如果提供了目标文件名，检查该文件是否在目录中
                if target_filename:
                    target_file = path / target_filename
                    if not target_file.exists():
                        self.logger.error(f"❌ 目标文件不存在于目录中：{target_filename}")
                        return False

                    # 检查目标文件是否可读
                    if not os.access(str(target_file), os.R_OK):
                        self.logger.error(f"❌ 目标文件不可读：{target_file}")
                        return False

                    # 检查目标文件大小
                    if target_file.stat().st_size == 0:
                        self.logger.error(f"❌ 目标文件大小为 0：{target_file}")
                        return False

                    self.logger.info(f"✅ 目录中的文件检查通过：{target_filename}")
                else:
                    self.logger.info(f"✅ 目录检查通过：{path}")

                return True
            else:
                # 路径不存在
                self.logger.error(f"❌ 路径不存在：{file_path}")
                return False

        except PermissionError as e:
            self.logger.error(f"❌ 权限错误：{e}")
            return False
        except FileNotFoundError as e:
            self.logger.error(f"❌ 文件未找到：{e}")
            return False
        except Exception as e:
            self.logger.error(f"❌ 文件检查过程中发生未知错误：{e}", exc_info=True)
            return False



    def _standardize_orientation(self, bold_path: str, space_path: str ,output_path: str) -> str:
        """
        空间方向编码统一
        Args:   prim_bold: 原始 bold 文件
                space: 用于参考的标准模板

        Returns:motion_corrected_bold: 头动矫正（4D）
                mean_bold: 取时间轴 [0:5] 平均（3D）
                reorient_mean_bold: 重定向后的平均图像（3D）

        """

        prim_bold = ants.image_read(bold_path)
        motion_corrected_bold = ants.motion_correction(prim_bold)
        _motion_corrected_bold_path = os.path.join(output_path, "motion_corrected_bold.nii.gz")
        motion_corrected_bold['motion_corrected'].to_file(_motion_corrected_bold_path)

        # motion_corrected_bold_to_np = motion_corrected_bold['motion_corrected'].numpy().copy()
        # #motion_corrected_bold_np = motion_corrected_bold_to_np.numpy().copy()
        # mean_bold_np = np.mean(motion_corrected_bold_to_np[:, :, :, 0:5], axis=3)
        # mean_bold = ants.from_numpy(mean_bold_np)
        # _mean_bold_path = os.path.join(output_path,
        #                                "mean_bold.nii.gz")
        # _mean_bold = ants.image_write(mean_bold, f"{output_path}mean_bold.nii.gz")  # file_2: mean_bold.nii.gz
        #
        #
        # _motion_corrected_bold_path = os.path.join(output_path, "motion_corrected_bold.nii.gz")
        #
        # prim_bold = ants.image_read(_mean_bold_path)
        # space = ants.image_read(space_path)
        # prim_bold.set_origin(space.origin)
        # prim_bold.set_spacing(prim_bold.spacing)
        # prim_bold.set_direction(space.direction)
        # _reorient_mean_bold = ants.image_write(prim_bold, f"{output_path}reorient_mean_bold.nii.gz")#file_3: reorient_mean_bold.nii.gz
        # _reorient_mean_bold_path = os.path.join(output_path, "reorient_mean_bold.nii.gz")

        motion_corrected_bold_to_np = motion_corrected_bold['motion_corrected'].numpy().copy()
        mean_bold_np = np.mean(motion_corrected_bold_to_np[:, :, :, 0:5], axis=3)
        mean_bold = ants.from_numpy(mean_bold_np)

        _mean_bold_path = os.path.join(output_path, "mean_bold.nii.gz")
        ants.image_write(mean_bold, _mean_bold_path)



        prim_bold = ants.image_read(_mean_bold_path)
        space = ants.image_read(space_path)
        prim_bold.set_origin(space.origin)
        prim_bold.set_spacing(prim_bold.spacing)
        prim_bold.set_direction(space.direction)

        _reorient_mean_bold_path = os.path.join(output_path, "reorient_mean_bold.nii.gz")
        ants.image_write(prim_bold, _reorient_mean_bold_path)

        return _reorient_mean_bold_path


    def _get_mask_from_BOLD(self, t1w_path: str,output_path: str, _reorient_mean_bold_path:str = None) :
        """
        获取 BOLD 文件的掩码
        :argument:  t1w: T1w结构像（平均化）
                    reorient_mean_bold: 重定向后的平均图像
        :returns:   prim_bold_mask: 从指定bold图像提取的掩膜

        """
        try:
            mean_bold = ants.image_read(_reorient_mean_bold_path)
            prim_mask = ants.get_mask(mean_bold)
            _prim_mask_path = os.path.join(output_path, "prim_bold_mask.nii.gz")
            _prim_mask = ants.image_write(prim_mask ,_prim_mask_path)#file_4: prim_bold_mask.nii.gz
            return _prim_mask_path

        except Exception as e:
            self.logger.error(f"  无法从 {_reorient_mean_bold_path} 获取掩码，尝试从 {t1w_path} 生成。{e}")
            prim_mask = ants.get_mask(ants.image_read(t1w_path))
            _prim_mask = ants.image_write(prim_mask ,f"{output_path}/prim_bold_mask.nii.gz")#file_4: prim_bold_mask.nii.gz

            _prim_mask_path = os.path.join(output_path, "prim_bold_mask.nii.gz")
            return _prim_mask_path



    def _create_accurate_mask(self,t1w_path: str ,prim_mask_path: str, space_path: str, atlas_path: str, output_path: str):
        """
        创建一个更准确、更精确的掩码
        :argument:  t1w: T1w结构像（平均化）
                    space: 标准模板图像
                    atlas: 标准图谱
                    (prim_mask: 从指定bold图像提取的掩膜)
        :returns:
                    accurate_mask: 基于标准模板提取的精确模板，用于T1结构像脑组织提取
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
                space_np = space.numpy().copy()
                ac_template_np = atlas_mask * space_np
                ac_template = ants.from_numpy(ac_template_np)
                # _ac_template = ants.image_write(ac_template, f"{output_path}accurate_mask.nii.gz")

            except FileNotFoundError:
                self.logger.error(f"  无法从 {space_path} 获取掩码，尝试使用bold掩膜")
                prim_mask = ants.image_read(prim_mask_path)
                prim_mask_np = prim_mask.numpy().copy()
                ac_template_np = atlas_mask * prim_mask_np
                ac_template = ants.from_numpy(ac_template_np)

            space = ants.image_read(space_path)
            ac_template.set_origin(space.origin)
            ac_template.set_spacing(space.spacing)
            ac_template.set_direction(space.direction)
            _ac_template_path = os.path.join(output_path, "accurate_mask.nii.gz")
            _ac_template = ants.image_write(ac_template, _ac_template_path)#file_6: accurate_mask.nii.gz
            return _ac_template_path
        except Exception as e:
            self.logger.error(f"  无法创建精确掩膜。{e}")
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

    # def EPI_correction(self, _reorient_mean_bold_path: str, prim_mask_path: str, output_path: str) -> str:
    #     """
    #     EPI 矫正
    #     """
    #     try:
    #         reorient_mean_bold = ants.image_read(_reorient_mean_bold_path)
    #         prim_mask = ants.image_read(prim_mask_path)
    #         EPI_corrected = ants.n4_bias_field_correction(image = reorient_mean_bold, mask = prim_mask)
    #         _EPI_corrected = ants.image_write(EPI_corrected, f"{output_path}EPI_corrected.nii.gz")#file_8: EPI_corrected.nii.gz
    #         _EPI_corrected_path = os.path.join(output_path, "EPI_corrected.nii.gz")
    #         return _EPI_corrected_path
    #     except Exception as e:
    #         self.logger.error(f"  无法对 {_reorient_mean_bold_path} 进行 N4 矫正，自动跳过。{e}")
    #         return _reorient_mean_bold_path
    #
    def _apply_mask_to_BOLD(self, reorient_mean_bold_path: str, prim_mask_path: str,_ac_template_path: str , output_path: str) :
        """
        将掩码应用到 BOLD 文件
        :argument:  reorient_mean_bold: 重定向后的bold平均图像
                    prim_mask: 源于bold、用于bold的掩膜
                    (ac_template: 适用于结构像的精确掩膜)
        :returns:   applied_mask_bold: 应用了掩膜的bold（去颅骨）
        """
        try:
            brain = ants.mask_image(ants.image_read(reorient_mean_bold_path), ants.image_read(prim_mask_path))
            _brain_path = os.path.join(output_path, "applied_mask_bold.nii.gz")
            _brain = ants.image_write(brain, _brain_path)#file_5: applied_mask_bold.nii.gz
            # _brain_path = os.path.join(output_path, "applied_mask_bold.nii.gz")
            # return _brain_path

            return _brain_path
        except Exception as e:
            self.logger.error(f"  无法将掩码应用到 {reorient_mean_bold_path}。{e}")
            return None


    # def apply_bold_to_t1w(self,t1w_path: str, brain_path: str ,space_path: str, output_path: str, _ac_template_path: str):
    #     """
    #     将 BOLD 文件应用到 T1w 文件
    #     :argument
    #     t1w_path: file path of ANTsImage
    #         t1w(t1_average)
    #     brain_
    #     """
    #     try:
    #         self.logger.info(f"  正在应用 {brain_path} ")
    #
    #         brain = ants.image_read(brain_path)
    #         space_prim = ants.image_read(space_path)
    #         ac_template = ants.image_read(_ac_template_path)
    #         t1w = ants.image_read(t1w_path)
    #
    #         ac_template_np = ac_template.numpy().copy()
    #         ac_template_np[ac_template_np>0] = 1
    #         space_prim_np = space_prim.numpy().copy()
    #         space_np = space_prim_np * ac_template_np
    #         space = ants.from_numpy(space_np)
    #         space.set_origin(space_prim.origin)
    #         space.set_spacing(space_prim.spacing)
    #         space.set_direction(space_prim.direction)
    #         ac_mask = ants.from_numpy(ac_template_np)
    #         ac_mask.set_origin(space_prim.origin)
    #         ac_mask.set_spacing(space_prim.spacing)
    #         ac_mask.set_direction(space_prim.direction)
    #
    #         ants.image_write(space, f"{output_path}brain_space.nii.gz")
    #         ants.image_write(ac_mask, f"{output_path}binary_ac_mask.nii.gz")
    #
    #
    #
    #
    #
    #         #debug information
    #         self.logger.info(
    #             f"brain shape={brain.shape}, "
    #             f"dim={brain.dimension}"
    #         )
    #
    #         self.logger.info(
    #             f"space shape={space.shape}, "
    #             f"dim={space.dimension}"
    #         )
    #
    #         self.logger.info(
    #             f"ac_template shape={ac_template.shape}, "
    #             f"dim={ac_template.dimension}"
    #         )
    #
    #         self.logger.info(
    #             f"brain spacing={brain.spacing}"
    #         )
    #
    #         self.logger.info(
    #             f"space spacing={space.spacing}"
    #         )
    #
    #         self.logger.info(
    #             f"brain origin={brain.origin}"
    #         )
    #
    #         self.logger.info(
    #             f"space origin={space.origin}"
    #         )
    #
    #         space = ants.resample_image_to_target(brain, space, interp_type='bSpline', verbose=True)
    #
    #         bold_registration = ants.registration(fixed=space,
    #                                               moving=brain,
    #                                               type_of_transform='SyN',
    #                                               syn_metric="mattes",
    #                                               reg_iterations=(100,70,50,0),
    #                                               total_sigma=0.5,
    #                                               verbose=True)
    #         ants.image_write(bold_registration['warpedmovout'], f"{output_path}bold_warpedmovout.nii.gz")
    #         apply_warp = ants.apply_transforms(fixed=space,
    #                                            moving=brain,
    #                                            transformlist=bold_registration['fwdtransforms'],
    #                                            interpolator='linear',
    #                                            imagetype=3,
    #                                            verbose=True)
    #         ants.image_write(apply_warp, f"{output_path}apply_warp.nii.gz")
    #
    #
    #         return apply_warp
    #
    #     except Exception as e:
    #         self.logger.error(f"  无法将 {brain_path} 应用。{e}")
    #         return None
    # def apply_bold_to_t1w(self,t1w_path: str, brain_path: str ,space_path: str, output_path: str, _ac_template_path: str):
    #     """
    #     将 BOLD 文件应用到 T1w 文件
    #     :argument
    #                 t1w: T1w结构像（平均化）
    #                 brain(applied_mask_bold): 应用了掩膜的bold
    #                 space: 标准空间
    #                 ac_template: 用于结构像的精确模板
    #     :returns
    #                 warpedmovout:
    #                 fwdtransforms:
    #     """
        # try:
        #     self.logger.info(f"  正在应用 {brain_path} ")
        #
        #     brain = ants.image_read(brain_path)
        #     space_prim = ants.image_read(space_path)
        #     ac_template = ants.image_read(_ac_template_path)
        #     t1w = ants.image_read(t1w_path)
        #
        #     ac_template_np = ac_template.numpy().copy()
        #     ac_template_np[ac_template.numpy() > 0] = 1
        #     space_prim_np = space_prim.numpy().copy()
        #     space_np = space_prim_np * ac_template_np
        #     space = ants.from_numpy(space_np)
        #     space.set_origin(space_prim.origin)
        #     space.set_spacing(space_prim.spacing)
        #     space.set_direction(space_prim.direction)
        #     ac_mask = ants.from_numpy(ac_template_np)
        #     ac_mask.set_origin(space_prim.origin)
        #     ac_mask.set_spacing(space_prim.spacing)
        #     ac_mask.set_direction(space_prim.direction)
        #
        #     ants.image_write(space, f"{output_path}brain_space.nii.gz")
        #     ants.image_write(ac_mask, f"{output_path}binary_ac_mask.nii.gz")
        #
        #     #debug information
        #     # self.logger.info(
        #     #     f"brain shape={brain.shape}, "
        #     #     f"dim={brain.dimension}"
        #     # )
        #     #
        #     # self.logger.info(
        #     #     f"space shape={space.shape}, "
        #     #     f"dim={brain.dimension}"
        #     # )
        #     #
        #     # self.logger.info(
        #     #     f"ac_template shape={ac_template.shape}, "
        #     #     f"dim={ac_template.dimension}"
        #     # )
        #     #
        #     # self.logger.info(
        #     #     f"brain spacing={brain.spacing}"
        #     # )
        #     #
        #     # self.logger.info(
        #     #     f"space spacing={space.spacing}"
        #     # )
        #     #
        #     # self.logger.info(
        #     #     f"brain origin={brain.origin}"
        #     # )
        #     #
        #     # self.logger.info(
        #     #     f"space origin={space.origin}"
        #     # )
        #
        #     # ======================================================================
        #     # ✅ 修复2：解决缩角落 → 把 space 重采样到 T1W 空间，而不是 brain
        #     # ======================================================================
        #     # brain_resampled = ants.resample_image_to_target(brain, space, interp_type='bSpline', verbose=True)
        #     brain_resampled = ants.registration(fixed=space,
        #                                         moving = brain,
        #                                         type_of_transform='Rigid',
        #                                         aff_metric='CC',
        #                                         aff_iterations=(50,30,20,0),
        #                                         total_sigma=0.5,
        #
        #                                         verbose=True
        #                                         )
        #
        #
        #     bold_registration = ants.registration(fixed=space,
        #                                           moving=brain_resampled,
        #                                           type_of_transform='SyN',
        #                                           syn_metric="mattes",
        #                                           reg_iterations=(50,30,20,0),
        #                                           total_sigma=0.5,
        #                                           output_inverse_warp=False,
        #                                           verbose=True)
        #     warped_image = bold_registration['warpedmovout']
        #     # warped_image = ants.resample_image_to_target(warped_image, t1w, interp_type='linear')  # 👈加这行
        #
        #     ants.image_write(warped_image, f"{output_path}bold_warpedmovout.nii.gz")
        #
        #     apply_warp = ants.apply_transforms(fixed=space,
        #                                        moving=brain_resampled,
        #                                        transformlist=bold_registration['fwdtransforms'],
        #                                        interpolator='linear',
        #                                        imagetype=0)
        #
        #     # 🔥 第二个结果也强制重采样到 T1 大小
        #     #apply_warp = ants.resample_image_to_target(apply_warp, t1w, interp_type='linear')  # 👈加这行
        #
        #     ants.image_write(apply_warp, f"{output_path}apply_warp.nii.gz")
        #
        #     return apply_warp
        #
        # except Exception as e:
        #     self.logger.error(f"  无法将 {brain_path} 应用。{e}")
        #     import traceback
        #     traceback.print_exc()
        #     return None
    # def apply_bold_to_t1w(self,t1w_path: str, brain_path: str ,space_path: str, output_path: str, _ac_template_path: str):
    #     """
    #     将 BOLD 文件应用到 T1w 文件
    #     :argument
    #                 t1w: T1w结构像（平均化）
    #                 brain(applied_mask_bold): 应用了掩膜的bold
    #                 space: 标准空间
    #                 ac_template: 用于结构像的精确模板
    #     :returns
    #                 warpedmovout:
    #                 fwdtransforms:
    #     """
    #     try:
    #         brian = ants.image_read(brain_path)
    #         space = ants.image_read(space_path)
    #         ac_template = ants.image_read(_ac_template_path)
    #
    #         brain_resampled = ants.resample_image_to_target(
    #             image=brian,
    #             target=space,
    #             interp_type="linear",
    #             verbose=False
    #         )
    #         brain_resampled.set_origin(space.origin)
    #         brain_resampled.set_spacing(space.spacing)
    #         brain_resampled.set_direction(space.direction)
    #         print("=== 内存中 brain_resampled 空间 ===")
    #         print("Spacing:", brain_resampled.spacing)
    #         print("Origin:", brain_resampled.origin)
    #         print("Direction:\n", brain_resampled.direction)
    #         ants.image_write(brain_resampled, os.path.join(output_path, "brain_resampled.nii.gz"))
    #         brain_resampled = ants.image_read(os.path.join(output_path, "brain_resampled.nii.gz"))
    #         print("\n=== 从文件读回 brain_resampled 空间 ===")
    #         print("Spacing:", brain_resampled.spacing)
    #         print("Origin:", brain_resampled.origin)
    #         print("Direction:\n", brain_resampled.direction)
    #         print("\n=== 标准模板 space 空间 ===")
    #         print("Spacing:", space.spacing)
    #         print("Origin:", space.origin)
    #         print("Direction:\n", space.direction)
    #
    #         ac_template_np = ac_template.numpy().copy()
    #         ac_template_np[ac_template_np > 0] = 1
    #         binary_ac_template = ants.from_numpy(ac_template_np)
    #         binary_ac_template.set_origin(space.origin)
    #         binary_ac_template.set_spacing(space.spacing)
    #         binary_ac_template.set_direction(space.direction)
    #         binary_ac_template_path = os.path.join(output_path, "binary_ac_mask.nii.gz")
    #         ants.image_write(binary_ac_template, binary_ac_template_path)
    #
    #         try:
    #             binary_ac_template_np = binary_ac_template.numpy().copy()
    #             space_np = space.numpy().copy()
    #             space_np *= binary_ac_template_np
    #             space = ants.from_numpy(space_np)
    #             space.set_origin(space.origin)
    #             space.set_spacing(space.spacing)
    #             space.set_direction(space.direction)
    #             brin_space_path = os.path.join(output_path, "brain_space.nii.gz")
    #             ants.image_write(space, brin_space_path)
    #
    #         except Exception as e:
    #             self.logger.error(f"  无法将 {space_path} 应用。{e}")
    #             import traceback
    #             traceback.print_exc()
    #             return None
    #
    #         bold_registration_rigid = ants.registration(fixed=space,
    #                                                   moving=brain_resampled,
    #                                                   type_of_transform='Rigid',
    #                                                   aff_metric='CC',
    #                                                   aff_iterations=(200,100,5),
    #                                                     aff_shrink_factors=(4, 2, 1),
    #                                                     aff_smoothing_sigmas=(2, 1, 0),
    #                                                   total_sigma=0.5,
    #                                                   verbose=True)
    #
    #         bold_registration = ants.registration(fixed=space,
    #                                               moving=bold_registration_rigid,
    #                                               type_of_transform='SyN',
    #                                               syn_metric="mattes",
    #                                               reg_iterations=(20,10,0),
    #                                               flow_sigma=3.0,
    #                                               total_sigma=0.5,
    #                                               output_inverse_warp=True,
    #                                               verbose=True)
    #         warped_image = bold_registration['warpedmovout']
    #         warped_image_path = os.path.join(output_path, "warped_image.nii.gz")
    #         ants.image_write(warped_image, warped_image_path)
    #         apply_warp = ants.apply_transforms(fixed=space,
    #                                           moving=brain_resampled,
    #                                           transformlist=bold_registration['fwdtransforms'],
    #                                           interpolator='linear',
    #                                           imagetype=0,
    #                                           verbose=True)
    #         apply_warp_path = os.path.join(output_path, "apply_warp.nii.gz")
    #         ants.image_write(apply_warp, apply_warp_path)
    #
    #     except Exception as e:
    #         self.logger.error(f"  无法将 {brain_path} 应用。{e}")
    #         import traceback
    #         traceback.print_exc()
    #         return None
    # def apply_bold_to_t1w(self, t1w_path: str, brain_path: str, space_path: str, output_path: str,
    #                       _ac_template_path: str):#错误流程
    #     """
    #     :argument
    #             t1w: T1w结构像（平均化）
    #             brain(applied_mask_bold): 应用了掩膜的bold
    #             space: 标准空间
    #             ac_template: 用于结构像的精确模板
    #
    #     """
    #     import os
    #     import numpy as np
    #     try:
    #         # ========= 1. 读取原始图像，拆分变量：不覆盖原始模板 =========
    #         brain_src = ants.image_read(brain_path)
    #         # 原始标准模板（全程保留，作为配准fixed）
    #         space_original = ants.image_read(space_path)
    #         ac_template = ants.image_read(_ac_template_path)
    #
    #         # ========= 2. BOLD 重采样 + 强制对齐到原始模板空间 =========
    #         # 第一步：尺寸重采样
    #         brain_resamp = ants.resample_image_to_target(
    #             image=brain_src,
    #             target=space_original,
    #             interp_type="linear",
    #             verbose=False
    #         )
    #         # 第二步：用原始模板全套空间重建（根治头信息失效）
    #         brain_arr = brain_resamp.numpy().copy()
    #         brain_aligned = ants.from_numpy(
    #             data=brain_arr,
    #             origin=space_original.origin,
    #             spacing=space_original.spacing,
    #             direction=space_original.direction
    #         )
    #         # 落地文件+重读，保证底层ITK同步
    #         out_nii = os.path.join(output_path, "brain_resampled.nii.gz")
    #         ants.image_write(brain_aligned, out_nii)
    #         brain_final = ants.image_read(out_nii)
    #
    #         # ========= 3. 掩码处理（基于原始模板，不篡改空间） =========
    #         ac_template_np = ac_template.numpy().copy()
    #         ac_template_np[ac_template_np > 0] = 1
    #         ac_template_np = ac_template_np.astype(np.float32)
    #
    #         # 二值掩码，沿用原始模板空间
    #         binary_ac = ants.from_numpy(
    #             ac_template_np,
    #             origin=space_original.origin,
    #             spacing=space_original.spacing,
    #             direction=space_original.direction
    #         )
    #         binary_path = os.path.join(output_path, "binary_ac_mask.nii.gz")
    #         ants.image_write(binary_ac, binary_path)
    #
    #         # 叠加掩码到模板：新建变量，绝不覆盖 space_original
    #         try:
    #             space_np = space_original.numpy().copy().astype(np.float32)
    #             space_np *= ac_template_np
    #             # 带掩码的模板（仅用于中间输出，不作为配准fixed）
    #             space_masked = ants.from_numpy(
    #                 space_np,
    #                 origin=space_original.origin,
    #                 spacing=space_original.spacing,
    #                 direction=space_original.direction
    #             )
    #             masked_path = os.path.join(output_path, "brain_space.nii.gz")
    #             ants.image_write(space_masked, masked_path)
    #         except Exception as e:
    #             self.logger.error(f"处理掩码模板失败：{e}")
    #             import traceback
    #             traceback.print_exc()
    #             return None
    #
    #         img_down_brain_final = ants.resample_image(
    #             image=brain_final,
    #             resample_params=(1.0, 1.0, 1.0),
    #             use_voxels=False,
    #             interp_type=0
    #         )
    #
    #         img_down_space_original = ants.resample_image(
    #             image=space_original,
    #             resample_params=(0.5, 0.5, 0.5),
    #             use_voxels=False,
    #             interp_type=0
    #         )
    #         print("img_down_brain_final\n")
    #         print(img_down_brain_final.shape)
    #         print(img_down_brain_final.spacing)
    #         print("brain_src\n")
    #         print(brain_src.direction)
    #         print(brain_src.origin)
    #         print(brain_src.spacing)
    #         print("space\n")
    #         print(space_original.direction)
    #         print(space_original.origin)
    #         print(space_original.spacing)
    #         print("brain_aligned\n")
    #         print(brain_aligned.direction)
    #         print(brain_aligned.origin)
    #         print(brain_aligned.spacing)
    #         print("\n")
    #
    #
    #
    #
    #         # ========= 4. 配准：fixed = 原始标准模板（关键！） =========
    #         # 刚性配准
    #         bold_reg_rigid = ants.registration(
    #             fixed=img_down_space_original,  # 使用【原始模板】，空间和BOLD完全一致space_original
    #             moving=img_down_brain_final,#brain_final
    #             type_of_transform='Rigid',
    #             aff_metric='mattes',
    #             aff_iterations=(200, 100, 5),
    #             aff_shrink_factors=(8, 4, 2),
    #             aff_smoothing_sigmas=(3, 2, 1),
    #             total_sigma=0.5,
    #             # convergence_threshold=1e-04,
    #             sampling_percentage=0.1,
    #             verbose=True
    #         )
    #
    #         # 非线性SyN配准
    #         bold_reg = ants.registration(
    #             fixed=img_down_space_original,
    #             moving=brain_final,
    #             initial_transform=bold_reg_rigid['fwdtransforms'][0],
    #             type_of_transform='SyN',
    #             syn_metric="mattes",
    #             reg_iterations=(20, 10, 0),
    #             flow_sigma=3.0,
    #             total_sigma=0.5,
    #             # convergence_threshold=1e-04,
    #             sampling_percentage=0.1,
    #             output_inverse_warp=False,
    #             verbose=True
    #         )
    #
    #         # ========= 5. 保存结果 =========
    #         warped_img = bold_reg['warpedmovout']
    #         ants.image_write(warped_img, os.path.join(output_path, "bold_warpedmovout.nii.gz"))
    #
    #         apply_warp = ants.apply_transforms(
    #             fixed=img_down_space_original,
    #             moving=img_down_brain_final,#brain_final
    #             transformlist=bold_reg['fwdtransforms'],
    #             interpolator='linear',
    #             imagetype=0,
    #             verbose=True
    #         )
    #         ants.image_write(apply_warp, os.path.join(output_path, "apply_warp.nii.gz"))
    #
    #     except Exception as e:
    #         self.logger.error(f"BOLD配准流程异常：{e}")
    #         import traceback
    #         traceback.print_exc()
    #         return None

    def apply_bold_to_t1w(self, t1w_path: str, brain_path: str, space_path: str, output_path: str,
                          _ac_template_path: str):
        import os
        import numpy as np

        try:
            # ========= 1. 读取原始图像 =========
            brain_src = ants.image_read(brain_path)
            space_original = ants.image_read(space_path)
            ac_template = ants.image_read(_ac_template_path)

            # ========= 2. 直接将 BOLD 重采样到标准模板空间（不再手动重建）=========
            brain_final = ants.resample_image_to_target(
                image=brain_src,
                target=space_original,
                interp_type="bSpline",
                verbose=False
            )
            # 此时 brain_final 已拥有与 space_original 完全一致的空间信息（原点、间距、方向）

            # ========= 3. 生成掩码并应用到模板（仅用于中间输出，不改变原始模板） =========
            ac_template_np = ac_template.numpy().copy()
            ac_template_np[ac_template_np > 0] = 1
            ac_template_np = ac_template_np.astype(np.float32)

            binary_ac = ants.from_numpy(
                ac_template_np,
                origin=space_original.origin,
                spacing=space_original.spacing,
                direction=space_original.direction
            )
            binary_path = os.path.join(output_path, "binary_ac_mask.nii.gz")
            ants.image_write(binary_ac, binary_path)

            try:
                space_np = space_original.numpy().copy().astype(np.float32)
                space_np *= ac_template_np
                space_masked = ants.from_numpy(
                    space_np,
                    origin=space_original.origin,
                    spacing=space_original.spacing,
                    direction=space_original.direction
                )
                masked_path = os.path.join(output_path, "brain_space.nii.gz")
                ants.image_write(space_masked, masked_path)
            except Exception as e:
                self.logger.error(f"处理掩码模板失败：{e}")
                import traceback
                traceback.print_exc()
                return None

            # ========= 4. 统一下采样到 0.5 mm iso =========
            img_down_brain_final = ants.resample_image(
                brain_final,
                resample_params=(0.5, 0.5, 0.5),
                use_voxels=False,
                interp_type=1  # 线性插值
            )

            img_down_space_original = ants.resample_image(
                space_original,
                resample_params=(0.5, 0.5, 0.5),
                use_voxels=False,
                interp_type=1
            )

            # ========= 5. 配准（注意：moving 使用下采样后的图像以保证空间一致性） =========
            # 刚性配准
            bold_reg_rigid = ants.registration(
                fixed=img_down_space_original,
                moving=img_down_brain_final,  # 统一使用下采样后的图像
                type_of_transform='Rigid',
                aff_metric='mattes',
                aff_iterations=(200, 100, 5),
                aff_shrink_factors=(8, 4, 2),
                aff_smoothing_sigmas=(3, 2, 1),
                total_sigma=0.5,
                sampling_percentage=0.1,
                verbose=True
            )

            # 非线性 SyN 配准（同样使用下采样图像，避免原点微移问题）
            bold_reg = ants.registration(
                fixed=img_down_space_original,
                moving=img_down_brain_final,  # 改为下采样图像
                initial_transform=bold_reg_rigid['fwdtransforms'][0],
                type_of_transform='SyNOnly',
                syn_metric="mattes",
                reg_iterations=(20, 10, 0),  # 建议后续调大迭代次数，此处保留原样
                flow_sigma=3.0,
                total_sigma=0.5,
                sampling_percentage=0.1,
                output_inverse_warp=False,
                verbose=True
            )

            # ========= 6. 保存结果 =========
            warped_img = bold_reg['warpedmovout']
            ants.image_write(warped_img, os.path.join(output_path, "bold_warpedmovout.nii.gz"))

            apply_warp = ants.apply_transforms(
                fixed=img_down_space_original,
                moving=img_down_brain_final,  # 与配准时使用的 moving 完全一致
                transformlist=bold_reg['fwdtransforms'],
                interpolator='linear',
                imagetype=0,
                verbose=True
            )
            ants.image_write(apply_warp, os.path.join(output_path, "apply_warp.nii.gz"))

        except Exception as e:
            self.logger.error(f"BOLD配准流程异常：{e}")
            import traceback
            traceback.print_exc()
            return None

#     def run(self):
#         # ================= 配置输入路径 =================
#         bold_path = "D:\\Data\\temp\\functional_process_test\\epi_bold_tra_iso1mm_2001.nii.gz"  # 原始 BOLD 文件
#         t1w_path = "D:\\Data\\temp\\functional_process_test\\T1w_averaged.nii.gz"  # T1 结构像
#         space_path = "D:\\Data\\temp\\functional_process_test\\space-RBT_V1_T1w.nii.gz"  # 标准模板
#         atlas_path = "D:\\Data\\temp\\functional_process_test\\RBT_atlas.nii.gz"  # 标准脑掩膜/图谱
#         output_path = "D:\\Data\\temp\\functional_process_test\\out45"  # 输出目录（确保以 / 结尾）
#         #brain_path = "D:\\Data\\temp\\functional_process_test\\brain.nii.gz"
#
#         # ================= 1. 文件完整性检查 =================
#         self._file_and_dir_check(bold_path)
#         self._file_and_dir_check(t1w_path)
#         self._file_and_dir_check(space_path)
#         self._file_and_dir_check(atlas_path)
#
#         # ================= 2. 方向统一 + 头动校正 + 时间平均 =================
#         # 输出: reorient_mean_bold.nii.gz
#         reorient_mean_bold_path = self._standardize_orientation(
#             bold_path, space_path, output_path
#         )
#
#         # ================= 3. 从 BOLD 提取初始掩膜 =================
#         # 输出: prim_bold_mask.nii.gz
#         prim_mask_path = self._get_mask_from_BOLD(
#             t1w_path, output_path, reorient_mean_bold_path
#         )
#
#         # ================= 4. 创建精确掩膜（结合 atlas + space） =================
#         # 输出: accurate_mask.nii.gz
#         accurate_mask_path = self._create_accurate_mask(
#             t1w_path, prim_mask_path, space_path, atlas_path, output_path
#         )
#
#         # ================= 5. 将掩膜应用到 BOLD（去颅骨） =================
#         # 输出: applied_mask_bold.nii.gz
#         applied_mask_bold_path = self._apply_mask_to_BOLD(
#             reorient_mean_bold_path, prim_mask_path, accurate_mask_path, output_path
#         )
#
#         # ================= 6. BOLD → 标准空间配准（Rigid + SyN） =================
#         # 输出: bold_warpedmovout.nii.gz, apply_warp.nii.gz 等
#         self.apply_bold_to_t1w(
#             t1w_path, applied_mask_bold_path, space_path, output_path, accurate_mask_path
#         )
#
#         self.logger.info("✅ 全部处理流程完成")
#
#
#
# FunctionalProcessorV2 = FunctionalProcessorV2()
# FunctionalProcessorV2.run()

    # def run(
    #         self,
    #         bold_path: str = "~/project/Easy-R-Images-Processer/test_antsimages/epi_bold_tra_iso1mm_2001.nii.gz",
    #         t1w_path: str = "~/project/Easy-R-Images-Processer/test_antsimages/T1w_averaged.nii.gz",
    #         space_path: str = "~/project/Easy-R-Images-Processer/test_antsimages/space-RBT_V1_T1w.nii.gz",
    #         atlas_path: str = "~/project/Easy-R-Images-Processer/test_antsimages/RBT_atlas.nii.gz",
    #         output_path: str = "~/project/Easy-R-Images-Processer/test_antsimages/out_test",
    #         skip_steps: List[str] = None,
    #         auto_create_output: bool = True
    # ) -> Dict[str, str]:
    #     """
    #     适配 Ubuntu 路径的测试版 run() 方法
    #     """
    #     import os
    #     from pathlib import Path
    #
    #     # 自动展开 ~ 为用户目录
    #     bold_path = os.path.expanduser(bold_path)
    #     t1w_path = os.path.expanduser(t1w_path)
    #     space_path = os.path.expanduser(space_path)
    #     atlas_path = os.path.expanduser(atlas_path)
    #     output_path = os.path.expanduser(output_path)
    #
    #     # 初始化返回结果
    #     result_paths = {
    #         "reorient_mean_bold": None,
    #         "prim_bold_mask": None,
    #         "accurate_mask": None,
    #         "applied_mask_bold": None,
    #         "bold_warpedmovout": os.path.join(output_path, "bold_warpedmovout.nii.gz"),
    #         "apply_warp": os.path.join(output_path, "apply_warp.nii.gz")
    #     }
    #
    #     skip_steps = skip_steps or []
    #     skip_steps = [s.lower() for s in skip_steps]
    #
    #     try:
    #         if auto_create_output:
    #             Path(output_path).mkdir(parents=True, exist_ok=True)
    #             self.logger.info(f"✅ 输出目录已创建：{output_path}")
    #
    #         # 文件完整性检查
    #         self.logger.info("===== 开始文件完整性检查 =====")
    #         check_results = [
    #             self._file_and_dir_check(bold_path),
    #             self._file_and_dir_check(t1w_path),
    #             self._file_and_dir_check(space_path),
    #             self._file_and_dir_check(atlas_path)
    #         ]
    #         if not all(check_results):
    #             self.logger.error("❌ 文件检查未通过，终止处理")
    #             return result_paths
    #
    #         # 1. 方向统一 + 头动校正 + 时间平均
    #         if "orientation" not in skip_steps:
    #             self.logger.info("===== 开始方向统一 + 头动校正 =====")
    #             reorient_mean_bold_path = self._standardize_orientation(
    #                 bold_path, space_path, output_path
    #             )
    #             result_paths["reorient_mean_bold"] = reorient_mean_bold_path
    #             self.logger.info(f"✅ 方向统一完成：{reorient_mean_bold_path}")
    #         else:
    #             self.logger.warning("⚠️ 跳过方向统一步骤")
    #             reorient_mean_bold_path = None
    #
    #         # 2. 从 BOLD 提取初始掩膜
    #         if "mask" not in skip_steps and reorient_mean_bold_path:
    #             self.logger.info("===== 开始提取初始BOLD掩膜 =====")
    #             prim_mask_path = self._get_mask_from_BOLD(
    #                 t1w_path, output_path, reorient_mean_bold_path
    #             )
    #             result_paths["prim_bold_mask"] = prim_mask_path
    #             self.logger.info(f"✅ 初始掩膜提取完成：{prim_mask_path}")
    #         else:
    #             self.logger.warning("⚠️ 跳过分初始掩膜提取步骤")
    #             prim_mask_path = None
    #
    #         # 3. 创建精确掩膜
    #         if "accurate_mask" not in skip_steps and prim_mask_path:
    #             self.logger.info("===== 开始创建精确掩膜 =====")
    #             accurate_mask_path = self._create_accurate_mask(
    #                 t1w_path, prim_mask_path, space_path, atlas_path, output_path
    #             )
    #             result_paths["accurate_mask"] = accurate_mask_path
    #             self.logger.info(f"✅ 精确掩膜创建完成：{accurate_mask_path}")
    #         else:
    #             self.logger.warning("⚠️ 跳过精确掩膜创建步骤")
    #             accurate_mask_path = None
    #
    #         # 4. 应用掩膜到 BOLD
    #         if "apply_mask" not in skip_steps and reorient_mean_bold_path and prim_mask_path and accurate_mask_path:
    #             self.logger.info("===== 开始应用掩膜到BOLD（去颅骨） =====")
    #             applied_mask_bold_path = self._apply_mask_to_BOLD(
    #                 reorient_mean_bold_path, prim_mask_path, accurate_mask_path, output_path
    #             )
    #             result_paths["applied_mask_bold"] = applied_mask_bold_path
    #             self.logger.info(f"✅ 掩膜应用完成：{applied_mask_bold_path}")
    #         else:
    #             self.logger.warning("⚠️ 跳过掩膜应用步骤")
    #             applied_mask_bold_path = None
    #
    #         # 5. BOLD → 标准空间配准
    #         if "registration" not in skip_steps and applied_mask_bold_path and accurate_mask_path:
    #             self.logger.info("===== 开始BOLD到T1W配准 =====")
    #             self.apply_bold_to_t1w(
    #                 t1w_path, applied_mask_bold_path, space_path, output_path, accurate_mask_path
    #             )
    #             self.logger.info(
    #                 f"✅ 配准完成，输出文件：{output_path}/bold_warpedmovout.nii.gz 和 {output_path}/apply_warp.nii.gz")
    #         else:
    #             self.logger.warning("⚠️ 跳过配准步骤")
    #
    #         self.logger.info("===== 全部处理流程完成 =====")
    #         return result_paths
    #
    #     except Exception as e:
    #         self.logger.error(f"❌ 处理过程中发生异常：{e}", exc_info=True)
    #         return result_paths
    def run(
            self,
            # bold_path: str = "~/project/Easy-R-Images-Processer/test_antsimages/epi_bold_tra_iso1mm_2001.nii.gz",
            # t1w_path: str = "~/project/Easy-R-Images-Processer/test_antsimages/T1w_averaged.nii.gz",
            # space_path: str = "~/project/Easy-R-Images-Processer/test_antsimages/space-RBT_V1_T1w.nii.gz",
            # atlas_path: str = "~/project/Easy-R-Images-Processer/test_antsimages/RBT_atlas.nii.gz",
            # output_path: str = "~/project/Easy-R-Images-Processer/test_antsimages/out_test",
            bold_path: str = "D:\\Data\\temp\\functional_process_test\\epi_bold_tra_iso1mm_2001.nii.gz",
            t1w_path: str = "D:\\Data\\temp\\functional_process_test\\T1w_averaged.nii.gz",
            space_path: str = "D:\\Data\\temp\\functional_process_test\\space-RBT_V1_T1w.nii.gz",
            atlas_path: str = "D:\\Data\\temp\\functional_process_test\\RBT_atlas.nii.gz",
            output_path: str = "D:\\Data\\temp\\functional_process_test\\out46",
            skip_steps: List[str] = None,
            auto_create_output: bool = True
    ) -> Dict[str, str]:
        import os
        from pathlib import Path

        # 展开路径
        bold_path = os.path.expanduser(bold_path)
        t1w_path = os.path.expanduser(t1w_path)
        space_path = os.path.expanduser(space_path)
        atlas_path = os.path.expanduser(atlas_path)
        output_path = os.path.expanduser(output_path)

        print(f"DEBUG: 输出目录 = {output_path}")
        print(f"DEBUG: 目录是否存在 = {os.path.exists(output_path)}")

        # 初始化结果
        result_paths = {
            "reorient_mean_bold": None,
            "prim_bold_mask": None,
            "accurate_mask": None,
            "applied_mask_bold": None,
        }

        skip_steps = skip_steps or []
        skip_steps = [s.lower() for s in skip_steps]

        try:
            if auto_create_output:
                Path(output_path).mkdir(parents=True, exist_ok=True)
                print(f"DEBUG: 已创建输出目录")

            # 1. 方向统一
            if "orientation" not in skip_steps:
                print("DEBUG: 开始方向统一")
                reorient_mean_bold_path = self._standardize_orientation(
                    bold_path, space_path, output_path
                )
                print(f"DEBUG: reorient_mean_bold_path = {reorient_mean_bold_path}")
                print(
                    f"DEBUG: 文件是否存在 = {os.path.exists(reorient_mean_bold_path) if reorient_mean_bold_path else False}")
                result_paths["reorient_mean_bold"] = reorient_mean_bold_path

            # 2. 提取掩码
            if "mask" not in skip_steps and result_paths["reorient_mean_bold"]:
                print("DEBUG: 开始提取掩码")
                prim_mask_path = self._get_mask_from_BOLD(
                    t1w_path, output_path, result_paths["reorient_mean_bold"]
                )
                print(f"DEBUG: prim_mask_path = {prim_mask_path}")
                print(f"DEBUG: 文件是否存在 = {os.path.exists(prim_mask_path) if prim_mask_path else False}")
                result_paths["prim_bold_mask"] = prim_mask_path

            # 3. 创建精确掩码
            if "accurate_mask" not in skip_steps and result_paths["prim_bold_mask"]:
                print("DEBUG: 开始创建精确掩码")
                accurate_mask_path = self._create_accurate_mask(
                    t1w_path, result_paths["prim_bold_mask"], space_path, atlas_path, output_path
                )
                print(f"DEBUG: accurate_mask_path = {accurate_mask_path}")
                print(f"DEBUG: 文件是否存在 = {os.path.exists(accurate_mask_path) if accurate_mask_path else False}")
                result_paths["accurate_mask"] = accurate_mask_path

            if "apply_mask" not in skip_steps and result_paths["reorient_mean_bold"] and result_paths["prim_bold_mask"]:
                print("DEBUG: 开始执行掩码应用到BOLD")
                applied_bold_path = self._apply_mask_to_BOLD(
                    result_paths["reorient_mean_bold"],
                    result_paths["prim_bold_mask"],
                    result_paths["accurate_mask"],  # 原函数第三个参数 _ac_template_path
                    output_path  # 原函数第四个参数 output_path
                )
                print(f"DEBUG: applied_mask_bold_path = {applied_bold_path}")
                print(f"DEBUG: 文件是否存在 = {os.path.exists(applied_bold_path) if applied_bold_path else False}")
                result_paths["applied_mask_bold"] = applied_bold_path

            self.apply_bold_to_t1w(
                t1w_path, result_paths["applied_mask_bold"], space_path, output_path, result_paths["accurate_mask"]
            )

            print("DEBUG: 流程结束，结果如下：")
            print(result_paths)
            return result_paths

        except Exception as e:
            print(f"DEBUG: 发生异常：{e}")
            return result_paths


# ------------------- 测试调用示例 -------------------
if __name__ == "__main__":
    # 1. 基础测试（使用默认路径）
    # processor = FunctionalProcessorV2()
    # results = processor.run()
    # print("生成的文件路径：", results)

    # 2. 自定义路径测试
    # processor = FunctionalProcessorV2()
    # results = processor.run(
    #     bold_path="你的测试BOLD文件路径.nii.gz",
    #     t1w_path="你的测试T1W文件路径.nii.gz",
    #     space_path="你的测试标准模板路径.nii.gz",
    #     atlas_path="你的测试图谱路径.nii.gz",
    #     output_path="你的测试输出目录",
    # )
    # print("生成的文件路径：", results)

    # 3. 跳过配准步骤（快速测试前序步骤）
    processor = FunctionalProcessorV2()
    results = processor.run(
        #skip_steps=["registration"],  # 跳过配准步骤
        # output_path="~/project/Easy-R-Images-Processer/test_antsimages/out_test"  # 自定义输出目录
        output_path="D:\\Data\\temp\\functional_process_test\\out46"
    )
    print("生成的文件路径：", results)











