"""合成商品庫存。"""

STOCK = {"p01": 5, "p02": 0}


def check_stock(product_id: str, quantity: int) -> bool:
    return STOCK.get(product_id, 0) >= quantity
