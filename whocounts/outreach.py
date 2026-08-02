"""What you can still say when validity is off the table.

Suppressing sensitivity does not leave you with nothing. Two definitions run
over the same population disagree by a countable number of people, and that
count is a fact about the file rather than an inference about medicine. It
survives every gate.

So the honest deliverable for a care team is not "this list is 87% accurate."
It is "these two defensible definitions differ by 17,000 people, here is who
sits in the gap, and nobody can tell you which list is right from this data."
That is a worse answer and a truer one, and it is still enough to make a
decision with.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb

from .validate import _RULES


@dataclass
class Divergence:
    left: str
    right: str
    only_left: int
    only_right: int
    both: int
    neither: int

    @property
    def disagreement(self) -> int:
        return self.only_left + self.only_right

    @property
    def jaccard(self) -> float:
        union = self.both + self.only_left + self.only_right
        return self.both / union if union else 0.0


def divergence(con: duckdb.DuckDBPyConnection, left: str, right: str,
               table: str = "main_gold.gd_diabetes_signals") -> Divergence:
    a, b = _RULES[left], _RULES[right]
    only_l, only_r, both, neither = con.execute(f"""
        SELECT
          count(*) FILTER (WHERE ({a}) AND NOT ({b})),
          count(*) FILTER (WHERE NOT ({a}) AND ({b})),
          count(*) FILTER (WHERE ({a}) AND ({b})),
          count(*) FILTER (WHERE NOT ({a}) AND NOT ({b}))
        FROM {table}
    """).fetchone()
    return Divergence(left, right, only_l, only_r, both, neither)


def all_pairs(con: duckdb.DuckDBPyConnection,
              table: str = "main_gold.gd_diabetes_signals") -> list[Divergence]:
    ids = list(_RULES)
    return [divergence(con, ids[i], ids[j], table)
            for i in range(len(ids)) for j in range(i + 1, len(ids))]


def swing(con: duckdb.DuckDBPyConnection,
          table: str = "main_gold.gd_diabetes_signals") -> dict:
    """The headline a care team actually needs: how far can the list move?"""
    sizes = {}
    for pid, rule in _RULES.items():
        sizes[pid] = con.execute(
            f"SELECT count(*) FROM {table} WHERE {rule}").fetchone()[0]
    lo_id = min(sizes, key=sizes.get)
    hi_id = max(sizes, key=sizes.get)
    d = divergence(con, lo_id, hi_id, table)
    return {
        "sizes": sizes,
        "smallest": (lo_id, sizes[lo_id]),
        "largest": (hi_id, sizes[hi_id]),
        "ratio": sizes[hi_id] / sizes[lo_id] if sizes[lo_id] else 0.0,
        "in_larger_not_smaller": d.only_right if d.left == lo_id else d.only_left,
    }
