"""HTML views for user authentication (register, login, logout) and My Reports."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.community_alerts.forms import LoginForm, RegisterForm
from apps.community_alerts.models import HazardReport


def _safe_next_url(request):
    next_url = request.POST.get("next") or request.GET.get("next") or "/"
    if not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return "/"
    return next_url


def register_view(request):
    if request.user.is_authenticated:
        return redirect("/")
    next_url = _safe_next_url(request)
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Account created! You can now report hazards.")
            return redirect(next_url)
    else:
        form = RegisterForm()
    return render(request, "auth/register.html", {"form": form, "next": next_url})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("/")
    next_url = _safe_next_url(request)
    if request.method == "POST":
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            login(request, form.user_cache)
            return redirect(next_url)
    else:
        form = LoginForm(request=request)
    return render(request, "auth/login.html", {"form": form, "next": next_url})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("/")


@login_required(login_url="/login/")
def my_reports_view(request):
    reports = (
        HazardReport.objects.filter(user=request.user)
        .prefetch_related("media", "confirmations")
        .order_by("-created_at")
    )
    return render(request, "dashboard/my_reports.html", {"reports": reports})


@login_required(login_url="/login/")
@require_POST
def delete_my_report_view(request, report_id: int):
    qs = HazardReport.objects.all() if request.user.is_staff else HazardReport.objects.filter(user=request.user)
    report = get_object_or_404(qs, pk=report_id)
    report.delete()
    messages.success(request, "Report deleted.")
    return redirect("my-reports")
