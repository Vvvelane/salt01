"""命令行：在 ``salt01`` 下 ``uv run python -m pipeline <命令> [品种 ...]``，品种默认全部研究品种（config scope）。

- ``scaffold [--overwrite]``：生成各品种 ``pipeline.ipynb``（已有文件默认不覆盖，覆盖会丢掉第一格里改过的参数）；
- ``run [--workers N]``：执行各品种 ``pipeline.ipynb``（原地保存输出，每个品种跑完关闭内核）；默认串行，``--workers`` 按品种并行。
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed

from core import load_config, products

from .execute import run_product
from .scaffold import scaffold


def main() -> None:
    parser = argparse.ArgumentParser(prog="pipeline")
    parser.add_argument("command", choices=["scaffold", "run"])
    parser.add_argument("products", nargs="*", help="EXCHANGE.CODE，默认全部研究品种")
    parser.add_argument("--overwrite", action="store_true", help="scaffold：覆盖已有 notebook")
    parser.add_argument("--workers", type=int, default=1, help="run：按品种并行的进程数（默认 1 = 串行）")
    args = parser.parse_args()
    targets = args.products or products(load_config())
    if args.command == "scaffold":
        for path in scaffold(targets, overwrite=args.overwrite):
            print(path)
        return
    if args.workers <= 1:
        for product_id in targets:
            print(run_product(product_id), flush=True)
        return
    failed = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(run_product, p): p for p in targets}
        for job in as_completed(jobs):
            try:
                print(job.result(), flush=True)
            except Exception as e:  # 一个品种失败不影响其他品种，最后汇总
                failed.append(jobs[job])
                print(f"{jobs[job]} 失败：{e}", flush=True)
    if failed:
        raise SystemExit(f"失败 {len(failed)} 个：{' '.join(failed)}")



if __name__ == "__main__":
    main()
