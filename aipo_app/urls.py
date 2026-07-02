"""
URL configuration for aipo_system project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.urls import include, path
from . import views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('', views.home, name='home'),
    path('attendance/', views.attendance_processor, name='attendance_processor'),
    path('upload-gemini/', views.upload_gemini, name='upload_gemini'),
    path('upload-ollama/', views.upload_ollama, name='upload_ollama'),
 
    path('projects/<int:project_id>/', views.project_page, name='project_page'),
    path('projects/<int:project_id>/sync-files/', views.sync_project_files, name='sync_project_files'),
    path('project-files/<int:file_id>/update-category/', views.update_file_category, name='update_file_category'),
 
    path('reimbursement/', views.reimbursement_upload, name='reimbursement_upload'),
    path('reimbursement/process/', views.reimbursement_process, name='reimbursement_process'),
    path('reimbursement/submit/', views.reimbursement_submit, name='reimbursement_submit'),
]