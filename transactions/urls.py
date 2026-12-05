from django.urls import path
from . import views

urlpatterns = [
    path('appearance/', views.AdminAppearanceView.as_view(), name='admin-appearance'),
    path('accounts/', views.PaymentAccountView.as_view(), name='admin-payment-accounts'),
    # List & filter all transactions
    path('transactions/', views.TransactionListView.as_view(), name='admin-tx-list'),

    # Dashboard stats
    path('transactions/stats/', views.TransactionStatsView.as_view(), name='admin-tx-stats'),

    # Single transaction detail
    path('transactions/<str:reference>/', views.TransactionDetailView.as_view(), name='admin-tx-detail'),

    # Retry a failed/pending transaction
    path('transactions/<str:reference>/retry/', views.TransactionRetryView.as_view(), name='admin-tx-retry'),

    # Refund a transaction
    path('transactions/<str:reference>/refund/', views.TransactionRefundView.as_view(), name='admin-tx-refund'),
]
