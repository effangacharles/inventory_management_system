from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db import transaction
from django.shortcuts import redirect, render
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.views import TokenRefreshView
from typing import cast

from .authentication import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME, enforce_csrf
from .forms import ProfileForm, RegistrationForm
from .jwt_settings import ACCESS_TOKEN_LIFETIME, REFRESH_TOKEN_LIFETIME
from .models import UserProfile


def _set_jwt_cookies(response, request, access_token, refresh_token=None):
    secure = not settings.DEBUG or request.is_secure()
    response.set_cookie(
        ACCESS_COOKIE_NAME,
        str(access_token),
        max_age=int(ACCESS_TOKEN_LIFETIME.total_seconds()),
        httponly=True,
        secure=secure,
        samesite="Lax",
        path="/",
    )
    if refresh_token is not None:
        response.set_cookie(
            REFRESH_COOKIE_NAME,
            str(refresh_token),
            max_age=int(REFRESH_TOKEN_LIFETIME.total_seconds()),
            httponly=True,
            secure=secure,
            samesite="Lax",
            path="/",
        )


class AccountLoginView(LoginView):
    template_name = "account/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        refresh_token = RefreshToken.for_user(form.get_user())
        _set_jwt_cookies(
            response,
            self.request,
            refresh_token.access_token,
            refresh_token,
        )
        return response


class AccountLogoutView(LogoutView):
    def post(self, request):
        refresh_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if refresh_token:
            outstanding_token = OutstandingToken.objects.filter(
                token=refresh_token
            ).first()
            if outstanding_token is not None:
                BlacklistedToken.objects.get_or_create(token=outstanding_token)

        response = super().post(request)
        response.delete_cookie(ACCESS_COOKIE_NAME, path="/")
        response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
        return response


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = RegistrationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save()
            UserProfile.objects.create(user=user)
        messages.success(request, "Your account is ready. Sign in to continue.")
        return redirect("account:login")

    return render(request, "account/register.html", {"form": form})


@login_required
def profile(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    form = ProfileForm(
        request.POST if request.method == "POST" else None,
        instance=request.user,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your profile was updated.")
        return redirect("account:profile")

    return render(
        request,
        "account/profile.html",
        {"form": form, "profile": profile},
    )


class CookieTokenRefreshView(TokenRefreshView):
    authentication_classes = ()
    permission_classes = (AllowAny,)

    def post(self, request):
        refresh_token = request.COOKIES.get(REFRESH_COOKIE_NAME)
        if not refresh_token:
            return Response(
                {"detail": "Refresh token cookie is missing."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        enforce_csrf(request._request)

        serializer = TokenRefreshSerializer(data={"refresh": refresh_token})
        serializer.is_valid(raise_exception=True)
        token_data = cast(dict[str, str], serializer.validated_data)

        response = Response(status=status.HTTP_204_NO_CONTENT)
        _set_jwt_cookies(
            response,
            request,
            token_data["access"],
            token_data.get("refresh"),
        )
        return response


class CurrentAccountView(APIView):
    def get(self, request):
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        return Response(
            {
                "id": request.user.pk,
                "username": request.user.get_username(),
                "email": request.user.email,
                "role": profile.role,
            }
        )
