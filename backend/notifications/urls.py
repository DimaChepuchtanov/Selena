from django.urls import path

from . import api

app_name = "notifications"

urlpatterns = [
    path("", api.links, name="links"),
    path("<str:provider>/", api.link_action, name="link-action"),
]
