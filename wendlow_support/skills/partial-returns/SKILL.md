---
name: partial-returns
description: How to handle a customer returning items. Use when a customer changed their mind about an order, or about part of one, or wants to send back some of the items for any other reason.
---

# Partial returns at Wendlow Home

1. Look up the order with `lookup_order` and find the item's `sku`. Check the
   return window in the refund policy.
2. If the customer has not said, ask which item, how many, and whether the
   items arrived damaged. Damaged items need a photo, as for any damage claim.
3. Quote the refund with `quote_partial_return` and tell the customer the
   breakdown: the price they paid per item, the restocking fee (only for a
   change of mind) and the refund.
4. Only when the customer confirms, call `refund_partial_return` with the same
   item, the same quantity and the same answer about damage. Never pass an
   amount, and never work one out yourself.
5. Give the customer the refund ID and say refunds take up to 7 business days.

If we sent the wrong item or left one out, steps 2 to 4 are different. There is
no photo and no fee, so ignore the fee and the refund in the quote. Asking for
the money back is the customer's confirmation: refund the quote's `goods`
figure with `issue_refund`, with the reason "wrong item" or "missing item".

If the customer returns items at different times, each return is quoted and
refunded on its own.
