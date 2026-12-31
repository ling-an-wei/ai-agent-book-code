"""只展示可被 AST 辨識的裝飾器；不是實際 HTTP 服務。"""

from .orders import create_order


class ExampleRouter:
    def get(self, path):
        def decorator(function):
            return function
        return decorator


app = ExampleRouter()


@app.get("/orders/preview")
async def preview_order() -> dict:
    return create_order("u01", "p01", 1)
