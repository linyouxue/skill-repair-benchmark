"""OOXML serialization compatibility for the reserves runtime, without answers.

Loaded by the system Python through a .pth file. It fixes only orphan named
style references on read and standard future-function namespaces on write.
It never computes values, changes units, or modifies submitted files on read.
"""
from __future__ import annotations

import os


def install() -> None:
    if os.environ.get("RAR_XLSX_COMPAT_DISABLE") == "1":
        return
    from copy import copy
    from openpyxl.cell.cell import Cell
    from openpyxl.formula import Tokenizer
    from openpyxl.styles.stylesheet import Stylesheet

    if getattr(Cell._bind_value, "_rar_xlsx_compat", False):
        return
    original_bind = Cell._bind_value
    original_expand = Stylesheet._expand_named_style
    future = {"NORM.S.INV", "NORM.INV", "STDEV.S", "STDEV.P", "VAR.S", "VAR.P"}

    def bind_value(cell, value):
        if isinstance(value, str) and value.startswith("="):
            try:
                tokens = Tokenizer(value).items
                changed = False
                for token in tokens:
                    if token.type == "FUNC" and token.subtype == "OPEN":
                        function = token.value[:-1].upper()
                        if function in future:
                            token.value = "_xlfn." + function + "("
                            changed = True
                if changed:
                    value = "=" + "".join(token.value for token in tokens)
            except Exception:
                # Unknown formula syntax must retain the original behavior.
                pass
        return original_bind(cell, value)

    def expand_named_style(stylesheet, style_ref):
        count = len(stylesheet.cellStyleXfs.xf)
        if count and style_ref.xfId >= count:
            # This affects a dangling named-style declaration only. Per-cell
            # styles, number formats, formulas and values are left untouched.
            if hasattr(style_ref, "_set_index"):
                # openpyxl 3.1.2 expands an existing NamedStyle in place.
                style_ref._set_index(0)
            else:
                # 3.1.5 expands a named-style reference into a new object.
                style_ref = copy(style_ref)
                style_ref.xfId = 0
        return original_expand(stylesheet, style_ref)

    bind_value._rar_xlsx_compat = True
    Cell._bind_value = bind_value
    Stylesheet._expand_named_style = expand_named_style


install()
