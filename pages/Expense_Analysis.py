
import streamlit as st
import pandas as pd
import numpy as np
from io import BytesIO
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak
)
from xml.sax.saxutils import escape

# -----------------------------------------
# 1. PAGE CONFIGURATION
# -----------------------------------------

st.title("🔍 Expense Intelligence Analysis")
st.caption("Identify potential billing issues and unusual expenses.")

from upload_manager import render_upload_center

render_upload_center()

if "expense_df" not in st.session_state:
    st.warning("Please upload your expense file from the Home page first.")
    st.stop()

raw_df = st.session_state["expense_df"].copy()

if raw_df.empty:
    st.warning("No expense data available.")
    st.stop()

# -----------------------------------------
# 2. DATA VALIDATION AND CLEANING
# -----------------------------------------

required_columns = [
    "Invoice_ID", "Date", "Supplier", "Item",
    "Quantity", "Unit_Price", "Total_Amount"
]

missing_columns = [
    col for col in required_columns
    if col not in raw_df.columns
]

if missing_columns:
    st.error("Missing required columns: " + ", ".join(missing_columns))
    st.stop()

df = raw_df.copy()

df["Date"] = pd.to_datetime(df["Date"], errors="coerce")

for col in ["Quantity", "Unit_Price", "Total_Amount"]:
    df[col] = pd.to_numeric(df[col], errors="coerce")

for col in ["Invoice_ID", "Supplier", "Item"]:
    df[col] = df[col].astype("string").str.strip()

df = df.dropna(subset=required_columns).copy()

df = df[
    (df["Invoice_ID"] != "") &
    (df["Supplier"] != "") &
    (df["Item"] != "") &
    (df["Quantity"] > 0) &
    (df["Unit_Price"] >= 0) &
    (df["Total_Amount"] >= 0)
].copy()

if df.empty:
    st.error("No valid expense records available.")
    st.stop()

# Stable row ID for tracking records
df["_Record_ID"] = np.arange(len(df))

# -----------------------------------------
# 3. CALCULATE ALERTS ON FULL DATASET
# -----------------------------------------

# A. Exact duplicate transactions
df["_Exact_Duplicate"] = df.duplicated(
    subset=required_columns,
    keep=False
)

# B. Repeated invoice references
# These may be legitimate multi-item invoices.
df["_Repeated_Invoice"] = df.duplicated(
    subset=["Invoice_ID", "Supplier"],
    keep=False
)

# C. Supplier price comparison
df = df.sort_values(
    ["Date", "_Record_ID"]
).copy()

df["_Previous_Price"] = (
    df.groupby(["Supplier", "Item"])["Unit_Price"].shift(1)
)

df["_Price_Increase_Percent"] = np.where(
    df["_Previous_Price"] > 0,
    (
        (df["Unit_Price"] - df["_Previous_Price"])
        / df["_Previous_Price"]
    ) * 100,
    np.nan
)

df["_Price_Alert"] = (
    df["_Price_Increase_Percent"] > 10
)

# D. Unusual spending
average = df["Total_Amount"].mean()
std = df["Total_Amount"].std()

if pd.isna(std):
    std = 0

spending_limit = average + (2 * std)

df["_Unusual"] = (
    df["Total_Amount"] > spending_limit
)

# E. Amount mismatch
df["_Expected_Amount"] = (
    df["Quantity"] * df["Unit_Price"]
)

df["_Mismatch"] = ~np.isclose(
    df["Total_Amount"],
    df["_Expected_Amount"],
    rtol=0.001,
    atol=0.01
)

# -----------------------------------------
# 4. SMART FILTERS
# -----------------------------------------

st.sidebar.divider()
st.sidebar.header("🔎 Expense Analysis Filters")

min_date = df["Date"].min().date()
max_date = df["Date"].max().date()

date_range = st.sidebar.date_input(
    "Select Date Range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
    key="analysis_date_range"
)

supplier_options = sorted(
    df["Supplier"].astype(str).unique().tolist()
)

selected_suppliers = st.sidebar.multiselect(
    "Select Suppliers",
    options=supplier_options,
    default=supplier_options,
    key="analysis_suppliers"
)

min_amount = float(df["Total_Amount"].min())
max_amount = float(df["Total_Amount"].max())

if min_amount < max_amount:
    amount_range = st.sidebar.slider(
        "Expense Amount Range (₹)",
        min_value=min_amount,
        max_value=max_amount,
        value=(min_amount, max_amount),
        step=max((max_amount - min_amount) / 100, 0.01),
        key="analysis_amount_range"
    )
else:
    amount_range = (min_amount, max_amount)

# Apply filters AFTER calculating alerts
filtered_df = df.copy()

if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
    start_date, end_date = date_range

    filtered_df = filtered_df[
        filtered_df["Date"].dt.date.between(start_date, end_date)
    ]

filtered_df = filtered_df[
    filtered_df["Supplier"].astype(str).isin(selected_suppliers)
]

filtered_df = filtered_df[
    filtered_df["Total_Amount"].between(
        amount_range[0], amount_range[1]
    )
]

if filtered_df.empty:
    st.warning("No records match the selected filters.")
    st.stop()

st.sidebar.success(
    f"{len(filtered_df)} records selected"
)

# -----------------------------------------
# 5. ALERT DATA
# -----------------------------------------

exact_duplicates = filtered_df[
    filtered_df["_Exact_Duplicate"]
].copy()

repeated_invoices = filtered_df[
    filtered_df["_Repeated_Invoice"]
].copy()

price_alerts = filtered_df[
    filtered_df["_Price_Alert"]
].copy()

unusual = filtered_df[
    filtered_df["_Unusual"]
].copy()

mismatches = filtered_df[
    filtered_df["_Mismatch"]
].copy()

st.divider()

# -----------------------------------------
# 6. DUPLICATE DETECTION
# -----------------------------------------

st.header("1. Possible Duplicate Invoices")

if exact_duplicates.empty:
    st.success("No exact duplicate transactions found.")
else:
    st.warning(
        f"{len(exact_duplicates)} exact duplicate records need review."
    )

    st.dataframe(
        exact_duplicates[required_columns],
        use_container_width=True,
        hide_index=True
    )

with st.expander("View repeated invoice references"):
    if repeated_invoices.empty:
        st.info("No repeated invoice references found.")
    else:
        st.info(
            "Repeated invoice references are not always duplicates. "
            "An invoice may legitimately contain multiple items."
        )

        reference_summary = (
            repeated_invoices.groupby(
                ["Invoice_ID", "Supplier"]
            )
            .agg(
                Record_Count=("Invoice_ID", "size"),
                Different_Items=("Item", "nunique"),
                Total_Recorded_Amount=("Total_Amount", "sum")
            )
            .reset_index()
        )

        st.dataframe(
            reference_summary,
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "Verify these invoice references against the original invoices."
        )

st.divider()

# -----------------------------------------
# 7. SUPPLIER PRICE CHANGES
# -----------------------------------------

st.header("2. Supplier Price Changes")

if price_alerts.empty:
    st.success("No significant price increases found.")
else:
    st.warning(
        f"{len(price_alerts)} price changes need review."
    )

    st.dataframe(
        price_alerts[
            [
                "Date", "Supplier", "Item",
                "_Previous_Price", "Unit_Price",
                "_Price_Increase_Percent"
            ]
        ].rename(columns={
            "_Previous_Price": "Previous_Price",
            "_Price_Increase_Percent": "Price_Increase_Percent"
        }),
        use_container_width=True,
        hide_index=True
    )

st.divider()

# -----------------------------------------
# 8. UNUSUAL SPENDING
# -----------------------------------------

st.header("3. Unusual Spending")

st.caption(
    f"Full-dataset review threshold: ₹{spending_limit:,.2f}"
)

if unusual.empty:
    st.success("No unusual spending detected.")
else:
    st.warning(
        f"{len(unusual)} transactions need review."
    )

    st.dataframe(
        unusual[required_columns],
        use_container_width=True,
        hide_index=True
    )

st.divider()

# -----------------------------------------
# 9. AMOUNT MISMATCH
# -----------------------------------------

st.header("4. Invoice Amount Mismatch")

if mismatches.empty:
    st.success("No calculation mismatches found.")
else:
    st.warning(
        f"{len(mismatches)} records need review."
    )

    mismatch_display = mismatches[
        [
            "Invoice_ID", "Supplier", "Item",
            "Quantity", "Unit_Price",
            "_Expected_Amount", "Total_Amount"
        ]
    ].rename(columns={
        "_Expected_Amount": "Expected_Amount"
    })

    st.dataframe(
        mismatch_display,
        use_container_width=True,
        hide_index=True
    )

st.divider()

# -----------------------------------------
# 10. ANALYSIS SUMMARY
# -----------------------------------------

st.header("📊 Analysis Summary")

c1, c2, c3, c4 = st.columns(4)

c1.metric("Selected Records", len(filtered_df))
c2.metric("Exact Duplicates", len(exact_duplicates))
c3.metric("Price Alerts", len(price_alerts))
c4.metric("Unusual Spending", len(unusual))

st.metric(
    "Amount Mismatches",
    len(mismatches)
)

# -----------------------------------------
# 11. CSV DOWNLOAD
# -----------------------------------------

st.divider()
st.header("📥 Download Analysis Report")

internal_columns = [
    "_Record_ID",
    "_Exact_Duplicate",
    "_Repeated_Invoice",
    "_Previous_Price",
    "_Price_Increase_Percent",
    "_Price_Alert",
    "_Unusual",
    "_Expected_Amount",
    "_Mismatch"
]

download_df = filtered_df.drop(
    columns=internal_columns,
    errors="ignore"
)

st.download_button(
    label="Download Expense Analysis CSV",
    data=download_df.to_csv(index=False).encode("utf-8"),
    file_name="LeakLens_Analysis_Report.csv",
    mime="text/csv"
)


# -----------------------------------------
# PDF REPORT GENERATION
# -----------------------------------------

def generate_analysis_pdf(
    filtered_df,
    exact_duplicates,
    price_alerts,
    unusual,
    mismatches,
    spending_limit
):
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=17 * mm,
        bottomMargin=17 * mm
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontSize=22,
        textColor=colors.HexColor("#17365D"),
        alignment=TA_CENTER,
        spaceAfter=5
    )

    subtitle_style = ParagraphStyle(
        "Subtitle",
        parent=styles["Normal"],
        fontSize=10,
        alignment=TA_CENTER,
        textColor=colors.grey,
        spaceAfter=15
    )

    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontSize=13,
        textColor=colors.HexColor("#17365D"),
        spaceBefore=12,
        spaceAfter=7
    )

    normal_style = ParagraphStyle(
        "SmallText",
        parent=styles["Normal"],
        fontSize=8,
        leading=11
    )

    story = []

    # Header
    story.append(
        Paragraph("LEAKLENS AI", title_style)
    )

    story.append(
        Paragraph(
            "BUSINESS EXPENSE INTELLIGENCE REPORT",
            subtitle_style
        )
    )

    story.append(
        Paragraph(
            f"Generated on: {datetime.now().strftime('%d %B %Y, %I:%M %p')}",
            normal_style
        )
    )

    story.append(Spacer(1, 10))

    # Executive Summary
    story.append(
        Paragraph("1. Executive Summary", section_style)
    )

    total_expenses = filtered_df["Total_Amount"].sum()

    summary_data = [
        ["Metric", "Result"],
        ["Selected Transactions", str(len(filtered_df))],
        ["Total Recorded Expenses", f"Rs. {total_expenses:,.2f}"],
        ["Exact Duplicate Records", str(len(exact_duplicates))],
        ["Price Increase Alerts", str(len(price_alerts))],
        ["Unusual Spending Alerts", str(len(unusual))],
        ["Amount Mismatches", str(len(mismatches))]
    ]

    summary_table = Table(
        summary_data,
        colWidths=[85 * mm, 75 * mm]
    )

    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0),
         colors.HexColor("#17365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("PADDING", (0, 0), (-1, -1), 7),
        ("FONTSIZE", (0, 0), (-1, -1), 9)
    ]))

    story.append(summary_table)

    # Analysis thresholds
    story.append(
        Paragraph("2. Analysis Parameters", section_style)
    )

    story.append(
        Paragraph(
            f"Unusual spending threshold: Rs. {spending_limit:,.2f}",
            normal_style
        )
    )

    story.append(
        Paragraph(
            "Supplier price increase threshold: Greater than 10%.",
            normal_style
        )
    )

    story.append(
        Paragraph(
            "Amount mismatch is calculated by comparing "
            "Quantity multiplied by Unit Price against Total Amount.",
            normal_style
        )
    )

    # Reusable table function
    def add_data_section(title, dataframe, columns):
        story.append(
            Paragraph(title, section_style)
        )

        if dataframe.empty:
            story.append(
                Paragraph(
                    "No records found for this category.",
                    normal_style
                )
            )
            return

        table_data = [columns]

        for _, row in dataframe.iterrows():
            values = []

            for col in columns:
                value = row.get(col, "")

                if pd.isna(value):
                    value = ""
                elif isinstance(value, (float, np.floating)):
                    value = f"{value:,.2f}"
                elif isinstance(value, pd.Timestamp):
                    value = value.strftime("%d-%m-%Y")
                else:
                    value = str(value)

                values.append(
                    Paragraph(escape(value), normal_style)
                )

            table_data.append(values)

        available_width = landscape(A4)[0] - 30 * mm
        col_width = available_width / len(columns)

        table = Table(
            table_data,
            colWidths=[col_width] * len(columns),
            repeatRows=1
        )

        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0),
             colors.HexColor("#17365D")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 5),
            ("FONTSIZE", (0, 0), (-1, -1), 8)
        ]))

        story.append(table)

    # Duplicate records
    add_data_section(
        "3. Exact Duplicate Transactions",
        exact_duplicates,
        [
            "Invoice_ID", "Supplier", "Item",
            "Quantity", "Unit_Price", "Total_Amount"
        ]
    )

    # Price alerts
    price_report = price_alerts.rename(columns={
        "_Previous_Price": "Previous_Price",
        "_Price_Increase_Percent": "Increase_Percent"
    })

    add_data_section(
        "4. Supplier Price Increase Alerts",
        price_report,
        [
            "Supplier", "Item",
            "Previous_Price", "Unit_Price",
            "Increase_Percent"
        ]
    )

    # Unusual spending
    add_data_section(
        "5. Unusual Spending Alerts",
        unusual,
        [
            "Invoice_ID", "Date", "Supplier",
            "Item", "Total_Amount"
        ]
    )

    # Amount mismatches
    mismatch_report = mismatches.copy()
    mismatch_report["Expected_Amount"] = (
        mismatch_report["Quantity"] *
        mismatch_report["Unit_Price"]
    )

    add_data_section(
        "6. Invoice Amount Mismatches",
        mismatch_report,
        [
            "Invoice_ID", "Supplier",
            "Expected_Amount", "Total_Amount"
        ]
    )

    # Expense records
    add_data_section(
        "7. Selected Expense Records",
        filtered_df,
        [
            "Invoice_ID", "Date", "Supplier",
            "Item", "Quantity", "Unit_Price",
            "Total_Amount"
        ]
    )

    # Recommendations
    story.append(
        Paragraph("8. Recommendations", section_style)
    )

    recommendations = [
        "Verify duplicate transactions against original invoices.",
        "Review supplier price increases before approving future purchases.",
        "Investigate unusually high expense transactions.",
        "Check invoice calculations and correct mismatched records.",
        "Verify all alerts manually before making financial decisions."
    ]

    for recommendation in recommendations:
        story.append(
            Paragraph(
                "• " + escape(recommendation),
                normal_style
            )
        )
        story.append(Spacer(1, 4))

    story.append(Spacer(1, 12))

    story.append(
        Paragraph(
            "<b>Disclaimer:</b> Alerts represent potential issues "
            "requiring investigation. They do not establish fraud "
            "or confirmed financial loss. Expense totals represent "
            "recorded transaction amounts.",
            normal_style
        )
    )

    # Footer and page numbering
    def add_footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)

        canvas.drawString(
            15 * mm,
            9 * mm,
            "LeakLens AI | Business Expense Intelligence System"
        )

        canvas.drawRightString(
            landscape(A4)[0] - 15 * mm,
            9 * mm,
            f"Page {document.page}"
        )

        canvas.restoreState()

    doc.build(
        story,
        onFirstPage=add_footer,
        onLaterPages=add_footer
    )

    buffer.seek(0)

    return buffer.getvalue()


# -----------------------------------------
# 12. FOOTER
# -----------------------------------------

st.divider()

st.caption(
    "LeakLens AI | Business Expense Intelligence System"
)

st.caption(
    "Alerts indicate records that may need investigation. "
    "They do not establish fraud or confirmed financial loss."
)
