"""
BIDS 结构文件组织工具
"""
from pathlib import Path
import shutil
from typing import Dict, List
from erp.utils.file_registry import FileRegistry, FileType


class BIDSOrganizer:
    """BIDS 结构组织者"""

    @staticmethod
    def get_bids_structure(registry: FileRegistry) -> Dict[str, Dict[str, List]]:
        """
        生成类 BIDS 结构
        返回: {subject_id: {session_id: {file_type: [file_paths]}}}
        """
        structure = {}

        for record in registry.get_all_files():
            subject = record.subject_id
            session = record.session_id
            file_type = record.file_type.value

            if subject not in structure:
                structure[subject] = {}
            if session not in structure[subject]:
                structure[subject][session] = {}
            if file_type not in structure[subject][session]:
                structure[subject][session][file_type] = []

            structure[subject][session][file_type].append(str(record.file_path))

        return structure

    @staticmethod
    def generate_bids_path(subject: str, session: str, file_type: str,
                           index: int = 0, suffix: str = "") -> str:
        """
        生成 BIDS 格式的文件路径
        例如: sub-MOUSE001/ses-01/anat/sub-MOUSE001_ses-01_T1w.nii.gz
        """
        # 映射文件类型到 BIDS 目录
        type_to_dir = {
            "T1w": "anat",
            "T2w": "anat",
            "BOLD": "func",
            "DWI": "dwi",
            "Other": "misc"
        }

        directory = type_to_dir.get(file_type, "misc")
        filename = f"{subject}_{session}_{file_type}"
        if suffix:
            filename += f"_{suffix}"
        if index > 0:
            filename += f"-{index}"

        return f"{directory}/{filename}.nii.gz"

    @staticmethod
    def export_to_bids(registry: FileRegistry, output_dir: str,
                       progress_callback=None) -> Dict[str, str]:
        """
        将文件按 BIDS 结构导出到指定目录
        返回: {原路径: 新路径}
        """
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        structure = BIDSOrganizer.get_bids_structure(registry)
        copied_files = {}
        total_files = sum(
            len(files)
            for sessions in structure.values()
            for file_types in sessions.values()
            for files in file_types.values()
        )

        current = 0
        for subject, sessions in structure.items():
            for session, file_types in sessions.items():
                for file_type, file_paths in file_types.items():
                    for idx, src_path in enumerate(file_paths):
                        # 生成目标路径
                        bids_path = BIDSOrganizer.generate_bids_path(
                            f"sub-{subject}",
                            f"ses-{session}",
                            file_type,
                            index=idx if len(file_paths) > 1 else 0
                        )
                        dest_path = output_path / bids_path
                        dest_path.parent.mkdir(parents=True, exist_ok=True)

                        # 复制文件
                        try:
                            shutil.copy2(src_path, dest_path)
                            copied_files[src_path] = str(dest_path)
                        except Exception as e:
                            print(f"❌ 复制失败 {src_path}: {e}")

                        current += 1
                        if progress_callback:
                            progress_callback(current, total_files, f"复制: {Path(src_path).name}")

        return copied_files
