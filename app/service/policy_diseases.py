
from decimal import Decimal

from app.models.policy import Policy


def calculate_policy_premium(policy: Policy) -> Decimal:  #calculates the additional 2% loading per disease.
    """
    Calculate the final policy premium using:
    Base premium + Child premium + Disease premium.
    """

    base_premium = Decimal(policy.base_premium)
    child_premium = Decimal(policy.application.child_premium or 0)
    disease_premium = Decimal(policy.disease_premium or 0)

    final_premium = base_premium + child_premium + disease_premium

    return final_premium.quantize(Decimal("0.01"))


def calculate_disease_premium(base_premium: Decimal,disease_count: int,) -> Decimal:  # combines base, child, and disease premiums.
    """
    Calculate disease loading at 2% of the original base premium
    for each disease.
    """

    loading_percentage = Decimal("2.00") / Decimal("100")

    disease_premium = ( base_premium * loading_percentage * disease_count )

    return disease_premium.quantize(Decimal("0.01"))
