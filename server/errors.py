class FabricError(Exception):
    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code, self.message, self.retryable = code, message, retryable

    def as_dict(self):
        return {"error": {"code": self.code, "message": self.message, "retryable": self.retryable}}
