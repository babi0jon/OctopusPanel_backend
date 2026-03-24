def build_marketplace_price(source_price: int | float, markup_percent: float) -> float:
    base = float(source_price)
    marketplace_price = base * (1 + (markup_percent / 100.0))
    return round(marketplace_price, 2)


def build_g2g_price(source_price: int | float, markup_percent: float) -> float:
    return build_marketplace_price(source_price, markup_percent)
