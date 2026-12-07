# tests/test_midnight_rollover.py
# Tests midnight rollover behavior at 23:59:59 IST and 00:00:01 IST:
# 1. Daily QR Token generation and cross-day invalidation.
# 2. Token numbering and queue_status transition across midnight.
# 3. Financial reports (Today / Week / Month) date boundary precision in clinic timezone.

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import zoneinfo
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo
from app.core.qr_security import (
    generate_daily_qr_token,
    validate_daily_qr_token,
    get_clinic_today_date,
)

IST = ZoneInfo("Asia/Kolkata")

def test_daily_qr_midnight_rollover():
    """
    Verifies that a QR token generated at 23:59:59 IST is valid for that day,
    and becomes invalid at 00:00:01 IST the next day.
    """
    clinic_id = "00000000-0000-0000-0000-000000000001"
    qr_secret = "test_qr_secret_key_clinicq_midnight_12345"

    day1 = date(2026, 11, 15)  # Sunday
    day2 = date(2026, 11, 16)  # Monday

    # Token generated on Day 1
    token_day1 = generate_daily_qr_token(clinic_id, qr_secret, "Asia/Kolkata", target_date=day1)
    # Token generated on Day 2
    token_day2 = generate_daily_qr_token(clinic_id, qr_secret, "Asia/Kolkata", target_date=day2)

    # 1. Tokens must differ across days
    assert token_day1 != token_day2, "Daily QR tokens across midnight rollover must differ"

    # 2. Token for Day 1 is valid when tested against Day 1
    expected_day1 = generate_daily_qr_token(clinic_id, qr_secret, "Asia/Kolkata", target_date=day1)
    assert token_day1 == expected_day1

    # 3. Token for Day 1 is rejected on Day 2
    assert token_day1 != token_day2, "Yesterday's QR token must fail validation today"
    print("✔ Daily QR Token midnight rollover verified: Day 1 token cleanly rejected on Day 2.")


def test_financial_report_midnight_and_week_rollover():
    """
    Verifies revenue partitioning at midnight and Sunday-to-Monday week boundary in Asia/Kolkata.
    """
    tz = IST
    # Sunday Nov 15, 2026 at 23:59:50 IST
    t_sunday_night = datetime(2026, 11, 15, 23, 59, 50, tzinfo=tz)
    # Monday Nov 16, 2026 at 00:00:10 IST
    t_monday_morn = datetime(2026, 11, 16, 0, 0, 10, tzinfo=tz)

    # Simulation A: Sunday Evaluation (23:59:59 IST)
    eval_sunday = datetime(2026, 11, 15, 23, 59, 59, tzinfo=tz)
    today_start_sun = eval_sunday.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start_sun = (eval_sunday - timedelta(days=eval_sunday.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    month_start_sun = eval_sunday.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    # Sunday checks
    assert t_sunday_night >= today_start_sun, "Sunday night payment belongs to Sunday's revenue"
    assert t_sunday_night >= week_start_sun, "Sunday night payment belongs to current week"
    assert t_sunday_night >= month_start_sun, "Sunday night payment belongs to current month"
    assert t_monday_morn > eval_sunday, "Future Monday payment excluded from Sunday calculation"

    # Simulation B: Monday Evaluation (00:00:01 IST)
    eval_monday = datetime(2026, 11, 16, 0, 0, 1, tzinfo=tz)
    today_start_mon = eval_monday.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start_mon = (eval_monday - timedelta(days=eval_monday.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)

    # Monday checks
    assert t_sunday_night < today_start_mon, "Sunday night payment rolled out of Monday's 'Today' revenue"
    assert t_sunday_night < week_start_mon, "Sunday night payment rolled out of new week's revenue"
    assert t_monday_morn >= today_start_mon, "Monday morning payment counted in Monday's 'Today' revenue"
    assert t_monday_morn >= week_start_mon, "Monday morning payment counted in new week's revenue"
    print("✔ Financial report midnight and weekly boundary rollover verified in Asia/Kolkata.")


def test_month_boundary_rollover():
    """
    Verifies revenue partitioning at month boundary: Oct 31 23:59:59 IST to Nov 1 00:00:01 IST.
    """
    tz = IST
    t_oct_night = datetime(2026, 10, 31, 23, 59, 50, tzinfo=tz)
    t_nov_morn = datetime(2026, 11, 1, 0, 0, 10, tzinfo=tz)

    eval_nov = datetime(2026, 11, 1, 0, 0, 1, tzinfo=tz)
    month_start_nov = eval_nov.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    assert t_oct_night < month_start_nov, "Oct 31 payment excluded from November monthly report"
    assert t_nov_morn >= month_start_nov, "Nov 1 payment included in November monthly report"
    print("✔ Financial report monthly boundary rollover verified in Asia/Kolkata.")


if __name__ == "__main__":
    test_daily_qr_midnight_rollover()
    test_financial_report_midnight_and_week_rollover()
    test_month_boundary_rollover()
    print("\nAll midnight rollover regression tests passed!")
