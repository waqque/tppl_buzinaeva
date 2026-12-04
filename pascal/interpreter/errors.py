class PascalError(Exception):

    def __init__(self, category: str, line: int, col: int, message: str):
        self.category = category
        self.line = line
        self.col = col
        self.message = message
        super().__init__(message)
