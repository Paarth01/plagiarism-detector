"""
Tokenizer & normalizer.

Converts Python source code into an abstracted token stream, following the
same principle real tools (JPlag, MOSS) use: strip whitespace/comments,
and collapse variable/function names into generic placeholders so that
trivial renaming doesn't defeat detection.

Why abstraction matters:
    `total = a + b`  and  `sum_val = x + y`
    should tokenize identically, since they're structurally the same line.
"""

from __future__ import annotations

import hashlib
import io
import keyword
import tokenize
from dataclasses import dataclass
from typing import List


@dataclass
class Token:
    """A single normalized token with its original source position."""
    type: str          # abstracted token type, e.g. 'NAME', 'OP', 'NUMBER'
    value: str         # normalized value (identifiers collapsed to 'ID')
    line: int          # 1-indexed source line, used later for report highlighting
    col: int


# Token types we keep as-is because their *type* carries meaning
# (keywords, operators, structural punctuation). Everything else
# (identifiers, literals) gets abstracted away.
_KEEP_VALUE_TYPES = {"OP"}


def tokenize_source(source: str) -> List[Token]:
    """
    Tokenize Python source into a normalized stream.

    - Comments and blank lines are dropped entirely.
    - String/number literals collapse to 'LITERAL' (their exact value
      shouldn't matter for structural plagiarism detection).
    - Identifiers collapse to 'ID' UNLESS they are Python keywords,
      which are kept verbatim (e.g. 'if', 'for', 'return') since control
      structure is exactly what we want to compare.
    - Indentation/dedent tokens are kept since they encode block structure.
    """
    tokens: List[Token] = []
    reader = io.StringIO(source).readline

    try:
        for tok in tokenize.generate_tokens(reader):
            tok_type = tokenize.tok_name[tok.type]

            if tok_type in ("COMMENT", "NL", "NEWLINE", "ENCODING", "ENDMARKER"):
                continue

            if tok_type == "NAME":
                if keyword.iskeyword(tok.string):
                    norm_type, norm_value = "KEYWORD", tok.string
                else:
                    norm_type, norm_value = "ID", "ID"
            elif tok_type in ("STRING", "NUMBER"):
                norm_type, norm_value = "LITERAL", "LITERAL"
            elif tok_type in ("INDENT", "DEDENT"):
                norm_type, norm_value = tok_type, tok_type
            elif tok_type == "OP":
                norm_type, norm_value = "OP", tok.string
            else:
                # Skip anything else (whitespace artifacts, etc.)
                continue

            tokens.append(Token(norm_type, norm_value, tok.start[0], tok.start[1]))

    except tokenize.TokenizeError:
        # Malformed/incomplete source — return whatever we got so far
        # rather than crashing the whole batch comparison.
        pass

    return tokens


def token_string(tokens: List[Token]) -> str:
    """
    Flatten a token stream into a single string of type codes, one char
    per token, for algorithms (like Rabin-Karp / GST) that want to treat
    the program as a string over a small alphabet.

    IMPORTANT: the (type, value) -> char mapping must be GLOBAL and STABLE
    across every document you plan to compare, not local to one call.
    Two files tokenized independently must map the same (type, value)
    pair to the same character, or every downstream comparison is
    comparing meaningless coincidental structure instead of real matches.
    We use a stable hash into a private-use Unicode range instead of
    order-of-first-appearance, so this holds regardless of call order.
    """
    def char_for(t: Token) -> str:
        key = f"{t.type}:{t.value}"
        # Stable across processes/runs (unlike Python's built-in hash(),
        # which is salted per-process for strings).
        digest = hashlib.md5(key.encode("utf-8")).digest()
        offset = int.from_bytes(digest[:2], "big") % 0xE000  # Private Use Area size
        return chr(0xE000 + offset)

    return "".join(char_for(t) for t in tokens)


if __name__ == "__main__":
    sample = '''
def add(a, b):
    # returns the sum
    total = a + b
    return total
'''
    toks = tokenize_source(sample)
    for t in toks:
        print(t)
    print("Token string:", token_string(toks))
