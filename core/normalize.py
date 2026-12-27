"""
Compiler-style normalization passes, applied to a function's AST before
structural serialization. Each pass targets one obfuscation technique;
tests/test_obfuscation_resistance.py measures them on the fixtures in
data/obfuscation_tests/ (no fixture exercises pass 3):

  1. Dead Code Elimination   -> defeats "inject irrelevant computations"
  2. Copy Propagation         -> defeats "split one line into several"
  3. Dependency-Aware Reorder -> defeats "reorder independent statements"

None of these are novel research — they're standard compiler techniques
(the same category of pass a real optimizing compiler runs) repurposed
here for normalization instead of optimization. That's a deliberate
choice: reusing well-understood, provably-correct techniques is safer
than inventing ad hoc heuristics, and it's honest about what's actually
being solved vs. not (see the loop-unification note at the bottom, which
is explicitly a heuristic with disclosed limitations).
"""

from __future__ import annotations

import ast
import copy
from typing import Dict, List, Set


# ---------------------------------------------------------------------------
# Pass 1: Dead Code Elimination
# ---------------------------------------------------------------------------

def eliminate_dead_code(func_node: ast.AST) -> ast.AST:
    """
    Remove simple `name = expr` assignments whose target is never read
    anywhere else in the function.

    Limitation (disclosed, not hidden): this is intra-procedural and does
    not attempt purity analysis on the RHS — an assignment with a
    side-effecting call on the right-hand side would still be removed if
    its target is unused. Real obfuscation-injected dead code is almost
    always side-effect-free by construction (that's what makes it "dead"
    without changing behavior), so this tradeoff is reasonable for this
    use case, but it is NOT a general-purpose dead-code eliminator.
    """
    node = copy.deepcopy(func_node)
    changed = True
    while changed:
        changed = False
        read_names = _collect_read_names(node)
        node, changed = _strip_unused_assignments(node, read_names)
    return node


def _collect_read_names(node: ast.AST) -> Set[str]:
    reads: Set[str] = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            reads.add(n.id)
    return reads


class _DeadAssignStripper(ast.NodeTransformer):
    def __init__(self, read_names: Set[str]):
        self.read_names = read_names
        self.removed_any = False

    def visit_Assign(self, node: ast.Assign):
        self.generic_visit(node)
        if (
            len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id not in self.read_names
        ):
            self.removed_any = True
            return None  # delete this statement
        return node


def _strip_unused_assignments(node: ast.AST, read_names: Set[str]):
    stripper = _DeadAssignStripper(read_names)
    new_node = stripper.visit(node)
    ast.fix_missing_locations(new_node)
    return new_node, stripper.removed_any


# ---------------------------------------------------------------------------
# Pass 2: Copy Propagation (inline single-use temporaries)
# ---------------------------------------------------------------------------

class _CopyPropagator(ast.NodeTransformer):
    """
    Within a single statement block (function body, if-body, loop-body —
    NOT crossing into nested blocks, which is the disclosed scope limit),
    find `tmp = expr` immediately followed by exactly one later use of
    `tmp` in that same block, and inline `expr` at the use site.

    This directly targets "split one line into several" obfuscation:
        square = n * n
        total = total + square
    becomes:
        total = total + n * n
    which then lets Dead Code Elimination remove the now-unused `square`
    assignment entirely on the next pass.
    """

    def generic_visit(self, node):
        # Recurse first so nested blocks get their own independent pass.
        super().generic_visit(node)
        for field in ("body", "orelse", "finalbody"):
            block = getattr(node, field, None)
            if isinstance(block, list) and all(isinstance(s, ast.stmt) for s in block):
                setattr(node, field, self._propagate_block(block))
        return node

    def _propagate_block(self, block: List[ast.stmt]) -> List[ast.stmt]:
        new_block = list(block)
        i = 0
        while i < len(new_block):
            stmt = new_block[i]
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
                and not _has_side_effect(stmt.value)
            ):
                name = stmt.targets[0].id
                rest = new_block[i + 1:]
                uses = _count_name_uses(rest, name)
                # only inline if used exactly once downstream in this block,
                # and never reassigned before that use
                if uses == 1 and not _reassigned_before_use(rest, name):
                    new_block = new_block[:i] + _substitute(rest, name, stmt.value)
                    continue  # re-check same index; the assign is now gone
            i += 1
        return new_block


def _has_side_effect(expr: ast.AST) -> bool:
    for n in ast.walk(expr):
        if isinstance(n, ast.Call):
            return True
    return False


def _count_name_uses(stmts: List[ast.stmt], name: str) -> int:
    count = 0
    for s in stmts:
        for n in ast.walk(s):
            if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Load):
                count += 1
    return count


def _reassigned_before_use(stmts: List[ast.stmt], name: str) -> bool:
    """Conservative safety check: if `name` is reassigned anywhere in the
    remaining block, don't inline (avoids incorrectly substituting a
    stale value)."""
    for s in stmts:
        for n in ast.walk(s):
            if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store):
                return True
    return False


class _NameSubstituter(ast.NodeTransformer):
    def __init__(self, name: str, replacement: ast.AST):
        self.name = name
        self.replacement = replacement
        self.did_substitute = False

    def visit_Name(self, node: ast.Name):
        if node.id == self.name and isinstance(node.ctx, ast.Load) and not self.did_substitute:
            self.did_substitute = True
            return copy.deepcopy(self.replacement)
        return node


def _substitute(stmts: List[ast.stmt], name: str, replacement: ast.AST) -> List[ast.stmt]:
    substituter = _NameSubstituter(name, replacement)
    new_stmts = []
    done = False
    for s in stmts:
        if not done:
            new_s = substituter.visit(copy.deepcopy(s))
            if substituter.did_substitute:
                done = True
            new_stmts.append(new_s)
        else:
            new_stmts.append(s)
    for s in new_stmts:
        ast.fix_missing_locations(s)
    return new_stmts


def propagate_copies(func_node: ast.AST) -> ast.AST:
    node = copy.deepcopy(func_node)
    return _CopyPropagator().visit(node)


# ---------------------------------------------------------------------------
# Pass 3: Dependency-Aware Canonical Reordering
# ---------------------------------------------------------------------------

def canonicalize_order(func_node: ast.AST) -> ast.AST:
    """
    For each statement block, compute def/use sets per statement and
    build a dependency DAG: statement i must stay before statement j if
    they share a variable (read-after-write, write-after-write, or
    write-after-read) AND i originally preceded j. Independent
    statements (no such edge in either direction) are free to reorder,
    and we break ties deterministically using each statement's own
    structure-only signature — so ANY permutation of the same
    independent statements normalizes to the same canonical order.

    This is a straightforward topological sort (Kahn's algorithm) over
    the dependency DAG, the same core algorithm you'd use for build-order
    or course-prerequisite problems — DSA doing real work here, not just
    scoring a demo.
    """
    node = copy.deepcopy(func_node)
    for n in ast.walk(node):
        for field in ("body", "orelse", "finalbody"):
            block = getattr(n, field, None)
            if isinstance(block, list) and all(isinstance(s, ast.stmt) for s in block):
                setattr(n, field, _canonicalize_block(block))
    return node


def _canonicalize_block(block: List[ast.stmt]) -> List[ast.stmt]:
    if len(block) <= 1:
        return block

    defs, uses = [], []
    for s in block:
        d, u = _def_use(s)
        defs.append(d)
        uses.append(u)

    n = len(block)
    edges = [[] for _ in range(n)]   # adjacency: must-precede
    indegree = [0] * n
    for i in range(n):
        for j in range(i + 1, n):
            if defs[i] & uses[j] or defs[i] & defs[j] or uses[i] & defs[j]:
                edges[i].append(j)
                indegree[j] += 1

    # Kahn's algorithm, tie-broken by structural signature for determinism
    from heapq import heappush, heappop
    sig = [_signature(s) for s in block]
    heap = [(sig[i], i) for i in range(n) if indegree[i] == 0]
    import heapq as _hq
    _hq.heapify(heap)

    order = []
    while heap:
        _, i = heappop(heap)
        order.append(i)
        for j in edges[i]:
            indegree[j] -= 1
            if indegree[j] == 0:
                heappush(heap, (sig[j], j))

    if len(order) != n:
        return block  # cycle or unexpected shape — fail safe, keep original

    return [block[i] for i in order]


def _def_use(stmt: ast.stmt):
    defs: Set[str] = set()
    uses: Set[str] = set()
    for n in ast.walk(stmt):
        if isinstance(n, ast.Name):
            if isinstance(n.ctx, ast.Store):
                defs.add(n.id)
            elif isinstance(n.ctx, ast.Load):
                uses.add(n.id)
    return defs, uses


def _signature(stmt: ast.stmt) -> str:
    """Structure-only signature for tie-breaking (reuses the same
    abstraction principle as core/ast_utils.serialize_structure, kept
    local here to avoid a circular import)."""
    parts = []

    def visit(n: ast.AST):
        parts.append(type(n).__name__)
        for child in ast.iter_child_nodes(n):
            visit(child)

    visit(stmt)
    return "".join(parts)


# ---------------------------------------------------------------------------
# Pass 4: Loop Idiom Canonicalization (for <-> while)
# ---------------------------------------------------------------------------

class _CountingWhileToFor(ast.NodeTransformer):
    """
    Detects the specific idiom:

        i = 0                      # counter init, immediately before the loop
        while i < BOUND:           # BOUND is typically len(seq) or a constant
            ... uses of seq[i] ...
            i = i + 1               # or i += 1, as the LAST statement in the body

    and rewrites it to:

        for __canon_elem in seq:
            ... seq[i] replaced with __canon_elem ...

    This is DELIBERATELY SCOPED to this one common idiom (it's exactly the
    transformation a student manually "de-for-ifying" a loop tends to
    produce, and exactly what our own attack_loop_conversion.py test case
    uses). It will NOT catch every semantically-equivalent while-loop —
    a while-loop with an early `break`, multiple counters, or a
    non-trivial stopping condition is intentionally left untouched rather
    than guessed at, because a wrong rewrite would silently change what
    the comparison is actually measuring. Scope discipline over false
    generality.
    """

    def generic_visit(self, node):
        super().generic_visit(node)
        for field in ("body", "orelse", "finalbody"):
            block = getattr(node, field, None)
            if isinstance(block, list) and all(isinstance(s, ast.stmt) for s in block):
                setattr(node, field, self._rewrite_block(block))
        return node

    def _rewrite_block(self, block: List[ast.stmt]) -> List[ast.stmt]:
        new_block = []
        i = 0
        while i < len(block):
            match = self._try_match_counting_while(block, i)
            if match is not None:
                for_node, consumed = match
                new_block.append(for_node)
                i += consumed
            else:
                new_block.append(block[i])
                i += 1
        return new_block

    def _try_match_counting_while(self, block: List[ast.stmt], idx: int):
        if idx + 1 >= len(block):
            return None
        init, loop = block[idx], block[idx + 1]

        # 1. init must be `counter = 0`
        if not (
            isinstance(init, ast.Assign)
            and len(init.targets) == 1
            and isinstance(init.targets[0], ast.Name)
            and isinstance(init.value, ast.Constant)
            and init.value.value == 0
        ):
            return None
        counter = init.targets[0].id

        # 2. loop must be `while counter < BOUND:`
        if not (
            isinstance(loop, ast.While)
            and isinstance(loop.test, ast.Compare)
            and len(loop.test.ops) == 1
            and isinstance(loop.test.ops[0], ast.Lt)
            and isinstance(loop.test.left, ast.Name)
            and loop.test.left.id == counter
        ):
            return None
        bound_expr = loop.test.comparators[0]
        seq_expr = _sequence_from_bound(bound_expr, counter, loop.body)
        if seq_expr is None:
            return None

        # 3. last statement in body must be `counter = counter + 1` / `counter += 1`
        if not loop.body:
            return None
        last = loop.body[-1]
        if not _is_increment_by_one(last, counter):
            return None

        # 4. counter must ONLY be used as an index (seq[counter]) elsewhere
        #    in the body — if it's used any other way, this isn't a clean
        #    "disguised for-loop" and we leave it alone.
        body_without_incr = loop.body[:-1]
        if not _counter_only_used_as_index(body_without_incr, counter, seq_expr):
            return None

        elem_name = f"__canon_elem_{counter}"
        new_body = [
            _replace_index_access(copy.deepcopy(stmt), counter, seq_expr, elem_name)
            for stmt in body_without_incr
        ]
        for_node = ast.For(
            target=ast.Name(id=elem_name, ctx=ast.Store()),
            iter=copy.deepcopy(seq_expr),
            body=new_body,
            orelse=[],
        )
        ast.copy_location(for_node, loop)
        ast.fix_missing_locations(for_node)
        return for_node, 2  # consumed both the init and the while statement


def _sequence_from_bound(bound_expr: ast.AST, counter: str, body: List[ast.stmt]):
    """Bound is `len(seq)` -> return seq. Extend here for other bound
    shapes if needed; unrecognized shapes correctly abstain (return None)."""
    if (
        isinstance(bound_expr, ast.Call)
        and isinstance(bound_expr.func, ast.Name)
        and bound_expr.func.id == "len"
        and len(bound_expr.args) == 1
    ):
        return bound_expr.args[0]
    return None


def _is_increment_by_one(stmt: ast.stmt, counter: str) -> bool:
    if isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name) and stmt.target.id == counter:
        return isinstance(stmt.op, ast.Add) and isinstance(stmt.value, ast.Constant) and stmt.value.value == 1
    if (
        isinstance(stmt, ast.Assign)
        and len(stmt.targets) == 1
        and isinstance(stmt.targets[0], ast.Name)
        and stmt.targets[0].id == counter
        and isinstance(stmt.value, ast.BinOp)
        and isinstance(stmt.value.op, ast.Add)
    ):
        left, right = stmt.value.left, stmt.value.right
        return (
            (isinstance(left, ast.Name) and left.id == counter and isinstance(right, ast.Constant) and right.value == 1)
            or (isinstance(right, ast.Name) and right.id == counter and isinstance(left, ast.Constant) and left.value == 1)
        )
    return False


def _counter_only_used_as_index(body: List[ast.stmt], counter: str, seq_expr: ast.AST) -> bool:
    for stmt in body:
        for n in ast.walk(stmt):
            if isinstance(n, ast.Name) and n.id == counter:
                # must be the index of a Subscript on the same sequence
                pass  # validated structurally below via parent tracking
    # Simpler, sufficient check: every occurrence of `counter` as a Name
    # must be inside a Subscript's slice, indexing the same seq_expr.
    valid_positions = set()
    for n in ast.walk(ast.Module(body=body, type_ignores=[])):
        if isinstance(n, ast.Subscript) and _same_expr(n.value, seq_expr):
            for inner in ast.walk(n.slice):
                if isinstance(inner, ast.Name) and inner.id == counter:
                    valid_positions.add(id(inner))
    all_counter_names = [
        n for stmt in body for n in ast.walk(stmt)
        if isinstance(n, ast.Name) and n.id == counter
    ]
    return len(all_counter_names) > 0 and all(id(n) in valid_positions for n in all_counter_names)


def _same_expr(a: ast.AST, b: ast.AST) -> bool:
    return ast.dump(a) == ast.dump(b)


class _IndexReplacer(ast.NodeTransformer):
    def __init__(self, counter: str, seq_expr: ast.AST, elem_name: str):
        self.counter = counter
        self.seq_expr = seq_expr
        self.elem_name = elem_name

    def visit_Subscript(self, node: ast.Subscript):
        self.generic_visit(node)
        if (
            _same_expr(node.value, self.seq_expr)
            and isinstance(node.slice, ast.Name)
            and node.slice.id == self.counter
        ):
            return ast.copy_location(ast.Name(id=self.elem_name, ctx=node.ctx), node)
        return node


def _replace_index_access(stmt: ast.stmt, counter: str, seq_expr: ast.AST, elem_name: str) -> ast.stmt:
    replacer = _IndexReplacer(counter, seq_expr, elem_name)
    new_stmt = replacer.visit(stmt)
    ast.fix_missing_locations(new_stmt)
    return new_stmt


def canonicalize_loops(func_node: ast.AST) -> ast.AST:
    node = copy.deepcopy(func_node)
    return _CountingWhileToFor().visit(node)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def normalize(func_node: ast.AST) -> ast.AST:
    """Run all passes. Order matters: loop canonicalization first (so a
    counting while-loop becomes a for-loop before the other passes see
    it — otherwise dead-code-elimination would treat the loop counter as
    "used" and never let us collapse the pattern), then copy propagation,
    then dead code elimination, then statement reordering."""
    node = canonicalize_loops(func_node)
    node = propagate_copies(node)
    node = eliminate_dead_code(node)
    node = canonicalize_order(node)
    return node
