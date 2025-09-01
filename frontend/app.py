import streamlit as st
import requests

API_URL = "http://backend:8000/query"  # service name from docker-compose

st.set_page_config(page_title="HUDAR Legal Assistant", page_icon="⚖️")

st.title("⚖️ HUDAR Legal Assistant")

# ----- keep chat history -----
if "messages" not in st.session_state:
    st.session_state.messages = []

# ----- render past messages (user / assistant) -----
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ----- bottom input box -----
if prompt := st.chat_input("Enter your question..."):
    # --- user message ---
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # --- call backend API ---
    with st.chat_message("assistant"):
        with st.spinner("🤖 Thinking..."):
            try:
                resp = requests.post(API_URL, json={"query": prompt}, timeout=30)
                data = resp.json()

                if "answer" in data:
                    answer = data["answer"]
                else:
                    answer = f"❌ Error: {data.get('error', 'unknown error')}"

            except Exception as e:
                answer = f"❌ Failed to connect to API: {e}"

            # show in UI + add to history
            st.markdown(answer)
            st.session_state.messages.append({"role": "assistant", "content": answer})
