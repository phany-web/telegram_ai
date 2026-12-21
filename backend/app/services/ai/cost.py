"""Estimated API cost of a request, from the per-model prices the administrator configures.

This is only for monitoring the operator's API spend. Users are never charged.
"""

from __future__ import annotations

from decimal import Decimal

from app.models import AIModel

_MILLION = Decimal(1_000_000)
_PRECISION = Decimal("0.000001")


def estimate_cost(model: AIModel, input_tokens: int, output_tokens: int) -> Decimal:
    input_price = model.input_cost_per_million or Decimal(0)
    output_price = model.output_cost_per_million or Decimal(0)
    cost = (Decimal(input_tokens) * input_price + Decimal(output_tokens) * output_price) / _MILLION
    return cost.quantize(_PRECISION)
