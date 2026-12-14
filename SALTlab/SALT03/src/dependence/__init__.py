"""Sample Dependence：并发数与平均唯一性，按配置计算。Part1 不生成产物，供 eda 与之后的模型阶段使用。"""

from .uniqueness import UNIQUENESS, uniqueness

__all__ = ["UNIQUENESS", "uniqueness"]
