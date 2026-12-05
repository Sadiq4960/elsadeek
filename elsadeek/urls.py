from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required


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
    return render(request, 'profile.html', {'user': request.user})


@login_required(login_url='/login/')
def home_view(request):
    return redirect('profile')


@staff_member_required(login_url='/login/')
def admin_panel_view(request):
    """Serve the custom admin panel (staff only)."""
    return render(request, 'admin_panel.html')


# ── URL patterns ──────────────────────────────────────────────────
urlpatterns = [
    # Django built-in admin (keep for superuser management)
    path('django-admin/', admin.site.urls),

    # Pages
    path('', home_view, name='home'),
    path('login/', auth_views.LoginView.as_view(template_name='login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('profile/', profile_view, name='profile'),
    path('signup/', include('transactions.auth_urls')),

    # Custom Admin Panel UI
    path('admin-panel/', admin_panel_view, name='admin-panel'),

    # Transaction REST API (admin only)
    path('api/admin/', include('transactions.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
