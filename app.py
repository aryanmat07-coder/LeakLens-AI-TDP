import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px

from upload_manager import render_upload_center


# ---------------------------------
# 1. PAGE CONFIGURATION
# ---------------------------------

st.set_page_config(
    page_title="LeakLens AI",
    page_icon="🔍",
    layout="wide"
)


# ---------------------------------
# 2. PROFESSIONAL UI STYLING
# ---------------------------------

st.markdown("""
<style>
.main {
    background-color: #0E1117;
}

.block-container {
    padding-top: 2rem;
    padding-bottom: 2rem;
}

h1 {
    color: #FFFFFF;
    font-weight: 800;
}

h2, h3 {
    color: #E5E7EB;
}

[data-testid="stMetric"] {
    background-color: #1B2333;
    border: 1px solid #303B50;
    padding: 20px;
    border-radius: 12px;
}

[data-testid="stMetricLabel"] {
    color: #AAB7CF;
}

[data-testid="stMetricValue"] {
    color: #FFFFFF;
}

[data-testid="stSidebar"] {
    background-color: #111827;
}

[data-testid="stFileUploader"] {
    background-color: #1B2333;
    border-radius: 12px;
    padding: 10px;
}

.stTabs [data-baseweb="tab"] {
    font-weight: 600;
}

.stButton button,
.stDownloadButton button {
    border-radius: 8px;
    font-weight: 600;
}
</style>
""", unsafe_allow_html=True)


# ---------------------------------
# 3. CUSTOM HEADER
# ---------------------------------

st.title("🔍 LeakLens AI")
st.subheader("Find the Money Your Business Is Losing.")

st.write("AI-Powered Business Expense Intelligence System")
st.divider()


# ---------------------------------
# 4. SHARED FILE UPLOADER
# ---------------------------------

# The same upload component is also used by the other pages.
# It stores the processed dataframe in st.session_state["expense_df"].
render_upload_center()

df = st.session_state.get("expense_df")

if df is None or not isinstance(df, pd.DataFrame) or df.empty:
    st.info("Upload a supported expense file to start the analysis.")
    st.stop()


# ---------------------------------
# 5. VALIDATE AND PREPARE DATA
# ---------------------------------

required_columns = [
    "Invoice_ID",
    "Date",
    "Supplier",
    "Item",
    "Quantity",
    "Unit_Price",
    "Total_Amount"
]

df = df.copy()

# Standard column names are expected from upload_manager.py.
missing_columns = [
    column for column in required_columns
    if column not in df.columns
]

if missing_columns:
    st.error(
        "The extracted data is missing required fields: "
        + ", ".join(missing_columns)
    )
    st.info(
        "Please upload a structured expense file or a readable invoice "
        "containing the required information."
    )
    st.stop()

# Clean and convert fields without inventing missing values.
df["Date"] = pd.to_datetime(df["Date"], errors="coerce")

for column in ["Quantity", "Unit_Price", "Total_Amount"]:
    df[column] = pd.to_numeric(df[column], errors="coerce")

for column in ["Invoice_ID", "Supplier", "Item"]:
    df[column] = df[column].astype("string").str.strip()

# Keep records with valid numeric expense values.
# Missing invoice/date text is not fabricated; date-based charts skip missing dates.
df = df.dropna(subset=["Quantity", "Unit_Price", "Total_Amount"])

df = df[
    (df["Quantity"] > 0)
    & (df["Unit_Price"] >= 0)
    & (df["Total_Amount"] >= 0)
].copy()

if df.empty:
    st.error("No valid expense records could be analysed from this file.")
    st.stop()

# Keep the cleaned dataframe available to all other pages.
st.session_state["expense_df"] = df.copy()

# Show a note for files parsed from invoices/documents/images.
upload_filename = st.session_state.get("upload_filename", "")
upload_kind = st.session_state.get("upload_kind", "")

if upload_kind == "invoice":
    st.info(
        "Invoice data was extracted from the uploaded document. "
        "Check the extracted fields and values before relying on the analysis. "
        "If item-level details were not available, the invoice total may be "
        "represented as one unitemized record."
    )


# ---------------------------------
# 6. DUPLICATE DETECTION
# ---------------------------------

# Multiple item rows can belong to one invoice. Therefore, repeated
# Invoice_ID + Supplier pairs are only flagged for review, not declared fraud.
duplicates = df[
    df.duplicated(
        subset=["Invoice_ID", "Supplier"],
        keep=False
    )
].copy()


# ---------------------------------
# 7. PRICE COMPARISON
# ---------------------------------

df = df.sort_values("Date", na_position="last").copy()

df["Previous_Price"] = (
    df.groupby(["Supplier", "Item"], dropna=False)["Unit_Price"]
    .shift(1)
)

df["Price_Increase_Percent"] = np.where(
    df["Previous_Price"] > 0,
    (
        (df["Unit_Price"] - df["Previous_Price"])
        / df["Previous_Price"]
    ) * 100,
    np.nan
)

price_alerts = df[
    df["Price_Increase_Percent"] > 10
].copy()


# ---------------------------------
# 8. UNUSUAL SPENDING DETECTION
# ---------------------------------

average_spending = df["Total_Amount"].mean()
std_spending = df["Total_Amount"].std()

if pd.isna(std_spending):
    std_spending = 0

spending_limit = average_spending + (2 * std_spending)

unusual_spending = df[
    df["Total_Amount"] > spending_limit
].copy()


# ---------------------------------
# 9. AMOUNT MISMATCH DETECTION
# ---------------------------------

df["Expected_Amount"] = df["Quantity"] * df["Unit_Price"]

df["Amount_Mismatch"] = ~np.isclose(
    df["Total_Amount"],
    df["Expected_Amount"],
    rtol=0.001,
    atol=0.01
)

mismatch_records = df[
    df["Amount_Mismatch"]
].copy()


# ---------------------------------
# 10. DASHBOARD METRICS
# ---------------------------------

st.header("📊 Business Expense Dashboard")

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Total Expenses",
    f"₹{df['Total_Amount'].sum():,.2f}"
)

valid_invoice_ids = df["Invoice_ID"].dropna()
col2.metric(
    "Total Invoices",
    f"{valid_invoice_ids.nunique():,}"
)

col3.metric(
    "Possible Duplicate Records",
    len(duplicates)
)

col4.metric(
    "Price Alerts",
    len(price_alerts)
)

st.divider()


# ---------------------------------
# 11. CHARTS
# ---------------------------------

st.subheader("📈 Expense Analysis")

chart1, chart2 = st.columns(2)

with chart1:
    supplier_expenses = (
        df.dropna(subset=["Supplier"])
        .groupby("Supplier")["Total_Amount"]
        .sum()
        .reset_index()
    )

    if supplier_expenses.empty:
        st.info("Supplier-wise chart is unavailable because supplier names are missing.")
    else:
        fig1 = px.bar(
            supplier_expenses,
            x="Supplier",
            y="Total_Amount",
            title="Supplier-wise Expenses",
            color="Total_Amount"
        )

        st.plotly_chart(
            fig1,
            use_container_width=True
        )

with chart2:
    dated_expenses = df.dropna(subset=["Date"]).copy()

    if dated_expenses.empty:
        st.info("Monthly trend is unavailable because valid dates were not extracted.")
    else:
        monthly_expenses = (
            dated_expenses.assign(
                Month=dated_expenses["Date"].dt.to_period("M").astype(str)
            )
            .groupby("Month")["Total_Amount"]
            .sum()
            .reset_index()
        )

        fig2 = px.line(
            monthly_expenses,
            x="Month",
            y="Total_Amount",
            markers=True,
            title="Monthly Expense Trend"
        )

        st.plotly_chart(
            fig2,
            use_container_width=True
        )

st.divider()


# ---------------------------------
# 12. ALERTS SECTION
# ---------------------------------

st.header("🚨 Expense Intelligence Alerts")

tab1, tab2, tab3, tab4 = st.tabs([
    "Duplicate Records",
    "Price Changes",
    "Unusual Spending",
    "Amount Mismatch"
])

with tab1:
    st.subheader("Possible Duplicate Invoice References")

    if duplicates.empty:
        st.success("No possible duplicate invoice references found.")
    else:
        st.warning(
            f"{len(duplicates)} records share an Invoice ID and Supplier. "
            "Review them; multiple line items can legitimately belong to one invoice."
        )
        st.dataframe(
            duplicates,
            use_container_width=True
        )

with tab2:
    st.subheader("Supplier Price Changes")

    if price_alerts.empty:
        st.success("No significant price increases found.")
        st.caption(
            "Price comparison requires multiple records for the same supplier and item."
        )
    else:
        st.warning(f"{len(price_alerts)} price alerts found.")
        st.dataframe(
            price_alerts[
                [
                    "Date",
                    "Supplier",
                    "Item",
                    "Previous_Price",
                    "Unit_Price",
                    "Price_Increase_Percent"
                ]
            ],
            use_container_width=True
        )

with tab3:
    st.subheader("Unusual Spending")

    if unusual_spending.empty:
        st.success("No unusual spending detected using the current dataset threshold.")
    else:
        st.warning(f"{len(unusual_spending)} records need review.")
        st.dataframe(
            unusual_spending,
            use_container_width=True
        )

with tab4:
    st.subheader("Amount Calculation Mismatch")

    if mismatch_records.empty:
        st.success("No amount mismatches found.")
    else:
        st.warning(f"{len(mismatch_records)} mismatches found.")
        st.dataframe(
            mismatch_records,
            use_container_width=True
        )

st.divider()


# ---------------------------------
# 13. DOWNLOAD REPORT
# ---------------------------------

st.header("📥 Download Analysis Report")

report = df.to_csv(index=False).encode("utf-8")

st.download_button(
    label="Download Expense Analysis CSV",
    data=report,
    file_name="LeakLens_Analysis_Report.csv",
    mime="text/csv"
)


# ---------------------------------
# 14. FOOTER
# ---------------------------------

st.divider()

st.caption(
    "LeakLens AI | Business Expense Intelligence System"
)

st.caption(
    "Alerts indicate records that may need investigation. "
    "They do not establish fraud or confirmed financial loss."
)
