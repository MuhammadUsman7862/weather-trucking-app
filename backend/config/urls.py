from django.urls import include, path, re_path

from routing.errors import json_404, json_500

urlpatterns = [
    path("api/v1/", include("routing.urls")),
    # Unknown paths get the JSON error envelope, in DEBUG too.
    re_path(r"^", json_404),
]

handler404 = json_404
handler500 = json_500
