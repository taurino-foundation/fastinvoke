"""Quote a shopping basket without trusting client prices.

Run: uv run python examples/checkout/main.py

The caller submits product codes and quantities, not prices. A nested Pydantic
model validates each line; the registry binds the camelCase cartItems key to
cart_items. Depends injects an application-owned catalogue for pricing in
integer cents. A second request demonstrates rejection of a zero quantity.
This is a quote only: no money is moved or customer details stored.
"""

import json
from typing import Annotated, Literal

import anyio
from pydantic import BaseModel, Field

from fastinvoke import CommandRegistry, Depends, InvokeRequest


class Item(BaseModel):
    sku: Literal["book", "pen"]
    quantity: Annotated[int, Field(gt=0, le=50)]


async def main() -> None:
    async with CommandRegistry() as app:
        app.container.register_singleton(dict, {"book": 2400, "pen": 175})

        @app.command()
        async def quote(cart_items: list[Item], prices: Annotated[dict, Depends()]) -> int:
            return sum(prices[item.sku] * item.quantity for item in cart_items)

        items = [{"sku": "book", "quantity": 1}, {"sku": "pen", "quantity": 1}]
        good = await app.dispatch(
            InvokeRequest(method="quote", result_id=1, error_id=2, args={"cartItems": items})
        )
        bad = await app.dispatch(
            InvokeRequest(
                method="quote",
                result_id=3,
                error_id=4,
                args={"cartItems": [{"sku": "pen", "quantity": 0}]},
            )
        )
        print(json.dumps({"cents": good.data, "invalid": bad.data["code"]}))


if __name__ == "__main__":
    anyio.run(main)
