"""
兔脑功能像 (fMRI BOLD) 处理核心模块
严格遵循流式处理原则 (Stream-Processing)，彻底避免 4D 数据全量加载导致的内存溢出 (OOM)
方向编码统一采用底层数据转置 + Affine 更新，摒弃仅修改头文件的错误做法
"""
import logging
import gc
import os
import shutil
import time
import numpy as np
import nibabel as nib
from nibabel import orientations
from pathlib import Path
from typing import List, Optional, Dict, Callable, Tuple, Union
from scipy.interpolate import interp1d

try:
    import ants
except ImportError:
    ants = None
    logging.warning("ANTsPy 未安装，核心处理功能将不可用")

class RabbitFunctionalProcessor:
    """兔脑功能像处理器（流式优化 & 方向一致性严格修复版）"""

    def __init__(self):
        self.logger = logging.getLogger("Rabbit.fMRI.Processor")
        if ants is None:
            raise ImportError("ANTsPy 未安装！请安装 ANTsPy 以继续。")

    # ==========================================
    # 辅助工具方法 (内存管理与文件 I/O)
    # ==========================================

    def _cleanup_ants_image(self, img):
        """显式清理 ANTs 图像对象，防止 C++ 层内存泄漏"""
        if img is not None:
            try:
                if hasattr(img, '_numpy_array'):
                    del img._numpy_array
                del img
                gc.collect()
            except Exception:
                pass

    def _close_nibabel_file(self, nii):
        """显式关闭 nibabel 文件句柄并释放 dataobj"""
        if nii is not None:
            try:
                if hasattr(nii, 'close'):
                    nii.close()
                if hasattr(nii, '_dataobj') and nii._dataobj is not None:
                    del nii._dataobj
            except Exception:
                pass
            gc.collect()

    def _get_axcodes(self, nii_or_path) -> Tuple[str, ...]:
        """获取 NIfTI 图像的方向编码 (如 ('R', 'A', 'S'))"""
        is_path = isinstance(nii_or_path, str)
        nii = nib.load(nii_or_path) if is_path else nii_or_path
        code = nib.orientations.aff2axcodes(nii.affine)
        if is_path:
            self._close_nibabel_file(nii)
        return code

    def _create_memmap(self, output_path: str, shape: tuple, dtype=np.float32) -> Tuple[np.memmap, str]:
        """创建内存映射文件用于流式写入"""
        temp_raw = output_path.replace('.nii.gz', '.raw')
        if temp_raw == output_path:
            temp_raw += '.raw'
        mm = np.memmap(temp_raw, dtype=dtype, mode='w+', shape=shape)
        return mm, temp_raw

    def _save_from_memmap(self, temp_raw: str, output_path: str, shape: tuple,
                          affine: np.ndarray, header: nib.Nifti1Header, dtype=np.float32):
        """从内存映射文件读取并保存为标准 NIfTI 格式，随后清理临时文件"""
        readonly_mm = np.memmap(temp_raw, dtype=dtype, mode='r', shape=shape)
        nii_out = nib.Nifti1Image(readonly_mm, affine, header=header)
        nii_out.header.set_data_dtype(dtype)
        nii_out.header.set_qform(affine, code=1)
        nii_out.header.set_sform(affine, code=1)

        # 1. 执行保存 (此时会读取 memmap 数据)
        nib.save(nii_out, output_path)

        # 2. 显式解除 Nibabel 内部对 memmap 的缓存引用
        if hasattr(nii_out, 'uncache'):
            nii_out.uncache()

        # 3. 删除 Python 对象引用
        del nii_out
        del readonly_mm

        # 4. Windows 环境下强制多次垃圾回收，等待底层文件句柄释放
        import time
        for _ in range(3):
            gc.collect()
            time.sleep(0.1)

        # 5. 安全删除临时文件 (捕获 PermissionError 防止流水线崩溃)
        if os.path.exists(temp_raw):
            try:
                os.remove(temp_raw)
            except PermissionError:
                self.logger.warning(
                    f"  ⚠️ 临时文件仍被系统占用，跳过删除: {os.path.basename(temp_raw)} (不影响最终结果)")
            except Exception as e:
                self.logger.warning(f"  ⚠️ 删除临时文件失败: {e}")

    # ==========================================
    # 核心处理步骤 (严格流式实现)
    # ==========================================

    def standardize_orientation_stream(self, bold_path: str, t1w_path: str, output_path: str) -> str:
        """
        步骤 1: 空间方向编码统一
        ✅ 修复：不单纯修改头文件，使用 nibabel 底层对 4D 数据进行逐帧转置/翻转，并更新 Affine
        """
        self.logger.info(f"[1/8] 统一方向编码 (流式): {bold_path} -> T1w 标准")

        t1w_axcodes = self._get_axcodes(t1w_path)
        bold_nii = nib.load(bold_path)
        bold_axcodes = self._get_axcodes(bold_nii)

        if bold_axcodes == t1w_axcodes:
            self.logger.info("  方向已一致，直接复制文件")
            self._close_nibabel_file(bold_nii)
            shutil.copy(bold_path, output_path)
            return output_path

        self.logger.info(f"  检测到方向不一致: BOLD {bold_axcodes} vs T1w {t1w_axcodes}")
        start_ornt = orientations.axcodes2ornt(bold_axcodes)
        end_ornt = orientations.axcodes2ornt(t1w_axcodes)
        transform = orientations.ornt_transform(start_ornt, end_ornt)

        # 计算新的空间形状和 Affine
        spatial_shape = bold_nii.shape[:3]
        new_spatial_shape = tuple(spatial_shape[int(transform[i, 0])] for i in range(3))
        new_affine = orientations.inv_ornt_aff(transform, spatial_shape) @ bold_nii.affine

        n_timepoints = bold_nii.shape[3] if len(bold_nii.shape) == 4 else 1
        out_shape = new_spatial_shape + (n_timepoints,) if n_timepoints > 1 else new_spatial_shape

        mm, temp_raw = self._create_memmap(output_path, out_shape)
        dataobj = bold_nii.dataobj

        try:
            for t in range(n_timepoints):
                vol = np.asarray(dataobj[:, :, :, t] if n_timepoints > 1 else dataobj).astype(np.float32)
                # 核心：底层数据重定向
                reoriented_vol = orientations.apply_orientation(vol, transform)
                if n_timepoints > 1:
                    mm[:, :, :, t] = reoriented_vol
                else:
                    mm[:] = reoriented_vol
                del vol, reoriented_vol

            mm.flush()
        finally:
            del mm
            gc.collect()
            self._close_nibabel_file(bold_nii)

        # 准备新的 Header
        new_header = bold_nii.header.copy()
        new_header['dim'][1:4] = new_spatial_shape
        if n_timepoints > 1:
            new_header['dim'][4] = n_timepoints

        self._save_from_memmap(temp_raw, output_path, out_shape, new_affine, new_header)
        self.logger.info(f"  ✅ 方向统一完成，新方向: {t1w_axcodes}")
        return output_path

    def apply_mask_stream(self, bold_path: str, mask_path: str, output_path: str) -> str:
        """步骤 2: 掩膜配对 (流式相乘，自动处理空间维度不匹配)"""
        self.logger.info(f"[2/8] 应用脑掩膜 (流式): {mask_path}")

        bold_nii = nib.load(bold_path)
        # ✅ 提前缓存所有元数据，防止 _dataobj 被清理后无法访问
        bold_shape = bold_nii.shape
        bold_affine = bold_nii.affine.copy()
        bold_header = bold_nii.header.copy()
        spatial_shape = bold_shape[:3]

        # 1. 安全读取 Mask (3D，体积较小，可直接用 ANTs 读取)
        mask_img_ants = ants.image_read(mask_path)
        mask_shape = mask_img_ants.shape

        # 2. 检查是否需要重采样
        if spatial_shape != mask_shape:
            self.logger.warning(f"  ⚠️ 检测到 Mask 与 BOLD 空间维度不一致！(BOLD: {spatial_shape}, Mask: {mask_shape})")
            self.logger.info("  正在将 Mask 重采样至 BOLD 空间 (最近邻插值)...")

            first_frame_data = np.asarray(bold_nii.dataobj[:, :, :, 0]).astype(np.float32)
            origin_3d = list(bold_header.get_best_affine()[:3, 3])
            spacing_3d = list(bold_header.get_zooms()[:3])
            direction_3d = self._get_direction_3x3_from_nibabel(bold_nii)

            bold_ref_ants = ants.from_numpy(
                first_frame_data, origin=origin_3d, spacing=spacing_3d, direction=direction_3d
            )
            del first_frame_data

            resampled_mask_img = ants.resample_image_to_target(
                mask_img_ants, bold_ref_ants, interp_type='nearestNeighbor'
            )
            mask_data = resampled_mask_img.numpy().astype(bool)

            self._cleanup_ants_image(resampled_mask_img)
            self._cleanup_ants_image(bold_ref_ants)
        else:
            mask_data = mask_img_ants.numpy().astype(bool)

        self._cleanup_ants_image(mask_img_ants)

        # 3. 流式应用 Mask 到 4D BOLD
        n_timepoints = bold_shape[3] if len(bold_shape) == 4 else 1
        mm, temp_raw = self._create_memmap(output_path, bold_shape)
        dataobj = bold_nii.dataobj

        try:
            for t in range(n_timepoints):
                vol = np.asarray(dataobj[:, :, :, t] if n_timepoints > 1 else dataobj).astype(np.float32)
                vol[~mask_data] = 0.0
                if n_timepoints > 1:
                    mm[:, :, :, t] = vol
                else:
                    mm[:] = vol
                del vol
                if t % 50 == 0:
                    mm.flush()
                    gc.collect()
            mm.flush()
        finally:
            del mm
            gc.collect()
            self._close_nibabel_file(bold_nii)  # <--- 这里清理了 _dataobj

        # ✅ 使用提前缓存的 bold_shape, bold_affine, bold_header
        self._save_from_memmap(temp_raw, output_path, bold_shape, bold_affine, bold_header)
        self.logger.info("  ✅ 掩膜应用完成")
        return output_path

    def motion_correction_stream(self, bold_path: str, output_path: str, ref_idx: int = 0) -> str:
        """步骤 3: 头动矫正 (流式逐帧配准，避免 ANTs 4D 内存爆炸)"""
        self.logger.info(f"[3/8] 头动矫正 (流式): 参考帧 {ref_idx}")

        bold_nii = nib.load(bold_path)
        bold_shape = bold_nii.shape
        bold_affine = bold_nii.affine.copy()
        bold_header = bold_nii.header.copy()
        n_timepoints = bold_shape[3]
        #n_timepoints = bold_nii.shape[3]
        dataobj = bold_nii.dataobj

        # 提取参考帧并转为 ANTs 对象
        ref_data = np.asarray(dataobj[:, :, :, ref_idx]).astype(np.float32)
        ref_img = ants.from_numpy(ref_data, origin=list(bold_nii.header.get_best_affine()[:3, 3]),
                                  spacing=list(bold_nii.header.get_zooms()[:3]),
                                  direction=self._get_direction_3x3_from_nibabel(bold_nii))
        del ref_data

        mm, temp_raw = self._create_memmap(output_path, bold_nii.shape)

        try:
            for t in range(n_timepoints):
                vol_data = np.asarray(dataobj[:, :, :, t]).astype(np.float32)
                vol_img = ants.from_numpy(vol_data, origin=ref_img.origin,
                                          spacing=ref_img.spacing, direction=ref_img.direction)
                del vol_data

                if t == ref_idx:
                    corrected_img = vol_img
                else:
                    reg = ants.registration(fixed=ref_img, moving=vol_img, type_of_transform='Rigid', verbose=False)
                    corrected_img = reg['warpedmovout']
                    self._cleanup_ants_image(reg)

                if n_timepoints > 1:
                    mm[:, :, :, t] = corrected_img.numpy()
                else:
                    mm[:] = corrected_img.numpy()

                self._cleanup_ants_image(vol_img)
                self._cleanup_ants_image(corrected_img)

                if t % 50 == 0:
                    mm.flush()
                    gc.collect()
            mm.flush()
        finally:
            del mm
            self._cleanup_ants_image(ref_img)
            self._close_nibabel_file(bold_nii)
            gc.collect()

        self._save_from_memmap(temp_raw, output_path, bold_shape, bold_affine, bold_header)
        return output_path

    def slice_timing_correction_stream(self, bold_path: str, output_path: str,
                                       tr: float, slice_order: Union[str, List[float]] = 'ascending') -> str:
        """步骤 4: 层间时间矫正 (STC, 流式逐 Slice 插值)"""
        self.logger.info(f"[4/8] 层间时间矫正 (STC, 流式)")

        bold_nii = nib.load(bold_path)
        bold_shape = bold_nii.shape
        bold_affine = bold_nii.affine.copy()
        bold_header = bold_nii.header.copy()
        shape = bold_nii.shape
        n_slices = shape[2]
        n_timepoints = shape[3]
        dataobj = bold_nii.dataobj

        # 计算每个 Slice 的采集时间偏移
        if isinstance(slice_order, str):
            slice_times = np.zeros(n_slices)
            time_per_slice = tr / n_slices
            if slice_order == 'ascending':
                slice_times = np.arange(n_slices) * time_per_slice
            elif slice_order == 'descending':
                slice_times = np.arange(n_slices)[::-1] * time_per_slice
            elif slice_order == 'interleaved':
                slice_times[0::2] = np.arange(0, n_slices, 2) * time_per_slice
                slice_times[1::2] = np.arange(1, n_slices, 2) * time_per_slice
        else:
            slice_times = np.array(slice_order)

        target_times = np.arange(n_timepoints) * tr
        mm, temp_raw = self._create_memmap(output_path, shape)

        try:
            for z in range(n_slices):
                # 读取单个 Slice 的所有时间点 (X, Y, T)
                slice_data = np.asarray(dataobj[:, :, z, :]).astype(np.float32)
                xy_shape = slice_data.shape[:2]
                ts_data = slice_data.reshape(-1, n_timepoints)

                actual_times = target_times + slice_times[z]
                f = interp1d(actual_times, ts_data, axis=1, kind='cubic', fill_value='extrapolate')
                corrected_ts = f(target_times)

                mm[:, :, z, :] = corrected_ts.reshape(xy_shape[0], xy_shape[1], n_timepoints)
                del slice_data, ts_data, corrected_ts

                if z % 10 == 0:
                    mm.flush()
                    gc.collect()
            mm.flush()
        finally:
            del mm
            self._close_nibabel_file(bold_nii)
            gc.collect()

        self._save_from_memmap(temp_raw, output_path, bold_shape, bold_affine, bold_header)
        return output_path

    def compute_mean_stream(self, bold_path: str, output_path: str) -> str:
        """步骤 6: 平均化 (流式累加)"""
        self.logger.info(f"[6/8] BOLD 平均化 (流式)")
        bold_nii = nib.load(bold_path)
        bold_affine = bold_nii.affine.copy()
        bold_header = bold_nii.header.copy()
        n_timepoints = bold_nii.shape[3]
        dataobj = bold_nii.dataobj

        mean_data = np.zeros(bold_nii.shape[:3], dtype=np.float64)
        for t in range(n_timepoints):
            mean_data += np.asarray(dataobj[:, :, :, t]).astype(np.float64)
            if t % 50 == 0: gc.collect()

        mean_data = (mean_data / n_timepoints).astype(np.float32)
        self._close_nibabel_file(bold_nii)

        mean_nii = nib.Nifti1Image(mean_data, bold_affine, header=bold_header)
        mean_nii.header.set_data_dtype(np.float32)
        nib.save(mean_nii, output_path)
        return output_path

    def bias_field_correction_stream(self, bold_path: str, mean_bold_path: str, output_path: str) -> str:
        """步骤 5: 偏磁场矫正 (N4, 基于 Mean BOLD 计算 Bias Field 后流式应用)"""
        self.logger.info(f"[5/8] 偏磁场矫正 (N4, 流式)")

        # 1. 计算 Bias Field
        mean_img = ants.image_read(mean_bold_path)
        n4_mean_img = ants.n4_bias_field_correction(mean_img, shrink_factor=2)

        mean_np = mean_img.numpy()
        n4_np = n4_mean_img.numpy()
        bias_field = mean_np / (n4_np + 1e-6)  # 避免除以 0

        self._cleanup_ants_image(mean_img)
        self._cleanup_ants_image(n4_mean_img)

        # 2. 流式应用 Bias Field 到 4D BOLD
        bold_nii = nib.load(bold_path)
        bold_shape = bold_nii.shape
        bold_affine = bold_nii.affine.copy()
        bold_header = bold_nii.header.copy()
        n_timepoints = bold_nii.shape[3]
        dataobj = bold_nii.dataobj

        mm, temp_raw = self._create_memmap(output_path, bold_nii.shape)
        try:
            for t in range(n_timepoints):
                vol = np.asarray(dataobj[:, :, :, t]).astype(np.float32)
                corrected_vol = vol / (bias_field + 1e-6)
                mm[:, :, :, t] = corrected_vol
                del vol, corrected_vol
                if t % 50 == 0:
                    mm.flush()
                    gc.collect()
            mm.flush()
        finally:
            del mm
            self._close_nibabel_file(bold_nii)
            gc.collect()

        self._save_from_memmap(temp_raw, output_path, bold_shape, bold_affine, bold_header)
        return output_path

    def register_bold_to_t1w(self, mean_bold_path: str, t1w_path: str, output_prefix: str) -> List[str]:
        """步骤 7: 映射至原始 T1w (配准)"""
        self.logger.info(f"[7/8] BOLD -> T1w 配准")
        mean_img = ants.image_read(mean_bold_path)
        t1w_img = ants.image_read(t1w_path)

        reg = ants.registration(fixed=t1w_img, moving=mean_img, type_of_transform='Affine', verbose=False)

        transform_paths = []
        for tf in reg['fwdtransforms']:
            if tf and Path(tf).exists():
                target_path = f"{output_prefix}_{Path(tf).name}"
                shutil.copy(tf, target_path)
                transform_paths.append(target_path)

        self._cleanup_ants_image(mean_img)
        self._cleanup_ants_image(t1w_img)
        self._cleanup_ants_image(reg.get('warpedmovout'))
        gc.collect()

        return transform_paths

    def apply_transforms_to_template_stream(self, bold_path: str, template_path: str,
                                            transformlist: List[str], output_path: str) -> str:
        """步骤 8: 应用 T1w Warp 映射至模板空间 (流式)"""
        self.logger.info(f"[8/8] 映射至模板空间 (流式)")

        template_img = ants.image_read(template_path)
        bold_nii = nib.load(bold_path)
        n_timepoints = bold_nii.shape[3]
        dataobj = bold_nii.dataobj

        # 模板空间形状
        out_shape = template_img.shape + (n_timepoints,)
        mm, temp_raw = self._create_memmap(output_path, out_shape)

        try:
            for t in range(n_timepoints):
                vol_data = np.asarray(dataobj[:, :, :, t]).astype(np.float32)
                vol_img = ants.from_numpy(vol_data, origin=list(bold_nii.header.get_best_affine()[:3, 3]),
                                          spacing=list(bold_nii.header.get_zooms()[:3]),
                                          direction=self._get_direction_3x3_from_nibabel(bold_nii))
                del vol_data

                warped_img = ants.apply_transforms(
                    fixed=template_img, moving=vol_img,
                    transformlist=transformlist, interpolator='linear', verbose=False
                )

                mm[:, :, :, t] = warped_img.numpy()
                self._cleanup_ants_image(vol_img)
                self._cleanup_ants_image(warped_img)

                if t % 20 == 0:
                    mm.flush()
                    gc.collect()
            mm.flush()
        finally:
            del mm
            self._cleanup_ants_image(template_img)
            self._close_nibabel_file(bold_nii)
            gc.collect()

        # 保存为 NIfTI (使用模板的 Affine 和 Header)
        header = nib.Nifti1Header()
        header.set_data_dtype(np.float32)
        header['pixdim'][1:4] = template_img.spacing
        self._save_from_memmap(temp_raw, output_path, out_shape, template_img.direction, header)
        return output_path

    def _get_direction_3x3_from_nibabel(self, nii):
        """从 nibabel 提取 3x3 方向矩阵"""
        affine = nii.affine
        zooms = nii.header.get_zooms()[:3]
        rotation = affine[:3, :3].copy()
        for i in range(3):
            if zooms[i] > 1e-10:
                rotation[:, i] /= zooms[i]
        return rotation

    # ==========================================
    # 主控 Pipeline
    # ==========================================

    def process_bold_pipeline(
        self,
        bold_path: str,
        t1w_path: str,
        mask_path: str,
        template_path: str,
        t1_to_template_transforms: List[str], # [Warp.nii.gz, Affine.mat]
        output_dir: str,
        tr: float = 2.0,
        slice_order: Union[str, List[float]] = 'ascending',
        progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict:
        """
        执行完整的兔脑 BOLD 处理流水线
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        self.logger.info("="*40)
        self.logger.info("启动兔脑 fMRI BOLD 严格流式处理流水线")
        self.logger.info("="*40)

        results = {"success": True, "outputs": {}, "steps_completed": []}
        temp_files = []

        try:
            def cb(pct, msg):
                if progress_callback: progress_callback(pct, msg)

            # 1. 方向统一
            cb(5, "步骤 1/8: 统一方向编码...")
            p_bold_reorient = str(output_dir / "01_bold_reoriented.nii.gz")
            self.standardize_orientation_stream(bold_path, t1w_path, p_bold_reorient)
            temp_files.append(p_bold_reorient)
            results["steps_completed"].append("orientation")

            # 2. 掩膜配对
            cb(15, "步骤 2/8: 掩膜配对...")
            p_bold_masked = str(output_dir / "02_bold_masked.nii.gz")
            self.apply_mask_stream(p_bold_reorient, mask_path, p_bold_masked)
            temp_files.append(p_bold_masked)
            results["steps_completed"].append("masking")

            # 3. 头动矫正
            cb(25, "步骤 3/8: 头动矫正...")
            p_bold_mc = str(output_dir / "03_bold_mc.nii.gz")
            self.motion_correction_stream(p_bold_masked, p_bold_mc)
            temp_files.append(p_bold_mc)
            results["steps_completed"].append("motion_correction")

            # 4. 层间时间矫正
            cb(40, "步骤 4/8: 层间时间矫正...")
            p_bold_stc = str(output_dir / "04_bold_stc.nii.gz")
            self.slice_timing_correction_stream(p_bold_mc, p_bold_stc, tr, slice_order)
            temp_files.append(p_bold_stc)
            results["steps_completed"].append("stc")

            # 5. 平均化 (为 N4 准备)
            cb(50, "步骤 5/8: 计算平均图...")
            p_bold_mean = str(output_dir / "05_bold_mean.nii.gz")
            self.compute_mean_stream(p_bold_stc, p_bold_mean)
            results["outputs"]["mean_bold"] = p_bold_mean
            results["steps_completed"].append("mean")

            # 6. 偏磁场矫正
            cb(60, "步骤 6/8: 偏磁场矫正 (N4)...")
            p_bold_n4 = str(output_dir / "06_bold_n4.nii.gz")
            self.bias_field_correction_stream(p_bold_stc, p_bold_mean, p_bold_n4)
            temp_files.append(p_bold_n4)
            results["steps_completed"].append("n4")

            # 7. BOLD -> T1w 配准
            cb(75, "步骤 7/8: BOLD 到 T1w 配准...")
            transform_prefix = str(output_dir / "07_bold_to_t1w")
            bold2t1w_transforms = self.register_bold_to_t1w(p_bold_mean, t1w_path, transform_prefix)
            results["outputs"]["bold2t1w_transforms"] = bold2t1w_transforms
            results["steps_completed"].append("registration")

            # 8. 映射至模板空间
            cb(85, "步骤 8/8: 映射至模板空间...")
            p_bold_template = str(output_dir / "08_bold_in_template_space.nii.gz")
            # 组合变换链: Template <- T1w <- BOLD
            full_transformlist = t1_to_template_transforms + bold2t1w_transforms
            self.apply_transforms_to_template_stream(p_bold_n4, template_path, full_transformlist, p_bold_template)
            results["outputs"]["bold_in_template"] = p_bold_template
            results["steps_completed"].append("template_mapping")

            cb(100, "处理完成")
            self.logger.info("✅ 流水线执行成功")

        except Exception as e:
            results["success"] = False
            results["error"] = str(e)
            self.logger.error(f"❌ 流水线中断: {e}", exc_info=True)
            if progress_callback: progress_callback(100, f"失败: {e}")

        finally:
            self.logger.info("清理中间临时文件...")
            for tf in temp_files:
                if os.path.exists(tf):
                    try: os.remove(tf)
                    except: pass
            gc.collect()

        return results

FunctionalProcessor = RabbitFunctionalProcessor