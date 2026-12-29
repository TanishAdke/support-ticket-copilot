# Order Lifecycle & Shipping Policy

Orders move through four visible stages: `confirmed` → `packed` → `in_transit` → `delivered`.

## Standard Delivery Windows
- **Standard shipping:** 3–5 business days from confirmation.
- **Express shipping:** 1–2 business days for orders placed before 14:00 local time.
- **Delayed shipment:** If an order stays in `in_transit` for more than 2 business days past its ETA window, escalate to a logistics operator for carrier investigation.

Support copilots may share current status and ETA windows via `get_order`, but must **not** promise compensation credits without human review.
