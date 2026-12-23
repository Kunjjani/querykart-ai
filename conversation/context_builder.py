
import json


DEFAULT_MAX_CONTEXT_CHARS = 8000


def build_conversation_context(
    memory,
    max_context_chars=DEFAULT_MAX_CONTEXT_CHARS
):

    if (
        not isinstance(max_context_chars, int)
        or isinstance(max_context_chars, bool)
        or max_context_chars <= 0
    ):
        raise ValueError(
            "Context budget must be a positive integer."
        )

    history = memory.get_history()

    selected = []

    context = ""

    for turn in reversed(history):

        entry = {
            "previous_question": turn["question"],
            "previous_sql": turn["sql"],
            "row_count": turn["row_count"]
        }

        candidate = [entry] + selected

        candidate_context = json.dumps(
            candidate,
            ensure_ascii=False,
            indent=2
        )

        if len(candidate_context) > max_context_chars:
            break

        selected = candidate

        context = candidate_context

    return {
        "context": context,
        "available_turns": len(history),
        "selected_turns": len(selected),
        "excluded_turns": len(history) - len(selected),
        "context_length": len(context)
    }
