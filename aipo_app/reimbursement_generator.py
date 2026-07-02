import os
import re

import openpyxl

def safe_write(ws, cell_coord, value):
    """
    Safely writes data to a cell. If the target cell is part of a merged group, 
    it automatically finds the 'Master' (top-left) cell and writes there instead.
    """
    for merged_range in ws.merged_cells.ranges:
        if cell_coord in merged_range:
            # Found it in a merged range! Write to the top-left coordinate.
            ws.cell(row=merged_range.min_row, column=merged_range.min_col, value=value)
            return
            
    # If it's a normal, unmerged cell, write to it directly.
    ws[cell_coord] = value

def generate_reimbursement_workbook(data, expense_items=None):
    if expense_items is None:
        expense_items = []

    # 1. Point Python to your blank template file
    template_path = os.path.join(os.path.dirname(__file__), '123.xlsx')
    
    # 2. Load the workbook 
    wb = openpyxl.load_workbook(template_path)
    ws = wb.active

    # 3. Inject Top Form Fields (Mapped to Rows 8 and 9)
    safe_write(ws, "B8", data.get('requested_by', ''))
    
    amount = float(data.get('total_amount', 0)) if data.get('total_amount') else ""
    safe_write(ws, "E8", amount)
    
    safe_write(ws, "B9", data.get('purpose', ''))
    safe_write(ws, "E9", data.get('form_date', ''))

    # 4. Inject the Extracted Receipt Data (Starts at Row 15)
    current_row = 15
    for item in expense_items:
        safe_write(ws, f"A{current_row}", item.get("date", ""))
        safe_write(ws, f"B{current_row}", item.get("desc", ""))
        
        # In the template, Reference is Col D, Amount is Col E, Budget is Col F
        safe_write(ws, f"D{current_row}", item.get("ref", ""))
        
        amt = item.get("amt", "")
        safe_write(ws, f"E{current_row}", float(amt) if amt else "")
        
        safe_write(ws, f"F{current_row}", item.get("acct", ""))
        current_row += 1

    # 5. Inject Total Amount (Row 24, Col E)
    safe_write(ws, "E24", amount)

    # 6. Inject Signatories (Names at Row 28, Positions at Row 29)
    safe_write(ws, "A28", data.get("prepared_by_name", ""))
    safe_write(ws, "A29", data.get("prepared_by_position", ""))
    
    safe_write(ws, "E28", data.get("approved_by_name", ""))
    safe_write(ws, "E29", f"Project Leader, {data.get('project_name', '')}")

    return wb


def write_reimbursement_to_sheet(data, mapping, credentials):
    """
    Duplicate a Google Sheet template and fill it from TemplateMapping field_mappings.
    `data` must use the same keys as TEMPLATE_FIELDS['reimbursement'].
    Returns the URL of the newly created filled sheet.
    """
    from template_mapping.sheets import duplicate_sheet, write_cell_to_sheet

    result = duplicate_sheet(mapping.google_sheet_id, credentials)
    new_sheet_id = result["id"]
    tab_name = mapping.sheet_tab_name

    for field_name, value in data.items():
        cell_info = mapping.field_mappings.get(field_name)
        if not cell_info:
            continue
        if cell_info.get("type") == "table":
            continue
        write_cell_to_sheet(new_sheet_id, tab_name, cell_info["cell"], value or "", credentials)

    return result["url"]