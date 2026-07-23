"""Ask Nepali Law — Streamlit UI.   Run:  streamlit run app.py"""
import streamlit as st
from rag import answer

st.set_page_config(page_title="Ask Nepali Law", page_icon="⚖️", layout="wide")

st.title("⚖️ Ask Nepali Law")
st.caption("Grounded answers from the actual text of Nepali law, with citations. "
           "Currently indexed: **Labour Act, 2017 (2074)**. "
           "Runs 100% locally — your questions never leave your computer.")

if "history" not in st.session_state:
    st.session_state.history = []

for turn in st.session_state.history:
    with st.chat_message(turn["role"]):
        st.markdown(turn["content"])
        if turn.get("sources"):
            with st.expander("📚 Sources used"):
                for s in turn["sources"]:
                    st.markdown(f"- **Section {s['section']}** — {s['title']} "
                                f"*(relevance {s['score']})*")

q = st.chat_input("e.g. How many days of maternity leave am I entitled to?")
if q:
    st.session_state.history.append({"role": "user", "content": q})
    with st.chat_message("user"):
        st.markdown(q)
    with st.chat_message("assistant"):
        with st.spinner("Searching the law and composing an answer…"):
            try:
                result = answer(q)
            except Exception as e:
                result = {"answer": f"Error: {e}. Is Ollama running with "
                          "`nomic-embed-text` and your chat model pulled?",
                          "sources": []}
        st.markdown(result["answer"])
        if result["sources"]:
            with st.expander("📚 Sources used"):
                for s in result["sources"]:
                    st.markdown(f"- **Section {s['section']}** — {s['title']} "
                                f"*(relevance {s['score']})*")
    st.session_state.history.append({"role": "assistant",
                                     "content": result["answer"],
                                     "sources": result["sources"]})

st.divider()
st.caption("⚠️ This tool provides legal information extracted from official "
           "law texts. It is not legal advice. Consult a qualified lawyer "
           "for your specific situation.")
