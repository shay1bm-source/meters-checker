import io
import re
import zipfile
import xml.etree.ElementTree as ET
import pandas as pd
import streamlit as st

try:
    import pypdf
    PDF_SUPPORT = True
except ImportError:
    PDF_SUPPORT = False

st.set_page_config(
    page_title="מערכת בדיקת מונים וברקודים",
    page_icon="📊",
    layout="wide",
)

st.title("📊 מערכת ניהול ובדיקת מונים וברקודים")
st.write(
    "השוואת מוני העגלה מול בדיקת דיוק (XML, PDF, ZIP או טקסט) ובדיקה פונקציונלית"
    " (אקסל, ZIP או הדבקה לפי 6 ספרות אחרונות)."
)


def normalize_meter(val):
    """מנרמל מספר מונה ל-6 ספרות אחרונות לאחר הסרת תווים שאינם ספרות."""
    if val is None:
        return ""
    s = str(val).strip()
    if s.endswith(".0"):
        s = s[:-2]
    cleaned = re.sub(r"\D", "", s)
    if not cleaned:
        return ""
    if len(cleaned) >= 6:
        return cleaned[-6:]
    return cleaned


def extract_meters_from_xml_content(xml_content):
    try:
        root = ET.fromstring(xml_content)
        extracted = []
        for elem in root.iter():
            if elem.text and elem.text.strip():
                val = elem.text.strip()
                cleaned_val = re.sub(r"\D", "", val)
                if "050" in cleaned_val and len(cleaned_val) >= 10:
                    match = re.search(r"(050\d{9})", cleaned_val)
                    if match:
                        extracted.append(match.group(1))
                    else:
                        extracted.append(cleaned_val.lstrip("0"))
        return list(set(extracted))
    except Exception:
        return []


def extract_meters_from_pdf(uploaded_file):
    if not PDF_SUPPORT:
        return []
    try:
        reader = pypdf.PdfReader(uploaded_file)
        extracted = []
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                extracted.extend(re.findall(r"\b050\d{9}\b", page_text))
        return list(set(extracted))
    except Exception:
        return []


def extract_functional_from_excel(excel_source, require_checkmeter=True):
    """
    מחזיר:
- valid_meters: מונים עם CheckMeter או Set Meter Time ו-RFlag תקין
- all_meters: כל המונים שמופיעים בקובץ
- open_res_only_meters: מונים שמופיעים רק תחת Open Resolution ללא CheckMeter/Set Meter Time
    """
    try:
        data_bytes = excel_source.read() if hasattr(excel_source, "read") else excel_source
        xls = pd.ExcelFile(io.BytesIO(data_bytes))
        sheet_name = "Data" if "Data" in xls.sheet_names else xls.sheet_names[0]
        df_excel = pd.read_excel(xls, sheet_name=sheet_name)

        meter_col_name = None
        for col in df_excel.columns:
            col_str = str(col).lower()
            if any(k in col_str for k in ["metternum", "meter", "kodmone", "מונה", "ברקוד"]):
                meter_col_name = col
                break

        notes_col_name = None
        for col in df_excel.columns:
            col_str = str(col).lower()
            if any(k in col_str for k in ["notes", "הערות", "סטטוס"]):
                notes_col_name = col
                break

        rflag_col_name = None
        for col in df_excel.columns:
            col_str = str(col).lower()
            if "rflag" in col_str or "flag" in col_str:
                rflag_col_name = col
                break

        if meter_col_name is None:
            df_all = pd.read_excel(xls, sheet_name=sheet_name, header=None)
            all_set = set()
            for col_idx in range(df_all.shape[1]):
                for val in df_all.iloc[:, col_idx].dropna():
                    norm = normalize_meter(val)
                    if norm:
                        all_set.add(norm)
            return {
                "valid_meters": sorted(list(all_set)),
                "all_meters": sorted(list(all_set)),
                "open_res_only_meters": [],
            }

        all_set = set()
        valid_set = set()
        notes_by_meter = {}

        for _, row in df_excel.iterrows():
            norm = normalize_meter(row[meter_col_name])
            if not norm:
                continue
            all_set.add(norm)

            note_val = (
                str(row[notes_col_name]).strip()
                if (notes_col_name and pd.notna(row[notes_col_name]))
                else ""
            )
            rflag_val = (
                row[rflag_col_name]
                if (rflag_col_name and pd.notna(row[rflag_col_name]))
                else True
            )
            rflag_ok = str(rflag_val).strip().lower() in ["true", "1", "yes"]

            notes_by_meter.setdefault(norm, []).append((note_val, rflag_ok))

            if not require_checkmeter:
                valid_set
