# Deploy EL-SADEEK on Vercel

## Before importing the project

1. Push the contents of this `elsadeek` directory to a GitHub repository.
2. Create a managed PostgreSQL database and copy its connection URL. SQLite is only a local-development fallback; Vercel's filesystem is ephemeral.
3. In Vercel, create a project from that repository. Set **Root Directory** to the repository root (the folder containing `manage.py`). Ensure the Framework Preset is **Django** (Vercel should detect it automatically).
4. Add these **Production** environment variables in Project Settings → Environment Variables:
   - `SECRET_KEY`: a unique, random Django secret (never commit it).
- `WALLET_ENABLED`: keep `false` until migration `0004_wallet_walletentry` is applied and provider credentials are configured; then set `true` to expose wallet actions.
   - `DATABASE_URL`: the PostgreSQL connection string from your database provider.
   - `DEBUG`: `False`.
   - `ALLOWED_HOSTS`: `.vercel.app` plus any custom domain, comma-separated (for example `.vercel.app,example.com,www.example.com`).
5. Deploy. Vercel's Django integration detects `manage.py`, routes requests to Django, and collects static files from the configured `STATIC_ROOT`.

## Payment and service provider configuration

Add provider secrets in Vercel Project Settings â†’ Environment Variables; do not commit them or paste them into chat. Set them for Production and Preview as appropriate.

- `PAYSTACK_SECRET_KEY`: Paystack secret key. Start with a test key.
- `PAYSTACK_LIVE_ENABLED`: keep `false` until verified end-to-end in test mode; enabling live mode alone does not make unimplemented services safe to sell.
- `VTPASS_API_KEY` and `VTPASS_PUBLIC_KEY`: VTpass API credentials from the VTpass developer account.
- `VTPASS_BASE_URL`: use `https://sandbox.vtpass.com/api` for testing; use `https://vtpass.com/api` only after VTpass grants live API access.
- `VTPASS_ELECTRICITY_SERVICE_IDS`: optional comma-separated allow-list of the electricity Disco service IDs enabled for this project.

Wallet deposits are credited only after the server verifies the Paystack transaction. VTpass purchases require valid service IDs, recipient/biller identifiers, and variation codes for plan-based services. A timeout leaves a transaction pending for staff reconciliation; a definite provider failure refunds the wallet reservation. Withdrawals are requests for staff review: staff must complete the external bank transfer before marking a request paid. Run the wallet migration against the persistent production PostgreSQL database before enabling wallet operations.

## Database initialization

After setting Vercel environment variables, install the project requirements locally, pull the Vercel environment for the target stage, then run migrations against the production database:

```sh
vercel env pull .env.production.local --environment=production
```

Load those variables in your shell (do not commit the file), then run:

```sh
python manage.py migrate
python manage.py createsuperuser
```

Alternatively, use your database provider's secure connection tooling to run the same Django commands. Do not expose the database URL in logs or share it.

## Local setup / preview

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

For a Vercel preview deployment, configure the same variables under the Preview environment, using a separate non-production database if possible. Set custom domains in Vercel and include those hostnames in `ALLOWED_HOSTS`.

## Notes

- Uploaded media is not persistent on Vercel. Use object storage for user-uploaded files.
- Vercel serverless functions are not an always-on Django server; background jobs and long-lived processes need a separate worker/service.
- Keep `.env` files and database credentials out of Git.

## Paystack checkout setup

The signed-in profile page can collect a one-off NGN payment through Paystack Checkout. Payment success is recorded only after a server-to-server verification confirms the reference, NGN currency, and exact amount. The webhook signature is checked before processing, and webhook events are safe to retry.

1. In Vercel → Project → Settings → Environment Variables, add `PAYSTACK_SECRET_KEY` with your Paystack **test secret key** (`sk_test_...`) for Preview and Production while you test.
2. Keep `PAYSTACK_LIVE_ENABLED=false`. Live secret keys are rejected unless this is deliberately set to `true`.
3. In the Paystack dashboard, configure the webhook URL as `https://elsadeek.vercel.app/payments/webhook/` (replace the hostname if your production domain differs).
4. Deploy and run a small Paystack test transaction. Check that it appears as **success** in Django Admin → Transactions only after Paystack verification.
5. Store real keys only in Vercel Environment Variables—never in GitHub or chat.

This first integration records a payment to the merchant; it does not credit an in-app wallet, issue a refund, or automatically purchase airtime, data, TV, or electricity. Those require a wallet ledger and a separate fulfilment provider such as VTpass. Paystack alone collects the customer's payment; it does not fulfil those services.
