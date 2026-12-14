"""串行执行一个 notebook 并原地保存输出（jupyter_client；工作目录为 notebook 所在目录，跑完关闭内核）。

出错时保存已执行到的输出并抛出异常，后面的格不再执行。
"""

from __future__ import annotations

import time
from pathlib import Path

import nbformat
from jupyter_client.manager import KernelManager


def execute(path: Path, timeout: int = 3600) -> None:
    nb = nbformat.read(path, as_version=4)
    km = KernelManager(kernel_name="python3")
    km.start_kernel(cwd=str(path.parent))
    kc = km.client()
    kc.start_channels()
    error = None
    try:
        kc.wait_for_ready(timeout=120)
        for cell in nb.cells:
            if cell.cell_type != "code":
                continue
            msg_id = kc.execute(cell.source)
            cell.outputs = []
            while True:
                msg = kc.get_iopub_msg(timeout=timeout)
                if msg["parent_header"].get("msg_id") != msg_id:
                    continue
                kind, content = msg["msg_type"], msg["content"]
                if kind == "status" and content["execution_state"] == "idle":
                    break
                if kind == "execute_input":
                    cell.execution_count = content["execution_count"]
                elif kind == "clear_output":
                    cell.outputs = []
                elif kind in ("stream", "display_data", "execute_result", "error"):
                    cell.outputs.append(nbformat.v4.output_from_msg(msg))
                    if kind == "error":
                        error = f"{content['ename']}: {content['evalue']}"
            if error:
                break
    finally:
        kc.stop_channels()
        km.shutdown_kernel(now=True)
        nbformat.write(nb, path)
    if error:
        raise RuntimeError(f"{path}: {error}")


def run_product(product_id: str) -> str:
    """执行一个品种的 ``pipeline.ipynb``（供 ``python -m pipeline run`` 串行或按品种并行调用）。"""
    from core import product_dir

    t = time.time()
    execute(product_dir(product_id) / "pipeline.ipynb")
    return f"{product_id} {time.time() - t:.0f}s"
