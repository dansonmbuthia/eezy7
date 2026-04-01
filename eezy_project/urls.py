from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path
from IMS import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('register/', views.register_view, name='register'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('log/', views.log_issue_view, name='log_issue'),
    path('assign-ticket/', views.assign_ticket, name='assign_ticket'),
    path('qc/jobs/', views.qc_jobs, name='qc_jobs'),
    path('qc/submit/<int:ticket_id>/', views.submit_qc_report, name='submit_qc_report'),
    path('reports/review/', views.review_reports, name='review_reports'),
    path('reports/review/<int:report_id>/<str:action>/', views.review_report_action, name='review_report_action'),
    path('reports/', views.reports_view, name='reports'),
    path('reports/export/<int:ticket_id>/', views.export_report_pdf, name='export_report_pdf'),
    path('users/', views.admin_users_view, name='admin_users'),
    path('users/bulk-action/', views.bulk_user_action, name='bulk_user_action'),
    path('users/<int:user_id>/<str:action>/', views.user_action, name='user_action'),
    path('users/<int:user_id>/role/', views.update_user_role, name='update_user_role'),
    path('roles/', views.role_list, name='role_list'),
    path('roles/new/', views.role_create, name='role_create'),
    path('roles/<int:role_id>/edit/', views.role_edit, name='role_edit'),
    path('roles/<int:role_id>/delete/', views.role_delete, name='role_delete'),
    path('logs/', views.logs_view, name='logs_view'),
    path('fetch-external-data/', views.fetch_external_vehicle, name='fetch_external_data'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)