from django.urls import include, path
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.routers import SimpleRouter

from .api import Contacts, Tasks, Subtasks
from .auth import SessionView
from .teams import AcceptView, InvitationView, LeaveView, ManageView, TeamsView

router = SimpleRouter()
for resource, view in (("contacts", Contacts), ("tasks", Tasks), ("subtasks", Subtasks)):
    router.register(resource, method_decorator(csrf_protect, name="dispatch")(view), basename=resource)

urlpatterns = [
    path("api/join/teams/<uuid:team_id>/manage/", ManageView.as_view()),
    path("api/join/teams/<uuid:team_id>/leave/", LeaveView.as_view()),
    path("api/join/teams/preview/", AcceptView.as_view(), {"preview": True}),
    path("api/join/teams/accept/", AcceptView.as_view()),
    path("api/join/teams/<uuid:team_id>/invite/", InvitationView.as_view(), {"action": "invite"}),
    path("api/join/teams/<uuid:team_id>/revoke/", InvitationView.as_view(), {"action": "revoke"}),
    path("api/join/teams/", TeamsView.as_view()),
    path("api/join/auth/<slug:operation>/", SessionView.as_view()),
    path("api/join/", include(router.urls)),
]
