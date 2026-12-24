"""EN 16931 invoice-field mapping, limited to XRechnung 3 and Factur-X EN16931."""

import re
from datetime import datetime
from decimal import Decimal

from lxml import etree

from ..invoices.schemas import Charge, InvoiceData, Line
from .errors import ExtractionError

UBL = "urn:oasis:names:specification:ubl:schema:xsd:"
CII = "urn:un:unece:uncefact:data:standard:"
NS = {
    "b": UBL + "CommonBasicComponents-2",
    "a": UBL + "CommonAggregateComponents-2",
    "r": CII + "CrossIndustryInvoice:100",
    "m": CII + "ReusableAggregateBusinessInformationEntity:100",
    "d": CII + "UnqualifiedDataType:100",
}
EN16931 = "urn:cen.eu:en16931:2017"
XRECHNUNG = EN16931 + "#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"


def _get(node, path, attribute=None):
    item = node.find(path, NS)
    if item is None:
        return None
    value = item.get(attribute) if attribute else item.text
    return (value or "").strip() or None


def _vat_id(party, path):
    if party is not None:
        for tax in party.findall(path, NS):
            if path == "a:PartyTaxScheme":
                if _get(tax, "a:TaxScheme/b:ID") == "VAT":
                    return _get(tax, "b:CompanyID")
            elif _get(tax, "m:ID", "schemeID") == "VA":
                return _get(tax, "m:ID")
    return None


def _read_adjustments(data: InvoiceData, nodes, *, line: Line | None = None) -> None:
    for node in nodes:
        ubl = node.tag == f"{{{NS['a']}}}AllowanceCharge"
        indicator = "b:ChargeIndicator" if ubl else "m:ChargeIndicator/d:Indicator"
        amount = "b:Amount" if ubl else "m:ActualAmount"
        reason = "b:AllowanceChargeReason" if ubl else "m:Reason"
        # A false indicator means a discount. We cannot reconcile discounts yet.
        if len(node.findall(indicator, NS)) != 1 or _get(node, indicator) not in ("true", "1"):
            data.adjustments_need_review = True
            continue
        if line and not line.po_line_number:
            data.adjustments_need_review = True
        value = _get(node, amount)
        if len(node.findall(amount, NS)) != 1 or _get(node, amount, "currencyID") not in (
            None,
            data.currency,
        ):
            value = None
        data.charges.append(
            Charge(
                amount=value,
                reason=_get(node, reason),
                line_number=line.po_line_number if line else None,
            )
        )


def _check_adjustment_totals(data: InvoiceData, node, prefix: str) -> None:
    allowances = node.findall(prefix + "AllowanceTotalAmount", NS)
    if allowances:
        discount = _get(node, prefix + "AllowanceTotalAmount") or ""
        if len(allowances) != 1 or not re.fullmatch(r"0+(?:\.0+)?", discount):
            data.adjustments_need_review = True

    path = prefix + "ChargeTotalAmount"
    # The header total repeats document charges. Line fees are already in the line totals.
    totals = node.findall(path, NS)
    if not totals:
        return
    total = Charge(amount=_get(node, path), reason=None, line_number=None)
    if (
        len(totals) != 1
        or _get(node, path, "currencyID") not in (None, data.currency)
        or not total.amount
        or Decimal(total.amount) < 0
    ):
        data.adjustments_need_review = True
    elif data.charges:
        if sum(Decimal(c.amount) for c in data.charges if c.amount) != Decimal(total.amount):
            data.adjustments_need_review = True
    elif Decimal(total.amount) > 0:
        data.charges.append(total)


def _ubl(root):
    seller = "a:AccountingSupplierParty/a:Party/"
    buyer = "a:AccountingCustomerParty/a:Party/"
    totals = "a:LegalMonetaryTotal/"
    currency = _get(root, "b:DocumentCurrencyCode")
    # UBL requires an ID even when only a seller's sales order was supplied.
    po_number = _get(root, "a:OrderReference/b:ID")
    tax = next(
        (
            item.text
            for item in root.findall("a:TaxTotal/b:TaxAmount", NS)
            if item.get("currencyID") == currency
        ),
        None,
    )
    items = root.findall("a:InvoiceLine", NS)
    data = InvoiceData(
        invoice_number=_get(root, "b:ID"),
        invoice_date=_get(root, "b:IssueDate"),
        supplier_name=_get(root, seller + "a:PartyLegalEntity/b:RegistrationName")
        or _get(root, seller + "a:PartyName/b:Name"),
        supplier_vat_id=_vat_id(root.find(seller[:-1], NS), "a:PartyTaxScheme"),
        buyer_name=_get(root, buyer + "a:PartyLegalEntity/b:RegistrationName")
        or _get(root, buyer + "a:PartyName/b:Name"),
        po_number=None if po_number == "NA" else po_number,
        currency=currency,
        payment_due_date=_get(root, "b:DueDate"),
        net_total=_get(root, totals + "b:TaxExclusiveAmount"),
        vat_total=tax,
        gross_total=_get(root, totals + "b:TaxInclusiveAmount"),
        lines=[
            Line(
                description=_get(item, "a:Item/b:Name") or _get(item, "a:Item/b:Description"),
                po_line_number=_get(item, "a:OrderLineReference/b:LineID"),
                unit=_get(item, "b:InvoicedQuantity", "unitCode"),
                quantity=_get(item, "b:InvoicedQuantity"),
                unit_price=_get(item, "a:Price/b:PriceAmount"),
                net_amount=_get(item, "b:LineExtensionAmount"),
                vat_rate=_get(item, "a:Item/a:ClassifiedTaxCategory/b:Percent"),
            )
            for item in items
        ],
    )
    _read_adjustments(data, root.findall("a:AllowanceCharge", NS))
    _check_adjustment_totals(data, root, totals + "b:")
    for item, line in zip(items, data.lines, strict=True):
        _read_adjustments(data, item.findall("a:AllowanceCharge", NS), line=line)
    return data


def _date(root, path):
    raw = _get(root, path + "/d:DateTimeString")
    if raw and len(raw) == 8:
        try:
            return datetime.strptime(raw, "%Y%m%d").date().isoformat()
        except ValueError:
            pass
    return raw  # Validation flags invalid date strings for review.


def _cii(root):
    transaction = root.find("r:SupplyChainTradeTransaction", NS)
    if transaction is None:
        raise ExtractionError("The invoice has no trade transaction.")
    agreement = "m:ApplicableHeaderTradeAgreement/"
    settlement = "m:ApplicableHeaderTradeSettlement/"
    totals = settlement + "m:SpecifiedTradeSettlementHeaderMonetarySummation/"
    currency = _get(transaction, settlement + "m:InvoiceCurrencyCode")
    tax = next(
        (
            item.text
            for item in transaction.findall(totals + "m:TaxTotalAmount", NS)
            if item.get("currencyID") == currency
        ),
        None,
    )
    line_agreement = "m:SpecifiedLineTradeAgreement/"
    quantity = "m:SpecifiedLineTradeDelivery/m:BilledQuantity"
    line_settlement = "m:SpecifiedLineTradeSettlement/"
    items = transaction.findall("m:IncludedSupplyChainTradeLineItem", NS)
    data = InvoiceData(
        invoice_number=_get(root, "r:ExchangedDocument/m:ID"),
        invoice_date=_date(root, "r:ExchangedDocument/m:IssueDateTime"),
        supplier_name=_get(transaction, agreement + "m:SellerTradeParty/m:Name"),
        supplier_vat_id=_vat_id(
            transaction.find(agreement + "m:SellerTradeParty", NS), "m:SpecifiedTaxRegistration"
        ),
        buyer_name=_get(transaction, agreement + "m:BuyerTradeParty/m:Name"),
        po_number=_get(
            transaction, agreement + "m:BuyerOrderReferencedDocument/m:IssuerAssignedID"
        ),
        currency=currency,
        payment_due_date=_date(
            transaction, settlement + "m:SpecifiedTradePaymentTerms/m:DueDateDateTime"
        ),
        net_total=_get(transaction, totals + "m:TaxBasisTotalAmount"),
        vat_total=tax,
        gross_total=_get(transaction, totals + "m:GrandTotalAmount"),
        lines=[
            Line(
                description=_get(item, "m:SpecifiedTradeProduct/m:Name"),
                po_line_number=_get(
                    item, line_agreement + "m:BuyerOrderReferencedDocument/m:LineID"
                ),
                unit=_get(item, quantity, "unitCode"),
                quantity=_get(item, quantity),
                unit_price=_get(
                    item, line_agreement + "m:NetPriceProductTradePrice/m:ChargeAmount"
                ),
                net_amount=_get(
                    item,
                    line_settlement
                    + "m:SpecifiedTradeSettlementLineMonetarySummation/m:LineTotalAmount",
                ),
                vat_rate=_get(
                    item, line_settlement + "m:ApplicableTradeTax/m:RateApplicablePercent"
                ),
            )
            for item in items
        ],
    )
    adjustments = "m:SpecifiedTradeAllowanceCharge"
    _read_adjustments(data, transaction.findall(settlement + adjustments, NS))
    _check_adjustment_totals(data, transaction, totals + "m:")
    for item, line in zip(items, data.lines, strict=True):
        _read_adjustments(data, item.findall(line_settlement + adjustments, NS), line=line)
    return data


def parse_xml(content: bytes, *, hybrid: bool = False) -> InvoiceData:
    if len(content) > 5_000_000:
        raise ExtractionError("Invoice XML exceeds 5 MB.")
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    try:
        root = etree.fromstring(content, parser)
    except etree.XMLSyntaxError:
        raise ExtractionError("Invalid invoice XML.") from None
    if root.getroottree().docinfo.doctype:
        raise ExtractionError("XML document type declarations are not supported.")
    if (
        not hybrid
        and root.tag == f"{{{UBL}Invoice-2}}Invoice"
        and _get(root, "b:CustomizationID") == XRECHNUNG
    ):
        return _ubl(root)
    if root.tag == f"{{{NS['r']}}}CrossIndustryInvoice":
        profile = _get(
            root, "r:ExchangedDocumentContext/m:GuidelineSpecifiedDocumentContextParameter/m:ID"
        )
        if profile == (EN16931 if hybrid else XRECHNUNG):
            return _cii(root)
    raise ExtractionError("Expected XRechnung 3 XML or a ZUGFeRD EN 16931 invoice.")
