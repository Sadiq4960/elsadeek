from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAdminUser
from django.db.models import Sum, Count, Q
from django.utils import timezone
from datetime import timedelta
import re
from urllib.parse import urlparse, urlencode
from .models import Transaction, Refund, PaymentAccount
from .serializers import TransactionSerializer, TransactionListSerializer
from .models import Wallet, WalletEntry
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.db import transaction as db_transaction
from django.db.models import F
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
import json, os, secrets, urllib.request, urllib.error, hmac, hashlib


def _paystack(path, payload=None):
    key = os.getenv('PAYSTACK_SECRET_KEY', '')
    if not key or key.startswith('sk_test_replace'):
        raise ValueError('Paystack is not configured.')
    if key.startswith('sk_live_') and os.getenv('PAYSTACK_LIVE_ENABLED', 'false').lower() != 'true':
        raise ValueError('Live Paystack payments are disabled until explicitly enabled.')
    req = urllib.request.Request('https://api.paystack.co/' + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}, method='POST' if payload is not None else 'GET')
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.loads(response.read().decode())


def _vtpass(path, payload=None):
    key, public = os.getenv('VTPASS_API_KEY', ''), os.getenv('VTPASS_PUBLIC_KEY', '')
    base = os.getenv('VTPASS_BASE_URL', 'https://sandbox.vtpass.com/api').rstrip('/')
    if not key or not public or key.startswith('replace_') or public.startswith('replace_'):
        raise ValueError('VTpass API credentials are not configured.')
    if base not in ('https://sandbox.vtpass.com/api', 'https://vtpass.com/api'):
        raise ValueError('VTPASS_BASE_URL must be the official VTpass sandbox or live API URL.')
    req = urllib.request.Request(base + '/' + path.lstrip('/'),
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={'api-key': key, 'public-key': public, 'Content-Type': 'application/json'},
        method='POST' if payload is not None else 'GET')
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode())


class WalletView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        if not settings.WALLET_ENABLED: return Response({'detail':'Wallet is not enabled.'},status=503)
        wallet, _ = Wallet.objects.get_or_create(user=request.user)
        entries = wallet.entries.all()[:50]
        return Response({'balance': str(wallet.balance), 'entries': [{'reference': e.reference, 'kind': e.kind, 'status': e.status, 'amount': str(e.amount), 'description': e.description, 'created_at': e.created_at} for e in entries]})


class WalletDepositView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        if not settings.WALLET_ENABLED: return Response({'detail':'Wallet is not enabled.'},status=503)
        try: amount = Decimal(str(request.data.get('amount', '')))
        except InvalidOperation: return Response({'detail':'Enter a valid amount.'}, status=400)
        if not amount.is_finite() or amount != amount.quantize(Decimal('0.01')) or amount < Decimal('100') or amount > Decimal('1000000'):
            return Response({'detail':'Deposit must be between NGN 100 and NGN 1,000,000.'}, status=400)
        wallet, _ = Wallet.objects.get_or_create(user=request.user)
        entry = WalletEntry.objects.create(wallet=wallet, kind='deposit', amount=amount, description='Paystack wallet deposit')
        try:
            result = _paystack('transaction/initialize', {'email': request.user.email, 'amount': int(amount * 100), 'reference': str(entry.reference), 'callback_url': request.build_absolute_uri('/api/admin/wallet/deposit/verify/')})
        except (ValueError, urllib.error.URLError, TimeoutError, OSError) as exc:
            entry.status='failed'; entry.save(update_fields=['status'])
            return Response({'detail':str(exc)}, status=503)
        if not result.get('status') or not result.get('data',{}).get('authorization_url'):
            entry.status='failed'; entry.save(update_fields=['status'])
            return Response({'detail':'Payment provider could not initialize deposit.'}, status=502)
        return Response({'reference':entry.reference,'authorization_url':result['data']['authorization_url']}, status=201)


class WalletDepositVerifyView(APIView):
    permission_classes = [AllowAny]
    def get(self, request):
        if not settings.WALLET_ENABLED: return Response({'detail':'Wallet is not enabled.'},status=503)
        reference = request.query_params.get('reference','')
        try: entry = WalletEntry.objects.select_related('wallet__user').get(reference=reference,kind='deposit')
        except WalletEntry.DoesNotExist: return Response({'detail':'Deposit not found.'},status=404)
        if entry.status == 'success': return Response({'detail':'Deposit already credited.','balance':str(entry.wallet.balance)})
        try: result = _paystack('transaction/verify/'+reference)
        except (ValueError, urllib.error.URLError, TimeoutError, OSError): return Response({'detail':'Unable to verify payment now.'},status=503)
        data=result.get('data',{})
        if not result.get('status') or data.get('status')!='success' or data.get('reference')!=reference or int(data.get('amount',0)) != int(entry.amount*100) or data.get('currency')!='NGN':
            return Response({'detail':'Payment is not verified as successful.'},status=400)
        with db_transaction.atomic():
            entry=WalletEntry.objects.select_for_update().select_related('wallet').get(pk=entry.pk)
            wallet=Wallet.objects.select_for_update().get(pk=entry.wallet_id)
            if entry.status!='success':
                wallet.balance=F('balance')+entry.amount; wallet.save(update_fields=['balance','updated_at']); wallet.refresh_from_db()
                entry.status='success'; entry.save(update_fields=['status'])
        return Response({'detail':'Deposit verified and credited.','balance':str(wallet.balance)})


class WalletPurchaseView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        if not settings.WALLET_ENABLED: return Response({'detail':'Wallet is not enabled.'},status=503)
        if not os.getenv('VTPASS_API_KEY') or not os.getenv('VTPASS_PUBLIC_KEY'):
            return Response({'detail':'VTpass is not configured; no wallet funds were taken.'},status=503)
        try: amount=Decimal(str(request.data.get('amount','')))
        except InvalidOperation: return Response({'detail':'Enter a valid amount.'},status=400)
        service=request.data.get('service',''); network=request.data.get('network','none')
        network_ids={'mtn':'mtn','airtel':'airtel','glo':'glo','9mobile':'9mobile'}
        service_id = ''
        if service in ('airtime','data') and network in network_ids:
            service_id=network_ids[network] + ('-data' if service=='data' else '')
        elif service in ('dstv','gotv'):
            service_id=service
        elif service=='phcn':
            service_id=str(request.data.get('service_id','')).strip()
            allowed=set(filter(None,os.getenv('VTPASS_ELECTRICITY_SERVICE_IDS','').split(',')))
            if not allowed or service_id not in allowed:
                return Response({'detail':'Electricity service IDs must be configured and enabled by the site administrator.'},status=400)
        variation=str(request.data.get('variation_code','')).strip()
        biller=str(request.data.get('billers_code') or request.data.get('phone_number') or '').strip()
        phone=str(request.data.get('phone_number','')).strip()
        if not amount.is_finite() or amount != amount.quantize(Decimal('0.01')) or amount<=0 or service_id=='' or service not in dict(Transaction.SERVICE_CHOICES) or not biller or not phone or len(biller)>40 or len(phone)>15:
            return Response({'detail':'Choose a supported service and enter its recipient/biller number and a valid amount.'},status=400)
        if service in ('data','dstv','gotv','phcn') and not variation:
            return Response({'detail':'A valid VTpass variation code is required for this service.'},status=400)
        # Verify the selected variation and its price server-side before reserving funds.
        if variation:
            try:
                catalogue=_vtpass('service-variations?'+urlencode({'serviceID':service_id}))
            except (ValueError, urllib.error.URLError, TimeoutError, OSError):
                return Response({'detail':'Could not validate the selected VTpass plan.'},status=503)
            variants=catalogue.get('content',{}).get('variations',[])
            selected=next((v for v in variants if v.get('variation_code')==variation),None)
            if not catalogue.get('response_description','').startswith('000') or not selected:
                return Response({'detail':'The selected service plan is unavailable.'},status=400)
            if selected.get('fixedPrice')=='Yes' and Decimal(str(selected.get('variation_amount','0'))) != amount:
                return Response({'detail':'Amount does not match the selected plan price.'},status=400)
        request_id=timezone.localtime().strftime('%Y%m%d%H%M')+secrets.token_hex(8)
        with db_transaction.atomic():
            wallet,_=Wallet.objects.get_or_create(user=request.user)
            wallet=Wallet.objects.select_for_update().get(pk=wallet.pk)
            if wallet.balance<amount: return Response({'detail':'Insufficient wallet balance.'},status=400)
            wallet.balance=F('balance')-amount; wallet.save(update_fields=['balance','updated_at'])
            tx=Transaction.objects.create(user=request.user,service=service,network=network,amount=amount,status='pending',phone_number=phone[:15],external_ref=request_id,description='VTpass '+service_id)
            entry=WalletEntry.objects.create(wallet=wallet,kind='purchase',status='pending',amount=amount,description='Reserved for '+tx.reference)
        payload={'request_id':request_id,'serviceID':service_id,'billersCode':biller,'amount':float(amount),'phone':phone,'email':request.user.email}
        if variation: payload['variation_code']=variation
        try:
            result=_vtpass('pay',payload)
        except (ValueError, urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            # Provider outcome may be unknown after a timeout. Keep the reservation and pending status for reconciliation.
            return Response({'reference':tx.reference,'status':'pending','detail':'Provider outcome is not yet known; funds remain reserved pending reconciliation.'},status=202)
        code=str(result.get('code',''))
        if code=='000':
            tx.status='success'; entry.status='success'
        elif code in ('099','001'):
            tx.status='pending'; entry.status='pending'
        else:
            with db_transaction.atomic():
                wallet=Wallet.objects.select_for_update().get(pk=entry.wallet_id)
                wallet.balance=F('balance')+amount; wallet.save(update_fields=['balance','updated_at'])
                tx.status='failed'; entry.status='failed'
        tx.save(update_fields=['status','updated_at']); entry.save(update_fields=['status'])
        return Response({'reference':tx.reference,'status':tx.status,'detail':result.get('response_description','VTpass response received.')},status=201 if tx.status=='success' else 202 if tx.status=='pending' else 502)


class WalletWithdrawalView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        if not settings.WALLET_ENABLED: return Response({'detail':'Wallet is not enabled.'},status=503)
        try: amount=Decimal(str(request.data.get('amount','')))
        except InvalidOperation: return Response({'detail':'Enter a valid amount.'},status=400)
        destination=str(request.data.get('destination','')).strip()
        if not amount.is_finite() or amount != amount.quantize(Decimal('0.01')) or amount<Decimal('100') or not destination or len(destination)>120:
            return Response({'detail':'Withdrawal minimum is NGN 100; provide a destination under 120 characters.'},status=400)
        with db_transaction.atomic():
            wallet,_=Wallet.objects.get_or_create(user=request.user)
            wallet=Wallet.objects.select_for_update().get(pk=wallet.pk)
            if wallet.balance<amount: return Response({'detail':'Insufficient wallet balance.'},status=400)
            wallet.balance=F('balance')-amount; wallet.save(update_fields=['balance','updated_at'])
            entry=WalletEntry.objects.create(wallet=wallet,kind='withdrawal',status='pending',amount=amount,description='Pending withdrawal to '+destination)
        return Response({'reference':entry.reference,'status':'pending','detail':'Withdrawal request submitted for admin review.'},status=201)


class WalletWithdrawalReviewView(APIView):
    permission_classes = [IsAdminUser]
    def get(self, request):
        if not settings.WALLET_ENABLED: return Response({'detail':'Wallet is not enabled.'},status=503)
        rows=WalletEntry.objects.filter(kind='withdrawal',status='pending').select_related('wallet__user')[:100]
        return Response([{'reference':e.reference,'username':e.wallet.user.username,'email':e.wallet.user.email,'amount':str(e.amount),'destination':e.description.removeprefix('Pending withdrawal to '),'created_at':e.created_at} for e in rows])
    def post(self, request, reference):
        if not settings.WALLET_ENABLED: return Response({'detail':'Wallet is not enabled.'},status=503)
        action=request.data.get('action')
        if action not in ('paid','reject'): return Response({'detail':'action must be paid or reject.'},status=400)
        try:
            with db_transaction.atomic():
                entry=WalletEntry.objects.select_for_update().select_related('wallet').get(reference=reference,kind='withdrawal')
                wallet=Wallet.objects.select_for_update().get(pk=entry.wallet_id)
                if entry.status!='pending': return Response({'detail':'Withdrawal was already processed.'},status=409)
                if action=='reject':
                    wallet.balance=F('balance')+entry.amount; wallet.save(update_fields=['balance','updated_at']); entry.status='failed'
                    entry.description+=' | Rejected and refunded by '+request.user.username
                else:
                    # Staff confirms the external bank transfer has already been completed.
                    entry.status='success'; entry.description+=' | Marked paid by '+request.user.username
                entry.save(update_fields=['status','description'])
        except WalletEntry.DoesNotExist: return Response({'detail':'Withdrawal request not found.'},status=404)
        return Response({'reference':entry.reference,'status':entry.status,'detail':'Withdrawal processed.'})


class WalletPurchaseRequeryView(APIView):
    permission_classes = [IsAdminUser]
    def post(self, request, reference):
        if not settings.WALLET_ENABLED: return Response({'detail':'Wallet is not enabled.'},status=503)
        try: tx=Transaction.objects.get(reference=reference,external_ref__gt='',status='pending')
        except Transaction.DoesNotExist: return Response({'detail':'Pending provider transaction not found.'},status=404)
        try: result=_vtpass('requery',{'request_id':tx.external_ref})
        except (ValueError,urllib.error.URLError,TimeoutError,OSError,json.JSONDecodeError): return Response({'detail':'Unable to query VTpass at this time.'},status=503)
        code=str(result.get('code',''))
        with db_transaction.atomic():
            tx=Transaction.objects.select_for_update().get(pk=tx.pk)
            entry=WalletEntry.objects.select_for_update().get(wallet__user=tx.user,kind='purchase',description='Reserved for '+tx.reference)
            if code=='000': tx.status='success'; entry.status='success'
            elif code in ('099','001'): return Response({'reference':reference,'status':'pending','detail':'VTpass transaction remains pending.'},status=202)
            else:
                wallet=Wallet.objects.select_for_update().get(pk=entry.wallet_id)
                wallet.balance=F('balance')+entry.amount; wallet.save(update_fields=['balance','updated_at'])
                tx.status='failed'; entry.status='failed'
            tx.save(update_fields=['status','updated_at']); entry.save(update_fields=['status'])
        return Response({'reference':reference,'status':tx.status,'detail':result.get('response_description','VTpass status reconciled.')})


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
