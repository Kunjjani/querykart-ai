"""UI-only helpers. No Gemini, MySQL or Streamlit dependency."""
import pandas as pd
from decimal import Decimal
from numbers import Real
import math


def as_frame(data):
    frame = data.copy() if isinstance(data, pd.DataFrame) else pd.DataFrame(data)
    # Streamlit requires unique column labels. Preserve all columns and order.
    used = set()
    labels = []
    for col in frame.columns:
        base = str(col)
        name = base
        n = 2
        while name in used:
            name = f"{base}_{n}"
            n += 1
        used.add(name)
        labels.append(name)
    frame.columns = labels
    return frame


def csv_bytes(frame):
    # Protect spreadsheet users against text cells/headers interpreted as formulas.
    def safe(value):
        if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
            return "'" + value
        if isinstance(value, str) and value.startswith(('\t', '\r', '\n')):
            return "'" + value
        return value
    export = frame.copy()
    for col in export.columns:
        export[col] = export[col].map(safe)
    export.columns = [safe(col) for col in export.columns]
    return export.to_csv(index=False).encode('utf-8-sig')


def session_metrics(turns):
    results = [turn['result'] for turn in turns]
    tokens = [r['total_tokens'] for r in results if r.get('total_tokens') is not None]
    return {'questions': len(results),
            'successful': sum(r.get('status') == 'SUCCESS' for r in results),
            'tokens': sum(tokens) if tokens else None}


def demo_question(question, memory, use_memory=True):
    """Fixed synthetic fixtures, not a model or a database simulation of accuracy."""
    q = ' '.join(question.lower().strip().rstrip('?.').split())
    year = None
    used_turns = 0
    if q in ('show monthly sales in 2018', 'show monthly sales in 2017'):
        year = int(q[-4:])
    elif q == 'what about 2017' and use_memory and memory.get_latest_turn():
        previous = memory.get_latest_turn()['question'].lower()
        if 'monthly sales' in previous:
            year = 2017
            used_turns = 1
    result = dict(status='UNSUPPORTED', question=question, data=None, sql=None,
                  row_count=0, truncated=False, rag_enabled=False, rag_examples=[],
                  memory_enabled=use_memory, memory_turns_used=used_turns,
                  message='Offline demo supports the two sample questions only.',
                  total_tokens=None, total_time=None)
    if year is None:
        return result
    sql = ("SELECT DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m') AS month, "
           "SUM(i.price) AS sales FROM orders o JOIN order_items i "
           "ON o.order_id = i.order_id WHERE o.order_status = 'delivered' "
           f"AND o.order_purchase_timestamp >= '{year}-01-01' "
           f"AND o.order_purchase_timestamp < '{year+1}-01-01' "
           "GROUP BY 1 ORDER BY 1")
    frame = pd.DataFrame({'month': [f'{year}-{i:02d}' for i in range(1, 13)],
                          'sales': [1000 + (year-2017)*250 + i*80 + (i%3)*120 for i in range(1,13)]})
    result.update(status='SUCCESS', data=frame, sql=sql, row_count=len(frame),
                  message='Synthetic demo results; no database or model was contacted.')
    if use_memory:
        memory.add_turn(question, sql, len(frame))
    return result


PAUSE_STATUSES = frozenset({"API_TIMEOUT", "API_UNAVAILABLE", "RATE_LIMIT", "API_AUTH_ERROR", "GENERATION_ERROR", "APP_ERROR"})


def chart_frame(frame):
    """Chart-only numeric conversion; preserve exact table and CSV values."""
    plot = frame.copy()
    for col in plot.columns:
        values = plot[col].dropna()
        if len(values) and any(isinstance(v, Decimal) for v in values) and all(
            isinstance(v, (Decimal, Real)) and not isinstance(v, bool) for v in values
        ):
            def finite_float(v):
                if pd.isna(v):
                    return float("nan")
                try:
                    number = float(v)
                    return number if math.isfinite(number) else float("nan")
                except (ValueError, OverflowError):
                    return float("nan")
            plot[col] = plot[col].map(finite_float).astype(float)
    return plot


def should_pause_live(result):
    return result.get("status") in PAUSE_STATUSES
