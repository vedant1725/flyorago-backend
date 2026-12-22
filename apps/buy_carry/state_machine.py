from rest_framework.exceptions import ValidationError

ALLOWED_TRANSITIONS = {
    'AWAITING_PAYMENT': {'ESCROW_LOCKED', 'CANCELLED'},
    'ESCROW_LOCKED': {'PURCHASED', 'DISPUTED', 'CANCELLED', 'REFUNDED'},
    'PURCHASED': {'IN_TRANSIT', 'DISPUTED'},
    'IN_TRANSIT': {'COMPLETED', 'DISPUTED'},
    'DISPUTED': {'REFUNDED', 'COMPLETED'},
    'COMPLETED': set(),
    'REFUNDED': set(),
    'CANCELLED': set(),
}


def validate_transition(current_status: str, target_status: str) -> None:
    allowed = ALLOWED_TRANSITIONS.get(current_status, set())
    if target_status not in allowed:
        raise ValidationError(
            f"Invalid order transition from '{current_status}' to '{target_status}'."
        )
