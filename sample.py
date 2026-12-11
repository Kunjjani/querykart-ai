import time

from llm.sql_generator import generate_sql
from database.executor import execute_sql


user_question = input("Enter your business question: ")

start_time = time.perf_counter()

try:

    # Step 1: Generate SQL using Gemini
    generated_sql = generate_sql(user_question)

    print("\nGenerated SQL:")
    print(generated_sql)

    # Step 2: Check unsupported questions
    if generated_sql == "UNSUPPORTED_QUESTION":

        print("\nThis question cannot be answered "
              "using the available database.")

    else:

        # Step 3: Validate and execute SQL
        result = execute_sql(generated_sql)

        # Step 4: Display results
        print("\nExecuted SQL:")
        print(result["executed_sql"])

        print("\nQuery Results:")
        print(result["data"].to_string(index=False))

        # Step 5: Display execution statistics
        print("\nExecution Statistics:")

        print("Rows returned:", result["row_count"])

        print(
            "Database execution time:",
            round(result["execution_time"], 3),
            "seconds"
        )

        print(
            "Results truncated:",
            result["truncated"]
        )

        print(
            "Total response time:",
            round(time.perf_counter() - start_time, 3),
            "seconds"
        )

except Exception as e:

    print("\nError:", e)