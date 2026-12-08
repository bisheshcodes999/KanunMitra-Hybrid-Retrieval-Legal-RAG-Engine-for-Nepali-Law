"""Ask Nepali Law — Streamlit UI.   Run:  streamlit run app.py"""
import streamlit as st

import rag

st.set_page_config(page_title="Ask Nepali Law", page_icon="⚖️", layout="wide")

st.title("⚖️ Ask Nepali Law")
st.caption("Grounded answers from the actual text of Nepali law, with citations. "
           "Currently indexed: **Labour Act, 2017 (2074)** and **Constitution of "
           "Nepal**. Runs 100% locally — your questions never leave your computer "
           "(unless you've configured a hosted fallback model).")

if "history" not in st.session_state:
    st.session_state.history = []

for turn in st.session_state.history:
    with st.chat_message(turn["role"]):
        (st.error if turn.get("error") else st.markdown)(turn["content"])
        if turn.get("sources"):
            with st.expander("📚 Sources used"):
                for s in turn["sources"]:
                    st.markdown(f"- **{s.get('label', 'Section ' + s['section'])}** "
                                f"— {s['title']} *(relevance {s['score']})*")

q = st.chat_input("e.g. How many days of maternity leave am I entitled to? "
                   "(or just say hi!)")
if q:
    # history passed to the model excludes the question we're about to ask
    # Failed turns (and the question that triggered them) are left out, so an
    # error message never gets fed back to the model as conversation context.
    turns = st.session_state.history
    history_for_model = [
        {"role": t["role"], "content": t["content"]}
        for i, t in enumerate(turns)
        if not t.get("error")
        and not (i + 1 < len(turns) and turns[i + 1].get("error"))
    ]
    st.session_state.history.append({"role": "user", "content": q})
    with st.chat_message("user"):
        st.markdown(q)

    with st.chat_message("assistant"):
        sources, failed = [], False
        try:
            with st.spinner("Searching the law…"):
                sources, gen = rag.answer_stream(q, history=history_for_model)
            answer_text = st.write_stream(gen)
        except Exception as e:
            failed = True
            answer_text = ("Sorry — I couldn't reach the language model, so I "
                           "can't answer right now. Make sure Ollama is running "
                           "with `bge-m3` and your chat model pulled (or "
                           "configure a hosted fallback — see README), then ask "
                           "again.")
            st.error(answer_text)
            with st.expander("Technical details"):
                st.code(f"{type(e).__name__}: {e}")
        if sources:
            with st.expander("📚 Sources used"):
                for s in sources:
                    st.markdown(f"- **{s.get('label', 'Section ' + s['section'])}** "
                                f"— {s['title']} *(relevance {s['score']})*")
    st.session_state.history.append({"role": "assistant",
                                     "content": answer_text,
                                     "sources": sources,
                                     "error": failed})

st.divider()
st.caption("⚠️ This tool provides legal information extracted from official "
           "law texts. It is not legal advice. Consult a qualified lawyer "
           "for your specific situation.")
