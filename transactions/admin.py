from django.contrib import admin
from .models import Transaction, Refund, PaymentAccount


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ['reference', 'user', 'service', 'network', 'amount', 'status', 'created_at']
    list_filter = ['status', 'service', 'network']
    search_fields = ['reference', 'user__username', 'user__email', 'phone_number']
    readonly_fields = ['id', 'reference', 'created_at', 'updated_at']
    ordering = ['-created_at']


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ['transaction', 'processed_by', 'refunded_at']
    readonly_fields = ['refunded_at']


admin.site.register(PaymentAccount)
