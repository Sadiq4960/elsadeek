from django.db import models
from django.contrib.auth.models import User
import uuid
from django.db.models import F


class Wallet(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='wallet')
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)


class WalletEntry(models.Model):
    KIND_CHOICES = [('deposit', 'Deposit'), ('purchase', 'Purchase'), ('withdrawal', 'Withdrawal'), ('refund', 'Refund')]
    STATUS_CHOICES = [('pending', 'Pending'), ('success', 'Success'), ('failed', 'Failed')]
    reference = models.CharField(max_length=40, unique=True, default=uuid.uuid4)
    wallet = models.ForeignKey(Wallet, on_delete=models.CASCADE, related_name='entries')
    kind = models.CharField(max_length=12, choices=KIND_CHOICES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class Transaction(models.Model):
    STATUS_CHOICES = [
        ('success', 'Success'),
        ('pending', 'Pending'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    ]

    SERVICE_CHOICES = [
        ('data', 'Data Bundle'),
        ('airtime', 'Airtime'),
        ('dstv', 'DStv'),
        ('gotv', 'GOtv'),
        ('phcn', 'PHCN / Electricity'),
        ('other', 'Other'),
    ]

    NETWORK_CHOICES = [
        ('mtn', 'MTN'),
        ('airtel', 'Airtel'),
        ('glo', 'Glo'),
        ('9mobile', '9mobile'),
        ('none', '—'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=20, unique=True, editable=False)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='transactions')
    service = models.CharField(max_length=20, choices=SERVICE_CHOICES)
    network = models.CharField(max_length=10, choices=NETWORK_CHOICES, default='none')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    description = models.CharField(max_length=255, blank=True)
    phone_number = models.CharField(max_length=15, blank=True)
    external_ref = models.CharField(max_length=100, blank=True, help_text="Reference from payment provider")
    retry_count = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.reference:
            last = Transaction.objects.order_by('-created_at').first()
            num = int(last.reference.replace('TXN-', '')) + 1 if last and last.reference else 1000
            self.reference = f'TXN-{num}'
        super().save(*args, **kwargs)

    def __str__(self):
        return f"#{self.reference} — {self.user} — ₦{self.amount} ({self.status})"


class Refund(models.Model):
    transaction = models.OneToOneField(Transaction, on_delete=models.CASCADE, related_name='refund')
    processed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    reason = models.TextField(blank=True)
    refunded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Refund for #{self.transaction.reference}"


class PaymentAccount(models.Model):
    opay = models.CharField(max_length=20, default='8012345678')
    palmpay = models.CharField(max_length=20, default='9021345678')
    moniepoint = models.CharField(max_length=20, default='7031234567')
    background_color = models.CharField(max_length=7, default='#05110D')
    background_image_url = models.URLField(blank=True, default='')

    def __str__(self):
        return 'Customer payment account numbers'
