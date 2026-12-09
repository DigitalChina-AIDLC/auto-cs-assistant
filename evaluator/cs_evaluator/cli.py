"""命令行入口（BR6.4）：参数解析与校验、退出码 0（全部通过）、1（有用例没通过）、2（无法运行）。"""

from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path
from typing import TextIO
from urllib.parse import urlsplit

from .client import Client
from .dataset import DatasetError, load_dataset, load_fixtures
from .report import render_console, write_result_file
from .runner import PreflightError, run_all

EXIT_OK, EXIT_FAILED, EXIT_CANNOT_RUN = 0, 1, 2
ENV_BASE_URL = "CS_BASE_URL"
DEFAULT_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT = 30.0
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

_PACK = Path(__file__).resolve().parents[2] / "汽车行业智能客服系统" / "汽车行业智能客服系统资料包"
DEFAULT_DATASET = _PACK / "04-黄金数据集" / "黄金数据集.json"
DEFAULT_FIXTURES = _PACK / "03-实现资料" / "业务样本.json"


class UsageError(Exception):
    """参数不合法，退出码 2。"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m cs_evaluator", description="黄金数据集评测：经 HTTP 在后端上逐例运行并核对"
    )
    parser.add_argument("--base-url", default=None, help=f"后端地址（环境变量 {ENV_BASE_URL}）")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET), help="黄金数据集 JSON")
    parser.add_argument("--fixtures", default=str(DEFAULT_FIXTURES), help="业务样本 JSON（只读）")
    parser.add_argument("--cases", default=None, help="逗号分隔的用例编号，默认核心 20 例")
    parser.add_argument("--repeat", default="1", help="每例重复次数（整数，至少 1）")
    parser.add_argument(
        "--timeout", default=str(int(DEFAULT_TIMEOUT)), help="每个请求的等待上限（秒）"
    )
    parser.add_argument("--output", default=None, help="完整结果 JSON 的路径；不指定则不写文件")
    return parser


def parse_repeat(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise UsageError(f"--repeat 必须是整数：{text}") from None
    if value < 1:
        raise UsageError(f"--repeat 必须不小于 1：{text}")
    return value


def parse_timeout(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise UsageError(f"--timeout 必须是正数：{text}") from None
    if not math.isfinite(value) or value <= 0:
        raise UsageError(f"--timeout 必须是正数：{text}")
    return value


def resolve_base_url(cli_value: str | None, environ: dict[str, str] | None = None) -> str:
    """命令行优先，其次环境变量，最后默认值；带账号口令的地址拒绝运行（NFR6.1）。"""
    env = os.environ if environ is None else environ
    raw = cli_value if cli_value else (env.get(ENV_BASE_URL) or DEFAULT_BASE_URL)
    try:
        parts = urlsplit(raw)
        username, password, hostname = parts.username, parts.password, parts.hostname
    except ValueError:
        raise UsageError("后端地址格式无效") from None
    if username is not None or password is not None or "@" in parts.netloc:
        raise UsageError("后端地址不能带账号口令（用户:口令@主机）")
    if parts.scheme not in ("http", "https") or not hostname:
        raise UsageError("后端地址必须是 http 或 https 开头的地址")
    return raw.rstrip("/")


def is_local(base_url: str) -> bool:
    return (urlsplit(base_url).hostname or "").lower() in LOCAL_HOSTS


def parse_cases(text: str | None) -> list[str] | None:
    if text is None:
        return None
    return [item.strip() for item in text.split(",") if item.strip()]


def main(
    argv: list[str] | None = None, *, out: TextIO | None = None, err: TextIO | None = None
) -> int:
    out = out or sys.stdout
    err = err or sys.stderr
    reconfigure = getattr(out, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(errors="replace")
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else EXIT_CANNOT_RUN

    try:
        repeat = parse_repeat(args.repeat)
        timeout = parse_timeout(args.timeout)
        base_url = resolve_base_url(args.base_url)
        dataset = load_dataset(args.dataset, parse_cases(args.cases))
        fixtures = load_fixtures(args.fixtures)
    except (UsageError, DatasetError) as exc:
        print(f"错误：{exc}", file=err)
        return EXIT_CANNOT_RUN

    if not is_local(base_url):
        print(f"警告：后端 {base_url} 不是本机地址：重置会清空该后端的会话与工单", file=out)

    def progress(line: str) -> None:
        print(line, file=out, flush=True)

    try:
        run, unregistered = run_all(
            dataset, fixtures, Client(base_url, timeout), repeat=repeat, progress=progress
        )
        print(render_console(run, unregistered), file=out, end="")
        if args.output:
            warning = write_result_file(run, args.output)
            if warning:
                print(f"警告：{warning}", file=err)
            else:
                print(f"结果文件：{args.output}", file=out)
    except PreflightError as exc:
        print(f"错误：{exc}", file=err)
        return EXIT_CANNOT_RUN
    except Exception as exc:  # 兜底：未预料的错误按"无法运行"处理，不与"有用例没通过"混淆
        print(
            f"错误：评测过程中出现未预料的错误（{type(exc).__name__}：{exc}），没有得出结论",
            file=err,
        )
        return EXIT_CANNOT_RUN
    return EXIT_OK if all(r.passed for r in run.results) else EXIT_FAILED
