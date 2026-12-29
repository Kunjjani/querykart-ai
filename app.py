"""QueryKart AI: session-scoped Streamlit interface."""
import streamlit as st
from conversation.memory import ConversationMemory
from ui_helpers import as_frame, csv_bytes, demo_question, session_metrics, chart_frame, should_pause_live

def render_app(*, public_demo_only=False):
    """Render the shared UI; the public entrypoint always disables live execution."""
    st.set_page_config(page_title='QueryKart AI', page_icon='📊', layout='wide')
    MAX_DISPLAY_TURNS = 20


    def reset_chat():
        st.session_state.turns = []
        st.session_state.memory = ConversationMemory()
        st.session_state.next_turn_id = 0
        st.session_state.live_ack = False
        st.session_state.pause_live = False
        st.session_state.busy = False
        st.session_state.show_pause_notice = False


    def memory_changed():
        if not st.session_state.use_memory:
            st.session_state.memory.clear()


    if 'turns' not in st.session_state:
        reset_chat()

    # Apply failure pause before constructing the checkbox widget on this rerun.
    if st.session_state.get('pause_live', False):
        st.session_state.live_ack = False
        st.session_state.pause_live = False
        st.session_state.show_pause_notice = True

    st.title('QueryKart AI')
    st.caption('Public interactive demo • synthetic data • no live model or database access' if public_demo_only else 'Natural-language analytics • MySQL • optional RAG and conversation memory')
    with st.sidebar:
        st.header('Chat settings')
        if public_demo_only:
            st.caption('Execution mode: Public offline demo (live access disabled)')
            mode = 'Offline demo'
        else:
            mode = st.radio('Execution mode', ['Offline demo', 'Live Gemini + MySQL'],
                            key='mode', on_change=reset_chat)
        live = not public_demo_only and mode == 'Live Gemini + MySQL'
        use_memory = st.checkbox('Conversation memory', value=True, key='use_memory',
                                 on_change=memory_changed)
        use_rag = False if public_demo_only else st.checkbox('Use RAG', value=True, key='use_rag', disabled=not live)
        if not live:
            st.caption('RAG is not executed in offline demo mode.')
        else:
            st.warning('Each submitted question may use one Gemini request. Live mode requires configured credentials, MySQL and an indexed RAG store if enabled.')
            st.checkbox('I understand — enable live requests', key='live_ack')
            if st.session_state.get('show_pause_notice') and not st.session_state.live_ack:
                st.info('Live requests paused after a failure. Enable them explicitly to continue; previous successful history is retained.')
        st.button('New chat / clear history', on_click=reset_chat, width="stretch")
        st.divider()
        metrics_box = st.container()
        st.caption('Memory: latest 5 successful turns. Display: latest 20 attempts. Turning memory off clears its context.')

    if not live:
        st.info('Offline demo — all results are synthetic. No API calls or MySQL queries. Try “Show monthly sales in 2018” followed by “What about 2017?”.')
    else:
        st.caption('Live mode: results come from the existing validated SQL pipeline. Review SQL and results before relying on them.')


    def show_result(result, turn_id):
        if result.get('status') != 'SUCCESS':
            st.warning(result.get('message', 'Question could not be completed.'))
            st.caption(f"Status: {result.get('status', 'UNKNOWN')}")
            return
        st.write(result.get('message', 'Query executed successfully.'))
        frame = as_frame(result.get('data'))
        if result.get('truncated'):
            st.warning('Only a limited result set is displayed. Charts and exports use these rows only.')
        cols = st.columns(3)
        cols[0].metric('Returned rows', result.get('row_count', len(frame)))
        elapsed = result.get('total_time')
        cols[1].metric('Time', f'{elapsed:.2f} s' if elapsed is not None else '—')
        tokens = result.get('total_tokens')
        cols[2].metric('Tokens', tokens if tokens is not None else '—')
        st.dataframe(frame, width="stretch", hide_index=True)
        st.download_button('Download displayed rows (CSV)', csv_bytes(frame),
                           file_name=f'querykart_turn_{turn_id}.csv', mime='text/csv',
                           key=f'csv_{turn_id}', disabled=frame.empty, on_click='ignore')
        chart_data = chart_frame(frame)
        numeric = list(chart_data.select_dtypes(include='number').columns)
        if len(frame) >= 2 and len(frame) <= 1000 and numeric and len(frame.columns) >= 2:
            with st.expander('Chart builder'):
                y = st.selectbox('Value', numeric, key=f'y_{turn_id}')
                x = st.selectbox('Category / time', [c for c in frame.columns if c != y], key=f'x_{turn_id}')
                chart = st.radio('Chart type', ['Bar', 'Line'], horizontal=True, key=f'chart_{turn_id}')
                plot = chart_data[[x, y]].dropna()
                if plot.empty or not plot[x].is_unique:
                    st.caption('Choose an axis with unique, non-empty values; no automatic aggregation is applied.')
                elif chart == 'Bar':
                    st.bar_chart(plot, x=x, y=y)
                else:
                    st.line_chart(plot, x=x, y=y)
        with st.expander('SQL and diagnostics'):
            st.code(result.get('sql') or '', language='sql')
            executed = result.get('executed_sql')
            if executed and executed != result.get('sql'):
                st.caption('Executed SQL (may include a result limit)')
                st.code(executed, language='sql')
            fields = ('memory_turns_used', 'rag_enabled', 'rag_examples', 'rag_similarity_scores',
                      'generation_time', 'execution_time', 'rag_retrieval_time', 'input_tokens', 'output_tokens')
            st.json({key: result[key] for key in fields if key in result})


    for turn in st.session_state.turns:
        with st.chat_message('user'):
            st.write(turn['question'])
        with st.chat_message('assistant'):
            show_result(turn['result'], turn['id'])

    question = st.chat_input('Ask a business question', key='question_input',
                             disabled=st.session_state.get('busy', False) or (live and not st.session_state.live_ack))
    if question and question.strip() and not st.session_state.get('busy', False) and (not live or st.session_state.live_ack):
        st.session_state.busy = True
        try:
            with st.chat_message('user'):
                st.write(question)
            with st.chat_message('assistant'):
                with st.status('Processing question…', expanded=True) as status:
                    def progress(message):
                        status.update(label=message)
                    try:
                        if live and not public_demo_only:
                            from services.chat_service import process_question
                            result = process_question(question, st.session_state.memory,
                                                      use_rag=use_rag, use_memory=use_memory,
                                                      progress=progress)
                        else:
                            result = demo_question(question, st.session_state.memory, use_memory)
                    except Exception as exc:
                        result = {'status': 'APP_ERROR', 'message': f'Application request failed ({type(exc).__name__}). Check local configuration.'}
                    ok = result.get('status') == 'SUCCESS'
                    status.update(label='Completed' if ok else 'Question not completed',
                                  state='complete' if ok else 'error', expanded=False)
                turn_id = st.session_state.next_turn_id
                st.session_state.next_turn_id += 1
                st.session_state.turns.append({'id': turn_id, 'question': question, 'result': result})
                st.session_state.turns = st.session_state.turns[-MAX_DISPLAY_TURNS:]
                if live and should_pause_live(result):
                    st.session_state.pause_live = True
        finally:
            st.session_state.busy = False
        st.rerun()

    with metrics_box:
        st.subheader('Recent chat metrics')
        metrics = session_metrics(st.session_state.turns)
        st.metric('Questions retained', metrics['questions'])
        st.metric('Successful', metrics['successful'])
        st.metric('Reported tokens', metrics['tokens'] if metrics['tokens'] is not None else '—')
        st.metric('Memory turns', len(st.session_state.memory))
        st.caption('Demo metrics cover retained synthetic turns; no API quota is consumed.' if public_demo_only else 'Metrics cover retained turns, not provider quota. Failed requests may also consume quota.')


if __name__ == "__main__":
    render_app()
