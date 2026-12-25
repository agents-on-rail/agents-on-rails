---
name: partial-returns
description: How to handle a customer returning some, but not all, of the items on an order. Use when a customer wants to send back part of an order.
---

# Partial returns at Wendlow Home

1. Look up the order with `lookup_order` and find the item's `sku`.
2. Ask, if the customer has not said: which item, how many, and whether
   they arrived damaged. Damaged items need a photo, as for any damage claim.
3. Quote the refund with `quote_partial_return` and tell the customer the
   breakdown: the price they paid per item, the restocking fee (5% for a
   change of mind, none for damage) and the refund.
4. Only when the customer confirms, call `refund_partial_return` with the
   same item, quantity and damage answer. Never pass an amount; never work
   one out yourself.
5. Give the customer the refund ID and say refunds take up to 7 business days.

If the customer returns items at different times, each return is quoted and
refunded on its own.
