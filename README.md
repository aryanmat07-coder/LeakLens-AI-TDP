# 🔍 LeakLens AI
### Find the Money Your Business Is Losing.

**LeakLens AI** is an AI-inspired Business Expense Intelligence System built with Python and Streamlit. It helps businesses analyze expense records, identify unusual transactions, detect duplicate invoices, and highlight potential cost leakages.


## 🌐 Live Demo

Try LeakLens AI here:

https://leaklens-ai-tdp-nadk7qdp4dujnhyuivpajq.streamlit.app/


## 📸 Application Preview

### Business Expense Dashboard

![LeakLens AI Dashboard](screenshots/dashboard.png)


## 📂 Source Code

GitHub Repository: https://github.com/aryanmat07-coder/LeakLens-AI-TDP


## 🚀 Features

- **Expense Dashboard:** View expense summaries and key business metrics.
- **Duplicate Detection:** Identify duplicate expense transactions and repeated invoice references.
- **Price Increase Alerts:** Detect supplier price increases above 10%.
- **Unusual Spending Detection:** Flag transactions exceeding the statistical spending threshold.
- **Amount Mismatch Detection:** Compare recorded amounts with calculated amounts.
- **Expense Analysis:** Filter and investigate transactions.
- **Reports:** Generate downloadable expense reports and summaries.
- **CSV Export:** Download analyzed expense data.

## 🛠️ Tech Stack

- Python
- Streamlit
- Pandas
- NumPy
- Plotly
- Matplotlib
- ReportLab
- OpenPyXL

## 📁 Project Structure

```text
LeakLens-AI/
│
├── app.py
├── pages/
│   ├── Dashboard.py
│   ├── Expense_Analysis.py
│   └── reports.py
│
├── requirements.txt
├── README.md
└── .gitignore
```

## ⚙️ Installation and Setup

1. Clone the repository:

```bash
git clone https://github.com/aryanmat07-coder/LeakLens-AI-TDP
```

2. Open the project directory:

```bash
cd LeakLens-AI
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Run the application:

```bash
streamlit run app.py
```

## 📊 How It Works

1. Upload an expense dataset in CSV or Excel format.
2. Explore expense summaries through the dashboard.
3. Analyze transactions using different detection modules.
4. Review potential anomalies and expense alerts.
5. Export the analyzed data and reports.

## ⚠️ Disclaimer

LeakLens AI identifies potential financial irregularities based on predefined rules and statistical methods. Its alerts do not independently establish fraud or confirmed financial loss. Results should be reviewed before making business decisions.

## 👨‍💻 Project Status

Core application features implemented. Testing, documentation, and cloud deployment are ongoing.
