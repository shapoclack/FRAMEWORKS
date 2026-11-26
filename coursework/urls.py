"""Маршруты URL для приложения coursework (ПР11)."""

from django.urls import path
from . import views

app_name = "coursework"

urlpatterns = [
    path("topics/", views.topic_list, name="topic_list"),
    path("topics/create/", views.topic_create, name="topic_create"),
    path("topics/<int:pk>/", views.topic_detail_by_id, name="topic_detail_by_id"),
    path("topics/<slug:slug>/edit/", views.topic_update, name="topic_update"),
    path("topics/<slug:slug>/release/", views.topic_release, name="topic_release"),
    path("topics/<slug:slug>/", views.topic_detail, name="topic_detail"),
    path("students/", views.student_list, name="student_list"),
    path("supervisors/", views.supervisor_list, name="supervisor_list"),
    path("available/", views.available_topics, name="available"),
    path("available-topics/", views.available_topics, name="available_topics"),
    path("active/", views.active_topics, name="active_topics"),
    path("statistics/", views.statistics, name="statistics"),
]
