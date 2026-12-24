from invoice_investigator.invoices.schemas import InvoiceData
from invoice_investigator.jobs import intake

BASE = "/api/v1"
SAMPLE = BASE + "/samples/DEV-PRICE-A"
REGISTER = BASE + "/invoices"


def extracted():
    return InvoiceData(
        invoice_number="INV-A",
        invoice_date="2026-01-03",
        supplier_name="demo TECHNIK GmbH",
        supplier_vat_id=None,
        buyer_name="Buyer",
        po_number="P-1",
        currency="EUR",
        payment_due_date=None,
        net_total="100.00",
        vat_total="19",
        gross_total="119",
        lines=[
            {
                "description": "Item",
                "quantity": "1",
                "unit": "C62",
                "unit_price": "100",
                "net_amount": "100",
                "vat_rate": "19",
                "po_line_number": "1",
            }
        ],
    )


def submit(visitor, data, sample=SAMPLE):
    response = visitor.post(sample)
    assert response.status_code == 202
    assert response.json()["matching"] is None
    intake.finish(intake.claim(), data=data)
    return visitor.get(REGISTER + "/" + response.json()["id"]).json()["matching"]


def ordered(count=1):
    invoice = extracted()
    invoice.po_number = "PO-001"
    invoice.buyer_name = "Demo Einkauf GmbH"
    invoice.invoice_date = "2026-12-10"
    invoice.lines[0].description = "USB-C docking station"
    invoice.lines[0].quantity = str(count)
    invoice.net_total = invoice.lines[0].net_amount = str(count * 100)
    invoice.vat_total = str(count * 19)
    invoice.gross_total = str(count * 119)
    return invoice
