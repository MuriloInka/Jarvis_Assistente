"""Calculadora falada: "quanto é 9 vezes 9", "raiz de 144", "15 por cento de 80", "2 elevado a 10".
Resolve na hora e sem errar (o modelo rápido às vezes erra conta de cabeça)."""
import ast
import math
import operator
import re

_WORDS = {"zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
          "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14, "quinze": 15,
          "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20, "trinta": 30, "quarenta": 40,
          "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80, "noventa": 90, "cem": 100, "cento": 100, "mil": 1000}
_OPS = [(r"\bdividido por\b|\bdivido por\b|÷|/", "/"), (r"\bvezes\b|\bmultiplicado por\b|×|\*|(?<=\d)\s*x\s*(?=\d)", "*"),
        (r"\bmais\b|\+", "+"), (r"\bmenos\b|−|-", "-"), (r"\belevado a\b|\belevado ao\b|\^|\*\*", "**")]
_ALLOWED = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
            ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED:
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(b) > 100:
            raise ValueError("expoente grande demais")
        return _ALLOWED[type(node.op)](a, b)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED:
        return _ALLOWED[type(node.op)](_eval(node.operand))
    raise ValueError("expressão não suportada")


def _num_words(t):
    for w, v in sorted(_WORDS.items(), key=lambda x: -len(x[0])):
        t = re.sub(rf"\b{w}\b", str(v), t)
    t = re.sub(r"(\d+) e (\d+)", lambda m: str(int(m.group(1)) + int(m.group(2))) if int(m.group(2)) < int(m.group(1)) else m.group(0), t)
    return t


def falar_numero(v):
    if isinstance(v, float) and abs(v - round(v)) < 1e-9:
        v = int(round(v))
    if isinstance(v, int):
        return f"{v:,}".replace(",", ".")
    s = f"{v:,.4f}".rstrip("0").rstrip(".")
    inteiro, _, dec = s.partition(".")
    return inteiro.replace(",", ".") + ("," + dec if dec else "")


def solve(text):
    """Retorna a frase com o resultado, ou None se não for uma conta simples."""
    t = text.lower().strip().rstrip("?.! ")
    t = re.sub(r"^(jarvis[, ]*)?(quanto (e|é|da|dá|fica)|calcula|calcule|qual (e|é) o resultado de|faz a conta)\s*", "", t)
    t = t.replace(",", ".")
    t = re.sub(r"\bpor ?cento\b", "%", t)
    t = _num_words(t)
    m = re.fullmatch(r"(?:a )?raiz(?: quadrada)? de (\d+(?:\.\d+)?)", t)
    if m:
        return f"A raiz quadrada de {falar_numero(float(m.group(1)))} é {falar_numero(math.sqrt(float(m.group(1))))}."
    m = re.fullmatch(r"(\d+(?:\.\d+)?) ?(?:%|por ?cento) de (\d+(?:\.\d+)?)", t)
    if m:
        p, b = float(m.group(1)), float(m.group(2))
        return f"{falar_numero(p)} por cento de {falar_numero(b)} é {falar_numero(p * b / 100)}."
    expr = t
    for rx, op in _OPS:
        expr = re.sub(rx, f" {op} ", expr)
    expr = re.sub(r"\s+", " ", expr).strip()
    if not re.fullmatch(r"[\d.\s+\-*/()]+", expr) or not re.search(r"\d\s*[+\-*/]", expr):
        return None
    try:
        v = _eval(ast.parse(expr, mode="eval"))
    except ZeroDivisionError:
        return "Não dá para dividir por zero, senhor."
    except Exception:
        return None
    return f"Dá {falar_numero(v)}."
