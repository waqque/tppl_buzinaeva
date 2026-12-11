from .errors import PascalError
from .parser import Assign, Block, Num, Print, UnaryOp, Var


class Interpreter:

    def __init__(self):
        self.scopes = []

    def eval_block(self, node):
        self.scopes.append({})
        for stmt in node.statements:
            if isinstance(stmt, Block):
                self.eval_block(stmt)
            elif isinstance(stmt, Print):
                print(self.eval_expr(stmt.expr))
            else:
                self.exec_assign(stmt)
        return self.scopes.pop()

    def exec_assign(self, node):
        value = self.eval_expr(node.expr)
        for scope in reversed(self.scopes):
            if node.name in scope:
                scope[node.name] = value
                return
        self.scopes[-1][node.name] = value

    def eval_expr(self, node):
        if isinstance(node, Num):
            return node.value
        if isinstance(node, Var):
            for scope in reversed(self.scopes):
                if node.name in scope:
                    return scope[node.name]
            raise PascalError(
                "runtime", node.line, node.col, f"undefined variable '{node.name}'"
            )
        if isinstance(node, UnaryOp):
            val = self.eval_expr(node.operand)
            return val if node.op == "+" else -val
        left = self.eval_expr(node.left)
        right = self.eval_expr(node.right)
        if node.op == "+":
            return left + right
        if node.op == "-":
            return left - right
        if node.op == "*":
            return left * right
        if right == 0:
            raise PascalError("runtime", node.line, node.col, "division by zero")
        if node.op == "/":
            return left / right
        if not (isinstance(left, int) and isinstance(right, int)):
            raise PascalError("runtime", node.line, node.col, "div/mod requires integer operands")
        q = abs(left) // abs(right)
        if (left < 0) != (right < 0):
            q = -q
        if node.op == "DIV":
            return q
        return left - q * right
