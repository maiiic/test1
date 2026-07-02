import base64
import json
import re
import time
import ollama
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from datetime import datetime, timedelta

from google import genai
from google.genai import types


_INSTRUCTIONS = """
Analyze this image as a handwritten employee timesheet.
Extract EVERY single row strictly line-by-line into an array of objects assigned to a top-level key named "rows".
Also extract the employee's full name and assign it to a top-level key named "employee_name".

Rules:
1. Match Date, Time In, and Time Out on the exact same row.
2. If a Date line has no times, set "Time_In": "" and "Time_Out": "".
3. Extract the Date exactly as written.
4. Ignore the Signature column.
5. Standardize present times to 12-hour format.
6. Capture Remarks exactly as written. If blank, output "".

Output ONLY valid JSON like:
{
  "employee_name": "May Angela Razon",
  "rows": [
    {
      "Date": "February 2, 2026",
      "Time_In": "",
      "Time_Out": "",
      "Remarks": "ONLINE MTG HOLIDAY"
    }
  ]
}
"""


def _is_quota_error(exc):
    msg = str(exc).lower()
    if any(kw in msg for kw in ("resource_exhausted", "quota", "429", "rate limit", "billing")):
        return True
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    return status_code == 429


def extract_attendance_data_gemini(image_file, api_key):
    files = image_file if isinstance(image_file, list) else [image_file]
    file_data = [(f.read(), f.content_type or "image/jpeg") for f in files]

    client = genai.Client(api_key=api_key)
    response = None

    for attempt in range(7):
        try:
            contents = [
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
                for image_bytes, mime_type in file_data
            ]
            contents.append(_INSTRUCTIONS)

            response = client.models.generate_content(
                model="gemini-2.5-flash-lite",
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1
                )
            )
            break

        except Exception as e:
            if "503" in str(e) and attempt < 6:
                time.sleep((2 ** attempt) * 5)
                continue
            raise

    if response is None:
        raise Exception("Gemini did not return a response.")

    data = json.loads(response.text)
    return data.get("employee_name", "Unknown Employee").strip(), data.get("rows", [])


def extract_attendance_data_ollama(image_file):
    files = image_file if isinstance(image_file, list) else [image_file]
    images = [base64.b64encode(f.read()).decode() for f in files]

    response = ollama.generate(
        model="qwen2.5vl:7b",
        prompt=_INSTRUCTIONS,
        images=images,
        stream=False,
    )

    raw = response["response"].strip()
    json_match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not json_match:
        raise ValueError("No valid JSON found in Ollama response.")

    data = json.loads(json_match.group(0))
    return data.get("employee_name", "Unknown Employee").strip(), data.get("rows", [])


def process_attendance(image_file, api_key):
    employee_name = "Unknown Employee"
    table_rows = []

    if api_key:
        try:
            employee_name, table_rows = extract_attendance_data_gemini(image_file, api_key)
        except Exception as exc:
            if _is_quota_error(exc):
                if isinstance(image_file, list):
                    for f in image_file:
                        f.seek(0)
                else:
                    image_file.seek(0)
            else:
                raise

    if not table_rows:
        employee_name, table_rows = extract_attendance_data_ollama(image_file)

    if not isinstance(table_rows, list) or len(table_rows) == 0:
        raise ValueError("AI did not return a valid list of rows.")

    row_dict = {}
    valid_dates = []

    for row in table_rows:
        date_str = row.get("Date", "").strip()
        dt = None

        for fmt in ("%B %d, %Y", "%b %d, %Y", "%B %d"):
            try:
                if "," not in date_str:
                    dt = datetime.strptime(f"{date_str}, 2026", "%B %d, %Y")
                else:
                    dt = datetime.strptime(date_str, fmt)
                break
            except ValueError:
                continue

        if dt:
            row_dict[dt.date()] = row
            valid_dates.append(dt.date())

    continuous_rows = []

    if valid_dates:
        start_date = min(valid_dates)
        end_date = max(valid_dates)
        current_date = start_date

        start_date_str = start_date.strftime("%B %d")
        end_date_str = end_date.strftime("%B %d, %Y")

        while current_date <= end_date:
            if current_date in row_dict:
                continuous_rows.append((current_date, row_dict[current_date]))
            else:
                continuous_rows.append((
                    current_date,
                    {
                        "Date": current_date.strftime("%B %d, %Y"),
                        "Time_In": "",
                        "Time_Out": "",
                        "Remarks": "",
                    }
                ))
            current_date += timedelta(days=1)
    else:
        continuous_rows = [(None, r) for r in table_rows]
        start_date_str = "Unknown"
        end_date_str = "Unknown"

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DTR"

    regular_font = Font(name="Arial", size=10)
    bold_font = Font(name="Arial", size=10, bold=True)

    header_fill = PatternFill(start_color="BDD7EE", end_color="BDD7EE", fill_type="solid")
    weekend_fill = PatternFill(start_color="C6D9F1", end_color="C6D9F1", fill_type="solid")

    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin")
    )

    center_align = Alignment(horizontal="center", vertical="center")
    right_align = Alignment(horizontal="right", vertical="center")

    ws["A1"] = "Month:"
    ws["C1"] = f"{start_date_str} - {end_date_str}"

    ws["A2"] = "Name:"
    ws["C2"] = employee_name

    ws["A3"] = "Designation:"
    ws["C3"] = "Project Admin Officer I"

    for row_num in range(1, 4):
        ws[f"A{row_num}"].font = regular_font
        ws[f"C{row_num}"].font = regular_font

    ws.merge_cells("C1:E1")
    ws.merge_cells("C2:E2")
    ws.merge_cells("C3:E3")

    headers = ["Date", "Time In", "Time Out", "Absent", "Late", "Remarks"]

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=5, column=col_num)
        cell.value = header
        cell.font = bold_font
        cell.fill = header_fill
        cell.alignment = center_align
        cell.border = thin_border

    start_row = 6

    for i, (dt, row) in enumerate(continuous_rows):
        current_row = start_row + i

        date_val = row.get("Date", "")
        t_in = row.get("Time_In", "").strip()
        t_out = row.get("Time_Out", "").strip()
        remarks = row.get("Remarks", "").strip()

        day_name = dt.strftime("%A").upper() if dt else ""

        if not t_in and not t_out and day_name in ["SATURDAY", "SUNDAY"]:
            remarks = day_name

        is_weekend_or_holiday = (
            not t_in
            and not t_out
            and remarks.upper() in [
                "SATURDAY",
                "SUNDAY",
                "HOLIDAY",
                "ONLINE MTG HOLIDAY",
            ]
        )

        if not remarks and not is_weekend_or_holiday:
            remarks = "Regular Working Days"

        if is_weekend_or_holiday:
            cell_date = ws.cell(row=current_row, column=1)
            cell_date.value = date_val
            cell_date.alignment = right_align

            ws.merge_cells(
                start_row=current_row,
                start_column=2,
                end_row=current_row,
                end_column=6
            )

            cell_remark = ws.cell(row=current_row, column=2)
            cell_remark.value = remarks.upper()
            cell_remark.alignment = center_align

            for col in range(1, 7):
                c = ws.cell(row=current_row, column=col)
                c.fill = weekend_fill
                c.border = thin_border
                c.font = regular_font

        else:
            row_data = [date_val, t_in, t_out, "0:00", "0:00", remarks]

            for col_num, value in enumerate(row_data, 1):
                cell = ws.cell(row=current_row, column=col_num)
                cell.value = value
                cell.font = regular_font
                cell.border = thin_border
                cell.alignment = center_align if col_num > 1 else right_align

    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 12
    ws.column_dimensions["C"].width = 12
    ws.column_dimensions["D"].width = 10
    ws.column_dimensions["E"].width = 10
    ws.column_dimensions["F"].width = 22

    return wb


def process_attendance_to_sheet(image_files, api_key, mapping, credentials):
    """
    Extract attendance data from images and write into a Google Sheet copy of mapping.
    Returns (sheet_url, used_fallback).
    """
    from template_mapping.sheets import duplicate_sheet, write_cell_to_sheet, write_range_to_sheet

    employee_name = "Unknown Employee"
    table_rows = []
    used_fallback = False

    if api_key:
        try:
            employee_name, table_rows = extract_attendance_data_gemini(image_files, api_key)
        except Exception as exc:
            if _is_quota_error(exc):
                used_fallback = True
                files = image_files if isinstance(image_files, list) else [image_files]
                for f in files:
                    f.seek(0)
            else:
                raise

    if not table_rows:
        used_fallback = True
        employee_name, table_rows = extract_attendance_data_ollama(image_files)

    if not isinstance(table_rows, list) or len(table_rows) == 0:
        raise ValueError("AI did not return a valid list of rows.")

    row_dict = {}
    valid_dates = []

    for row in table_rows:
        date_str = row.get("Date", "").strip()
        dt = None
        for fmt in ("%B %d, %Y", "%b %d, %Y", "%B %d"):
            try:
                if "," not in date_str:
                    dt = datetime.strptime(f"{date_str}, 2026", "%B %d, %Y")
                else:
                    dt = datetime.strptime(date_str, fmt)
                break
            except ValueError:
                continue
        if dt:
            row_dict[dt.date()] = row
            valid_dates.append(dt.date())

    continuous_rows = []
    if valid_dates:
        start_date = min(valid_dates)
        end_date = max(valid_dates)
        current_date = start_date
        start_date_str = start_date.strftime("%B %d")
        end_date_str = end_date.strftime("%B %d, %Y")
        while current_date <= end_date:
            if current_date in row_dict:
                continuous_rows.append((current_date, row_dict[current_date]))
            else:
                continuous_rows.append((
                    current_date,
                    {"Date": current_date.strftime("%B %d, %Y"), "Time_In": "", "Time_Out": "", "Remarks": ""},
                ))
            current_date += timedelta(days=1)
    else:
        continuous_rows = [(None, r) for r in table_rows]
        start_date_str = "Unknown"
        end_date_str = "Unknown"

    result = duplicate_sheet(mapping.google_sheet_id, credentials)
    new_sheet_id = result["id"]
    tab_name = mapping.sheet_tab_name
    field_mappings = mapping.field_mappings

    header_data = {
        "employee_name": employee_name,
        "month_year": f"{start_date_str} - {end_date_str}",
        "position": "Project Admin Officer I",
    }
    for field_name, value in header_data.items():
        cell_info = field_mappings.get(field_name)
        if cell_info and cell_info.get("type") != "table":
            write_cell_to_sheet(new_sheet_id, tab_name, cell_info["cell"], value, credentials)

    rows_start_info = field_mappings.get("rows_start")
    if rows_start_info and continuous_rows:
        start_cell = rows_start_info["cell"].upper()
        match = re.match(r"([A-Z]+)(\d+)", start_cell)
        if match:
            start_row = int(match.group(2))
            table_data = []
            for dt, row in continuous_rows:
                t_in = row.get("Time_In", "").strip()
                t_out = row.get("Time_Out", "").strip()
                remarks = row.get("Remarks", "").strip()
                day_name = dt.strftime("%A").upper() if dt else ""
                if not t_in and not t_out and day_name in ["SATURDAY", "SUNDAY"]:
                    remarks = day_name
                is_weekend_or_holiday = (
                    not t_in
                    and not t_out
                    and remarks.upper() in ["SATURDAY", "SUNDAY", "HOLIDAY", "ONLINE MTG HOLIDAY"]
                )
                if not remarks and not is_weekend_or_holiday:
                    remarks = "Regular Working Days"
                table_data.append([row.get("Date", ""), t_in, t_out, "0:00", "0:00", remarks])
            end_row = start_row + len(table_data) - 1
            write_range_to_sheet(
                new_sheet_id, tab_name,
                f"A{start_row}:F{end_row}",
                table_data,
                credentials,
            )

    return result["url"], used_fallback
