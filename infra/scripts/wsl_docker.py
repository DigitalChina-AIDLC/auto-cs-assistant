"""WSL Docker 包装程序：在 Windows 上通过 `wsl --exec docker` 调用 WSL 2 里的 Docker。

CDK 通过环境变量 CDK_DOCKER 指向 wsl-docker.cmd 即可使用本机没有的 docker 命令。
- 把参数里的 Windows 绝对路径（X:\\... 或 X:/...，含等号后面的路径）改写成 /mnt/x/...，
  其余参数原样保留。
- 标准输入、输出、错误直接继承，`docker login --password-stdin` 的令牌经标准输入传入，
  不落盘，也不进命令行参数。
- 返回 docker 的退出码；找不到 wsl 时输出一行中文错误并以非零退出码结束。
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys

_WIN_PATH = re.compile(r"^([A-Za-z]):[\\/](.*)$")
_WIN_DRIVE_ONLY = re.compile(r"^([A-Za-z]):$")
# 第一个等号之前是前缀，等号之后以 Windows 绝对路径开头。
_KEY_VALUE_PATH = re.compile(r"^([^=]*=)([A-Za-z]:[\\/].*)$")


def convert_arg(arg: str) -> str:
    """把一个参数里的 Windows 绝对路径改成 /mnt/<盘符>/...；不是路径则原样返回。

    也处理 `key=D:\\path`、`--file=D:\\x\\Dockerfile` 这类等号后面的路径，保留等号及其前缀。
    """
    prefixed = _KEY_VALUE_PATH.match(arg)
    if prefixed:
        prefix, path = prefixed.groups()
        return prefix + convert_arg(path)
    match = _WIN_PATH.match(arg)
    if match:
        drive, rest = match.groups()
        return f"/mnt/{drive.lower()}/" + rest.replace("\\", "/")
    drive_only = _WIN_DRIVE_ONLY.match(arg)
    if drive_only:
        return f"/mnt/{drive_only.group(1).lower()}"
    return arg


def build_command(args: list[str]) -> list[str]:
    # --exec 直接执行 docker，不经 WSL 默认 shell 重新解析，带空格的参数保持为一个参数。
    return ["wsl", "--exec", "docker", *[convert_arg(a) for a in args]]


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if shutil.which("wsl") is None:
        print("错误：找不到 wsl 命令，请先安装并启用 WSL 2。", file=sys.stderr)
        return 127
    return subprocess.call(build_command(args))


if __name__ == "__main__":
    sys.exit(main())
