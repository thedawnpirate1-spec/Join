from django.urls import include, path
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.routers import SimpleRouter

from .api import Contacts
from .auth import SessionView

router = SimpleRouter()
for resource, view in (("contacts", Contacts),):
    router.register(resource, method_decorator(csrf_protect, name="dispatch")(view), basename=resource)

urlpatterns = [
    path("api/join/auth/<slug:operation>/", SessionView.as_view()),
    path("api/join/", include(router.urls)),
]
