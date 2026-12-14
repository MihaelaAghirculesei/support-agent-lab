"""Demo app: `uv run streamlit run app/streamlit_app.py`.

Two pages: try the agent on an email, and see how reliable it is, version after version.
"""

import streamlit as st

st.set_page_config(
    page_title="Support Agent Lab",
    page_icon=":material/support_agent:",
    layout="wide",
)

pages = [
    st.Page("views/try_agent.py", title="Try the agent", icon=":material/mail:", default=True),
    st.Page("views/results.py", title="Results", icon=":material/bar_chart:"),
]
st.navigation(pages, position="top").run()
