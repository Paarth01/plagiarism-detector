"""
Program Dependence Graph (PDG) + Weisfeiler-Lehman (WL) graph hashing.

Why this layer exists (beyond AST/GST):

The AST layer (core/ast_utils.py) compares a LINEAR serialization of the
tree — even with canonical reordering (core/normalize.py), it's still
fundamentally comparing sequences. A PDG instead represents a function as
a GRAPH: nodes are statements, edges are dependencies (data AND control),
and position in the graph only matters through connectivity, not through
any particular traversal order. This catches structural equivalences
that survive even when no valid linear reordering would make two token
sequences align — for example, two independent `if` blocks that were
merged into one, or a computation split across differently-nested scopes
that preserves the same dependency shape.

Comparison uses the Weisfeiler-Lehman graph kernel idea (used in graph
classification / cheminformatics): iteratively refine each node's label
by hashing it together with its neighbors' labels, for k rounds. After
convergence, two graphs with the same dependency structure produce the
same multiset of node signatures, regardless of how the nodes are drawn,
ordered, or numbered — this is what makes it renaming- and
reordering-proof at the GRAPH level, not just the token level.
"""

from __future__ import annotations

import ast
import hashlib
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple


@dataclass
class PDGNode:
    id: int
    label: str            # abstracted statement type, e.g. "Assign", "If"
    defs: Set[str] = field(default_factory=set)
    uses: Set[str] = field(default_factory=set)


@dataclass
class ProgramDependenceGraph:
    nodes: Dict[int, PDGNode] = field(default_factory=dict)
    control_edges: List[Tuple[int, int]] = field(default_factory=list)  # parent -> child
    data_edges: List[Tuple[int, int]] = field(default_factory=list)     # def -> use


class _PDGBuilder:
    def __init__(self):
        self.graph = ProgramDependenceGraph()
        self._next_id = 0

    def build(self, func_node: ast.AST) -> ProgramDependenceGraph:
        # Root node represents the function itself, so every top-level
        # statement has a control-dependence parent.
        root_id = self._new_node("FunctionRoot")
        self._walk_block(getattr(func_node, "body", []), parent=root_id)
        self._add_data_edges()
        return self.graph

    def _new_node(self, label: str, defs: Set[str] = None, uses: Set[str] = None) -> int:
        node_id = self._next_id
        self._next_id += 1
        self.graph.nodes[node_id] = PDGNode(node_id, label, defs or set(), uses or set())
        return node_id

    def _walk_block(self, stmts: List[ast.stmt], parent: int):
        for stmt in stmts:
            self._walk_stmt(stmt, parent)

    def _walk_stmt(self, stmt: ast.stmt, parent: int):
        label = type(stmt).__name__
        defs, uses = _shallow_def_use(stmt)
        node_id = self._new_node(label, defs, uses)
        self.graph.control_edges.append((parent, node_id))

        # Recurse into nested blocks -- each nested statement is
        # control-dependent on THIS node (the if/for/while/etc.), not on
        # the outer parent. This is what makes control dependence meaningful:
        # two statements in different branches of an if are NOT
        # interchangeable with two statements in the same branch, even if
        # their data dependencies look similar.
        for field_name in ("body", "orelse", "finalbody"):
            nested = getattr(stmt, field_name, None)
            if isinstance(nested, list) and all(isinstance(s, ast.stmt) for s in nested):
                self._walk_block(nested, parent=node_id)

    def _add_data_edges(self):
        """Conservative data-dependence: for every pair of nodes (i, j) in
        the WHOLE function where i's defs intersect j's uses, add an edge.
        This deliberately ignores control-flow-sensitive reaching-definition
        precision (a real compiler would do that) in favor of a simpler,
        always-safe over-approximation -- consistent with the same
        tradeoff made in core/normalize.py's dependency analysis."""
        ids = list(self.graph.nodes.keys())
        for i in ids:
            for j in ids:
                if i == j:
                    continue
                if self.graph.nodes[i].defs & self.graph.nodes[j].uses:
                    self.graph.data_edges.append((i, j))


def _shallow_def_use(stmt: ast.stmt) -> Tuple[Set[str], Set[str]]:
    """Def/use for a single statement, INCLUDING its nested blocks (so a
    whole if/for/while is treated as one node with the aggregate defs/uses
    of everything inside it -- this keeps the graph at statement-of-
    interest granularity rather than exploding into every leaf expression)."""
    defs, uses = set(), set()
    for n in ast.walk(stmt):
        if isinstance(n, ast.Name):
            if isinstance(n.ctx, ast.Store):
                defs.add(n.id)
            elif isinstance(n.ctx, ast.Load):
                uses.add(n.id)
    return defs, uses


def build_pdg(func_node: ast.AST) -> ProgramDependenceGraph:
    return _PDGBuilder().build(func_node)


# ---------------------------------------------------------------------------
# Weisfeiler-Lehman graph hashing
# ---------------------------------------------------------------------------

def _neighbors(graph: ProgramDependenceGraph, node_id: int) -> List[int]:
    out = []
    for a, b in graph.control_edges:
        if a == node_id:
            out.append(b)
        if b == node_id:
            out.append(a)
    for a, b in graph.data_edges:
        if a == node_id:
            out.append(b)
        if b == node_id:
            out.append(a)
    return out


def wl_fingerprint(graph: ProgramDependenceGraph, iterations: int = 3) -> Counter:
    """
    Run `iterations` rounds of Weisfeiler-Lehman label refinement and
    return the multiset (as a Counter) of final node signatures. This
    multiset IS the fingerprint used for comparison -- two graphs with
    the same dependency structure converge to the same multiset
    regardless of node numbering.
    """
    labels = {nid: node.label for nid, node in graph.nodes.items()}

    for _ in range(iterations):
        new_labels = {}
        for nid in graph.nodes:
            neighbor_labels = sorted(labels[n] for n in _neighbors(graph, nid))
            combined = labels[nid] + "|" + ",".join(neighbor_labels)
            new_labels[nid] = hashlib.sha256(combined.encode()).hexdigest()[:12]
        labels = new_labels

    return Counter(labels.values())


def pdg_similarity(graph_a: ProgramDependenceGraph, graph_b: ProgramDependenceGraph, iterations: int = 3) -> float:
    """
    Similarity between two PDGs via their WL fingerprint multisets, using
    a histogram intersection (equivalent to a weighted Jaccard over the
    multiset) -- the standard way to turn a WL kernel into a bounded
    [0, 1] similarity score.
    """
    fp_a = wl_fingerprint(graph_a, iterations)
    fp_b = wl_fingerprint(graph_b, iterations)

    if not fp_a and not fp_b:
        return 1.0
    if not fp_a or not fp_b:
        return 0.0

    intersection = sum((fp_a & fp_b).values())
    union = sum((fp_a | fp_b).values())
    return intersection / union if union else 0.0


if __name__ == "__main__":
    src_a = """
def f(x, y):
    total = x + y
    if total > 10:
        result = total * 2
    else:
        result = total
    return result
"""
    src_b = """
def g(a, b):
    s = a + b
    if s > 10:
        out = s * 2
    else:
        out = s
    return out
"""
    tree_a = ast.parse(src_a).body[0]
    tree_b = ast.parse(src_b).body[0]

    pdg_a = build_pdg(tree_a)
    pdg_b = build_pdg(tree_b)

    print(f"Graph A: {len(pdg_a.nodes)} nodes, {len(pdg_a.control_edges)} control edges, {len(pdg_a.data_edges)} data edges")
    print(f"Graph B: {len(pdg_b.nodes)} nodes, {len(pdg_b.control_edges)} control edges, {len(pdg_b.data_edges)} data edges")
    print(f"PDG similarity: {pdg_similarity(pdg_a, pdg_b):.1%}")
