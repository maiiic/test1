import os
import re
from datetime import datetime

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import logout
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import Project, ProjectFile
from .gemini_attendance_processor import process_attendance, process_attendance_to_sheet
from .google_drive_exporter import upload_workbook_to_google_sheet
from .google_drive_reader import get_drive_files, categorize_file
from .receipt_extractor import extract_receipt_data
from .reimbursement_generator import generate_reimbursement_workbook, write_reimbursement_to_sheet
from template_mapping.models import TemplateMapping
from template_mapping.sheets import get_credentials


MOOE_CATEGORIES = [
    "Traveling Expenses-Local",
    "Traveling Expenses-Foreign",
    "Training Expenses",
    "Scholarship Grants/Expenses",
    "Office Supplies Expenses",
    "Food Supplies Expenses",
    "Drugs and Medicines Expenses",
    "Representation Expenses",
    "Transportation and Delivery Expenses",
    "Rent/Lease Expenses",
    "Postage and Courier Services",
    "Internet Subscription Expenses",
    "Other Maintenance and Operating Expenses",
]


def login_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    return render(request, "aipo_app/login.html")


def logout_view(request):
    logout(request)
    return redirect("login")

def home(request):
    status_tab = request.GET.get("status_tab", "all")
    search_name = request.GET.get("search_name", "")
    search_leader = request.GET.get("search_leader", "")
    search_start = request.GET.get("search_start", "")
    search_end = request.GET.get("search_end", "")

    all_projects = Project.objects.all().order_by("-date_created")

    count_all = all_projects.count()
    count_ongoing = all_projects.filter(status="ongoing").count()
    count_ended = all_projects.filter(status="ended").count()

    if status_tab == "ongoing":
        projects = all_projects.filter(status="ongoing")
    elif status_tab == "ended":
        projects = all_projects.filter(status="ended")
    else:
        projects = all_projects

    if search_name:
        projects = projects.filter(name__icontains=search_name)

    if search_leader:
        projects = projects.filter(leader__icontains=search_leader)

    if search_start:
        projects = projects.filter(date_created__date__gte=search_start)

    if search_end:
        projects = projects.filter(date_created__date__lte=search_end)

    if request.method == "POST":
        form_type = request.POST.get("form_type")

        if form_type == "project":
            name = request.POST.get("name", "").strip()
            leader = request.POST.get("leader", "").strip()
            drive_url = request.POST.get("drive_folder_url", "").strip()

            match = re.search(r"/folders/([a-zA-Z0-9_-]+)", drive_url)
            folder_id = match.group(1) if match else None

            if name and leader:
                project = Project.objects.create(
                    name=name,
                    leader=leader,
                    drive_folder_id=folder_id,
                    status="ongoing",
                )

                messages.success(request, "Project created successfully.")
                return redirect("project_page", project_id=project.id)

            messages.error(request, "Name and leader are required.")

    context = {
        "projects": projects,
        "count_all": count_all,
        "count_ongoing": count_ongoing,
        "count_ended": count_ended,
        "status_tab": status_tab,
        "search_name": search_name,
        "search_leader": search_leader,
        "search_start": search_start,
        "search_end": search_end,
    }

    return render(request, "aipo_app/home.html", context)

def project_page(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    project.last_opened_at = timezone.now()
    project.save(update_fields=["last_opened_at"])

    category_filter = request.GET.get("category", "")
    all_files = project.files.all().order_by("category", "name")

    if category_filter:
        files = all_files.filter(category=category_filter)
    else:
        files = all_files

    return render(request, "aipo_app/project_page.html", {
        "project": project,
        "files": files,
        "category_filter": category_filter,
        "attendance_count": all_files.filter(category="attendance").count(),
        "reimbursement_count": all_files.filter(category="reimbursement").count(),
        "other_count": all_files.filter(category="other").count(),
    })

def sync_project_files(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    if not project.drive_folder_id:
        messages.error(request, "This project has no Drive folder linked.")
        return redirect("project_page", project_id=project.id)

    try:
        drive_files = get_drive_files(project.drive_folder_id)

        for file in drive_files:
            ProjectFile.objects.update_or_create(
                project=project,
                google_file_id=file["id"],
                defaults={
                    "name": file.get("name", ""),
                    "mime_type": file.get("mimeType", ""),
                    "web_view_link": file.get("webViewLink", ""),
                    "date_modified": (
                        parse_datetime(file.get("modifiedTime"))
                        if file.get("modifiedTime")
                        else None
                    ),
                    "category": categorize_file(file.get("name", "")),
                },
            )

        messages.success(request, "Drive files synced successfully.")

    except Exception as e:
        messages.error(request, f"Drive sync error: {str(e)}")

    return redirect("project_page", project_id=project.id)

def update_file_category(request, file_id):
    project_file = get_object_or_404(ProjectFile, id=file_id)

    if request.method == "POST":
        project_file.category = request.POST.get("category", "other")
        project_file.save(update_fields=["category"])
        messages.success(request, "File category updated.")

    return redirect("project_page", project_id=project_file.project.id)

def attendance_processor(request):
    sheet_url = request.session.pop("success", None)
    attendance_templates = TemplateMapping.objects.filter(
        template_type="attendance", is_active=True
    ).select_related("project")

    return render(request, "aipo_app/attendance_processor.html", {
        "sheet_url": sheet_url,
        "attendance_templates": attendance_templates,
    })

def upload_gemini(request):
    if request.method == "POST":
        image1 = request.FILES.get("image1")
        image2 = request.FILES.get("image2")
        template_id = request.POST.get("template_id", "").strip()

        if not image1 or not image2:
            return render(request, "aipo_app/attendance_processor.html", {
                "error": "Please upload both images.",
            })

        try:
            if template_id:
                mapping = get_object_or_404(TemplateMapping, id=template_id, is_active=True)
                credentials = get_credentials(request)
                sheet_url, _fallback = process_attendance_to_sheet(
                    [image1, image2],
                    api_key=os.getenv("GEMINI_API_KEY"),
                    mapping=mapping,
                    credentials=credentials,
                )
            else:
                workbook = process_attendance(
                    [image1, image2],
                    api_key=os.getenv("GEMINI_API_KEY"),
                )
                sheet_url = upload_workbook_to_google_sheet(
                    workbook,
                    f"DTR_Gemini_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                )

            request.session["success"] = sheet_url
            return redirect("attendance_processor")

        except Exception as e:
            return render(request, "aipo_app/attendance_processor.html", {
                "error": f"Gemini Error: {str(e)}",
            })

    return redirect("attendance_processor")

def upload_ollama(request):
    if request.method == "POST":
        image_file = request.FILES.get("attendance_image")

        if not image_file:
            return render(request, "aipo_app/attendance_processor.html", {
                "error": "Please upload an image.",
            })

        try:
            workbook = process_attendance_ollama(image_file)

            sheet_url = upload_workbook_to_google_sheet(
                workbook,
                f"DTR_Ollama_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            )

            request.session["success"] = sheet_url
            return redirect("attendance_processor")

        except Exception as e:
            return render(request, "aipo_app/attendance_processor.html", {
                "error": f"Ollama Error: {str(e)}",
            })

    return redirect("attendance_processor")

def reimbursement_upload(request):
    sheet_url = request.session.pop("success", None)
    reimbursement_templates = TemplateMapping.objects.filter(
        template_type="reimbursement", is_active=True
    ).select_related("project")

    return render(request, "aipo_app/reimbursement_upload.html", {
        "sheet_url": sheet_url,
        "reimbursement_templates": reimbursement_templates,
    })

def reimbursement_process(request):
    if request.method == "POST":
        image_file = request.FILES.get("receipt_image")
        template_id = request.POST.get("template_id", "").strip()

        if not image_file:
            return render(request, "aipo_app/reimbursement_upload.html", {
                "error": "Upload an image.",
            })

        try:
            extracted_data, extractor_used = extract_receipt_data(image_file)

            return render(request, "aipo_app/reimbursement_details.html", {
                "data": extracted_data,
                "categories": MOOE_CATEGORIES,
                "extractor_used": extractor_used,
                "template_id": template_id,
            })

        except Exception as e:
            return render(request, "aipo_app/reimbursement_upload.html", {
                "error": f"Extraction Error: {str(e)}",
            })

    return redirect("reimbursement_upload")

def reimbursement_submit(request):
    if request.method == "POST":
        try:
            template_id = request.POST.get("template_id", "").strip()

            if template_id:
                mapping = get_object_or_404(TemplateMapping, id=template_id, is_active=True)
                credentials = get_credentials(request)
                all_data = {
                    "requested_by": request.POST.get("requested_by"),
                    "total_amount": request.POST.get("amount"),
                    "amount": request.POST.get("amount"),
                    "form_date": request.POST.get("form_date"),
                    "purpose": request.POST.get("purpose"),
                    "prepared_by_name": request.POST.get("prepared_by_name"),
                    "prepared_by_position": request.POST.get("prepared_by_position"),
                    "approved_by_name": request.POST.get("approved_by_name"),
                    "project_name": request.POST.get("project_name"),
                    "receipt_date": request.POST.get("receipt_date"),
                    "category": request.POST.get("category"),
                    "shop": request.POST.get("shop"),
                    "reference": request.POST.get("reference"),
                    "budget_acct": request.POST.get("budget_acct"),
                }
                sheet_url = write_reimbursement_to_sheet(all_data, mapping, credentials)
            else:
                final_data = {
                    "requested_by": request.POST.get("requested_by"),
                    "total_amount": request.POST.get("amount"),
                    "form_date": request.POST.get("form_date"),
                    "purpose": request.POST.get("purpose"),
                    "prepared_by_name": request.POST.get("prepared_by_name"),
                    "prepared_by_position": request.POST.get("prepared_by_position"),
                    "approved_by_name": request.POST.get("approved_by_name"),
                    "project_name": request.POST.get("project_name"),
                }
                expense_items = [
                    {
                        "date": request.POST.get("receipt_date"),
                        "desc": f"{request.POST.get('category')} - {request.POST.get('shop')}",
                        "ref": request.POST.get("reference"),
                        "amt": request.POST.get("amount"),
                        "acct": request.POST.get("budget_acct"),
                    }
                ]
                workbook = generate_reimbursement_workbook(final_data, expense_items)
                sheet_url = upload_workbook_to_google_sheet(
                    workbook,
                    f"Reimbursement_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                )

            request.session["success"] = sheet_url
            return redirect("reimbursement_upload")

        except Exception as e:
            return render(request, "aipo_app/reimbursement_upload.html", {
                "error": f"Generation Error: {str(e)}",
            })

    return redirect("reimbursement_upload")