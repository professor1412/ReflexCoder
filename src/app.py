import streamlit as st
from pathlib import Path
import sys

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.document_loader import DocumentLoader
from src.langgraph_workflow import LangGraphCodeAssistant
from src.config import config

st.set_page_config(page_title="LangGraph Code Assistant", layout="wide")
st.title("🤖 LangGraph Code Assistant (Powered by Qwen)")

# Session state initialization
if "context" not in st.session_state:
    st.session_state.context = None
if "assistant" not in st.session_state:
    st.session_state.assistant = None
if "model" not in st.session_state:
    st.session_state.model = config.default_model

# Sidebar: setup & controls
with st.sidebar:
    st.header("⚙️ Setup")
    if st.button("📚 Load Documentation"):
        with st.spinner("Loading LCEL docs..."):
            loader = DocumentLoader()
            st.session_state.context = loader.load_lcel_docs()
            st.success(f"Loaded {len(st.session_state.context)} chars")
    if st.button("🔄 Create Assistant"):
        if st.session_state.context:
            with st.spinner("Initializing assistant..."):
                st.session_state.assistant = LangGraphCodeAssistant(
                    st.session_state.context,
                    model=st.session_state.model
                )
            st.success("Assistant ready!")
        else:
            st.error("Please load documentation first.")

    st.header("🔧 Settings")
    model_options = [
        "Qwen/Qwen2.5-72B-Instruct",
        "Qwen/Qwen2.5-7B-Instruct",
    ]
    st.selectbox(
        "Model",
        model_options,
        index=(model_options.index(st.session_state.model)
               if st.session_state.model in model_options else 0),
        key="model"
    )
    max_iterations = st.slider("Max Iterations", 1, 10, config.max_iterations)
    reflect_enabled = st.checkbox(
        "Enable reflection step",
        value=(config.reflection_mode == "reflect"),
        help="Ask the model to explicitly diagnose a failure before retrying, instead of just retrying directly."
    )

    if st.session_state.context:
        st.info(f"Docs loaded: {len(st.session_state.context)} chars")
    if st.session_state.assistant:
        st.info(f"Assistant: {st.session_state.model}")

# Main area
st.header("💬 Ask a Question")
question = st.text_area(
    "Enter your coding question about LCEL:",
    placeholder="e.g., How do I build a RAG chain in LCEL?",
    height=100
)

col1, col2 = st.columns([1, 1])
with col1:
    if st.button("🚀 Generate Solution", type="primary"):
        if not question:
            st.warning("Please enter a question.")
        elif not st.session_state.assistant:
            st.warning("Please create the assistant first (sidebar).")
        else:
            with st.spinner("Generating solution..."):
                st.session_state.assistant.max_iterations = max_iterations
                st.session_state.assistant.reflection_mode = "reflect" if reflect_enabled else "do_not_reflect"
                try:
                    result = st.session_state.assistant.generate_solution(question)
                    st.session_state.result = result
                    if result.get("generation"):
                        st.success("Solution generated!")
                    else:
                        st.error("No solution generated.")
                except Exception as e:
                    st.error(f"Failed to generate a solution: {e}")
with col2:
    if st.button("🔄 Retry"):
        if "result" in st.session_state:
            st.session_state.result = None
            st.rerun()

# Display results
if "result" in st.session_state and st.session_state.result:
    result = st.session_state.result
    solution = result.get("generation")
    if solution:
        tab1, tab2, tab3, tab4 = st.tabs(["📝 Description", "📦 Imports", "💻 Code", "❌ Errors"])
        with tab1:
            st.write(solution.prefix)
        with tab2:
            st.code(solution.imports, language="python")
        with tab3:
            st.code(solution.code, language="python")
        with tab4:
            if result.get("error") == "no":
                st.success("No errors detected")
            else:
                st.error(f"Iterations used: {result.get('iterations')}")
                # Show last error messages
                messages = result.get("messages", [])
                errors = [c for r, c in messages if r == "user" and ("fail" in c.lower() or "error" in c.lower())]
                for e in errors[-2:]:
                    st.error(e)
    else:
        st.warning("No solution in the result.")