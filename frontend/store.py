"""浏览器本地存储桥（localStorage）——手动交易账户的离线备份。

Streamlit Community Cloud 的容器是**临时的**：应用休眠被回收、或重新部署后，
`data/manual/*.json` 会消失。这里把账户快照镜像到访问者自己的浏览器里，
重启后自动读回来；换设备/换浏览器时用「导出 / 导入 JSON」搬数据。

只用于手动交易这种「有状态、量很小、且不敏感」的演示数据，
不要放密钥之类的敏感信息（localStorage 对同源脚本可读）。

⚠️ 组件值是**异步**的：挂载那一轮返回 default，浏览器应答后触发一次 rerun，
下一轮才拿得到真实值。调用方必须容忍「第一轮 None」。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit.components.v1 as components

_COMPONENT_DIR = Path(__file__).parent / "store_component"
_component = components.declare_component("local_store", path=str(_COMPONENT_DIR))


def read_store(key: str, *, widget_key: str | None = None, default: Any = None) -> Any:
    """从浏览器 localStorage 读 JSON 值；没有（或还没应答）时返回 default。"""
    return _component(
        store_key=key,
        mode="read",
        value=None,
        key=widget_key,
        default=default,
    )


def write_store(key: str, value: Any) -> None:
    """把 JSON 值写进浏览器 localStorage（隐私模式/配额不足时静默失败）。"""
    _component(store_key=key, mode="write", value=value, default=None)
