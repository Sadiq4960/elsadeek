from django.contrib import admin
from django.utils.html import format_html
from .models import Transaction, Refund, PaymentAccount, Wallet, WalletEntry


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = (
        "reference", "user", "service", "network",
        "amount_display", "status_badge", "created_at",
    )
    list_filter = ("status", "service", "network", "created_at")
    search_fields = (
        "reference", "external_ref", "user__username",
        "user__email", "phone_number", "description",
    )
    readonly_fields = ("id", "reference", "created_at", "updated_at")
    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    list_select_related = ("user",)
    list_per_page = 50
    empty_value_display = "—"

    @admin.display(description="Amount", ordering="amount")
    def amount_display(self, obj):
        return f"₦{obj.amount:,.2f}"

    @admin.display(description="Status", ordering="status")
    def status_badge(self, obj):
        colors = {
            "success": "#15803d",
            "pending": "#b45309",
            "failed": "#b91c1c",
            "refunded": "#475569",
        }
        color = colors.get(obj.status, "#334155")
        return format_html(
            '<span style="padding:3px 9px;border-radius:999px;'
            'background:{};color:white;font-weight:600">{}</span>',
            color,
            obj.get_status_display(),
        )


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ("transaction", "processed_by", "refunded_at")
    list_filter = ("refunded_at",)
    search_fields = (
        "transaction__reference",
        "transaction__user__username",
        "processed_by__username",
        "reason",
    )
    readonly_fields = ("refunded_at",)
    date_hierarchy = "refunded_at"
    list_select_related = ("transaction", "processed_by")
    list_per_page = 50


@admin.register(PaymentAccount)
class PaymentAccountAdmin(admin.ModelAdmin):
    list_display = ("opay", "palmpay", "moniepoint", "background_color")
    fieldsets = (
        ("Payment account details", {"fields": ("opay", "palmpay", "moniepoint")}),
        ("Login page appearance", {"fields": ("background_color", "background_image_url")}),
    )
    list_per_page = 1

    def has_add_permission(self, request):
        return not PaymentAccount.objects.exists() and super().has_add_permission(request)


@admin.register(WalletEntry)
class WalletEntryAdmin(admin.ModelAdmin):
    list_display = ['reference', 'wallet', 'kind', 'amount', 'status', 'created_at']
    list_filter = ['kind', 'status', 'created_at']
    search_fields = ['reference', 'wallet__user__username', 'wallet__user__email', 'description']
    readonly_fields = ['reference', 'wallet', 'kind', 'amount', 'created_at']
    ordering = ['-created_at']


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ['user', 'balance', 'updated_at']
    search_fields = ['user__username', 'user__email']
    readonly_fields = ['user', 'balance', 'updated_at']
