import time
import pandas as pd
import sqlglot
from sqlglot import exp

from database.connection import get_db_connection
from security.sql_validator import validate_sql


MAX_ROWS = 1000
QUERY_TIMEOUT_MS = 30000


def execute_sql(sql_query):

    # Validate SQL before execution
    is_valid, message = validate_sql(sql_query)

    if not is_valid:
        raise ValueError(message)

    # Parse the validated query
    query = sqlglot.parse_one(sql_query, read="mysql")

    # Apply a maximum result limit
    existing_limit = query.args.get("limit")

    if existing_limit is None:

        query = query.limit(MAX_ROWS + 1)

    else:

        limit_value = existing_limit.expression

        if not isinstance(limit_value, exp.Literal):
            raise ValueError("Invalid LIMIT expression.")

        if not limit_value.is_int:
            raise ValueError("LIMIT must be an integer.")

        if int(limit_value.this) > MAX_ROWS:
            query = query.limit(MAX_ROWS + 1)

    safe_sql = query.sql(dialect="mysql")

    # Validate the final SQL again
    is_valid, message = validate_sql(safe_sql)

    if not is_valid:
        raise ValueError(message)

    connection = None
    cursor = None

    start_time = time.perf_counter()

    try:

        connection = get_db_connection()
        cursor = connection.cursor(buffered=True)

        # Configure MySQL execution timeout
        cursor.execute(
            "SET SESSION max_execution_time = %s",
            (QUERY_TIMEOUT_MS,)
        )

        # Additional database-level protection
        cursor.execute("START TRANSACTION READ ONLY")

        print("\nExecuting SQL query...", flush=True)

        cursor.execute(safe_sql)

        rows = cursor.fetchall()
        columns = cursor.column_names

        truncated = len(rows) > MAX_ROWS

        # Convert results into a DataFrame
        dataframe = pd.DataFrame(
            rows[:MAX_ROWS],
            columns=columns
        )

        execution_time = time.perf_counter() - start_time

        return {
            "data": dataframe,
            "executed_sql": safe_sql,
            "row_count": len(dataframe),
            "execution_time": execution_time,
            "truncated": truncated
        }

    finally:

        if connection is not None:
            try:
                connection.rollback()
            finally:
                try:
                    if cursor is not None:
                        cursor.close()
                finally:
                    connection.close()