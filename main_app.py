from pathlib import Path
import os
import re
import sqlite3

import pandas as pd
import streamlit as st

from style_config import apply_custom_design, display_footer, display_header


BASE_DIR = Path(__file__).resolve().parent
DB_FILE = BASE_DIR / "finance.db"
CSV_FILE = BASE_DIR / "expenses.csv"
REQUIRED_COLUMNS = {"date", "description", "category", "amount"}


try:
    import google.generativeai as genai
except ImportError:
    genai = None


def get_secret(name):
    try:
        return st.secrets.get(name)
    except Exception:
        return None


@st.cache_data(show_spinner=False)
def load_data():
    if DB_FILE.exists():
        with sqlite3.connect(DB_FILE) as conn:
            df = pd.read_sql_query("SELECT * FROM transactions", conn)
    elif CSV_FILE.exists():
        df = pd.read_csv(CSV_FILE)
    else:
        return None, f"Neither {DB_FILE.name} nor {CSV_FILE.name} was found."

    missing = REQUIRED_COLUMNS.difference(df.columns)
    if missing:
        return None, f"Missing required column(s): {', '.join(sorted(missing))}"

    df = df.copy()
    df["date"] = pd.to_datetime(df["date"], dayfirst=True, errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df["category"] = df["category"].fillna("Uncategorized").astype(str)
    df["description"] = df["description"].fillna("").astype(str)
    df = df.dropna(subset=["date", "amount"])

    if df.empty:
        return None, "No valid transaction rows were found."

    return df.sort_values("date"), None


def configure_ai(api_key):
    if genai is None:
        return None, None, "Install google-generativeai to enable AI analysis."

    if not api_key:
        return None, None, "Add a Gemini API key in the sidebar to enable AI analysis."

    genai.configure(api_key=api_key)

    try:
        available_models = [
            model.name
            for model in genai.list_models()
            if "generateContent" in getattr(model, "supported_generation_methods", [])
        ]
    except Exception as exc:
        return None, None, f"Could not fetch Gemini models for this API key: {exc}"

    if not available_models:
        return None, None, "No Gemini text-generation models are available for this API key."

    preferred_models = [
        "models/gemini-2.0-flash-lite",
        "models/gemini-2.0-flash",
        "models/gemini-flash-latest",
        "models/gemini-2.5-flash",
        "models/gemini-1.5-flash",
    ]
    model_name = next(
        (name for name in preferred_models if name in available_models),
        available_models[0],
    )

    return genai.GenerativeModel(model_name), model_name, None


def get_local_answer(df, question):
    category_summary = (
        df.groupby("category", as_index=False)["amount"]
        .sum()
        .sort_values("amount", ascending=False)
    )
    monthly_summary = (
        df.assign(month=df["date"].dt.strftime("%b %Y"))
        .groupby("month", as_index=False)["amount"]
        .sum()
    )

    question_lower = question.lower()
    mentioned_categories = get_mentioned_categories(df, question)

    if mentioned_categories:
        filtered_df = df[df["category"].isin(mentioned_categories)]
        category_total = filtered_df["amount"].sum()
        category_names = ", ".join(mentioned_categories)
        return (
            f"{category_names} spending is Rs. {category_total:,.2f} "
            f"across {len(filtered_df)} transactions."
        )

    if "category" in question_lower or "categories" in question_lower:
        lines = [
            f"{row.category}: Rs. {row.amount:,.2f}"
            for row in category_summary.itertuples(index=False)
        ]
        return "Spending by category:\n" + "\n".join(lines)

    if "month" in question_lower or "monthly" in question_lower:
        lines = [
            f"{row.month}: Rs. {row.amount:,.2f}"
            for row in monthly_summary.itertuples(index=False)
        ]
        return "Monthly spending:\n" + "\n".join(lines)

    if "highest" in question_lower or "top" in question_lower or "most" in question_lower:
        top_row = category_summary.iloc[0]
        return f"Highest spending category is {top_row['category']} with Rs. {top_row['amount']:,.2f}."

    if "average" in question_lower or "avg" in question_lower:
        return f"Average transaction amount is Rs. {df['amount'].mean():,.2f}."

    if any(word in question_lower for word in ["total", "spending", "spent", "expense", "expenses", "kharcha", "kharach"]):
        return f"Total spending is Rs. {df['amount'].sum():,.2f} across {len(df)} transactions."

    return (
        f"Total spending is Rs. {df['amount'].sum():,.2f} across {len(df)} transactions. "
        f"The highest spending category is {category_summary.iloc[0]['category']}."
    )


def should_show_shopping_groceries_chart(question):
    question_lower = question.lower()
    return (
        "shopping" in question_lower
        and "grocer" in question_lower
        and ("month" in question_lower or "monthly" in question_lower)
        and ("chart" in question_lower or "bar" in question_lower or "compare" in question_lower)
    )


def should_show_expenses_area_chart(question):
    question_lower = question.lower()
    return (
        ("area" in question_lower or "over time" in question_lower or "trend" in question_lower)
        and ("expense" in question_lower or "spending" in question_lower or "amount" in question_lower)
        and ("chart" in question_lower or "plot" in question_lower or "graph" in question_lower)
    )


def contains_any(text, keywords):
    return any(keyword in text for keyword in keywords)


def get_requested_limit(question, default=10):
    match = re.search(r"\b(\d{1,3})\b", question)
    if not match:
        return default
    return max(1, min(int(match.group(1)), 100))


def asks_for_recent_transactions(question):
    question_lower = question.lower()
    asks_for_rows = contains_any(
        question_lower,
        ["transaction", "transactions", "record", "records", "entry", "entries"],
    )
    asks_for_recent = contains_any(
        question_lower,
        ["recent", "latest", "last", "newest", "most recent", "abhi", "naya"],
    )
    return asks_for_rows and asks_for_recent


def asks_for_transaction_table(question):
    question_lower = question.lower()
    mentions_transaction_rows = contains_any(
        question_lower,
        [
            "transaction",
            "transactions",
            "record",
            "records",
            "entry",
            "entries",
        ],
    )
    asks_to_show = contains_any(
        question_lower,
        ["show", "list", "display", "give", "get", "fetch", "dikhao", "dikhado", "batao"],
    )
    asks_for_ordered_rows = contains_any(
        question_lower,
        [
            "recent",
            "latest",
            "last",
            "newest",
            "oldest",
            "first",
            "earliest",
            "top",
            "highest",
            "largest",
            "biggest",
            "lowest",
            "smallest",
            "least",
        ],
    )
    asks_for_expense_rows = contains_any(
        question_lower,
        ["expense list", "expenses list", "list of expense", "list of expenses"],
    ) or (
        contains_any(question_lower, ["expense", "expenses"])
        and asks_for_ordered_rows
    )
    return (mentions_transaction_rows or asks_for_expense_rows) and (
        asks_to_show or asks_for_ordered_rows
    )


def get_transaction_table(df, question):
    question_lower = question.lower()
    table_df = df.copy()
    mentioned_categories = get_mentioned_categories(table_df, question)

    if mentioned_categories:
        table_df = table_df[table_df["category"].isin(mentioned_categories)]

    if contains_any(question_lower, ["oldest", "first", "earliest"]):
        title_prefix = "Oldest"
        table_df = table_df.sort_values("date", ascending=True)
    elif contains_any(question_lower, ["top", "highest", "largest", "biggest"]):
        title_prefix = "Highest Amount"
        table_df = table_df.sort_values("amount", ascending=False)
    elif contains_any(question_lower, ["lowest", "smallest", "least"]):
        title_prefix = "Lowest Amount"
        table_df = table_df.sort_values("amount", ascending=True)
    else:
        title_prefix = "Most Recent"
        table_df = table_df.sort_values("date", ascending=False)

    limit = len(table_df) if "all" in question_lower else get_requested_limit(question)
    return title_prefix, table_df.head(limit)


def show_transaction_table(df, question):
    title_prefix, transaction_df = get_transaction_table(df, question)

    if transaction_df.empty:
        st.warning("No transactions match this query in the current filters.")
        return

    st.subheader(f"{title_prefix} {len(transaction_df)} Transactions")
    st.dataframe(
        transaction_df.assign(date=transaction_df["date"].dt.strftime("%d-%m-%Y")),
        use_container_width=True,
        hide_index=True,
    )

    total = transaction_df["amount"].sum()
    st.info(f"Showing {len(transaction_df)} transactions. Total amount: Rs. {total:,.2f}.")


def show_recent_transactions(df, question):
    limit = get_requested_limit(question)
    recent_df = df.sort_values("date", ascending=False).head(limit)

    st.subheader(f"Most Recent {len(recent_df)} Transactions")
    st.dataframe(
        recent_df.assign(date=recent_df["date"].dt.strftime("%d-%m-%Y")),
        use_container_width=True,
        hide_index=True,
    )

    total = recent_df["amount"].sum()
    st.info(f"Showing {len(recent_df)} most recent transactions. Total amount: Rs. {total:,.2f}.")


def asks_for_chart(question):
    question_lower = question.lower()
    return contains_any(
        question_lower,
        [
            "chart",
            "graph",
            "plot",
            "visual",
            "visualize",
            "diagram",
            "bar",
            "pie",
            "donut",
            "area",
            "line",
            "trend",
            "compare",
            "comparison",
            "bana",
            "banao",
            "banado",
            "dikhao",
            "dikhado",
            "draw",
        ],
    )


def asks_for_local_calculation(question):
    question_lower = question.lower()
    return contains_any(
        question_lower,
        [
            "total",
            "spending",
            "spent",
            "expense",
            "expenses",
            "amount",
            "category",
            "categories",
            "month",
            "monthly",
            "highest",
            "top",
            "most",
            "average",
            "avg",
            "kitna",
            "kitni",
            "kharcha",
            "kharach",
            "kul",
        ],
    )


def show_monthly_category_comparison(df, categories):
    category_lookup = {category.lower(): category for category in df["category"].unique()}
    selected_categories = [
        category_lookup[category.lower()]
        for category in categories
        if category.lower() in category_lookup
    ]

    if len(selected_categories) < 2:
        st.warning("Shopping and Groceries data must both be available in the selected filters.")
        return

    chart_df = df[df["category"].isin(selected_categories)].copy()
    chart_df["month"] = chart_df["date"].dt.to_period("M").dt.to_timestamp()
    chart_df = (
        chart_df.groupby(["month", "category"], as_index=False)["amount"]
        .sum()
        .sort_values("month")
    )

    pivot_df = chart_df.pivot(index="month", columns="category", values="amount").fillna(0)
    pivot_df.index = pivot_df.index.strftime("%b %Y")
    pivot_df.index.name = "Month"
    st.subheader(f"Monthly Spending: {' vs '.join(selected_categories)}")
    st.bar_chart(pivot_df, use_container_width=True)
    st.dataframe(
        pivot_df.reset_index(),
        use_container_width=True,
        hide_index=True,
    )


def show_total_expenses_area_chart(df):
    chart_df = df.copy()
    chart_df["date"] = chart_df["date"].dt.date
    chart_df = (
        chart_df.groupby("date", as_index=False)["amount"]
        .sum()
        .sort_values("date")
    )
    chart_df["cumulative_amount"] = chart_df["amount"].cumsum()

    st.subheader("Total Expenses Over Time")
    st.area_chart(
        chart_df.set_index("date")[["cumulative_amount"]],
        use_container_width=True,
    )
    st.dataframe(
        chart_df.rename(
            columns={
                "date": "Date",
                "amount": "Daily Expense",
                "cumulative_amount": "Total Expenses",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )


def detect_chart_type(question):
    question_lower = question.lower()
    if not asks_for_chart(question):
        return None
    if "pie" in question_lower or "donut" in question_lower:
        return "pie"
    if "area" in question_lower:
        return "area"
    if "line" in question_lower or "trend" in question_lower:
        return "line"
    if "bar" in question_lower or "compare" in question_lower or "comparison" in question_lower:
        return "bar"
    if "chart" in question_lower or "graph" in question_lower or "plot" in question_lower:
        return "bar"
    return None


def get_mentioned_categories(df, question):
    question_lower = question.lower()
    return [
        category
        for category in sorted(df["category"].unique())
        if category.lower() in question_lower
    ]


def get_monthly_summary(df):
    chart_df = df.copy()
    chart_df["month"] = chart_df["date"].dt.to_period("M").dt.to_timestamp()
    chart_df = (
        chart_df.groupby("month", as_index=False)["amount"]
        .sum()
        .sort_values("month")
    )
    chart_df["month"] = chart_df["month"].dt.strftime("%b %Y")
    return chart_df


def get_daily_summary(df):
    chart_df = df.copy()
    chart_df["date"] = chart_df["date"].dt.date
    return (
        chart_df.groupby("date", as_index=False)["amount"]
        .sum()
        .sort_values("date")
    )


def show_chart_analysis(chart_df, label_column, value_column="amount"):
    total = chart_df[value_column].sum()
    top_row = chart_df.sort_values(value_column, ascending=False).iloc[0]
    st.info(
        f"Analysis: Total expense is Rs. {total:,.2f}. "
        f"Highest value is {top_row[label_column]} with Rs. {top_row[value_column]:,.2f}."
    )


def render_requested_chart(df, question):
    chart_type = detect_chart_type(question)
    if chart_type is None:
        return False

    question_lower = question.lower()
    mentioned_categories = get_mentioned_categories(df, question)
    chart_df = df[df["category"].isin(mentioned_categories)].copy() if mentioned_categories else df.copy()

    if chart_df.empty:
        st.warning("Selected categories do not have data in the current filters.")
        return True

    is_monthly = "month" in question_lower or "monthly" in question_lower
    is_time_chart = (
        is_monthly
        or "time" in question_lower
        or "date" in question_lower
        or "daily" in question_lower
        or chart_type in ["area", "line"]
    )
    is_category_chart = "category" in question_lower or "categories" in question_lower or chart_type == "pie"

    if len(mentioned_categories) >= 2 and is_monthly:
        show_monthly_category_comparison(chart_df, mentioned_categories)
        st.info(get_local_answer(chart_df, question))
        return True

    if chart_type == "pie":
        pie_df = (
            chart_df.groupby("category", as_index=False)["amount"]
            .sum()
            .sort_values("amount", ascending=False)
        )
        st.subheader("Expense Share by Category")
        st.vega_lite_chart(
            pie_df,
            {
                "mark": {"type": "arc", "innerRadius": 0},
                "encoding": {
                    "theta": {"field": "amount", "type": "quantitative"},
                    "color": {"field": "category", "type": "nominal"},
                    "tooltip": [
                        {"field": "category", "type": "nominal"},
                        {"field": "amount", "type": "quantitative", "format": ",.2f"},
                    ],
                },
            },
            use_container_width=True,
        )
        st.dataframe(pie_df, use_container_width=True, hide_index=True)
        show_chart_analysis(pie_df, "category")
        return True

    if is_time_chart:
        if is_monthly:
            time_df = get_monthly_summary(chart_df)
            index_column = "month"
            title = "Monthly Expenses"
        else:
            time_df = get_daily_summary(chart_df)
            index_column = "date"
            title = "Expenses Over Time"

        if "total" in question_lower or "cumulative" in question_lower or chart_type == "area":
            time_df["total_expenses"] = time_df["amount"].cumsum()
            value_column = "total_expenses"
            title = "Total Expenses Over Time"
        else:
            value_column = "amount"

        st.subheader(title)
        plot_df = time_df.set_index(index_column)[[value_column]]
        if chart_type == "area":
            st.area_chart(plot_df, use_container_width=True)
        elif chart_type == "line":
            st.line_chart(plot_df, use_container_width=True)
        else:
            st.bar_chart(plot_df, use_container_width=True)

        st.dataframe(time_df, use_container_width=True, hide_index=True)
        show_chart_analysis(time_df, index_column, value_column)
        return True

    if is_category_chart or chart_type == "bar":
        category_df = (
            chart_df.groupby("category", as_index=False)["amount"]
            .sum()
            .sort_values("amount", ascending=False)
        )
        st.subheader("Expenses by Category")
        plot_df = category_df.set_index("category")[["amount"]]
        if chart_type == "line":
            st.line_chart(plot_df, use_container_width=True)
        elif chart_type == "area":
            st.area_chart(plot_df, use_container_width=True)
        else:
            st.bar_chart(plot_df, use_container_width=True)

        st.dataframe(category_df, use_container_width=True, hide_index=True)
        show_chart_analysis(category_df, "category")
        return True

    return False


def build_finance_context(df):
    category_summary = df.groupby("category", as_index=False)["amount"].sum()
    category_summary = category_summary.sort_values("amount", ascending=False)
    monthly_summary = df.assign(month=df["date"].dt.strftime("%b %Y"))
    monthly_summary = monthly_summary.groupby("month", as_index=False)["amount"].sum()

    return f"""
Total transactions: {len(df)}
Total spending: {df["amount"].sum():.2f}
Date range: {df["date"].min().date()} to {df["date"].max().date()}

Spending by category:
{category_summary.to_string(index=False)}

Spending by month:
{monthly_summary.to_string(index=False)}
"""


st.set_page_config(page_title="FinQuery AI Analyst", layout="wide")
apply_custom_design()
display_header()

df_raw, error_message = load_data()

if error_message:
    st.error(error_message)
    st.info("Run db_setup.py once after updating expenses.csv.")
    display_footer()
    st.stop()

with st.sidebar:
    st.title("Dashboard Settings")
    st.write(f"Total database records: **{len(df_raw)}**")

    all_categories = sorted(df_raw["category"].unique())
    selected_categories = st.multiselect(
        "Filter Categories",
        options=all_categories,
        default=all_categories,
    )

    api_key = (
        get_secret("GEMINI_API_KEY")
        or os.getenv("GEMINI_API_KEY")
        or st.text_input("Gemini API Key", type="password")
    )

    st.divider()
    st.download_button(
        "Export CSV Report",
        data=df_raw.to_csv(index=False),
        file_name="finance_report.csv",
        mime="text/csv",
    )

df = df_raw[df_raw["category"].isin(selected_categories)].copy()

if df.empty:
    st.warning("No records match the selected filters.")
    display_footer()
    st.stop()

total_spent = df["amount"].sum()
avg_transaction = df["amount"].mean()
top_category = df.groupby("category")["amount"].sum().idxmax()

col1, col2, col3 = st.columns(3)
col1.metric("Total Transactions", len(df))
col2.metric("Total Spent", f"Rs. {total_spent:,.2f}")
col3.metric("Top Category", top_category)

st.markdown("<br>", unsafe_allow_html=True)

st.subheader("FinQuery AI Analyst")
user_query = st.text_input("Ask a finance question")

if user_query:
    if asks_for_transaction_table(user_query):
        show_transaction_table(df, user_query)
    elif render_requested_chart(df, user_query):
        pass
    elif should_show_shopping_groceries_chart(user_query):
        show_monthly_category_comparison(df, ["Shopping", "Groceries"])
        st.info(get_local_answer(df[df["category"].isin(["Shopping", "Groceries"])], user_query))
    elif should_show_expenses_area_chart(user_query):
        show_total_expenses_area_chart(df)
        st.info(f"Total expenses over time end at Rs. {df['amount'].sum():,.2f}.")
    elif asks_for_local_calculation(user_query):
        st.info(get_local_answer(df, user_query))
    else:
        model, model_name, ai_error = configure_ai(api_key)
        if ai_error:
            st.warning(ai_error)
            st.info(get_local_answer(df, user_query))
        else:
            st.caption(f"Using Gemini model: {model_name}")
            with st.spinner("Analyzing your finance data..."):
                try:
                    prompt = f"""
You are a finance data analyst. Answer the user's question using only this summarized transaction data.
Be concise, use exact totals from the context, and format money as rupees.

Context:
{build_finance_context(df)}

Question: {user_query}
"""
                    response = model.generate_content(prompt)
                    st.success(response.text.strip())
                except Exception as exc:
                    error_text = str(exc)
                    if "429" in error_text or "quota" in error_text.lower():
                        st.warning(
                            "Gemini quota is temporarily exhausted. Showing a local calculation instead."
                        )
                        st.info(get_local_answer(df, user_query))
                    else:
                        st.error(f"AI analysis failed: {exc}")

st.divider()

st.subheader("Verified Expenditure Breakdown")
summary_df = df.groupby("category", as_index=False)["amount"].sum()
summary_df = summary_df.sort_values("amount", ascending=False)
st.bar_chart(summary_df, x="category", y="amount")

st.subheader("Recent Transactions")
recent_df = df.sort_values("date", ascending=False).head(20)
st.dataframe(
    recent_df.assign(date=recent_df["date"].dt.strftime("%d-%m-%Y")),
    use_container_width=True,
    hide_index=True,
)

with st.expander("Summary Details"):
    st.write(f"Average transaction amount: Rs. {avg_transaction:,.2f}")
    st.write(f"Records shown after filters: {len(df)}")
    st.write(f"Date range: {df['date'].min().date()} to {df['date'].max().date()}")

display_footer()
