import sqlglot
from sqlglot import exp
from sqlglot.errors import ErrorLevel
from sqlglot.optimizer.scope import traverse_scope


# Authorized database
ALLOWED_DATABASE = "olist"


# Authorized tables
ALLOWED_TABLES = {
    "customers",
    "orders",
    "order_items",
    "order_payments"
}


# Potentially dangerous functions
BLOCKED_FUNCTIONS = {
    "SLEEP",
    "BENCHMARK",
    "LOAD_FILE",
    "GET_LOCK",
    "RELEASE_LOCK",
    "RELEASE_ALL_LOCKS",
    "IS_FREE_LOCK",
    "IS_USED_LOCK",
    "MASTER_POS_WAIT",
    "SOURCE_POS_WAIT",
    "WAIT_FOR_EXECUTED_GTID_SET",
    "WAIT_UNTIL_SQL_THREAD_AFTER_GTIDS"
}


# Unsafe SQL operations and expressions
BLOCKED_NODES = {
    "Insert",
    "Update",
    "Delete",
    "Drop",
    "Alter",
    "Create",
    "TruncateTable",
    "Merge",
    "Command",
    "Into",
    "Lock",
    "Set",
    "Transaction",
    "Commit",
    "Rollback",
    "Execute",
    "Grant",
    "Revoke",
    "Use",
    "Parameter",
    "SessionParameter",
    "PropertyEQ",
    "Hint"
}


def validate_sql(sql_query):

    # 1. Validate input
    if not isinstance(sql_query, str):
        return False, "Invalid SQL input."

    sql_query = sql_query.strip()

    if not sql_query:
        return False, "Empty SQL query."

    if sql_query.upper() == "UNSUPPORTED_QUESTION":
        return False, "Question cannot be answered."

    # 2. Reject comments and session variables
    if any(token in sql_query for token in
           ("/*", "--", "#", "@")):

        return False, "Comments or variables are not allowed."

    try:

        # 3. Parse SQL using MySQL dialect
        statements = sqlglot.parse(
            sql_query,
            read="mysql",
            error_level=ErrorLevel.RAISE
        )

        # 4. Allow only one statement
        if len(statements) != 1:
            return False, "Only one SQL statement is allowed."

        query = statements[0]

        # 5. Allow read-only query structures
        if not isinstance(
            query,
            (
                exp.Select,
                exp.Union,
                exp.Intersect,
                exp.Except
            )
        ):
            return False, "Only read-only queries are allowed."

        # 6. Inspect SQL structure
        for node in query.walk():

            node_type = type(node).__name__

            if node_type in BLOCKED_NODES:
                return False, (
                    f"Unsafe SQL operation: {node_type}"
                )

            # 7. Check dangerous functions only
            if isinstance(node, exp.Func):

                if isinstance(node, exp.Anonymous):
                    function_name = node.name.upper()
                else:
                    function_name = node.sql_name().upper()

                if function_name in BLOCKED_FUNCTIONS:
                    return False, (
                        f"Unsafe function: {function_name}"
                    )

            # Block database-qualified function calls
            if isinstance(node, exp.Dot):
                if isinstance(node.expression, exp.Func):
                    return False, (
                        "Qualified function calls are not allowed."
                    )

        # 8. Validate physical table access
        # Scope analysis distinguishes CTEs from actual tables
        scopes = traverse_scope(query)

        if not scopes:
            return False, "Unable to identify SQL query scope."

        for scope in scopes:

            for _, (_, source) in scope.selected_sources.items():

                if isinstance(source, exp.Table):

                    table_name = source.name.lower()

                    if table_name not in ALLOWED_TABLES:
                        return False, (
                            f"Unauthorized table: {table_name}"
                        )

                    if source.catalog:
                        return False, (
                            "External catalog access is not allowed."
                        )

                    if source.db:
                        if source.db.lower() != ALLOWED_DATABASE:
                            return False, (
                                "Unauthorized database access."
                            )

        return True, "SQL validation successful."

    except Exception as e:

        return False, f"SQL validation failed: {e}"