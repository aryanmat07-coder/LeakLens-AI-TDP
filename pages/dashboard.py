
import streamlit as st
import pandas as pd
import plotly.express as px

# ---------------------------------
# 1. PAGE TITLE
# ---------------------------------

st.title("📊 Business Expense Dashboard")
st.caption("Your business expense overview")

from upload_manager import render_upload_center

render_upload_center()


# ---------------------------------
# 2. CHECK UPLOADED DATA
# ---------------------------------

if "expense_df" not in st.session_state:
    st.warning("Please upload your expense file from the Home page first.")
    st.stop()

df = st.session_state["expense_df"].copy()

if df.empty:
    st.warning("No expense data available.")
    st.stop()

# Prepare data types
df["Date"] = pd.to_datetime(df["Date"], errors="coerce")

for col in ["Quantity", "Unit_Price", "Total_Amount"]:
    df[col] = pd.to_numeric(df[col], errors="coerce")

df = df.dropna(
    subset=["Date", "Supplier", "Total_Amount"]
)

if df.empty:
    st.warning("No valid expense records available.")
    st.stop()

# ---------------------------------
# 3. SMART FILTERS
# ---------------------------------

st.sidebar.divider()
st.sidebar.header("🔎 Smart Filters")

# Date filter
min_date = df["Date"].min().date()
max_date = df["Date"].max().date()

date_range = st.sidebar.date_input(
    "Select Date Range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

# Supplier filter
supplier_options = sorted(
    df["Supplier"].dropna().unique().tolist()
)

selected_suppliers = st.sidebar.multiselect(
    "Select Suppliers",
    options=supplier_options,
    default=supplier_options
)

# Expense amount filter
minimum_amount = float(df["Total_Amount"].min())
maximum_amount = float(df["Total_Amount"].max())

if minimum_amount < maximum_amount:

    amount_range = st.sidebar.slider(
        "Expense Amount Range (₹)",
        min_value=minimum_amount,
        max_value=maximum_amount,
        value=(minimum_amount, maximum_amount),
        step=max((maximum_amount - minimum_amount) / 100, 0.01)
    )

else:
    amount_range = (minimum_amount, maximum_amount)
    st.sidebar.caption(
        f"All records have the same amount: ₹{minimum_amount:,.2f}"
    )

# Apply filters
filtered_df = df.copy()

if len(date_range) == 2:
    start_date, end_date = date_range

    filtered_df = filtered_df[
        filtered_df["Date"].dt.date.between(
            start_date, end_date
        )
    ]

filtered_df = filtered_df[
    filtered_df["Supplier"].isin(selected_suppliers)
]

filtered_df = filtered_df[
    filtered_df["Total_Amount"].between(
        amount_range[0], amount_range[1]
    )
]

if filtered_df.empty:
    st.warning("No records match the selected filters.")
    st.stop()

# Use filtered data for dashboard
df = filtered_df.copy()

st.sidebar.success(
    f"{len(df)} records selected"
)


# ---------------------------------
# 3. CALCULATE METRICS
# ---------------------------------

total_expenses = df["Total_Amount"].sum()

total_invoices = df["Invoice_ID"].nunique()

duplicates = df[
    df.duplicated(
        subset=["Invoice_ID", "Supplier"],
        keep=False
    )
]

df = df.sort_values("Date").copy()

df["Previous_Price"] = (
    df.groupby(["Supplier", "Item"])["Unit_Price"]
    .shift(1)
)

df["Price_Increase_Percent"] = (
    (
        df["Unit_Price"] - df["Previous_Price"]
    ) / df["Previous_Price"]
) * 100

price_alerts = df[
    df["Price_Increase_Percent"] > 10
]

# ---------------------------------
# 4. DISPLAY KPI CARDS
# ---------------------------------

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Total Expenses",
    f"₹{total_expenses:,.2f}"
)

col2.metric(
    "Total Invoices",
    total_invoices
)

col3.metric(
    "Possible Duplicates",
    len(duplicates)
)

col4.metric(
    "Price Alerts",
    len(price_alerts)
)

st.divider()

# ---------------------------------
# 5. SUPPLIER EXPENSE CHART
# ---------------------------------

st.subheader("Supplier-wise Expenses")

supplier_data = (
    df.groupby("Supplier")["Total_Amount"]
    .sum()
    .reset_index()
)

fig1 = px.bar(
    supplier_data,
    x="Supplier",
    y="Total_Amount",
    title="Expenses by Supplier",
    color="Total_Amount"
)

st.plotly_chart(
    fig1,
    use_container_width=True
)

# ---------------------------------
# 6. MONTHLY EXPENSE CHART
# ---------------------------------

st.subheader("Monthly Expense Trend")

monthly_data = (
    df.assign(
        Month=df["Date"].dt.to_period("M").astype(str)
    )
    .groupby("Month")["Total_Amount"]
    .sum()
    .reset_index()
)

fig2 = px.line(
    monthly_data,
    x="Month",
    y="Total_Amount",
    markers=True,
    title="Monthly Spending"
)

st.plotly_chart(
    fig2,
    use_container_width=True
)

# ---------------------------------
# 7. RECENT TRANSACTIONS
# ---------------------------------

st.subheader("Recent Transactions")

recent_data = df.sort_values(
    "Date",
    ascending=False
).head(10)

st.dataframe(
    recent_data,
    use_container_width=True,
    hide_index=True
)

st.caption(
    "LeakLens AI | Business Expense Intelligence"
)
