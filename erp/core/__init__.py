"""
核心功能模块
"""
from erp.core.converter import DICOMConverter
from erp.core.processor import StructuralProcessor
#from erp.core.functional import FunctionalProcessor
from erp.core.functional_v2 import FunctionalProcessorV2

__all__ = ['DICOMConverter',
           'StructuralProcessor',
           #'FunctionalProcessor'
           'FunctionalProcessorV2']