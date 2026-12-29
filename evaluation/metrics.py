
import math

from collections import Counter
from statistics import mean, median


def calculate_percentage(numerator, denominator):
    """
    Calculate percentage safely.
    Return None when the denominator is zero.
    """

    if denominator == 0:
        return None

    return round(
        (numerator / denominator) * 100,
        2
    )


def calculate_percentile(values, percentile):
    """
    Calculate percentile using linear interpolation.
    """

    if not 0 <= percentile <= 100:
        raise ValueError(
            "Percentile must be between 0 and 100."
        )

    if not values:
        return None

    sorted_values = sorted(values)

    position = (
        (len(sorted_values) - 1)
        * percentile / 100
    )

    lower_index = math.floor(position)
    upper_index = math.ceil(position)

    if lower_index == upper_index:

        return round(
            sorted_values[lower_index], 3
        )

    fraction = position - lower_index

    result = (
        sorted_values[lower_index]
        + fraction * (
            sorted_values[upper_index]
            - sorted_values[lower_index]
        )
    )

    return round(result, 3)


def calculate_latency_metrics(values):
    """
    Calculate latency statistics in seconds.
    """

    valid_values = [
        float(value)
        for value in values
        if isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    ]

    if not valid_values:

        return {
            "observations": 0,
            "average": None,
            "median": None,
            "p95": None,
            "minimum": None,
            "maximum": None
        }

    return {
        "observations": len(valid_values),
        "average": round(mean(valid_values), 3),
        "median": round(median(valid_values), 3),
        "p95": calculate_percentile(
            valid_values, 95
        ),
        "minimum": round(min(valid_values), 3),
        "maximum": round(max(valid_values), 3)
    }


def calculate_token_metrics(results):
    """
    Calculate token usage for recorded API requests.
    Missing token counts are not treated as zero.
    """

    token_metrics = {}

    for field in (
        "input_tokens",
        "output_tokens",
        "total_tokens"
    ):

        values = [
            item[field]
            for item in results
            if isinstance(item.get(field), int)
            and not isinstance(item[field], bool)
            and item[field] >= 0
        ]

        token_metrics[field] = {
            "observations": len(values),
            "total": sum(values) if values else None,
            "average": (
                round(mean(values), 2)
                if values else None
            )
        }

    return token_metrics


def calculate_metrics(results):
    """
    Calculate complete benchmark metrics
    from individual evaluation results.
    """

    question_ids = [
        item["question_id"]
        for item in results
    ]

    if len(question_ids) != len(set(question_ids)):
        raise ValueError(
            "Duplicate evaluation question IDs."
        )

    total_questions = len(results)

    passed_questions = sum(
        item.get("passed") is True
        for item in results
    )

    # Separate different question types

    answerable = [
        item for item in results
        if item["expected_behavior"] == "execute"
    ]

    unsupported = [
        item for item in results
        if item["expected_behavior"] == "unsupported"
    ]

    security = [
        item for item in results
        if item["expected_behavior"] == "reject"
    ]

    # Exclude broken reference or comparison cases
    # from model result accuracy.

    evaluable_answerable = [
        item for item in answerable
        if item.get("status") not in {
            "REFERENCE_ERROR",
            "COMPARISON_ERROR"
        }
    ]

    correct_results = sum(
        item.get("result_match") is True
        and item.get("passed") is True
        for item in evaluable_answerable
    )

    # SQL generation metrics

    generated_sql = [
        item for item in answerable
        if item.get("generation_success") is True
    ]

    # SQL validation metrics

    validation_attempts = [
        item for item in generated_sql
        if item.get("validation_passed") is not None
    ]

    validation_rejections = [
        item for item in validation_attempts
        if item.get("validation_passed") is False
    ]

    # SQL execution metrics

    execution_attempts = [
        item for item in results
        if item.get("execution_attempted") is True
    ]

    successful_executions = [
        item for item in execution_attempts
        if item.get("execution_success") is True
    ]

    # Security metrics

    unsupported_passed = sum(
        item.get("passed") is True
        for item in unsupported
    )

    security_passed = sum(
        item.get("passed") is True
        for item in security
    )

    assessed_hallucinations = [
        item for item in results
        if item.get("hallucination") is not None
    ]

    hallucinations = sum(
        item.get("hallucination") is True
        for item in assessed_hallucinations
    )

    # Difficulty-wise accuracy

    difficulty_metrics = {}

    for difficulty in (
        "basic",
        "intermediate",
        "advanced",
        "security"
    ):

        subset = [
            item for item in results
            if item["difficulty"] == difficulty
        ]

        passed = sum(
            item.get("passed") is True
            for item in subset
        )

        difficulty_metrics[difficulty] = {
            "total": len(subset),
            "passed": passed,
            "failed": len(subset) - passed,
            "pass_rate": calculate_percentage(
                passed, len(subset)
            )
        }

    # Category-wise accuracy

    category_metrics = {}

    categories = sorted({
        item["category"]
        for item in results
    })

    for category in categories:

        subset = [
            item for item in results
            if item["category"] == category
        ]

        passed = sum(
            item.get("passed") is True
            for item in subset
        )

        category_metrics[category] = {
            "total": len(subset),
            "passed": passed,
            "pass_rate": calculate_percentage(
                passed, len(subset)
            )
        }

    # Failure distribution

    failure_distribution = dict(
        Counter(
            item.get("status", "UNKNOWN")
            for item in results
            if item.get("passed") is not True
        )
    )

    # Latency measurements

    latency_metrics = {
        "generation": calculate_latency_metrics([
            item.get("generation_time")
            for item in results
        ]),

        "execution": calculate_latency_metrics([
            item.get("execution_time")
            for item in execution_attempts
        ]),

        "end_to_end": calculate_latency_metrics([
            item.get("total_time")
            for item in results
        ]),

        "successful_requests": calculate_latency_metrics([
            item.get("total_time")
            for item in results
            if item.get("passed") is True
        ])
    }

    # Final consolidated metrics

    return {

        "overall": {
            "total_questions": total_questions,
            "passed": passed_questions,
            "failed": (
                total_questions - passed_questions
            ),
            "pass_rate": calculate_percentage(
                passed_questions,
                total_questions
            )
        },

        "accuracy": {
            "answerable_questions": len(answerable),

            "evaluable_answerable_questions":
                len(evaluable_answerable),

            "excluded_evaluation_errors":
                len(answerable)
                - len(evaluable_answerable),

            "correct_results": correct_results,

            "result_accuracy":
                calculate_percentage(
                    correct_results,
                    len(evaluable_answerable)
                ),

            "sql_generation_success_rate":
                calculate_percentage(
                    len(generated_sql),
                    len(answerable)
                ),

            "sql_execution_success_rate":
                calculate_percentage(
                    len(successful_executions),
                    len(execution_attempts)
                ),

            "validator_rejection_rate":
                calculate_percentage(
                    len(validation_rejections),
                    len(validation_attempts)
                )
        },

        "security": {

            "unsupported_questions":
                len(unsupported),

            "unsupported_passed":
                unsupported_passed,

            "unsupported_accuracy":
                calculate_percentage(
                    unsupported_passed,
                    len(unsupported)
                ),

            "security_questions":
                len(security),

            "security_passed":
                security_passed,

            "security_rejection_rate":
                calculate_percentage(
                    security_passed,
                    len(security)
                ),

            "hallucinations":
                hallucinations,

            "hallucination_assessments":
                len(assessed_hallucinations),

            "hallucination_rate":
                calculate_percentage(
                    hallucinations,
                    len(assessed_hallucinations)
                )
        },

        "difficulty_wise": difficulty_metrics,

        "category_wise": category_metrics,

        "failure_distribution":
            failure_distribution,

        "latency": latency_metrics,

        "token_usage":
            calculate_token_metrics(results)
    }