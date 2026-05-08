from __future__ import annotations

import copyreg
from types import MappingProxyType


def _build_mappingproxy(payload: dict) -> MappingProxyType:  # type: ignore[type-arg]
    return MappingProxyType(payload)


def _reduce_mappingproxy(mp: MappingProxyType) -> tuple:  # type: ignore[type-arg]
    return (_build_mappingproxy, (dict(mp),))


copyreg.pickle(MappingProxyType, _reduce_mappingproxy)
