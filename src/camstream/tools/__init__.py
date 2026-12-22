"""camstream.tools — diagnostics layer.

Layering rule (ARCHITECTURE P7, enforced by tests): this package and its
subpackages may import only the standard library plus ``camstream.config``
and ``camstream.contract``. Tools never import engines, specs, cameras or
runtime — the contract and config are the only shared surface, which keeps a
future split into a separate distribution a one-afternoon extraction.
"""
