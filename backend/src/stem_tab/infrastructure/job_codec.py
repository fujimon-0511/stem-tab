"""ジョブ（dataclass の入れ子）と JSON の相互変換。

ドメインのクラスに保存のための処理を書かずに済むよう、型注釈を読んで自動で変換する。
扱える型: dataclass / Enum / datetime / tuple[X, ...] / dict[K, V] / X | None / 数値・文字列・真偽値
"""

from __future__ import annotations

import dataclasses
import types
import typing
from datetime import datetime
from enum import Enum
from typing import Any

from stem_tab.domain.job import Job


def encode(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: encode(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (tuple, list)):
        return [encode(v) for v in value]
    if isinstance(value, dict):
        return {str(encode(k)): encode(v) for k, v in value.items()}
    return value


def decode(tp: Any, data: Any) -> Any:
    origin = typing.get_origin(tp)
    if origin in (typing.Union, types.UnionType):
        if data is None:
            return None
        inner = [a for a in typing.get_args(tp) if a is not type(None)]
        return decode(inner[0], data)
    if origin is tuple:
        args = typing.get_args(tp)
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(decode(args[0], v) for v in data)
        return tuple(decode(a, v) for a, v in zip(args, data, strict=True))
    if origin is dict:
        key_t, val_t = typing.get_args(tp)
        return {decode(key_t, k): decode(val_t, v) for k, v in data.items()}
    if isinstance(tp, type):
        if dataclasses.is_dataclass(tp):
            hints = typing.get_type_hints(tp)
            # 古い保存データにない項目は既定値のまま、新しい保存データにしかない項目は無視する
            kwargs = {f.name: decode(hints[f.name], data[f.name])
                      for f in dataclasses.fields(tp) if f.name in data}
            return tp(**kwargs)
        if issubclass(tp, Enum):
            return tp(data)
        if tp is datetime:
            return datetime.fromisoformat(data)
        if tp is float:
            return float(data)
    return data


def job_to_dict(job: Job) -> dict[str, Any]:
    return {"format": 1, "job": encode(job)}


def job_from_dict(data: dict[str, Any]) -> Job:
    return decode(Job, data["job"])
