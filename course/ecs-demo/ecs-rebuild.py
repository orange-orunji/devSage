"""在 ECS 的 opsdesk-ecs 部署目录运行，可在网页终端断开后继续。"""
import fcntl
import hashlib
import os
from pathlib import Path
import subprocess
import sys

PROJECT = Path("/root/opsdesk-lite/opsdesk-ecs")
NAME = "torch-2.11.0+cpu-cp311-cp311-manylinux_2_28_x86_64.whl"
SIZE = 190218265
SHA256 = "8a56a8c95531ef0e454510ba8bbd9d11dc7a9000337265210b10f6bfeacdd485"
SOURCES = (
    "https://mirrors.aliyun.com/pytorch-wheels/cpu/",
    "https://mirrors.nju.edu.cn/pytorch/whl/cpu/",
    "https://download-r2.pytorch.org/whl/cpu/",
)
INDEX = "https://mirrors.aliyun.com/pypi/simple"
COMPOSE = ["docker", "compose", "-f", "compose.ecs.yaml"]


def verified(path):
    if not path.is_file() or path.stat().st_size != SIZE:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == SHA256


def prepare_wheel(cache):
    wheel = cache / NAME
    if wheel.exists():
        if not verified(wheel):
            sys.exit("已有 wheel 校验失败，请检查 " + str(wheel))
        print("已复用 CPU wheel，SHA-256 校验通过。", flush=True)
        return

    part = wheel.with_suffix(".whl.part")
    for base in SOURCES:
        offset = part.stat().st_size if part.exists() else 0
        if offset >= SIZE:
            break
        print(f"从 {base} 下载 CPU wheel，已有 {offset}/{SIZE} 字节。", flush=True)
        subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error",
                        "--connect-timeout", "15", "--speed-limit", "8192",
                        "--speed-time", "60", "--retry", "2", "--continue-at", "-",
                        "--output", str(part), base + NAME.replace("+", "%2B")])
    if not verified(part):
        if part.exists() and part.stat().st_size >= SIZE:
            sys.exit("wheel 校验失败，已保留 .part。请检查并移开错误文件后重试。")
        sys.exit("wheel 下载未完成，重跑本脚本将继续下载。")
    part.rename(wheel)
    print("CPU wheel 下载完成并通过官方 SHA-256 校验。", flush=True)


def build_recipe(source):
    # 保持先前构建中 ECR / Debian 两层的指令内容，便于 BuildKit 复用缓存。
    text = source.replace("FROM node:", "FROM public.ecr.aws/docker/library/node:")
    text = text.replace("FROM python:", "FROM public.ecr.aws/docker/library/python:")
    apt = 'RUN sed -i "s@http://deb.debian.org/@https://mirrors.aliyun.com/@g" /etc/apt/sources.list.d/debian.sources'
    text = text.replace("RUN apt-get update", apt + "\nRUN apt-get update")
    start = text.index("RUN pip install --no-cache-dir --user --index-url https://download.pytorch.org/whl/cpu")
    end = text.index("    && pip check", start) + len("    && pip check")
    mount = "--mount=type=cache,id=opsdesk-pip-cp311,target=/root/.cache/pip"
    install = f"python -m pip install --index-url {INDEX} --user"
    replacement = (
        f"RUN --mount=type=bind,from=opsdesk_wheels,target=/wheels {mount} "
        f"{install} /wheels/{NAME}\n"
        f"RUN {mount} echo 'torch==2.11.0+cpu' > /tmp/cpu-constraints.txt "
        f"&& {install} -c /tmp/cpu-constraints.txt -r requirements.txt && python -m pip check"
    )
    return (text[:start] + replacement + text[end:]).encode()


def main():
    os.chdir(PROJECT)
    with Path(".ecs-rebuild.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("已有恢复任务正在运行。")
        subprocess.run(COMPOSE + ["config", "--quiet"], check=True)
        recipe = build_recipe(Path("src/Dockerfile").read_text(encoding="utf-8"))
        cache = Path(".ecs-wheels")
        cache.mkdir(exist_ok=True)
        prepare_wheel(cache)
        print("开始构建 API 镜像。", flush=True)
        subprocess.run(["docker", "buildx", "build", "--load", "--progress=plain",
                        "--build-context", f"opsdesk_wheels={cache.resolve()}",
                        "-t", "opsdesk-ecs-api", "-f", "-", "./src"],
                       input=recipe, check=True)
        subprocess.run(COMPOSE + ["up", "-d", "--no-build", "--pull", "never", "--wait"], check=True)
        subprocess.run(["curl", "--fail", "--show-error", "--silent",
                        "http://127.0.0.1:8001/health"], check=True)
        print("\n部署完成，健康检查通过。", flush=True)


if __name__ == "__main__":
    main()
