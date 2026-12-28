# Test plan: Stripe test mode (not run)

**Status: plan only.** Run it only after the owner approves and provides a Stripe **test-mode** account. Test mode
moves no money. Live keys (`sk_live_…`) are refused by `billing.stripe_test_key()`: checkout answers 503 and no
payment is created (`test_live_stripe_keys_are_refused`).

## What it proves
The Stripe adapter (`backend/siteveriq/billing_api.py`: `stripe_checkout`, `stripe_to_internal`, the `stripe`
webhook) behaves like the internal sandbox against Stripe's real servers. That covers:
- signature checks with Stripe's own signing
- event mapping: `checkout.session.completed` → succeeded, `checkout.session.expired` → failed,
  `charge.refunded` → refunded
- idempotency on Stripe's retries
- refund amounts

## Prerequisites (owner)
1. Create a Stripe account and stay in **test mode**.
2. Put `STRIPE_SECRET_KEY=sk_test_…` and `STRIPE_WEBHOOK_SECRET=whsec_…` in the environment of a **private**
   deployment, or in a local `.env` that is never committed. Never put them in the repository, the chat or the
   preview container: its start script removes them on purpose.
3. Use the Stripe CLI (`stripe listen --forward-to http://127.0.0.1:8000/api/billing/webhook/stripe`) or a test
   webhook endpoint that points at that private deployment.

## Steps and expected results
| # | Step | Expected |
|---|---|---|
| 1 | Billing page with the test key set | The provider shows "Stripe test mode" and the notice says only Stripe test cards work; there is no live-mode wording |
| 2 | Buy the smallest pack; pay with card `4242 4242 4242 4242` | Redirect to Stripe Checkout (test). After `checkout.session.completed` the payment is **paid** and credits are granted exactly once |
| 3 | `stripe events resend <id>` for the same event | No second grant (event id applied once) |
| 4 | Pay with declined card `4000 0000 0000 0002` | Checkout shows the decline and nothing is marked paid. The payment stays open until Stripe sends `checkout.session.expired` (to test it now, run `stripe checkout sessions expire <id>`), then becomes **failed**. No credits are granted |
| 5 | Refund the step 2 charge in the Stripe dashboard before using credits | `charge.refunded` arrives and the payment becomes **refunded**; credits are removed |
| 6 | Buy again, use one run, refund | The refund covers only the unused part (matches `test_refund_after_some_credits_were_used_covers_only_the_unused_part`) |
| 7 | Send a webhook with a wrong signature (`curl` with a bad `stripe-signature`) | 400; no state change |
| 8 | Replace the key with an `sk_live_…`-shaped dummy | Checkout answers 503; the billing page still loads |

Record each event id, the payment status before and after, and the credit balance. Delete the test data in Stripe
afterwards.

## Not covered even after this
Taxes, invoices, receipts, disputes and payouts. These are not implemented.
