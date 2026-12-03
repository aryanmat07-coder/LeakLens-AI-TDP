
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px

# ---------------------------------
# 1. PAGE CONFIGURATION
# ---------------------------------

st.set_page_config(
    page_title="LeakLens AI",
    page_icon="🔍",
    layout="wide"
)


# ---------------------------------
# PROFESSIONAL UI STYLING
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
# 2. CUSTOM HEADER
# ---------------------------------

st.title("🔍 LeakLens AI")
st.subheader("Find the Money Your Business Is Losing.")

st.write(
    "AI-Powered Business Expense Intelligence System"
)

st.divider()

# ---------------------------------
# 3. FILE UPLOAD
# ---------------------------------

st.sidebar.header("Upload Expense Data")

uploaded_file = st.sidebar.file_uploader(
    "Upload CSV or Excel file",
    type=["csv", "xlsx"]
)


# ---------------------------------
# 4. LOAD DATA
# ---------------------------------

if uploaded_file is not None:

    try:
        if uploaded_file.name.endswith(".csv"):
            df = pd.read_csv(
                uploaded_file,
                sep=None,
                engine="python",
                encoding="utf-8-sig"
            )
        else:
            df = pd.read_excel(uploaded_file)

        st.success("File uploaded successfully!")

    except Exception as e:
        st.error(f"Unable to read file: {e}")
        st.stop()

else:
    st.info("Please upload an expense CSV or Excel file.")
    st.stop()



# ---------------------------------
# 5. VALIDATE COLUMNS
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

# Clean column names
df.columns = (
    df.columns.astype(str)
    .str.replace("\ufeff", "", regex=False)
    .str.strip()
)

missing_columns = [
    col for col in required_columns
    if col not in df.columns
]

if missing_columns:

    st.error(
        f"Missing columns: {', '.join(missing_columns)}"
    )

    st.write("Columns detected in your file:")
    st.write(list(df.columns))

    st.info(
        "Please check your CSV or Excel column names."
    )

    st.stop()


# ---------------------------------
# 6. DATA CLEANING
# ---------------------------------

df = df.copy()

df["Date"] = pd.to_datetime(
    df["Date"], errors="coerce"
)

for col in ["Quantity", "Unit_Price", "Total_Amount"]:
    df[col] = pd.to_numeric(
        df[col], errors="coerce"
    )

df["Invoice_ID"] = df["Invoice_ID"].astype("string").str.strip()
df["Supplier"] = df["Supplier"].astype("string").str.strip()
df["Item"] = df["Item"].astype("string").str.strip()

df = df.dropna(
    subset=required_columns
)

df = df[
    (df["Quantity"] > 0) &
    (df["Unit_Price"] >= 0) &
    (df["Total_Amount"] >= 0)
]

if df.empty:
    st.error("No valid records found in this file.")
    st.stop()

# Save cleaned data for other pages
st.session_state["expense_df"] = df.copy()

# ---------------------------------
# 7. DUPLICATE DETECTION
# ---------------------------------

duplicates = df[
    df.duplicated(
        subset=["Invoice_ID", "Supplier"],
        keep=False
    )
].copy()

# ---------------------------------
# 8. PRICE COMPARISON
# ---------------------------------

df = df.sort_values("Date").copy()

df["Previous_Price"] = (
    df.groupby(["Supplier", "Item"])["Unit_Price"]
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
# 9. UNUSUAL SPENDING DETECTION
# ---------------------------------

average_spending = df["Total_Amount"].mean()
std_spending = df["Total_Amount"].std()

if pd.isna(std_spending):
    std_spending = 0

spending_limit = (
    average_spending + (2 * std_spending)
)

unusual_spending = df[
    df["Total_Amount"] > spending_limit
].copy()

# ---------------------------------
# 10. AMOUNT MISMATCH DETECTION
# ---------------------------------

df["Expected_Amount"] = (
    df["Quantity"] * df["Unit_Price"]
)

df["Amount_Mismatch"] = (
    ~np.isclose(
        df["Total_Amount"],
        df["Expected_Amount"],
        rtol=0.001,
        atol=0.01
    )
)

mismatch_records = df[
    df["Amount_Mismatch"]
].copy()

# ---------------------------------
# 11. DASHBOARD METRICS
# ---------------------------------

st.header("📊 Business Expense Dashboard")

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Total Expenses",
    f"₹{df['Total_Amount'].sum():,.2f}"
)

col2.metric(
    "Total Invoices",
    f"{df['Invoice_ID'].nunique():,}"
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
# 12. CHARTS
# ---------------------------------

st.subheader("📈 Expense Analysis")

chart1, chart2 = st.columns(2)

with chart1:

    supplier_expenses = (
        df.groupby("Supplier")["Total_Amount"]
        .sum()
        .reset_index()
    )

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

    monthly_expenses = (
        df.assign(
            Month=df["Date"].dt.to_period("M").astype(str)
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
# 13. ALERTS SECTION
# ---------------------------------

st.header("🚨 Expense Intelligence Alerts")

tab1, tab2, tab3, tab4 = st.tabs([
    "Duplicate Records",
    "Price Changes",
    "Unusual Spending",
    "Amount Mismatch"
])

with tab1:

    st.subheader("Possible Duplicate Invoices")

    if duplicates.empty:
        st.success("No possible duplicate records found.")
    else:
        st.warning(
            f"{len(duplicates)} records need review."
        )
        st.dataframe(
            duplicates,
            use_container_width=True
        )

with tab2:

    st.subheader("Supplier Price Changes")

    if price_alerts.empty:
        st.success("No significant price increases found.")
    else:
        st.warning(
            f"{len(price_alerts)} price alerts found."
        )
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
        st.success("No unusual spending detected.")
    else:
        st.warning(
            f"{len(unusual_spending)} records need review."
        )
        st.dataframe(
            unusual_spending,
            use_container_width=True
        )

with tab4:

    st.subheader("Amount Calculation Mismatch")

    if mismatch_records.empty:
        st.success("No amount mismatches found.")
    else:
        st.warning(
            f"{len(mismatch_records)} mismatches found."
        )
        st.dataframe(
            mismatch_records,
            use_container_width=True
        )

st.divider()

# ---------------------------------
# 14. DOWNLOAD REPORT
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
# 15. FOOTER
# ---------------------------------

st.divider()

st.caption(
    "LeakLens AI | Business Expense Intelligence System"
)

st.caption(
    "Alerts indicate records that may need investigation. "
    "They do not establish fraud or confirmed financial loss."
)
