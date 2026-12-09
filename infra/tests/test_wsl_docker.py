"""WSL Docker 包装程序测试：不真正调用 WSL。"""

from scripts import wsl_docker


def test_windows_path_rewritten():
    assert (
        wsl_docker.convert_arg(r"D:\git_repo\auto-cs-assistant")
        == "/mnt/d/git_repo/auto-cs-assistant"
    )
    assert wsl_docker.convert_arg("C:/x/y") == "/mnt/c/x/y"


def test_only_path_argument_changes():
    cmd = wsl_docker.build_command(["build", "-f", r"D:\x\Dockerfile", r"D:\x"])
    assert cmd == ["wsl", "--exec", "docker", "build", "-f", "/mnt/d/x/Dockerfile", "/mnt/d/x"]


def test_non_path_arguments_kept():
    args = ["build", "--platform", "linux/amd64", "-t", "auto-cs-demo:local"]
    assert wsl_docker.build_command(args)[3:] == args


def test_linux_and_relative_paths_unchanged():
    for arg in ("/mnt/d/x", "./Dockerfile", "relative/dir", "123456789012.dkr.ecr/x:y"):
        assert wsl_docker.convert_arg(arg) == arg


def test_exit_code_passthrough(monkeypatch):
    seen = {}

    def fake_call(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["kwargs"] = kwargs
        return 3

    monkeypatch.setattr(wsl_docker.shutil, "which", lambda name: "wsl.exe")
    monkeypatch.setattr(wsl_docker.subprocess, "call", fake_call)
    assert wsl_docker.main(["ps"]) == 3
    assert seen["cmd"] == ["wsl", "--exec", "docker", "ps"]


def test_argument_with_space_stays_one_argument():
    cmd = wsl_docker.build_command(["build", "--label", "a b c", "-t", "x"])
    assert "a b c" in cmd
    assert cmd.count("--label") == 1 and cmd[cmd.index("--label") + 1] == "a b c"


def test_exec_is_used():
    cmd = wsl_docker.build_command(["ps"])
    assert cmd[:3] == ["wsl", "--exec", "docker"]


def test_key_value_windows_path_rewritten():
    assert wsl_docker.convert_arg(r"src=D:\x") == "src=/mnt/d/x"
    assert wsl_docker.convert_arg(r"--file=D:\x\Dockerfile") == "--file=/mnt/d/x/Dockerfile"
    assert wsl_docker.convert_arg("--tag=name:v1") == "--tag=name:v1"
    assert wsl_docker.convert_arg("--label=a=b") == "--label=a=b"
    cmd = wsl_docker.build_command(["buildx", r"--config=C:\Users\x\.docker"])
    assert cmd[-1] == "--config=/mnt/c/Users/x/.docker"


def test_login_password_stdin_passes_through_with_inherited_streams(monkeypatch):
    seen = {}

    def fake_call(cmd, **kwargs):
        seen["cmd"] = cmd
        seen["kwargs"] = kwargs
        return 0

    monkeypatch.setattr(wsl_docker.shutil, "which", lambda name: "wsl.exe")
    monkeypatch.setattr(wsl_docker.subprocess, "call", fake_call)
    args = ["login", "--username", "AWS", "--password-stdin", "123.dkr.ecr.us-east-1.amazonaws.com"]
    assert wsl_docker.main(args) == 0
    assert seen["cmd"] == ["wsl", "--exec", "docker", *args]
    # 不设置 stdin、stdout、stderr（不用管道、不捕获），子进程继承当前进程的标准流。
    for key in ("stdin", "stdout", "stderr", "input", "capture_output"):
        assert key not in seen["kwargs"]


def test_missing_wsl_gives_one_line_chinese_error(monkeypatch, capsys):
    monkeypatch.setattr(wsl_docker.shutil, "which", lambda name: None)
    assert wsl_docker.main(["ps"]) != 0
    err = capsys.readouterr().err
    assert len(err.strip().splitlines()) == 1
    assert "wsl" in err and "错误" in err


def test_drive_only_argument():
    assert wsl_docker.convert_arg("D:") == "/mnt/d"
