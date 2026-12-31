"""合成使用者資料。"""

USERS = {"u01": {"name": "示例甲", "active": True},
         "u02": {"name": "示例乙", "active": False}}


def get_user(user_id: str) -> dict | None:
    return USERS.get(user_id)
