"""Internal immutable invoice and full credit-note records; no public/storage integration.

Numbers and identity come from a trusted reviewed issuer. Draft PDF is a deterministic
test artifact, not a compliant tax invoice template or proof of real issuance.
"""

import hashlib
import json
from dataclasses import dataclass
from uuid import UUID, uuid7

from sqlalchemy import Connection, RowMapping, text

from .ledger import LedgerConflict, _now, _wallet


@dataclass(frozen=True)
class InvoiceDraft:
    order_id: UUID
    number: str
    identity: dict[str, str]
    tax: dict[str, object]
    currency: str
    net_minor: int
    tax_minor: int
    total_minor: int
    pdf: bytes


def _pdf(lines: list[str]) -> bytes:
    """Minimal single-page deterministic synthetic PDF with escaped ASCII text."""
    safe = []
    for line in lines:
        if not line.isascii() or any(ord(c) < 32 for c in line) or len(line) > 100:
            raise LedgerConflict("Invoice fixture renderer requires bounded ASCII fields")
        safe.append(line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)"))
    stream = (
        "BT /F1 11 Tf 50 780 Td 16 TL\n" + "\n".join(f"({line}) Tj T*" for line in safe) + "\nET"
    ).encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(data))
        data.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        data.extend(f"{offset:010d} 00000 n \n".encode())
    data.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(data)


def _paid(conn: Connection, org: UUID, order: UUID) -> RowMapping:
    row = (
        conn.execute(
            text("""
            SELECT o.kind,o.amount_minor,o.currency,o.snapshot,f.payment_id
            FROM commerce.purchase_orders o JOIN commerce.order_fulfillments f
              ON f.org_id=o.org_id AND f.order_id=o.id AND f.amount_minor=o.amount_minor
              AND f.currency=o.currency
            JOIN commerce.payment_transactions p
              ON p.org_id=f.org_id AND p.id=f.payment_id AND p.order_id=f.order_id
            WHERE o.org_id=:org AND o.id=:order AND o.status='FULFILLED' AND o.amount_minor>0
            FOR UPDATE OF o
            """),
            dict(org=org, order=order),
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise LedgerConflict("Verified fulfillment required for invoice")
    return row


def prepare_invoice(
    conn: Connection, org: UUID, order: UUID, number: str, identity: dict[str, str]
) -> InvoiceDraft:
    """Prepare exact immutable paid-order amounts and synthetic draft PDF."""
    _wallet(conn, org)
    row = _paid(conn, org, order)
    if not 0 < len(number) <= 60 or not {"issuer", "customer"}.issubset(identity):
        raise LedgerConflict("Reviewed invoice numbering and identity required")
    snapshot = row["snapshot"]
    if row["kind"] == "UPGRADE":
        snapshot = conn.execute(
            text("""
            SELECT quote_snapshot->'checkout_authorization' FROM commerce.subscription_changes
            WHERE org_id=:org AND status='APPLIED' AND quote_snapshot->>'bound_order_id'=:order
            """),
            dict(org=org, order=str(order)),
        ).scalar_one_or_none()
        if not isinstance(snapshot, dict) or snapshot.get("order_id") != str(order):
            raise LedgerConflict("Verified upgrade tax provenance required")
    net, tax = snapshot.get("net_minor"), snapshot.get("tax_minor")
    if (
        type(net) is not int
        or type(tax) is not int
        or net < 0
        or tax < 0
        or net + tax != row["amount_minor"]
        or type(snapshot.get("tax_inclusive")) is not bool
        or not snapshot.get("tax_rule_id")
    ):
        raise LedgerConflict("Locked tax assessment required for invoice")
    rule = conn.execute(
        text("SELECT id FROM commerce.tax_rules WHERE id=CAST(:id AS uuid)"),
        dict(id=snapshot["tax_rule_id"]),
    ).scalar_one_or_none()
    if rule is None:
        raise LedgerConflict("Recorded tax rule unavailable")
    tax_snapshot = dict(
        tax_rule_id=str(rule),
        tax_inclusive=snapshot["tax_inclusive"],
        net_minor=net,
        tax_minor=tax,
        payment_id=str(row["payment_id"]),
    )
    currency = row["currency"]
    pdf = _pdf(
        [
            "SYNTHETIC INVOICE DRAFT - NOT FOR COMMERCIAL ISSUE",
            f"Number: {number}",
            f"Issuer: {identity['issuer']}",
            f"Customer: {identity['customer']}",
            f"Order: {order}",
            f"Currency: {currency} (minor units)",
            f"Net: {net}",
            f"Tax: {tax}",
            f"Total: {row['amount_minor']}",
        ]
    )
    return InvoiceDraft(
        order, number, dict(identity), tax_snapshot, currency, net, tax, row["amount_minor"], pdf
    )


def record_invoice(
    conn: Connection,
    org: UUID,
    draft: InvoiceDraft,
    *,
    verified_object_key: str,
    verified_sha256: str,
) -> UUID:
    """Record after a trusted private artifact adapter verifies exact bytes; no I/O here."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        current = prepare_invoice(conn, org, draft.order_id, draft.number, draft.identity)
        digest = hashlib.sha256(current.pdf).hexdigest()
        expected_key = f"invoices/{org}/{draft.order_id}/{digest}.pdf"
        if draft != current or verified_sha256 != digest or verified_object_key != expected_key:
            raise LedgerConflict("Invoice artifact evidence mismatch")
        tax = {**draft.tax, "pdf_sha256": digest, "synthetic": True}
        prior = (
            conn.execute(
                text("""
                SELECT id,invoice_number,issued_identity,issued_tax_snapshot,pdf_object_key
                FROM commerce.invoices WHERE org_id=:org AND order_id=:order FOR UPDATE
                """),
                dict(org=org, order=draft.order_id),
            )
            .mappings()
            .one_or_none()
        )
        if prior is not None:
            if (
                prior["invoice_number"] != draft.number
                or prior["issued_identity"] != draft.identity
                or prior["issued_tax_snapshot"] != tax
                or prior["pdf_object_key"] != expected_key
            ):
                raise LedgerConflict("Conflicting immutable invoice replay")
            return UUID(str(prior["id"]))
        invoice = uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.invoices
            (id,org_id,order_id,invoice_number,currency,total_minor,tax_minor,issued_at,
             issued_identity,issued_tax_snapshot,pdf_object_key)
            VALUES (:id,:org,:order,:number,:currency,:total,:tax,:now,
                    CAST(:identity AS jsonb),CAST(:snapshot AS jsonb),:key)
            """),
            dict(
                id=invoice,
                org=org,
                order=draft.order_id,
                number=draft.number,
                currency=draft.currency,
                total=draft.total_minor,
                tax=draft.tax_minor,
                now=_now(conn),
                identity=json.dumps(draft.identity),
                snapshot=json.dumps(tax),
                key=expected_key,
            ),
        )
        conn.execute(
            text("""
            INSERT INTO commerce.invoice_items
            (id,org_id,invoice_id,description,amount_minor,tax_minor)
            VALUES (:id,:org,:invoice,'Verified purchase',:net,:tax)
            """),
            dict(id=uuid7(), org=org, invoice=invoice, net=draft.net_minor, tax=draft.tax_minor),
        )
        return invoice


def record_full_credit_note(
    conn: Connection, org: UUID, invoice: UUID, refund: UUID, number: str
) -> UUID:
    """Record only a verified full refund of the original invoiced payment."""
    if not conn.in_transaction():
        raise LedgerConflict("Caller must own a transaction")
    with conn.begin_nested():
        _wallet(conn, org)
        row = (
            conn.execute(
                text("""
                SELECT i.total_minor,i.currency,i.issued_tax_snapshot,
                       r.amount_minor,r.currency AS refund_currency
                FROM commerce.invoices i JOIN commerce.order_fulfillments f
                  ON f.org_id=i.org_id AND f.order_id=i.order_id
                JOIN commerce.refunds r ON r.org_id=f.org_id AND r.payment_id=f.payment_id
                WHERE i.org_id=:org AND i.id=:invoice AND r.id=:refund
                  AND r.status='COMPLETED' AND r.provider_ref IS NOT NULL
                """),
                dict(org=org, invoice=invoice, refund=refund),
            )
            .mappings()
            .one_or_none()
        )
        if (
            row is None
            or row["amount_minor"] != row["total_minor"]
            or row["currency"] != row["refund_currency"]
            or not 0 < len(number) <= 60
        ):
            raise LedgerConflict("Verified full invoiced-payment refund required")
        prior = (
            conn.execute(
                text("""
                SELECT id,number,refund_id FROM commerce.credit_notes
                WHERE org_id=:org AND invoice_id=:invoice FOR UPDATE
                """),
                dict(org=org, invoice=invoice),
            )
            .mappings()
            .one_or_none()
        )
        if prior is not None:
            if prior["number"] != number or prior["refund_id"] != refund:
                raise LedgerConflict("Conflicting immutable credit note replay")
            return UUID(str(prior["id"]))
        note = uuid7()
        conn.execute(
            text("""
            INSERT INTO commerce.credit_notes
            (id,org_id,invoice_id,refund_id,number,amount_minor,currency,issued_at,snapshot)
            VALUES (:id,:org,:invoice,:refund,:number,:amount,:currency,:now,
                    CAST(:snapshot AS jsonb))
            """),
            dict(
                id=note,
                org=org,
                invoice=invoice,
                refund=refund,
                number=number,
                amount=row["amount_minor"],
                currency=row["currency"],
                now=_now(conn),
                snapshot=json.dumps(
                    {"original_tax": row["issued_tax_snapshot"], "synthetic": True}
                ),
            ),
        )
        return note
