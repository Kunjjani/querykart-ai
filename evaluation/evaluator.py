import math
from collections import Counter
from decimal import Decimal
from numbers import Real
from datetime import date, datetime

import pandas as pd


ABS_TOLERANCE = 0.01
REL_TOLERANCE = 1e-9


def normalize_value(value):

    # Handle NULL, NaN and NaT
    if pd.isna(value):
        return None

    # Normalize date and datetime values
    if isinstance(value, (datetime, date)):
        return value.isoformat()

    # Normalize numeric data types
    if isinstance(value, (Real, Decimal)):
        return value

    # Normalize text
    if isinstance(value, str):
        return value.strip()

    return value


def values_match(expected, actual):

    expected = normalize_value(expected)
    actual = normalize_value(actual)

    # Compare NULL values
    if expected is None or actual is None:
        return expected is None and actual is None

    # Compare numeric values
    if (
        isinstance(expected, (Real, Decimal))
        and isinstance(actual, (Real, Decimal))
    ):

        return math.isclose(
            float(expected),
            float(actual),
            rel_tol=REL_TOLERANCE,
            abs_tol=ABS_TOLERANCE
        )

    # Compare non-numeric values
    return expected == actual


def rows_match(expected_row, actual_row):

    if len(expected_row) != len(actual_row):
        return False

    return all(
        values_match(expected, actual)
        for expected, actual in zip(
            expected_row, actual_row
        )
    )


def compare_results(
    expected_df,
    actual_df,
    order_sensitive=False
):

    # Validate inputs
    if not isinstance(expected_df, pd.DataFrame):
        return False, "Invalid expected DataFrame."

    if not isinstance(actual_df, pd.DataFrame):
        return False, "Invalid actual DataFrame."

    # Compare row count
    if len(expected_df) != len(actual_df):

        return False, (
            f"Row count mismatch: "
            f"expected {len(expected_df)}, "
            f"actual {len(actual_df)}."
        )

    # Compare column count
    if len(expected_df.columns) != len(actual_df.columns):

        return False, (
            f"Column count mismatch: "
            f"expected {len(expected_df.columns)}, "
            f"actual {len(actual_df.columns)}."
        )

    # Convert DataFrames into rows
    expected_rows = list(
        expected_df.itertuples(index=False, name=None)
    )

    actual_rows = list(
        actual_df.itertuples(index=False, name=None)
    )

    # Compare ordered results
    if order_sensitive:

        for index, (expected, actual) in enumerate(
            zip(expected_rows, actual_rows)
        ):

            if not rows_match(expected, actual):

                return False, (
                    f"Result mismatch at row {index + 1}. "
                    f"Expected: {expected}, "
                    f"Actual: {actual}"
                )

        return True, "Ordered results match."

    # Compare unordered results
    # Preserve duplicate rows
    unmatched_indices = set(range(len(actual_rows)))

    for expected_row in expected_rows:

        matched_index = None

        for index in unmatched_indices:

            if rows_match(
                expected_row,
                actual_rows[index]
            ):

                matched_index = index
                break

        if matched_index is None:

            return False, (
                f"No matching row found for: "
                f"{expected_row}"
            )

        unmatched_indices.remove(matched_index)

    return True, "Unordered results match."