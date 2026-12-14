from django.urls import path

from .auth import SessionView

urlpatterns = [
    path("api/join/auth/<slug:operation>/", SessionView.as_view()),
]
