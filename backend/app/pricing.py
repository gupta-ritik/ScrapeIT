from .schemas import DiscountInput, DiscountResult


def effective_price(terms: DiscountInput) -> DiscountResult:
    coupon = (
        min(terms.item_minor, terms.coupon_minor)
        if terms.item_minor >= terms.coupon_minimum_minor else 0
    )
    payable = cashback = effective = None
    if terms.shipping_minor is not None and terms.tax_minor is not None:
        payable = terms.item_minor - coupon + terms.shipping_minor + terms.tax_minor
        cashback = (
            min(payable, terms.card_cashback_minor)
            if terms.card_eligible and payable >= terms.card_minimum_minor else 0
        )
        effective = payable - cashback
    return DiscountResult(
        currency=terms.currency, applied_coupon_minor=coupon,
        cashback_minor=cashback, payable_minor=payable, effective_minor=effective,
    )
