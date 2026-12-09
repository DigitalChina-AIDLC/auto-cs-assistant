"""命令行入口：python -m autocs_evaluator。

实现：functional-spec.md“对外接口”（--dataset、--suite、--case、--repeat、--mode、--out）、
BR4.5（退出码 0 全部通过，1 有失败、不稳定或降级，2 数据集、参数、配置或输出错误）、BR1.2、
BR5.1（在线模式缺配置时退出码 2，不降级为离线）、NFR3.1（控制台输出同样经过统一脱敏函数，
异常只输出错误码和字段路径）。对应 FR11.1、FR11.2。
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Mapping, Sequence
from pathlib import Path

from autocs_conversation.inference import default_inference
from autocs_evaluator.assemble import AssemblyFactory, ConfigError, make_factory
from autocs_evaluator.dataset import DatasetError, load_dataset, select_cases
from autocs_evaluator.global_checks import load_profile
from autocs_evaluator.ids import make_run_id
from autocs_evaluator.masking import mask_text_for_output, safe_error
from autocs_evaluator.models import EvaluationRun
from autocs_evaluator.report import OutputError, exit_code_for, write_outputs
from autocs_evaluator.runner import RunOptions, run_evaluation
from autocs_rules import load_lexicon, load_rules

EXIT_OK, EXIT_FAILED, EXIT_ERROR = 0, 1, 2


def _say(line: str) -> None:
    print(mask_text_for_output(line))


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("必须大于 0")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="autocs_evaluator", description="黄金数据集评测器")
    parser.add_argument("--dataset", required=True, help="黄金数据集 JSON 文件路径")
    parser.add_argument("--suite", default="CORE", help="套件，本期只接受 CORE")
    parser.add_argument("--case", action="append", default=[], help="只运行指定用例，可重复")
    parser.add_argument("--repeat", type=_positive_int, default=1, help="每个用例重跑次数")
    parser.add_argument("--mode", choices=("offline", "live"), default="offline")
    parser.add_argument("--out", default=None, help="输出目录，默认 eval-out/<run_id>")
    return parser


def _summary_lines(run: EvaluationRun, out_dir: Path) -> list[str]:
    s = run.summary
    lines = [
        f"run_id={run.run_id} mode={run.mode} dataset={run.dataset_id}",
        f"executed={s.executed} passed={s.passed} failed={len(s.failed_cases)} "
        f"unstable={len(s.unstable_cases)} degraded_turns={s.degraded_turns}",
        f"latency_p50_ms={s.latency_p50_ms} latency_p95_ms={s.latency_p95_ms}",
    ]
    lines += [f"failed {item.case_id}: {item.first_failure}" for item in s.failed_cases]
    lines.append(f"output={out_dir}")
    return lines


def main(
    argv: Sequence[str] | None = None,
    *,
    factory: AssemblyFactory | None = None,
    environ: Mapping[str, str] | None = None,
) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else EXIT_ERROR
    if (os.environ if environ is None else environ).get("AUTOCS_FIXTURE", "").strip():
        # 黄金数据集只对应 cs_ops_v1.json；演示夹具会让期望值失效。
        _say("错误：评测时不能设置 AUTOCS_FIXTURE（演示夹具与黄金数据集不对应）")
        return EXIT_ERROR
    run_id = make_run_id()
    out_dir = Path(args.out) if args.out else Path("eval-out") / run_id
    try:
        dataset = load_dataset(args.dataset)
        select_cases(dataset, args.suite, args.case)
        if factory is None:
            factory, inference = make_factory(args.mode, environ)
        else:
            inference = default_inference()
    except (DatasetError, ConfigError) as exc:
        _say(f"错误：{safe_error(exc)}")
        return EXIT_ERROR
    except Exception as exc:
        _say(f"错误：{safe_error(exc)}")
        return EXIT_ERROR
    try:
        rules = load_rules()
        options = RunOptions(
            run_id=run_id,
            inference=inference,
            rule_version=rules.version,
            lexicon_version=load_lexicon(rules=rules).lexicon_version,
            mode=args.mode,
            repeats=args.repeat,
            suite=args.suite,
            case_ids=tuple(args.case),
        )
        profile = load_profile()
        run = run_evaluation(dataset, options, factory, profile=profile)
        write_outputs(run, out_dir, profile.secrets)
    except OutputError as exc:
        _say(f"错误：{safe_error(exc)}")
        return EXIT_ERROR
    except Exception as exc:
        _say(f"错误：{safe_error(exc)}")
        return EXIT_ERROR
    for line in _summary_lines(run, out_dir):
        _say(line)
    return exit_code_for(run)
