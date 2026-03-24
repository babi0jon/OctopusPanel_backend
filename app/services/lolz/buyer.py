"""Placeholder for LOLZ buying workflow.

This module is intentionally kept to preserve a stable extension point
for future buying features.
"""


class LolzBuyer:
    def buy(self, item_id: str) -> None:
        raise NotImplementedError(
            f"Buying flow is not implemented yet (item_id={item_id!r})"
        )
