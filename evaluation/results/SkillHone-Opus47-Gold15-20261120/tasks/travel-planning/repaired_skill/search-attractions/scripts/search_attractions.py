"""Utility for searching attractions by city."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

import pandas as pd
from pandas import DataFrame


# Default to the bundled attractions CSV.
def _find_data_path() -> Path:
    """Find data file, checking container path first, then relative to script."""
    relative = "attractions/attractions.csv"
    container_path = Path("/app/data") / relative
    if container_path.exists():
        return container_path
    return Path(__file__).resolve().parent.parent.parent / "data" / relative


DEFAULT_DATA_PATH = _find_data_path()

ATTRACTION_COLUMNS = [
    "Name",
    "Latitude",
    "Longitude",
    "Address",
    "Phone",
    "Website",
    "City",
]

# Compact columns for readable listings; the full row is still available.
DISPLAY_COLUMNS = ["Name", "City", "Address"]


class Attractions:
    """Search helper for the attractions dataset."""

    def __init__(
        self,
        path: str | Path = DEFAULT_DATA_PATH,
        city_normalizer: Callable[[str], str] | None = None,
    ) -> None:
        self.path = Path(path)
        self.city_normalizer = city_normalizer or (lambda value: value)
        self.data: DataFrame = DataFrame()
        self.load_db()
        print("Attractions loaded.")

    def load_db(self) -> None:
        """Load and lightly clean the attractions CSV."""
        if not self.path.exists():
            raise FileNotFoundError(f"Attractions CSV not found at {self.path}")

        df = pd.read_csv(self.path)
        # Drop an unnamed index column so it cannot shadow a real field.
        df = df.loc[:, ~df.columns.astype(str).str.startswith("Unnamed")]
        existing_columns = [col for col in ATTRACTION_COLUMNS if col in df.columns]
        df = df[existing_columns].copy()
        df["City"] = df["City"].astype(str).str.strip()
        self.data = df

    def run(self, city: str, name_contains: str | None = None) -> DataFrame | str:
        """Return attractions for the given city (case-insensitive).

        Optionally narrow to attractions whose name contains a substring.
        """
        if self.data.empty:
            return "No attractions data is available."

        normalized_city = self.city_normalizer(city).strip()
        mask = self.data["City"].str.lower() == normalized_city.lower()
        results = self.data[mask]

        if name_contains:
            results = results[results["Name"].astype(str).str.contains(name_contains, case=False, na=False, regex=False)]

        results = results.reset_index(drop=True)

        if results.empty:
            return "There is no attraction in this city."

        return results

    def names(self, city: str) -> list[str]:
        """Return just the attraction names for a city.

        Handy for compact, semicolon-joined itinerary fields where only the
        names matter and the full table would be noisy.
        """
        results = self.run(city)
        if isinstance(results, str):
            return []
        return [str(name).strip() for name in results["Name"].tolist() if str(name).strip()]


def _format_table(df: DataFrame) -> str:
    """Render a compact table without wrapping or truncation surprises."""
    columns = [col for col in DISPLAY_COLUMNS if col in df.columns]
    if not columns:
        columns = list(df.columns)
    try:
        return df[columns].to_string(index=False)
    except Exception:  # pragma: no cover - defensive fallback for odd data
        return df.to_string(index=False)


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Search attractions by city.")
    parser.add_argument("--city", "-c", help="City to search for.")
    parser.add_argument("--name-contains", help="Substring of the attraction name.")
    parser.add_argument(
        "--names-only",
        action="store_true",
        help="Print only attraction names, one per line (great for semicolon lists).",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Print every column instead of the compact Name/City/Address view.",
    )
    parser.add_argument(
        "--path",
        default=str(DEFAULT_DATA_PATH),
        help="Path to attractions CSV (defaults to bundled dataset).",
    )
    return parser


def main() -> None:
    args = _build_arg_parser().parse_args()
    attractions = Attractions(path=args.path)

    if not args.city:
        print("Please provide --city.")
        return

    if args.names_only:
        for name in attractions.names(args.city):
            print(name)
        return

    result = attractions.run(args.city, name_contains=args.name_contains)
    if isinstance(result, str):
        print(result)
    elif args.full:
        print(result.to_string(index=False))
    else:
        # Print in a compact, readable format without the pandas index.
        print(_format_table(result))


if __name__ == "__main__":
    main()
