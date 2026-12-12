"""Transform validated payroll records into balanced double-entry journal lines."""
from decimal import Decimal

from .models import LedgerEntry, PayrollRecord

SALARY_EXPENSE = "6000-SALARIES"
BENEFITS_EXPENSE = "6100-BENEFITS"
NET_PAY_PAYABLE = "2100-NET-PAY-PAYABLE"
DEDUCTIONS_PAYABLE = "2200-DEDUCTIONS-PAYABLE"
BENEFITS_PAYABLE = "2300-BENEFITS-PAYABLE"


def to_ledger_entries(record: PayrollRecord) -> list[LedgerEntry]:
    ref = f"{record.employee_id}-{record.pay_period_end.isoformat()}"

    def line(account: str, debit: Decimal = Decimal("0"), credit: Decimal = Decimal("0")) -> LedgerEntry:
        return LedgerEntry(
            reference=ref,
            account=account,
            cost_center=record.cost_center,
            posting_date=record.pay_period_end,
            debit=debit,
            credit=credit,
            currency=record.currency,
        )

    entries = [
        line(SALARY_EXPENSE, debit=record.gross_pay),
        line(NET_PAY_PAYABLE, credit=record.net_pay),
    ]
    if record.deductions:
        entries.append(line(DEDUCTIONS_PAYABLE, credit=record.deductions))
    if record.benefits_employer:
        entries.append(line(BENEFITS_EXPENSE, debit=record.benefits_employer))
        entries.append(line(BENEFITS_PAYABLE, credit=record.benefits_employer))

    assert_balanced(entries)
    return entries


def assert_balanced(entries: list[LedgerEntry]) -> None:
    debits = sum((e.debit for e in entries), Decimal("0"))
    credits = sum((e.credit for e in entries), Decimal("0"))
    if debits != credits:
        raise ValueError(f"unbalanced journal: debits={debits} credits={credits}")
