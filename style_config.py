import streamlit as st


def apply_custom_design():
    st.markdown(
        """
        <style>
            .stApp {
                background-color: #0f172a !important;
                color: #ffffff !important;
            }

            [data-testid="stSidebar"] {
                background-color: #020617 !important;
                border-right: 1px solid #1e293b;
            }

            div[data-testid="stMetric"] {
                background-color: #1e293b !important;
                border: 1px solid #334155 !important;
                border-radius: 8px;
                padding: 12px;
            }

            div[data-testid="stMetricLabel"] p {
                color: #94a3b8 !important;
            }

            div[data-testid="stMetricValue"] div {
                color: #38bdf8 !important;
            }

            .stTextInput input,
            .stMultiSelect [data-baseweb="select"] {
                background-color: #1e293b !important;
                color: white !important;
                border-color: #334155 !important;
            }

           footer,
                #MainMenu {
                visibility: hidden;
            }

        </style>
        """,
        unsafe_allow_html=True,
    )


def display_header():
    st.markdown(
        """
        <div style="text-align:center; padding:20px 0 24px;">
            <h1 style="color:white; margin:0; font-size:2.5rem;">FinQuery AI Analyst</h1>
            <p style="color:#38bdf8; font-weight:bold; margin-top:8px;">BCA Minor Project | Data Intelligence</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def display_footer():
    st.markdown(
        """
        <div style="text-align:center; color:#64748b; margin-top:48px;">
            DBUU 2025-26
        </div>
        """,
        unsafe_allow_html=True,
    )
