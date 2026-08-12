"""
Union-Find (Disjoint Set Union) with path compression + union by rank.

Used to cluster flagged submission pairs into groups ("plagiarism rings")
instead of reporting isolated pairs — the same job JPlag does with
agglomerative hierarchical clustering, implemented here with a simpler
and faster DSU since our clustering criterion (threshold-based pairwise
flag) doesn't need dendrogram-style linkage.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List


class UnionFind:
    def __init__(self, items: List[str]):
        self.parent: Dict[str, str] = {item: item for item in items}
        self.rank: Dict[str, int] = {item: 0 for item in items}

    def find(self, x: str) -> str:
        if self.parent[x] != x:
            self.parent[x] = self.find(self.parent[x])  # path compression
        return self.parent[x]

    def union(self, x: str, y: str) -> None:
        root_x, root_y = self.find(x), self.find(y)
        if root_x == root_y:
            return
        # union by rank
        if self.rank[root_x] < self.rank[root_y]:
            root_x, root_y = root_y, root_x
        self.parent[root_y] = root_x
        if self.rank[root_x] == self.rank[root_y]:
            self.rank[root_x] += 1

    def clusters(self) -> Dict[str, List[str]]:
        groups: Dict[str, List[str]] = defaultdict(list)
        for item in self.parent:
            groups[self.find(item)].append(item)
        # Only return groups with more than one member — singletons aren't
        # a "ring" worth reporting.
        return {root: members for root, members in groups.items() if len(members) > 1}


if __name__ == "__main__":
    uf = UnionFind(["a.py", "b.py", "c.py", "d.py", "e.py"])
    # simulate flagged pairs above threshold
    uf.union("a.py", "b.py")
    uf.union("b.py", "c.py")
    uf.union("d.py", "e.py")

    for root, members in uf.clusters().items():
        print(f"Cluster: {members}")
