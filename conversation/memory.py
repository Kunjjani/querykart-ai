
from dataclasses import dataclass, asdict
from collections import deque
from datetime import datetime, timezone


DEFAULT_MAX_TURNS = 5


@dataclass(frozen=True)
class ConversationTurn:

    question: str
    sql: str
    row_count: int
    timestamp: str


class ConversationMemory:

    def __init__(self, max_turns=DEFAULT_MAX_TURNS):

        if (
            not isinstance(max_turns, int)
            or isinstance(max_turns, bool)
            or max_turns <= 0
        ):
            raise ValueError(
                "max_turns must be a positive integer."
            )

        self.max_turns = max_turns

        self._history = deque(
            maxlen=max_turns
        )

    def add_turn(self, question, sql, row_count):

        if (
            not isinstance(question, str)
            or not question.strip()
        ):
            raise ValueError(
                "Question must be a non-empty string."
            )

        if (
            not isinstance(sql, str)
            or not sql.strip()
        ):
            raise ValueError(
                "SQL must be a non-empty string."
            )

        if sql.strip().upper() == "UNSUPPORTED_QUESTION":

            raise ValueError(
                "Unsupported questions cannot be stored."
            )

        if (
            not isinstance(row_count, int)
            or isinstance(row_count, bool)
            or row_count < 0
        ):
            raise ValueError(
                "row_count must be a non-negative integer."
            )

        turn = ConversationTurn(
            question=question.strip(),
            sql=sql.strip(),
            row_count=row_count,
            timestamp=datetime.now(
                timezone.utc
            ).isoformat()
        )

        self._history.append(turn)

        return turn

    def get_history(self):

        return [
            asdict(turn)
            for turn in self._history
        ]

    def get_latest_turn(self):

        if not self._history:
            return None

        return asdict(
            self._history[-1]
        )

    def clear(self):

        self._history.clear()

    def is_empty(self):

        return len(self._history) == 0

    def __len__(self):

        return len(self._history)
