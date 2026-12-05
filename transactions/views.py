from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAdminUser
from django.db.models import Sum, Count, Q
from django.utils import timezone
from datetime import timedelta
import re
from urllib.parse import urlparse
from .models import Transaction, Refund, PaymentAccount
from .serializers import TransactionSerializer, TransactionListSerializer


class PaymentAccountView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        account, _ = PaymentAccount.objects.get_or_create(pk=1)
        return Response({'opay': account.opay, 'palmpay': account.palmpay, 'moniepoint': account.moniepoint})

    def post(self, request):
        values = {key: str(request.data.get(key, '')).strip() for key in ('opay', 'palmpay', 'moniepoint')}
        if any(not value.isdigit() or not 6 <= len(value) <= 20 for value in values.values()):
            return Response({'detail': 'Enter 6–20 digit account numbers.'}, status=status.HTTP_400_BAD_REQUEST)
        account, _ = PaymentAccount.objects.get_or_create(pk=1)
        for key, value in values.items():
            setattr(account, key, value)
        account.save()
        return Response(values)


class AdminAppearanceView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        account, _ = PaymentAccount.objects.get_or_create(pk=1)
        return Response({'background_color': account.background_color, 'background_image_url': account.background_image_url})

    def post(self, request):
        color = str(request.data.get('background_color', '')).strip()
        image_url = str(request.data.get('background_image_url', '')).strip()
        parsed = urlparse(image_url) if image_url else None
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            return Response({'detail': 'Choose a valid 6-digit hex color.'}, status=status.HTTP_400_BAD_REQUEST)
        if image_url and (not parsed or parsed.scheme != 'https' or not parsed.netloc or re.search(r'[\s"\'()\\]', image_url)):
            return Response({'detail': 'Use a valid HTTPS image URL.'}, status=status.HTTP_400_BAD_REQUEST)
        account, _ = PaymentAccount.objects.get_or_create(pk=1)
        account.background_color = color
        account.background_image_url = image_url
        account.save(update_fields=['background_color', 'background_image_url'])
        return Response({'background_color': color, 'background_image_url': image_url})


class TransactionListView(APIView):
    """
    GET /api/admin/transactions/
    List all transactions with optional filters.
    Query params:
      - status: success | pending | failed | refunded
      - service: data | airtime | dstv | gotv | phcn
      - network: mtn | airtel | glo | 9mobile
      - search: searches reference, username, email
      - page: page number (default 1)
      - page_size: results per page (default 20, max 100)
    """
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = Transaction.objects.select_related('user').all()

        # Filters
        status_filter = request.query_params.get('status')
        service_filter = request.query_params.get('service')
        network_filter = request.query_params.get('network')
        search = request.query_params.get('search', '').strip()

        if status_filter:
            qs = qs.filter(status=status_filter)
        if service_filter:
            qs = qs.filter(service=service_filter)
        if network_filter:
            qs = qs.filter(network=network_filter)
        if search:
            qs = qs.filter(
                Q(reference__icontains=search) |
                Q(user__username__icontains=search) |
                Q(user__email__icontains=search) |
                Q(user__first_name__icontains=search) |
                Q(user__last_name__icontains=search) |
                Q(phone_number__icontains=search)
            )

        # Pagination
        page = max(1, int(request.query_params.get('page', 1)))
        page_size = min(100, int(request.query_params.get('page_size', 20)))
        total = qs.count()
        start = (page - 1) * page_size
        end = start + page_size

        serializer = TransactionListSerializer(qs[start:end], many=True)
        return Response({
            'count': total,
            'page': page,
            'page_size': page_size,
            'total_pages': (total + page_size - 1) // page_size,
            'results': serializer.data,
        })


class TransactionDetailView(APIView):
    """
    GET /api/admin/transactions/<reference>/
    Retrieve full details of a single transaction.
    """
    permission_classes = [IsAdminUser]

    def get(self, request, reference):
        try:
            tx = Transaction.objects.select_related('user', 'refund__processed_by').get(reference=reference)
        except Transaction.DoesNotExist:
            return Response({'error': 'Transaction not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(TransactionSerializer(tx).data)


class TransactionRetryView(APIView):
    """
    POST /api/admin/transactions/<reference>/retry/
    Retry a failed or pending transaction.
    """
    permission_classes = [IsAdminUser]

    def post(self, request, reference):
        try:
            tx = Transaction.objects.get(reference=reference)
        except Transaction.DoesNotExist:
            return Response({'error': 'Transaction not found.'}, status=status.HTTP_404_NOT_FOUND)

        if tx.status == 'success':
            return Response({'error': 'Cannot retry a successful transaction.'}, status=status.HTTP_400_BAD_REQUEST)
        if tx.status == 'refunded':
            return Response({'error': 'Cannot retry a refunded transaction.'}, status=status.HTTP_400_BAD_REQUEST)
        if tx.retry_count >= 3:
            return Response({'error': 'Maximum retry limit (3) reached.'}, status=status.HTTP_400_BAD_REQUEST)

        # ── Place your actual payment provider retry logic here ──
        # e.g.: result = payment_gateway.retry(tx.external_ref)
        # For now we mark it as pending and increment retry count.
        tx.retry_count += 1
        tx.status = 'pending'
        tx.save()

        return Response({
            'message': f'Transaction #{reference} queued for retry ({tx.retry_count}/3).',
            'reference': reference,
            'retry_count': tx.retry_count,
            'status': tx.status,
        })


class TransactionRefundView(APIView):
    """
    POST /api/admin/transactions/<reference>/refund/
    Refund a failed or pending transaction back to user wallet.
    Body (optional): { "reason": "..." }
    """
    permission_classes = [IsAdminUser]

    def post(self, request, reference):
        try:
            tx = Transaction.objects.select_related('user').get(reference=reference)
        except Transaction.DoesNotExist:
            return Response({'error': 'Transaction not found.'}, status=status.HTTP_404_NOT_FOUND)

        if tx.status == 'refunded':
            return Response({'error': 'Transaction already refunded.'}, status=status.HTTP_400_BAD_REQUEST)
        if tx.status == 'success':
            return Response({'error': 'Cannot refund a successful transaction without manual review.'}, status=status.HTTP_400_BAD_REQUEST)
        if hasattr(tx, 'refund'):
            return Response({'error': 'A refund record already exists.'}, status=status.HTTP_400_BAD_REQUEST)

        reason = request.data.get('reason', '')

        # ── Place your wallet credit logic here ──
        # e.g.: tx.user.wallet.credit(tx.amount)

        Refund.objects.create(
            transaction=tx,
            processed_by=request.user,
            reason=reason,
        )
        tx.status = 'refunded'
        tx.save()

        return Response({
            'message': f'₦{tx.amount} refunded to {tx.user.username} for transaction #{reference}.',
            'reference': reference,
            'amount': str(tx.amount),
            'refunded_by': request.user.username,
            'status': 'refunded',
        })


class TransactionStatsView(APIView):
    """
    GET /api/admin/transactions/stats/
    Returns summary stats for the dashboard.
    Query params:
      - days: number of days to look back (default 30)
    """
    permission_classes = [IsAdminUser]

    def get(self, request):
        days = int(request.query_params.get('days', 30))
        since = timezone.now() - timedelta(days=days)
        qs = Transaction.objects.filter(created_at__gte=since)

        total_revenue = qs.filter(status='success').aggregate(
            total=Sum('amount')
        )['total'] or 0

        by_status = qs.values('status').annotate(count=Count('id'), total=Sum('amount'))
        by_service = qs.filter(status='success').values('service').annotate(
            count=Count('id'), total=Sum('amount')
        )

        today = timezone.now().date()
        today_qs = Transaction.objects.filter(created_at__date=today)

        return Response({
            'period_days': days,
            'total_revenue': total_revenue,
            'total_transactions': qs.count(),
            'today_transactions': today_qs.count(),
            'today_failed': today_qs.filter(status='failed').count(),
            'by_status': list(by_status),
            'by_service': list(by_service),
        })
