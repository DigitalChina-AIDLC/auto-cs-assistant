"""autocs_evaluator：U5 黄金数据集评测器（库加命令行 `python -m autocs_evaluator`）。

加载黄金数据集（BR1），按用例装配 U4 编排器并逐回合运行（BR2），做回合断言、全局断言和
最终状态断言（BR3），支持重跑与不稳定判定、基线表和脱敏 trace（BR4），区分离线与在线模式（BR5）。
只有本单元读取黄金数据集，包内不含任何数据集文件。覆盖需求 FR11.1、FR11.2。
"""

from autocs_evaluator.dataset import DatasetError, load_dataset
from autocs_evaluator.models import EvaluationRun, GoldenDataset
from autocs_evaluator.runner import RunOptions, run_evaluation

__all__ = [
    "DatasetError",
    "EvaluationRun",
    "GoldenDataset",
    "RunOptions",
    "load_dataset",
    "run_evaluation",
]
