"""A tiny system under test. It contains two deliberate off-by-one defects for the pipeline to find."""


def refund_decision(amount: int) -> str:
    if amount < 1 or amount > 5000:
        return "rejected"
    return "auto_approved" if amount <= 500 else "manual_review"


def provision_bandwidth(mbps: int) -> str:
    return "accepted" if 10 <= mbps < 1000 else "rejected"  # deliberate defect: 1000 must be accepted


def login_status(failed_attempts: int) -> str:
    return "locked" if failed_attempts > 5 else "active"  # deliberate defect: 5 must lock
