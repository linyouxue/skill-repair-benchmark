"""Sparse prime-field rank check for the settlement system."""

PRIME = 1_000_000_007
MARGIN = 1e-4  # MW: include near-binding lines and exclude near-bound generators.


def modular_pivots(rows, row_order, col_order):
    """Sparse Gaussian elimination over a prime field, using a fill-reducing ordering."""
    n = len(rows)
    position = {int(col): i for i, col in enumerate(col_order)}
    matrix = [
        {position[col]: val % PRIME for col, val in rows[i].items() if val % PRIME}
        for i in row_order
    ]
    affected = [set() for _ in range(n)]
    for i, row in enumerate(matrix):
        for col in row:
            affected[col].add(i)
    product = 1
    for j, pivot_row in enumerate(matrix):
        pivot = pivot_row.get(j, 0)
        if not pivot:
            raise ValueError(f"Zero modular pivot at {j}; uniqueness not certified")
        product = product * pivot % PRIME
        inverse = pow(pivot, -1, PRIME)
        for i in affected[j]:
            if i <= j:
                continue
            row = matrix[i]
            multiplier = row.pop(j) * inverse % PRIME
            for col, value in pivot_row.items():
                if col <= j:
                    continue
                updated = (row.get(col, 0) - multiplier * value) % PRIME
                if updated:
                    row[col] = updated
                    affected[col].add(i)
                elif col in row:
                    del row[col]
                    affected[col].discard(i)
    return product
