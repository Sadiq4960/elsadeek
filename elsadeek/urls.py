from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import ensure_csrf_cookie
from transactions.models import PaymentAccount


# ── Simple views ──────────────────────────────────────────────────

def login_view(request):
    """Custom login page using our branded template."""
    if request.user.is_authenticated:
        return redirect('profile')
    return auth_views.LoginView.as_view(
        template_name='login.html',
        redirect_authenticated_user=True,
    )(request)


@login_required(login_url='/login/')
def profile_view(request):
    account, _ = PaymentAccount.objects.get_or_create(pk=1)
    return render(request, 'profile.html', {'user': request.user, 'payment_account': account})


@login_required(login_url='/login/')
def home_view(request):
    return redirect('profile')


@staff_member_required(login_url='/login/')
@ensure_csrf_cookie
def admin_panel_view(request):
    """Serve the custom admin panel (staff only)."""
    account, _ = PaymentAccount.objects.get_or_create(pk=1)
    return render(request, 'admin_panel.html', {'payment_account': account})


# ── URL patterns ──────────────────────────────────────────────────
urlpatterns = [
    # Django built-in admin (keep for superuser management)
    path('django-admin/', admin.site.urls),

    # Pages
    path('', home_view, name='home'),
    path('login/', auth_views.LoginView.as_view(template_name='login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('password_reset/', auth_views.PasswordResetView.as_view(
        template_name='registration/password_reset_form.html',
        email_template_name='registration/password_reset_email.html',
        subject_template_name='registration/password_reset_subject.txt',
        success_url='/password_reset/done/',
    ), name='password_reset'),
    path('password_reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='registration/password_reset_done.html',
    ), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='registration/password_reset_confirm.html',
        success_url='/reset/done/',
    ), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='registration/password_reset_complete.html',
    ), name='password_reset_complete'),
    path('profile/', profile_view, name='profile'),
    path('signup/', include('transactions.auth_urls')),

    # Custom Admin Panel UI
    path('admin-panel/', admin_panel_view, name='admin-panel'),

    # Transaction REST API (admin only)
    path('api/admin/', include('transactions.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
