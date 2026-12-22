"""统一的任务错误类型，错误码见 docs/pdf_translation_spec.md 第 6.3 节。"""


class AppError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message

    def to_dict(self):
        return {"error_code": self.code, "message": self.message}


class TaskCancelled(AppError):
    def __init__(self, message="用户取消"):
        super().__init__("CANCELLED", message)
