from django.urls import path
from .payments import PaystackInitializeView, PaystackWebhookView, paystack_return

urlpatterns = [
    path("initialize/", PaystackInitializeView.as_view(), name="paystack-initialize"),
    path("webhook/", PaystackWebhookView.as_view(), name="paystack-webhook"),
    path("return/", paystack_return, name="paystack-return"),
]
