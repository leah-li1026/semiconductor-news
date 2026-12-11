# -*- coding: utf-8 -*-
"""每周一本地备份更新（GitHub Actions 的兜底）。

每周一无条件本地抓取一次并推送（同日重复抓取会覆盖当日快照，不重复追加）。
这样即使 Actions 上立创商城抓取被风控拦截，阻容感历史也能持续积累。
由 Windows 计划任务 SemiconductorNewsWeeklyUpdate 每周一 12:07 调起
（weekly_auto_update.bat -> 本脚本）。
"""
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(r"C:\Users\lwjin\Desktop\semiconductor-news")
LOG = REPO / "weekly_auto_update.log"


def log(msg: str) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run(cmd: list) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, cwd=REPO, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )


def main() -> int:
    log("===== 每周一自动更新开始 =====")

    log("运行 update_prices.py ...")
    run([sys.executable, "update_prices.py"])
    log("运行 update_passive.py ...")
    run([sys.executable, "update_passive.py"])
    log("运行 build_metrics.py ...")
    run([sys.executable, "build_metrics.py"])

    run(["git", "add", "index.html", "passive_history.json",
         "_storage_history.json", "_analysis_data.json", "metrics.json"])
    diff = run(["git", "diff", "--cached", "--quiet"])
    if diff.returncode == 0:
        log("抓取完成但无数据变更，结束")
        return 0

    stamp = datetime.now().strftime("%Y-%m-%d")
    run(["git", "commit", "-m", f"chore: 每周一本地备份更新价格数据 {stamp}"])
    log("已提交，准备推送 ...")

    run(["git", "pull", "--rebase", "origin", "master"])
    push = run(["git", "push", "origin", "master"])
    if push.returncode == 0:
        log("推送成功，GitHub Pages 将在 1 分钟内更新")
    else:
        log(f"推送失败: {push.stderr.strip() or push.stdout.strip()}")
        log("请检查 git 账号是否有 leah-li1026/semiconductor-news 的写权限")
        return 1

    log("===== 每周一自动更新完成 =====")
    return 0


if __name__ == "__main__":
    sys.exit(main())
