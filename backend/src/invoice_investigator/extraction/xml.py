"""EN 16931 invoice-field mapping, limited to XRechnung 3 and Factur-X EN16931."""

from datetime import datetime

from lxml import etree

from ..invoices.schemas import InvoiceData, Line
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
    return InvoiceData(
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
            for item in root.findall("a:InvoiceLine", NS)
        ],
    )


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
    return InvoiceData(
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
            for item in transaction.findall("m:IncludedSupplyChainTradeLineItem", NS)
        ],
    )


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
