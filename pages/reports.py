
import streamlit as st
import pandas as pd
import numpy as np
from io import BytesIO
from datetime import datetime
from html import escape

# -----------------------------------------
# 1. PAGE CONFIGURATION
# -----------------------------------------

st.title("📄 Professional Expense Reports")
st.caption(
    "Business expense intelligence, financial insights "
    "and downloadable reports."
)

from upload_manager import render_upload_center

render_upload_center()

# -----------------------------------------
# 2. CHECK AND LOAD DATA
# -----------------------------------------

if "expense_df" not in st.session_state:
    st.warning("Please upload your expense file from the Home page.")
    st.stop()

raw_df = st.session_state["expense_df"].copy()

if raw_df.empty:
    st.warning("No expense data available.")
    st.stop()

required_columns = [
    "Invoice_ID",
    "Date",
    "Supplier",
    "Item",
    "Quantity",
    "Unit_Price",
    "Total_Amount"
]

missing_columns = [
    col for col in required_columns
    if col not in raw_df.columns
]

if missing_columns:
    st.error(
        "Missing required columns: "
        + ", ".join(missing_columns)
    )
    st.stop()

# -----------------------------------------
# 3. DATA CLEANING
# -----------------------------------------

raw_df["Date"] = pd.to_datetime(
    raw_df["Date"], errors="coerce"
)

for col in ["Quantity", "Unit_Price", "Total_Amount"]:
    raw_df[col] = pd.to_numeric(
        raw_df[col], errors="coerce"
    )

raw_df = raw_df.dropna(
    subset=required_columns
).copy()

if raw_df.empty:
    st.error("No valid expense records found.")
    st.stop()

# Unique row identifier for tracking records
raw_df["_Record_ID"] = np.arange(len(raw_df))

# -----------------------------------------
# 4. CALCULATE ALERTS ON FULL DATASET
# -----------------------------------------

# Duplicate invoices
raw_df["_Duplicate"] = raw_df.duplicated(
    subset=["Invoice_ID", "Supplier"],
    keep=False
)

# Supplier price changes
raw_df = raw_df.sort_values("Date").copy()

raw_df["_Previous_Price"] = (
    raw_df.groupby(
        ["Supplier", "Item"]
    )["Unit_Price"].shift(1)
)

raw_df["_Price_Increase_Percent"] = np.where(
    raw_df["_Previous_Price"] > 0,
    (
        (
            raw_df["Unit_Price"]
            - raw_df["_Previous_Price"]
        ) / raw_df["_Previous_Price"]
    ) * 100,
    np.nan
)

raw_df["_Price_Alert"] = (
    raw_df["_Price_Increase_Percent"] > 10
)

# Unusual spending threshold
overall_average = raw_df["Total_Amount"].mean()
overall_std = raw_df["Total_Amount"].std()

if pd.isna(overall_std):
    overall_std = 0

spending_limit = overall_average + (2 * overall_std)

raw_df["_Unusual"] = (
    raw_df["Total_Amount"] > spending_limit
)

# Invoice amount mismatch
raw_df["_Expected_Amount"] = (
    raw_df["Quantity"] * raw_df["Unit_Price"]
)

raw_df["_Mismatch"] = ~np.isclose(
    raw_df["Total_Amount"],
    raw_df["_Expected_Amount"],
    rtol=0.001,
    atol=0.01
)

# -----------------------------------------
# 5. SMART FILTERS
# -----------------------------------------

st.sidebar.divider()
st.sidebar.header("🔎 Report Filters")

min_date = raw_df["Date"].min().date()
max_date = raw_df["Date"].max().date()

date_range = st.sidebar.date_input(
    "Select Date Range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
    key="professional_reports_date"
)

supplier_options = sorted(
    raw_df["Supplier"].astype(str).unique().tolist()
)

selected_suppliers = st.sidebar.multiselect(
    "Select Suppliers",
    options=supplier_options,
    default=supplier_options,
    key="professional_reports_suppliers"
)

min_amount = float(raw_df["Total_Amount"].min())
max_amount = float(raw_df["Total_Amount"].max())

if min_amount < max_amount:
    amount_range = st.sidebar.slider(
        "Expense Amount Range (₹)",
        min_value=min_amount,
        max_value=max_amount,
        value=(min_amount, max_amount),
        key="professional_reports_amount"
    )
else:
    amount_range = (min_amount, max_amount)

# Apply filters
filtered_df = raw_df.copy()

if len(date_range) == 2:
    start_date, end_date = date_range

    filtered_df = filtered_df[
        filtered_df["Date"].dt.date.between(
            start_date, end_date
        )
    ]

filtered_df = filtered_df[
    filtered_df["Supplier"].astype(str).isin(
        selected_suppliers
    )
]

filtered_df = filtered_df[
    filtered_df["Total_Amount"].between(
        amount_range[0], amount_range[1]
    )
]

if filtered_df.empty:
    st.warning("No records match the selected filters.")
    st.stop()

# Remove internal columns from downloadable expense data
internal_columns = [
    "_Record_ID",
    "_Duplicate",
    "_Previous_Price",
    "_Price_Increase_Percent",
    "_Price_Alert",
    "_Unusual",
    "_Expected_Amount",
    "_Mismatch"
]

report_df = filtered_df.drop(
    columns=internal_columns,
    errors="ignore"
).copy()

st.sidebar.success(
    f"{len(filtered_df)} records selected"
)

# -----------------------------------------
# 6. FILTERED ALERT DATA
# -----------------------------------------

duplicates = filtered_df[
    filtered_df["_Duplicate"]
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

# -----------------------------------------
# 7. SUPPLIER SUMMARY
# -----------------------------------------

supplier_summary = (
    filtered_df.groupby("Supplier")
    .agg(
        Total_Expenses=("Total_Amount", "sum"),
        Total_Invoices=("Invoice_ID", "nunique"),
        Total_Transactions=("Invoice_ID", "count")
    )
    .reset_index()
    .sort_values("Total_Expenses", ascending=False)
)

total_expenses = filtered_df["Total_Amount"].sum()
total_invoices = filtered_df["Invoice_ID"].nunique()
total_records = len(filtered_df)

# -----------------------------------------
# 8. EXECUTIVE DASHBOARD
# -----------------------------------------

st.divider()

st.header("📊 Executive Summary")
st.caption("Financial overview of your selected transactions.")

c1, c2, c3 = st.columns(3)

c1.metric(
    "Total Expenses",
    f"₹{total_expenses:,.2f}"
)

c2.metric(
    "Total Invoices",
    total_invoices
)

c3.metric(
    "Total Transactions",
    total_records
)

c4, c5, c6 = st.columns(3)

c4.metric(
    "Possible Duplicates",
    len(duplicates)
)

c5.metric(
    "Price Alerts",
    len(price_alerts)
)

c6.metric(
    "Unusual Spending",
    len(unusual)
)

st.metric(
    "Amount Mismatches",
    len(mismatches)
)

st.divider()

# -----------------------------------------
# 9. SUPPLIER ANALYTICS
# -----------------------------------------

st.header("🏢 Supplier-wise Expense Analysis")

st.dataframe(
    supplier_summary,
    use_container_width=True,
    hide_index=True
)

# -----------------------------------------
# 10. MONTHLY ANALYSIS
# -----------------------------------------

st.header("📅 Monthly Expense Analysis")

monthly_summary = (
    filtered_df.assign(
        Month=filtered_df["Date"].dt.to_period("M").astype(str)
    )
    .groupby("Month")["Total_Amount"]
    .sum()
    .reset_index()
    .sort_values("Month")
)

if not monthly_summary.empty:
    st.line_chart(
        monthly_summary.set_index("Month"),
        y="Total_Amount"
    )

# -----------------------------------------
# 11. ALERT SUMMARY
# -----------------------------------------

st.divider()
st.header("🚨 Intelligence Findings")

alert_parts = []

for alert_name, alert_data in [
    ("Possible Duplicate", duplicates),
    ("Price Increase", price_alerts),
    ("Unusual Spending", unusual),
    ("Amount Mismatch", mismatches)
]:
    if not alert_data.empty:
        part = alert_data.copy()
        part["Alert_Type"] = alert_name
        alert_parts.append(part)

if alert_parts:
    alerts_report = pd.concat(
        alert_parts,
        ignore_index=True
    )

    alerts_report = alerts_report.drop_duplicates(
        subset=["_Record_ID", "Alert_Type"]
    )

    display_alerts = alerts_report.drop(
        columns=internal_columns,
        errors="ignore"
    )

    st.dataframe(
        display_alerts,
        use_container_width=True,
        hide_index=True
    )
else:
    alerts_report = pd.DataFrame()
    st.success("No potential issues found in selected records.")

# -----------------------------------------
# 12. RECOMMENDATIONS
# -----------------------------------------

st.divider()
st.header("💡 Business Recommendations")

recommendations = []

if not duplicates.empty:
    recommendations.append(
        "Review possible duplicate invoices before processing "
        "or approving payments."
    )

if not price_alerts.empty:
    recommendations.append(
        "Investigate supplier price increases above 10% "
        "and compare alternative quotations."
    )

if not unusual.empty:
    recommendations.append(
        "Review high-value transactions against purchase "
        "orders and approval limits."
    )

if not mismatches.empty:
    recommendations.append(
        "Verify quantity, unit price and invoice totals "
        "for calculation discrepancies."
    )

if not recommendations:
    recommendations.append(
        "No issues were flagged by the current rules. "
        "Continue regular expense monitoring."
    )

for i, recommendation in enumerate(recommendations, 1):
    st.write(f"**{i}.** {recommendation}")

# -----------------------------------------
# 13. REPORT SUMMARY DATA
# -----------------------------------------

summary_data = pd.DataFrame({
    "Metric": [
        "Total Expenses",
        "Total Invoices",
        "Total Transactions",
        "Possible Duplicate Records",
        "Price Alerts",
        "Unusual Spending Records",
        "Amount Mismatches"
    ],
    "Value": [
        total_expenses,
        total_invoices,
        total_records,
        len(duplicates),
        len(price_alerts),
        len(unusual),
        len(mismatches)
    ]
})

# -----------------------------------------
# 14. ALERT EXPORT DATA
# -----------------------------------------

if not alerts_report.empty:
    export_alerts = alerts_report.drop(
        columns=internal_columns,
        errors="ignore"
    ).copy()
else:
    export_alerts = pd.DataFrame(
        columns=list(report_df.columns) + ["Alert_Type"]
    )

# -----------------------------------------
# 15. CSV DOWNLOAD
# -----------------------------------------

st.divider()
st.header("📥 Download Your Reports")

st.download_button(
    "📄 Download Expense Report (CSV)",
    data=report_df.to_csv(index=False).encode("utf-8"),
    file_name="LeakLens_Expense_Report.csv",
    mime="text/csv",
    use_container_width=True
)

# -----------------------------------------
# 16. EXCEL REPORT
# -----------------------------------------

excel_buffer = BytesIO()

with pd.ExcelWriter(
    excel_buffer,
    engine="openpyxl"
) as writer:

    summary_data.to_excel(
        writer,
        sheet_name="Executive Summary",
        index=False
    )

    report_df.to_excel(
        writer,
        sheet_name="Expenses",
        index=False
    )

    supplier_summary.to_excel(
        writer,
        sheet_name="Supplier Analysis",
        index=False
    )

    monthly_summary.to_excel(
        writer,
        sheet_name="Monthly Analysis",
        index=False
    )

    export_alerts.to_excel(
        writer,
        sheet_name="Alerts",
        index=False
    )

st.download_button(
    "📊 Download Complete Excel Report",
    data=excel_buffer.getvalue(),
    file_name="LeakLens_Professional_Report.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    use_container_width=True
)

# -----------------------------------------
# 17. PROFESSIONAL PDF GENERATOR
# -----------------------------------------

def generate_pdf_report():

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import (
        getSampleStyleSheet,
        ParagraphStyle
    )
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
        Image,
        KeepTogether
    )
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from xml.sax.saxutils import escape as xml_escape

    import matplotlib.pyplot as plt
    import matplotlib.ticker as mticker

    buffer = BytesIO()

    page_size = landscape(A4)

    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=19 * mm,
        bottomMargin=19 * mm,
        title="LeakLens AI - Professional Expense Report",
        author="LeakLens AI"
    )

    styles = getSampleStyleSheet()

    navy = colors.HexColor("#17365D")
    blue = colors.HexColor("#2563EB")
    light_blue = colors.HexColor("#EFF5FC")
    grey = colors.HexColor("#64748B")
    border_color = colors.HexColor("#DCE4ED")
    light_grey = colors.HexColor("#F4F7FB")

    title_style = ParagraphStyle(
        "BrandTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=25,
        leading=30,
        textColor=navy,
        alignment=TA_CENTER,
        spaceAfter=5
    )

    subtitle_style = ParagraphStyle(
        "BrandSubtitle",
        parent=styles["Normal"],
        fontSize=11,
        leading=15,
        textColor=grey,
        alignment=TA_CENTER,
        spaceAfter=12
    )

    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=17,
        textColor=navy,
        spaceBefore=12,
        spaceAfter=7,
        keepWithNext=True
    )

    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["Normal"],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#334155")
    )

    cell_style = ParagraphStyle(
        "CellText",
        parent=styles["Normal"],
        fontSize=7.5,
        leading=9,
        wordWrap="CJK"
    )

    cell_header_style = ParagraphStyle(
        "CellHeader",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=colors.white
    )

    elements = []

    # ---------------------------------
    # PDF HEADER
    # ---------------------------------

    elements.append(
        Paragraph("LEAKLENS AI", title_style)
    )

    elements.append(
        Paragraph(
            "BUSINESS EXPENSE INTELLIGENCE REPORT",
            subtitle_style
        )
    )

    header_info = [
        [
            Paragraph(
                "<b>Report generated</b><br/>"
                + datetime.now().strftime("%d %B %Y, %I:%M %p"),
                body_style
            ),
            Paragraph(
                "<b>Analysis period</b><br/>"
                + filtered_df["Date"].min().strftime("%d %b %Y")
                + " to "
                + filtered_df["Date"].max().strftime("%d %b %Y"),
                body_style
            ),
            Paragraph(
                "<b>Transactions analyzed</b><br/>"
                + str(total_records),
                body_style
            )
        ]
    ]

    header_table = Table(
        header_info,
        colWidths=[85 * mm, 85 * mm, 85 * mm]
    )

    header_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), light_blue),
        ("BOX", (0, 0), (-1, -1), 0.7, border_color),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, border_color),
        ("PADDING", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    elements.append(header_table)
    elements.append(Spacer(1, 12))

    # ---------------------------------
    # EXECUTIVE SUMMARY
    # ---------------------------------

    elements.append(
        Paragraph("01. Executive Summary", heading_style)
    )

    summary_rows = [
        [
            "TOTAL EXPENSES",
            "INVOICES",
            "TRANSACTIONS",
            "POTENTIAL ALERTS"
        ],
        [
            f"Rs. {total_expenses:,.2f}",
            str(total_invoices),
            str(total_records),
            str(
                len(duplicates)
                + len(price_alerts)
                + len(unusual)
                + len(mismatches)
            )
        ]
    ]

    summary_table_pdf = Table(
        summary_rows,
        colWidths=[63.75 * mm] * 4
    )

    summary_table_pdf.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (-1, 1), light_blue),
        ("TEXTCOLOR", (0, 1), (-1, 1), navy),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTSIZE", (0, 1), (-1, 1), 15),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("PADDING", (0, 0), (-1, -1), 10),
        ("BOX", (0, 0), (-1, -1), 0.7, border_color),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, border_color)
    ]))

    elements.append(summary_table_pdf)

    # ---------------------------------
    # ALERT BREAKDOWN
    # ---------------------------------

    elements.append(
        Paragraph("02. Expense Risk Overview", heading_style)
    )

    risk_rows = [
        ["Alert Category", "Records Flagged"],
        ["Possible Duplicate Records", str(len(duplicates))],
        ["Supplier Price Alerts", str(len(price_alerts))],
        ["Unusual Spending", str(len(unusual))],
        ["Amount Mismatches", str(len(mismatches))]
    ]

    risk_table = Table(
        risk_rows,
        colWidths=[145 * mm, 65 * mm],
        repeatRows=1
    )

    risk_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white,
            light_grey
        ]),
        ("GRID", (0, 0), (-1, -1), 0.5, border_color),
        ("PADDING", (0, 0), (-1, -1), 7)
    ]))

    elements.append(risk_table)

    # ---------------------------------
    # SUPPLIER CHART
    # ---------------------------------

    elements.append(
        Paragraph("03. Supplier Expense Analysis", heading_style)
    )

    chart_buffer = BytesIO()

    chart_data = supplier_summary.head(10).sort_values(
        "Total_Expenses",
        ascending=True
    )

    fig, ax = plt.subplots(figsize=(8.2, 3.2))

    ax.barh(
        chart_data["Supplier"].astype(str),
        chart_data["Total_Expenses"]
    )

    ax.set_xlabel("Total Expenses (Rs.)")
    ax.set_title("Top Supplier Expenses", fontsize=12)
    ax.xaxis.set_major_formatter(
        mticker.StrMethodFormatter("{x:,.0f}")
    )

    ax.grid(axis="x", alpha=0.2)
    ax.set_axisbelow(True)

    fig.tight_layout()
    fig.savefig(
        chart_buffer,
        format="png",
        dpi=160,
        bbox_inches="tight"
    )
    plt.close(fig)

    chart_buffer.seek(0)

    elements.append(
        Image(
            chart_buffer,
            width=225 * mm,
            height=88 * mm,
            kind="proportional"
        )
    )

    # ---------------------------------
    # MONTHLY TREND CHART
    # ---------------------------------

    if not monthly_summary.empty:

        elements.append(
            Paragraph("04. Monthly Expense Trend", heading_style)
        )

        monthly_buffer = BytesIO()

        fig, ax = plt.subplots(figsize=(8.2, 3.0))

        ax.plot(
            monthly_summary["Month"],
            monthly_summary["Total_Amount"],
            marker="o",
            linewidth=2
        )

        ax.set_title("Monthly Spending Pattern", fontsize=12)
        ax.set_ylabel("Expenses (Rs.)")
        ax.tick_params(axis="x", rotation=35)

        ax.yaxis.set_major_formatter(
            mticker.StrMethodFormatter("{x:,.0f}")
        )

        ax.grid(alpha=0.2)
        fig.tight_layout()

        fig.savefig(
            monthly_buffer,
            format="png",
            dpi=160,
            bbox_inches="tight"
        )

        plt.close(fig)
        monthly_buffer.seek(0)

        elements.append(
            Image(
                monthly_buffer,
                width=225 * mm,
                height=82 * mm,
                kind="proportional"
            )
        )

    # ---------------------------------
    # SUPPLIER TABLE
    # ---------------------------------

    elements.append(
        Paragraph("05. Supplier Performance Summary", heading_style)
    )

    supplier_rows = [
        ["Supplier", "Total Expenses", "Invoices", "Transactions"]
    ]

    for _, row in supplier_summary.iterrows():

        supplier_rows.append([
            Paragraph(
                xml_escape(str(row["Supplier"])),
                cell_style
            ),
            f"Rs. {row['Total_Expenses']:,.2f}",
            str(row["Total_Invoices"]),
            str(row["Total_Transactions"])
        ])

    supplier_pdf_table = Table(
        supplier_rows,
        colWidths=[90 * mm, 65 * mm, 45 * mm, 45 * mm],
        repeatRows=1
    )

    supplier_pdf_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white,
            light_grey
        ]),
        ("GRID", (0, 0), (-1, -1), 0.5, border_color),
        ("PADDING", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    elements.append(supplier_pdf_table)

    # ---------------------------------
    # DETAILED ALERT TABLE
    # ---------------------------------

    elements.append(
        Paragraph("06. Detailed Intelligence Findings", heading_style)
    )

    if not alerts_report.empty:

        alert_columns = [
            "Alert_Type",
            "Invoice_ID",
            "Supplier",
            "Item",
            "Total_Amount"
        ]

        alert_rows = [[
            Paragraph(
                xml_escape(col.replace("_", " ")),
                cell_header_style
            )
            for col in alert_columns
        ]]

        for _, row in alerts_report.iterrows():

            alert_rows.append([
                Paragraph(
                    xml_escape(str(row["Alert_Type"])),
                    cell_style
                ),
                Paragraph(
                    xml_escape(str(row["Invoice_ID"])),
                    cell_style
                ),
                Paragraph(
                    xml_escape(str(row["Supplier"])),
                    cell_style
                ),
                Paragraph(
                    xml_escape(str(row["Item"])),
                    cell_style
                ),
                f"Rs. {row['Total_Amount']:,.2f}"
            ])

        alert_pdf_table = Table(
            alert_rows,
            colWidths=[
                42 * mm,
                38 * mm,
                52 * mm,
                55 * mm,
                58 * mm
            ],
            repeatRows=1
        )

        alert_pdf_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                colors.white,
                light_grey
            ]),
            ("GRID", (0, 0), (-1, -1), 0.5, border_color),
            ("PADDING", (0, 0), (-1, -1), 6),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
        ]))

        elements.append(alert_pdf_table)

    else:

        elements.append(
            Paragraph(
                "No potential issues were detected in the selected records.",
                body_style
            )
        )

    # ---------------------------------
    # RECOMMENDATIONS
    # ---------------------------------

    elements.append(
        Paragraph("07. Business Recommendations", heading_style)
    )

    pdf_recommendations = []

    if not duplicates.empty:
        pdf_recommendations.append(
            "Review possible duplicate invoice records "
            "before approving payments."
        )

    if not price_alerts.empty:
        pdf_recommendations.append(
            "Compare supplier quotations and investigate "
            "unit price increases exceeding 10%."
        )

    if not unusual.empty:
        pdf_recommendations.append(
            "Verify high-value expenses against purchase "
            "orders and approval policies."
        )

    if not mismatches.empty:
        pdf_recommendations.append(
            "Reconcile invoice totals with quantity multiplied "
            "by unit price."
        )

    if not pdf_recommendations:
        pdf_recommendations.append(
            "Continue periodic expense monitoring and "
            "maintain regular invoice reconciliation."
        )

    for number, recommendation in enumerate(
        pdf_recommendations, 1
    ):

        elements.append(
            Paragraph(
                f"<b>{number}.</b> {xml_escape(recommendation)}",
                body_style
            )
        )

        elements.append(Spacer(1, 4))

    # ---------------------------------
    # DISCLAIMER
    # ---------------------------------

    elements.append(Spacer(1, 12))

    disclaimer = Table(
        [[
            Paragraph(
                "<b>Important Disclaimer</b><br/>"
                "This report uses rule-based analytical checks to "
                "identify transactions requiring review. Duplicate "
                "records, price changes, unusual spending and amount "
                "mismatches are potential indicators only. They do "
                "not establish fraud, wrongdoing or confirmed "
                "financial loss. Verify findings against original "
                "invoices and accounting records.",
                body_style
            )
        ]],
        colWidths=[245 * mm]
    )

    disclaimer.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), light_blue),
        ("BOX", (0, 0), (-1, -1), 0.7, border_color),
        ("PADDING", (0, 0), (-1, -1), 10)
    ]))

    elements.append(disclaimer)

    # ---------------------------------
    # PAGE FOOTER
    # ---------------------------------

    def add_footer(canvas, document):

        canvas.saveState()

        canvas.setStrokeColor(border_color)
        canvas.line(
            15 * mm,
            14 * mm,
            page_size[0] - 15 * mm,
            14 * mm
        )

        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(grey)

        canvas.drawString(
            15 * mm,
            9 * mm,
            "LeakLens AI | Business Expense Intelligence"
        )

        canvas.drawRightString(
            page_size[0] - 15 * mm,
            9 * mm,
            f"Page {document.page}"
        )

        canvas.restoreState()

    doc.build(
        elements,
        onFirstPage=add_footer,
        onLaterPages=add_footer
    )

    buffer.seek(0)

    return buffer.getvalue()

# -----------------------------------------
# 18. PDF DOWNLOAD
# -----------------------------------------

st.download_button(
    "📑 Download Professional PDF Report",
    data=generate_pdf_report(),
    file_name="LeakLens_Professional_Report.pdf",
    mime="application/pdf",
    use_container_width=True
)

# -----------------------------------------
# 19. FOOTER
# -----------------------------------------

st.divider()

st.caption(
    "LeakLens AI | Business Expense Intelligence System"
)

st.caption(
    "Reports are generated from the selected filters. "
    "All alerts require manual verification."
)