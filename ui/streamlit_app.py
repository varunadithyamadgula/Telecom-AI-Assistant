import sys
from pathlib import Path

import streamlit as st
import pandas as pd

# allow imports from project root (so we can import orchestration)
sys.path.append(str(Path(__file__).parent.parent))
from utils.database import run_query
from agents.service_agents import _load_customer_profile

from orchestration.graph import create_graph, TelecomAssistantState


def init_session():
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if "user_type" not in st.session_state:
        st.session_state.user_type = None
    if "email" not in st.session_state:
        st.session_state.email = None
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    if "graph" not in st.session_state:
        st.session_state.graph = create_graph()


def run_query_through_graph(query: str) -> str:
    """Send a query through our LangGraph workflow."""
    state: TelecomAssistantState = {
        "query": query,
        "customer_info": {"email": st.session_state.email},
        "classification": "",
        "intermediate_responses": {},
        "final_response": "",
        "chat_history": st.session_state.chat_history,
    }

    result = st.session_state.graph.invoke(state)
    return result["final_response"]


def sidebar_login():
    with st.sidebar:
        st.title("Telecom Service Assistant")

        if not st.session_state.authenticated:
            st.subheader("Login")
            email = st.text_input("Email Address").lower().strip()
            user_type = st.selectbox("User Type", ["Customer", "Admin"])

            if st.button("Login"):

                # ----------- ADMIN LOGIN VALIDATION -----------
                if user_type == "Admin":
                    if email != "admin1@gmail.com":
                        st.error("Invalid admin credentials")
                        return

                    # successful admin login
                    st.session_state.authenticated = True
                    st.session_state.user_type = "Admin"
                    st.session_state.email = email
                    st.success("Logged in as Admin")
                    st.rerun()

                # ----------- CUSTOMER LOGIN VALIDATION -----------
                if user_type == "Customer":

                    if not email or "@" not in email:
                        st.error("Please enter a valid email address.")
                        return

                    # check if this customer exists in DB
                    rows = run_query(
                        "SELECT * FROM customers WHERE email = :email LIMIT 1",
                        {"email": email},
                    )

                    if not rows:
                        st.error("Customer not found. Please enter a registered email.")
                        return

                    # successful customer login
                    st.session_state.authenticated = True
                    st.session_state.user_type = "Customer"
                    st.session_state.email = email
                    st.success("Logged in successfully")
                    st.rerun()

        else:
            # session already authenticated
            st.success(f"Logged in as {st.session_state.user_type}")
            st.text(f"Email: {st.session_state.email}")

            if st.button("Logout"):
                st.session_state.authenticated = False
                st.session_state.user_type = None
                st.session_state.email = None
                st.session_state.chat_history = []
                st.rerun()

def customer_view():
    st.title("Welcome to Telecom Service Assistant")

    tab1, tab2, tab3 = st.tabs(["Chat Assistant", "My Account", "Network Status"])

    # ---- Chat tab ----
    with tab1:
        st.header("Chat with our AI Assistant")

        for msg in st.session_state.chat_history:
            with st.chat_message(msg["role"]):
                st.write(msg["content"])

        if prompt := st.chat_input("How can I help you today?"):
            st.session_state.chat_history.append({"role": "user", "content": prompt})
            with st.chat_message("user"):
                st.write(prompt)

            with st.chat_message("assistant"):
                with st.spinner("Thinking..."):
                    response = run_query_through_graph(prompt)
                    st.write(response)

            st.session_state.chat_history.append(
                {"role": "assistant", "content": response}
            )

        # ---- My Account tab ----
    with tab2:
        st.header("My Account Information")

        # Load customer data from DB
        profile = _load_customer_profile(st.session_state.email)

        customer = profile.get("customer")
        current_plan = profile.get("current_plan")
        usage = profile.get("usage")

        # ------------ Customer Basic Info ------------
        if customer:
            st.subheader("Customer Details")
            st.write(f"**Name:** {customer['name']}")
            st.write(f"**Email:** {customer['email']}")
            st.write(f"**Customer ID:** {customer['customer_id']}")
        else:
            st.warning("Customer profile not found in database.")
            return

        # ------------ Current Plan Info (NO HARDCODE) ------------
        st.subheader("Current Plan")

        if current_plan:
            st.write(f"**Plan Name:** {current_plan['name']} ({current_plan['plan_id']})")
            st.write(f"**Monthly Cost:** ₹{current_plan['monthly_cost']}")

            col1, col2, col3 = st.columns(3)
            with col1:
                data_limit = (
                    "Unlimited" if current_plan["unlimited_data"]
                    else f"{current_plan['data_limit_gb']} GB"
                )
                st.metric("Data Limit", data_limit)

            with col2:
                voice_limit = (
                    "Unlimited" if current_plan["unlimited_voice"]
                    else f"{current_plan['voice_minutes']} mins"
                )
                st.metric("Voice Limit", voice_limit)

            with col3:
                sms_limit = (
                    "Unlimited" if current_plan["unlimited_sms"]
                    else f"{current_plan['sms_count']} SMS"
                )
                st.metric("SMS Limit", sms_limit)

        else:
            st.warning("No plan information found.")

        # ------------ Usage Info ------------
        st.subheader("Latest Usage")

        if usage:
            st.write(f"**Billing Period:** {usage['billing_period_start']} → {usage['billing_period_end']}")

            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Data Used", f"{usage['data_used_gb']} GB")

            with col2:
                voice_used = usage["voice_minutes_used"] or 0
                st.metric("Voice Used", f"{voice_used} mins")

            with col3:
                sms_used = usage["sms_count_used"] or 0
                st.metric("SMS Used", f"{sms_used}")

            st.write(f"**Total Bill Amount:** ₹{usage['total_bill_amount']}")

        else:
            st.warning("No usage data available.")

    # ---- Network Status tab ----
       # ---- Network Status tab ----
    with tab3:
        st.header("Network Status")

        # ------------------ Load coverage quality from DB ------------------
        try:
            coverage_rows = run_query("SELECT * FROM coverage_quality")
            if coverage_rows:
                coverage_df = pd.DataFrame(coverage_rows)
                st.subheader("4G / 5G Coverage Status by Region")
                st.dataframe(coverage_df, use_container_width=True)
            else:
                st.info("No coverage data available in the database.")
        except Exception as e:
            st.error(f"Failed to load coverage data: {e}")

        # ------------------ Load ongoing network incidents ------------------
        st.subheader("Network Incidents & Outages")

        try:
            incidents = run_query(
                "SELECT * FROM network_incidents WHERE status != 'Resolved'"
            )
            if incidents:
                incident_df = pd.DataFrame(incidents)
                st.dataframe(incident_df, use_container_width=True)
            else:
                st.success("No ongoing network issues reported.")
        except Exception as e:
            st.error(f"Failed to load incident data: {e}")


def admin_view():
    st.title("Admin Dashboard")

    tab1, tab2, tab3 = st.tabs(
        ["Knowledge Base Management", "Customer Support", "Network Monitoring"]
    )

    # ---- Knowledge base tab ----
    with tab1:
        st.header("Knowledge Base Management")
        st.subheader("Upload Documents to Knowledge Base")

        uploaded_files = st.file_uploader(
            "Upload PDF, Markdown, or Text files",
            type=["pdf", "md", "txt"],
            accept_multiple_files=True,
        )

        if uploaded_files:
            for f in uploaded_files:
                st.success(f"Processed {f.name} and added to knowledge base (demo)")

        st.subheader("Existing Documents")

        doc_df = pd.DataFrame({
            "Document Name": [
                "Service Plans Guide.md",
                "Network Troubleshooting Guide.md",
                "Billing FAQs.md",
                "Technical Support Guide.md",
            ],
            "Type": ["Markdown"] * 4,
            "Last Updated": ["2023-06-20", "2023-06-18", "2023-06-15", "2023-06-10"],
        })

        st.dataframe(doc_df, use_container_width=True)

    # ---- Support tab ----
    with tab2:
        st.header("Customer Support Dashboard")
        ticket_df = pd.DataFrame(
            {
                "Ticket ID": ["TKT004", "TKT005"],
                "Customer": ["Ananya Singh", "Vikram Reddy"],
                "Issue": ["Account reactivation", "Slow internet speeds"],
                "Status": ["In Progress", "Assigned"],
                "Priority": ["Medium", "Medium"],
                "Created": ["2023-06-15", "2023-06-17"],
            }
        )
        st.dataframe(ticket_df, use_container_width=True)

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Open Tickets", "2", "-3")
        with col2:
            st.metric("Avg. Resolution Time", "4.3 hours", "-0.5")
        with col3:
            st.metric("Customer Satisfaction", "92%", "+3%")

    # ---- Network monitoring tab ----
    with tab3:
        st.header("Network Monitoring")
        incident_df = pd.DataFrame(
            {
                "Incident ID": ["INC003"],
                "Type": ["Equipment Failure"],
                "Location": ["Delhi West"],
                "Affected Services": ["Voice, Data, SMS"],
                "Started": ["2023-06-15 08:15:00"],
                "Status": ["In Progress"],
                "Severity": ["Critical"],
            }
        )
        st.dataframe(incident_df, use_container_width=True)


def main():
    st.set_page_config(
        page_title="Telecom Service Assistant",
        page_icon="📶",
        layout="wide",
    )

    init_session()
    sidebar_login()

    if st.session_state.authenticated:
        if st.session_state.user_type == "Customer":
            customer_view()
        else:
            admin_view()
    else:
        st.title("Telecom Service Assistant")
        st.write("Please log in from the sidebar to continue.")
