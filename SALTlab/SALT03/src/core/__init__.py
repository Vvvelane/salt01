"""SALT03 公共层：固定约定与时间划分（``config``）、产物位置与读取（``outputs``）、分布统计格式（``stats``）。

Part1：market → es → gap → label → event，各模块只计算；产物由各品种 ``pipeline.ipynb`` 写入。
"""

from .config import CODE_VERSION, CONFIGS, ES_TIERS, LABEL_TYPE, load_config, period, products, window
from .outputs import label_set_name, output_dir, product_dir, read_output, read_params
from .stats import dist, dist_table

__all__ = [
    "CODE_VERSION", "CONFIGS", "ES_TIERS", "LABEL_TYPE", "dist", "dist_table", "label_set_name", "load_config",
    "output_dir", "period", "product_dir", "products", "read_output", "read_params", "window",
]
