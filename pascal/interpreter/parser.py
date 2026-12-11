from .errors import PascalError


class Block:
    def __init__(self, statements):
        self.statements = statements


class Assign:
    def __init__(self, name, expr):
        self.name = name
        self.expr = expr


class Print:
    def __init__(self, expr):
        self.expr = expr


class BinOp:
    def __init__(self, left, op, right, line, col):
        self.left = left
        self.op = op
        self.right = right
        self.line = line
        self.col = col


class UnaryOp:
    def __init__(self, op, operand):
        self.op = op
        self.operand = operand


class Num:
    def __init__(self, value):
        self.value = value


class Var:
    def __init__(self, name, line, col):
        self.name = name
        self.line = line
        self.col = col


class Parser:

    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    @property
    def current(self):
        return self.tokens[self.pos]

    def advance(self):
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def eat(self, token_type, label):
        if self.current.type != token_type:
            tok = self.current
            raise PascalError("syntax", tok.line, tok.col, f"expected {label}")
        return self.advance()

    def parse_program(self):
        block = self.parse_complex_statement()
        self.eat("DOT", "'.'")
        if self.current.type != "EOF":
            tok = self.current
            raise PascalError("syntax", tok.line, tok.col, f"unexpected token '{tok.value}'")
        return block

    def parse_complex_statement(self):
        self.eat("BEGIN", "'BEGIN'")
        statements = self.parse_statement_list()
        self.eat("END", "'END'")
        return Block(statements)

    def parse_statement_list(self):
        statements = []
        stmt = self.parse_statement()
        if stmt is not None:
            statements.append(stmt)
        while self.current.type == "SEMI":
            self.advance()
            stmt = self.parse_statement()
            if stmt is not None:
                statements.append(stmt)
        if self.current.type in ("ID", "BEGIN", "PRINT"):
            tok = self.current
            raise PascalError("syntax", tok.line, tok.col, "expected ';'")
        return statements

    def parse_statement(self):
        if self.current.type == "BEGIN":
            return self.parse_complex_statement()
        if self.current.type == "PRINT":
            return self.parse_print()
        if self.current.type == "ID":
            return self.parse_assignment()
        return None

    def parse_print(self):
        self.advance()
        return Print(self.parse_expr())

    def parse_assignment(self):
        var = self.advance()
        self.eat("ASSIGN", "':='")
        expr = self.parse_expr()
        return Assign(var.value, expr)

    def parse_expr(self):
        node = self.parse_term()
        while self.current.type == "OPERATOR" and self.current.value in ("+", "-"):
            op = self.advance()
            node = BinOp(node, op.value, self.parse_term(), op.line, op.col)
        return node

    def parse_term(self):
        node = self.parse_factor()
        while self.current.type == "OPERATOR" and self.current.value in ("*", "/", "DIV", "MOD"):
            op = self.advance()
            node = BinOp(node, op.value, self.parse_factor(), op.line, op.col)
        return node

    def parse_factor(self):
        tok = self.current
        if tok.type == "OPERATOR" and tok.value in ("+", "-"):
            self.advance()
            return UnaryOp(tok.value, self.parse_factor())
        if tok.type == "NUMBER":
            self.advance()
            value = float(tok.value) if "." in tok.value else int(tok.value)
            return Num(value)
        if tok.type == "LPAREN":
            self.advance()
            node = self.parse_expr()
            self.eat("RPAREN", "')'")
            return node
        if tok.type == "ID":
            self.advance()
            return Var(tok.value, tok.line, tok.col)
        raise PascalError("syntax", tok.line, tok.col, "expected expression")
