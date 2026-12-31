"""訂單規則樣本；不讀真實帳戶，也不寫入訂單。"""

from .users import get_user as lookup_user
from . import catalog as stock


def create_order(user_id: str, product_id: str, quantity: int) -> dict:
    if quantity <= 0:
        return {"狀態": "拒絕", "原因": "數量須大於零"}
    user = lookup_user(user_id)
    if user is None:
        return {"狀態": "拒絕", "原因": "使用者不存在"}
    if not user["active"]:
        return {"狀態": "拒絕", "原因": "使用者未啟用"}
    if not stock.check_stock(product_id, quantity):
        return {"狀態": "拒絕", "原因": "庫存不足"}
    return {"狀態": "草案", "使用者": user_id,
            "商品": product_id, "數量": quantity}


def lookup_through_object(repository, user_id: str):
    """用來展示：同名方法不等於已解析的 users.get_user。"""
    return repository.get_user(user_id)
