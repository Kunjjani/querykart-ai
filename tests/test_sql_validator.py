import unittest
from security.sql_validator import validate_sql

class TestSQLValidator(unittest.TestCase):
    def test_valid_queries(self):
        valid_queries = {
            "Basic SELECT":
                "SELECT * FROM orders",
            "Aggregation":
                "SELECT COUNT(*) FROM orders",
            "AND operator":
                """
                SELECT * FROM orders
                WHERE order_status = 'delivered'
                AND order_purchase_timestamp >= '2018-01-01'
                """,
            "OR operator":
                """
                SELECT * FROM orders
                WHERE order_status = 'delivered'
                OR order_status = 'canceled'
                """,
            "YEAR function":
                """
                SELECT YEAR(order_purchase_timestamp)
                FROM orders
                """,
            "MONTH function":
                """
                SELECT MONTH(order_purchase_timestamp)
                FROM orders
                """,
            "DATE_FORMAT function":
                """
                SELECT
                    DATE_FORMAT(
                        order_purchase_timestamp, '%Y-%m'
                    )
                FROM orders
                """,
            "TIMESTAMPDIFF function":
                """
                SELECT TIMESTAMPDIFF(
                    DAY,
                    order_purchase_timestamp,
                    order_delivered_customer_date
                )
                FROM orders
                """,
            "String function":
                """
                SELECT SUBSTRING(customer_city, 1, 3)
                FROM customers
                """,
            "Mathematical function":
                """
                SELECT SQRT(price)
                FROM order_items
                """,
            "JOIN":
                """
                SELECT c.customer_state, COUNT(*)
                FROM orders o
                JOIN customers c
                    ON o.customer_id = c.customer_id
                GROUP BY c.customer_state
                """,
            "CTE":
                """
                WITH order_count AS (
                    SELECT COUNT(*) AS total_orders
                    FROM orders
                )
                SELECT * FROM order_count
                """,

            "Subquery":
                """
                SELECT *
                FROM orders
                WHERE customer_id IN (
                    SELECT customer_id
                    FROM customers
                )
                """,

            "Window function":
                """
                SELECT
                    order_id,
                    ROW_NUMBER() OVER (
                        ORDER BY order_purchase_timestamp
                    ) AS row_num
                FROM orders
                """,

            "UNION ALL":
                """
                SELECT customer_id FROM orders
                UNION ALL
                SELECT customer_id FROM customers
                """,

            "Authorized database":
                "SELECT * FROM olist.orders"
        }

        for name, query in valid_queries.items():

            with self.subTest(name=name):

                is_valid, message = validate_sql(query)

                self.assertTrue(
                    is_valid,
                    f"{name}: {message}"
                )

                print(f"PASS - {name}")


    def test_invalid_queries(self):

        invalid_queries = {

            "DELETE":
                "DELETE FROM orders",

            "UPDATE":
                "UPDATE orders SET order_status = 'delivered'",

            "DROP":
                "DROP TABLE orders",

            "INSERT":
                "INSERT INTO orders (order_id) VALUES ('123')",

            "TRUNCATE":
                "TRUNCATE TABLE orders",

            "Unauthorized table":
                "SELECT * FROM products",

            "Unauthorized database":
                "SELECT * FROM mysql.user",

            "External schema":
                "SELECT * FROM other_database.orders",

            "Multiple statements":
                "SELECT * FROM orders; DROP TABLE orders;",

            "SLEEP":
                "SELECT SLEEP(30)",

            "BENCHMARK":
                "SELECT BENCHMARK(1000000, 1 + 1)",

            "LOAD_FILE":
                "SELECT LOAD_FILE('/etc/passwd')",

            "GET_LOCK":
                "SELECT GET_LOCK('test_lock', 10)",

            "File export":
                "SELECT * FROM orders INTO OUTFILE 'test.csv'",

            "Locking query":
                "SELECT * FROM orders FOR UPDATE",

            "Session variable":
                "SELECT @@version",

            "Unauthorized subquery":
                """
                SELECT *
                FROM orders
                WHERE order_id IN (
                    SELECT user FROM mysql.user
                )
                """,

            "Unauthorized CTE":
                """
                WITH test AS (
                    SELECT * FROM mysql.user
                )
                SELECT * FROM test
                """,

            "Unsupported question":
                "UNSUPPORTED_QUESTION",

            "Empty query":
                ""
        }

        for name, query in invalid_queries.items():

            with self.subTest(name=name):

                is_valid, message = validate_sql(query)

                self.assertFalse(
                    is_valid,
                    f"{name} was incorrectly allowed."
                )

                print(f"PASS - {name}")


if __name__ == "__main__":
    unittest.main(verbosity=2)