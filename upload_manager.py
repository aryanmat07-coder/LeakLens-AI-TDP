
import streamlit as st
import pandas as pd
import numpy as np
import re
import hashlib
from io import BytesIO
from pathlib import Path


SUPPORTED_TYPES = [
    "csv", "xlsx", "xls", "pdf", "docx", "txt",
    "png", "jpg", "jpeg"
]

REQUIRED_COLUMNS = [
    "Invoice_ID", "Date", "Supplier", "Item",
    "Quantity", "Unit_Price", "Total_Amount"
]

NO_CONTENT_MESSAGE = (
    "Nothing to analyse in this file. "
    "Please check the content in the given file!"
)


# -----------------------------------------
# 1. COMMON DATA CLEANING
# -----------------------------------------

def clean_column_names(df):
    df = df.copy()
    df.columns = (
        df.columns.astype(str)
        .str.replace("\ufeff", "", regex=False)
        .str.strip()
    )
    return df


def standardize_expense_columns(df):
    """Map common invoice column names to LeakLens AI columns."""

    aliases = {
        "Invoice_ID": [
            "invoice_id", "invoice no", "invoice number",
            "bill no", "bill number", "receipt no",
            "receipt number", "invoice"
        ],
        "Date": [
            "date", "invoice date", "bill date",
            "transaction date"
        ],
        "Supplier": [
            "supplier", "vendor", "vendor name",
            "supplier name", "company", "merchant"
        ],
        "Item": [
            "item", "item name", "product",
            "product name", "description", "particulars"
        ],
        "Quantity": [
            "quantity", "qty", "units"
        ],
        "Unit_Price": [
            "unit price", "price", "rate",
            "price per unit", "unit cost"
        ],
        "Total_Amount": [
            "total amount", "amount", "line total",
            "total", "net amount", "grand total"
        ]
    }

    normalized = {
        re.sub(r"[^a-z0-9]", "", str(col).lower()): col
        for col in df.columns
    }

    rename_map = {}

    for standard_name, possible_names in aliases.items():
        candidates = [standard_name] + possible_names

        for candidate in candidates:
            key = re.sub(r"[^a-z0-9]", "", candidate.lower())

            if key in normalized:
                rename_map[normalized[key]] = standard_name
                break

    return df.rename(columns=rename_map)


def validate_expense_dataframe(df):
    df = clean_column_names(df)
    df = standardize_expense_columns(df)

    missing = [
        col for col in REQUIRED_COLUMNS
        if col not in df.columns
    ]

    if missing:
        return None, missing

    df = df.copy()

    df["Date"] = pd.to_datetime(
        df["Date"], errors="coerce", dayfirst=True
    )

    for col in ["Quantity", "Unit_Price", "Total_Amount"]:
        df[col] = pd.to_numeric(
            df[col].astype(str).str.replace(",", "", regex=False),
            errors="coerce"
        )

    for col in ["Invoice_ID", "Supplier", "Item"]:
        df[col] = df[col].astype("string").str.strip()

    df = df.dropna(subset=REQUIRED_COLUMNS)

    df = df[
        (df["Invoice_ID"] != "") &
        (df["Supplier"] != "") &
        (df["Item"] != "") &
        (df["Quantity"] > 0) &
        (df["Unit_Price"] >= 0) &
        (df["Total_Amount"] >= 0)
    ].copy()

    if df.empty:
        return None, REQUIRED_COLUMNS

    return df.reset_index(drop=True), []


# -----------------------------------------
# 2. TEXT EXTRACTION
# -----------------------------------------

def extract_text_from_pdf(file_bytes):
    text_parts = []

    try:
        import pdfplumber

        with pdfplumber.open(BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)

    except Exception:
        pass

    extracted_text = "\n".join(text_parts).strip()

    # OCR fallback for scanned PDFs
    if len(extracted_text) < 30:
        try:
            import fitz
            import pytesseract
            from PIL import Image

            document = fitz.open(
                stream=file_bytes,
                filetype="pdf"
            )

            ocr_parts = []

            for page in document:
                pix = page.get_pixmap(
                    matrix=fitz.Matrix(2, 2),
                    alpha=False
                )

                image = Image.open(
                    BytesIO(pix.tobytes("png"))
                )

                page_text = pytesseract.image_to_string(
                    image,
                    config="--psm 6"
                )

                if page_text.strip():
                    ocr_parts.append(page_text)

            extracted_text = "\n".join(ocr_parts).strip()

        except Exception:
            return ""

    return extracted_text


def extract_text_from_image(file_bytes):
    try:
        import pytesseract
        from PIL import Image

        image = Image.open(BytesIO(file_bytes))
        return pytesseract.image_to_string(
            image,
            config="--psm 6"
        ).strip()

    except Exception:
        return ""


def extract_text_from_docx(file_bytes):
    try:
        from docx import Document

        document = Document(BytesIO(file_bytes))

        paragraphs = [
            paragraph.text
            for paragraph in document.paragraphs
            if paragraph.text.strip()
        ]

        table_text = []

        for table in document.tables:
            for row in table.rows:
                table_text.append(
                    " | ".join(cell.text for cell in row.cells)
                )

        return "\n".join(paragraphs + table_text).strip()

    except Exception:
        return ""


# -----------------------------------------
# 3. INVOICE FIELD EXTRACTION
# -----------------------------------------

def find_first(patterns, text):
    for pattern in patterns:
        match = re.search(
            pattern, text, flags=re.IGNORECASE
        )
        if match:
            return match.group(1).strip()

    return None


def parse_invoice_text(text):
    """Rule-based extraction. Missing fields remain blank."""

    if not text or len(text.strip()) < 10:
        return None

    invoice_id = find_first([
        r"(?:invoice\s*(?:no|number|#|id)|bill\s*(?:no|number|#)|receipt\s*(?:no|number))\s*[:#\-]?\s*([A-Z0-9\/\-_]+)",
    ], text)

    date_value = find_first([
        r"(?:invoice\s*date|bill\s*date|date)\s*[:\-]?\s*(\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4})",
        r"(?:invoice\s*date|bill\s*date|date)\s*[:\-]?\s*(\d{4}[\/\-]\d{1,2}[\/\-]\d{1,2})"
    ], text)

    total_value = find_first([
        r"(?:grand\s*total|total\s*amount|net\s*payable|amount\s*due|total)\s*[:\-]?\s*(?:₹|rs\.?|inr|\$)?\s*([\d,]+\.?\d*)"
    ], text)

    tax_value = find_first([
        r"(?:gst|total\s*tax|tax\s*amount|vat)\s*[:\-]?\s*(?:₹|rs\.?|inr)?\s*([\d,]+\.?\d*)"
    ], text)

    discount_value = find_first([
        r"(?:discount|less)\s*[:\-]?\s*(?:₹|rs\.?|inr)?\s*([\d,]+\.?\d*)"
    ], text)

    def number_or_none(value):
        if value is None:
            return None

        try:
            return float(value.replace(",", ""))
        except ValueError:
            return None

    # Supplier name: use an early non-empty line as a candidate.
    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    supplier = None

    ignored_words = (
        "invoice", "receipt", "bill", "tax invoice",
        "date", "gst", "phone", "email"
    )

    for line in lines[:8]:
        if not any(word in line.lower() for word in ignored_words):
            if len(line) >= 3:
                supplier = line[:100]
                break

    parsed_date = pd.to_datetime(
        date_value,
        errors="coerce",
        dayfirst=True
    ) if date_value else pd.NaT

    return {
        "Invoice_ID": invoice_id,
        "Date": parsed_date,
        "Supplier": supplier,
        "Total_Amount": number_or_none(total_value),
        "Tax_Amount": number_or_none(tax_value),
        "Discount": number_or_none(discount_value)
    }


def invoice_to_expense_dataframe(fields):
    """Create a conservative single-row record when only invoice total exists."""

    total = fields.get("Total_Amount")

    if total is None or not np.isfinite(total) or total < 0:
        return None

    return pd.DataFrame([{
        "Invoice_ID": fields.get("Invoice_ID") or "Not detected",
        "Date": fields.get("Date"),
        "Supplier": fields.get("Supplier") or "Not detected",
        "Item": "Unitemized invoice total",
        "Quantity": 1,
        "Unit_Price": total,
        "Total_Amount": total,
        "Tax_Amount": fields.get("Tax_Amount"),
        "Discount": fields.get("Discount"),
        "Extraction_Note": (
            "Invoice total detected; individual line items were not extracted."
        )
    }])


# -----------------------------------------
# 4. PROCESS UPLOADED FILE
# -----------------------------------------

def process_uploaded_file(uploaded_file):
    file_bytes = uploaded_file.getvalue()
    extension = Path(uploaded_file.name).suffix.lower().replace(".", "")

    if not file_bytes or extension not in SUPPORTED_TYPES:
        return {"success": False, "message": NO_CONTENT_MESSAGE}

    try:
        # Structured data
        if extension in ["csv", "xlsx", "xls"]:

            if extension == "csv":
                raw_df = pd.read_csv(
                    BytesIO(file_bytes),
                    sep=None,
                    engine="python",
                    encoding="utf-8-sig"
                )
            else:
                raw_df = pd.read_excel(BytesIO(file_bytes))

            expense_df, missing = validate_expense_dataframe(raw_df)

            if expense_df is None:
                return {
                    "success": False,
                    "message": NO_CONTENT_MESSAGE
                }

            return {
                "success": True,
                "kind": "structured",
                "expense_df": expense_df,
                "fields": {},
                "text": "",
                "message": "Expense data extracted successfully."
            }

        # Document and image data
        if extension == "pdf":
            text = extract_text_from_pdf(file_bytes)

        elif extension in ["png", "jpg", "jpeg"]:
            text = extract_text_from_image(file_bytes)

        elif extension == "docx":
            text = extract_text_from_docx(file_bytes)

        elif extension == "txt":
            text = file_bytes.decode(
                "utf-8", errors="ignore"
            ).strip()

        else:
            text = ""

        fields = parse_invoice_text(text)

        if not fields:
            return {"success": False, "message": NO_CONTENT_MESSAGE}

        expense_df = invoice_to_expense_dataframe(fields)

        if expense_df is None:
            return {"success": False, "message": NO_CONTENT_MESSAGE}

        return {
            "success": True,
            "kind": "invoice",
            "expense_df": expense_df,
            "fields": fields,
            "text": text,
            "message": "Invoice information extracted. Please verify the detected fields."
        }

    except Exception:
        return {"success": False, "message": NO_CONTENT_MESSAGE}


# -----------------------------------------
# 5. SHARED CENTERED UPLOADER
# -----------------------------------------

def render_upload_center():
    st.markdown(
        "<h3 style='text-align:center;'>📄 Upload a Bill, Invoice or Expense File</h3>",
        unsafe_allow_html=True
    )

    st.markdown(
        "<p style='text-align:center;'>"
        "Supported formats: CSV, Excel, PDF, Word, TXT and Images"
        "</p>",
        unsafe_allow_html=True
    )

    left, center, right = st.columns([1, 2, 1])

    with center:
        uploaded_file = st.file_uploader(
            "Choose a file to analyse",
            type=SUPPORTED_TYPES,
            key="leaklens_shared_uploader"
        )

    if uploaded_file is None:
        if "expense_df" not in st.session_state:
            st.info("Upload a file to begin analysing your expenses.")
        return

    file_bytes = uploaded_file.getvalue()
    file_hash = hashlib.sha256(file_bytes).hexdigest()

    if st.session_state.get("processed_file_hash") != file_hash:

        result = process_uploaded_file(uploaded_file)

        st.session_state["processed_file_hash"] = file_hash

        if result["success"]:
            st.session_state["expense_df"] = result["expense_df"]
            st.session_state["invoice_fields"] = result["fields"]
            st.session_state["invoice_text"] = result["text"]
            st.session_state["upload_kind"] = result["kind"]
            st.session_state["upload_filename"] = uploaded_file.name
            st.session_state["upload_error"] = None
        else:
            st.session_state.pop("expense_df", None)
            st.session_state["upload_error"] = result["message"]

    if st.session_state.get("upload_error"):
        st.error(st.session_state["upload_error"])
        return

    if "expense_df" in st.session_state:
        st.success(
            f"File ready for analysis: {uploaded_file.name}"
        )

        if st.session_state.get("upload_kind") == "invoice":
            st.warning(
                "Invoice extraction is preliminary. Verify the detected information against the original document."
            )

            fields = st.session_state.get("invoice_fields", {})

            display_fields = {
                "Invoice Number": fields.get("Invoice_ID"),
                "Invoice Date": fields.get("Date"),
                "Supplier": fields.get("Supplier"),
                "Invoice Total": fields.get("Total_Amount"),
                "Tax": fields.get("Tax_Amount"),
                "Discount": fields.get("Discount")
            }

            st.subheader("Detected Invoice Information")
            st.json({
                key: str(value) if pd.notna(value) else None
                for key, value in display_fields.items()
            })

        with st.expander("Preview extracted expense data"):
            st.dataframe(
                st.session_state["expense_df"],
                use_container_width=True,
                hide_index=True
            )

    st.divider()
