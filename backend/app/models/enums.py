from enum import Enum


class BusinessRole(str, Enum):
    OWNER = "owner"
    ADMIN = "admin"
    ACCOUNTANT = "accountant"
    MEMBER = "member"
    VIEWER = "viewer"


class InvoiceStatus(str, Enum):
    DRAFT = "draft"
    SENT = "sent"
    PARTIALLY_PAID = "partially_paid"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class PaymentDirection(str, Enum):
    INCOMING = "incoming"
    OUTGOING = "outgoing"


class PaymentMethod(str, Enum):
    UPI = "upi"
    BANK_TRANSFER = "bank_transfer"
    NEFT = "neft"
    RTGS = "rtgs"
    IMPS = "imps"
    CARD = "card"
    CASH = "cash"
    CHEQUE = "cheque"
    OTHER = "other"


class ExpenseStatus(str, Enum):
    DRAFT = "draft"
    RECORDED = "recorded"
    APPROVED = "approved"
    PAID = "paid"
    CANCELLED = "cancelled"


class TransactionType(str, Enum):
    CREDIT = "credit"
    DEBIT = "debit"


class AccountType(str, Enum):
    ASSET = "asset"
    LIABILITY = "liability"
    EQUITY = "equity"
    REVENUE = "revenue"
    EXPENSE = "expense"


class JournalEntryStatus(str, Enum):
    DRAFT = "draft"
    POSTED = "posted"
    VOIDED = "voided"


class GSTRecordType(str, Enum):
    OUTWARD_SUPPLY = "outward_supply"
    INWARD_SUPPLY = "inward_supply"
    ADJUSTMENT = "adjustment"


class NotificationType(str, Enum):
    INFO = "info"
    WARNING = "warning"
    SUCCESS = "success"
    ALERT = "alert"


class SubscriptionStatus(str, Enum):
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class DocumentEntityType(str, Enum):
    INVOICE = "invoice"
    EXPENSE = "expense"
    PAYMENT = "payment"
    GST_RECORD = "gst_record"
    CUSTOMER = "customer"
    VENDOR = "vendor"
    BUSINESS = "business"
    OTHER = "other"
