from django.urls import path

from . import api

urlpatterns = [
    path("chat/", api.chat),
    path("call/", api.call),
    path("requests/", api.requests),
    path("requests/<int:pk>/done/", api.request_done),
]
