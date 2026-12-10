from django.http import HttpResponse
from rest_framework.authentication import CSRFCheck
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS
from rest_framework_simplejwt.authentication import JWTAuthentication

ACCESS_COOKIE_NAME = "jwt_access"
REFRESH_COOKIE_NAME = "jwt_refresh"


def enforce_csrf(django_request):
    check = CSRFCheck(lambda req: HttpResponse(req.path))
    check.process_request(django_request)
    reason = check.process_view(django_request, None, (), {})
    if reason:
        raise PermissionDenied(f"CSRF Failed: {reason}")


class CookieJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        header = self.get_header(request)
        if header is not None:
            return super().authenticate(request)

        raw_token = request.COOKIES.get(ACCESS_COOKIE_NAME)
        if raw_token is None:
            return None

        validated_token = self.get_validated_token(raw_token.encode("utf-8"))
        if request.method not in SAFE_METHODS:
            enforce_csrf(request._request)
        return self.get_user(validated_token), validated_token
