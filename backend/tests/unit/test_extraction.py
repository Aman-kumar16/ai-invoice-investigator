from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from pypdf import PdfWriter

from invoice_investigator.extraction import ExtractionError, extract, validate_invoice

XR = "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"
EN = "urn:cen.eu:en16931:2017"
CII = b"""<r:CrossIndustryInvoice
 xmlns:r="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
 xmlns:m="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
 xmlns:d="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
 <r:ExchangedDocumentContext><m:GuidelineSpecifiedDocumentContextParameter>
 <m:ID>PROFILE</m:ID></m:GuidelineSpecifiedDocumentContextParameter></r:ExchangedDocumentContext>
 <r:ExchangedDocument><m:ID>INV-001</m:ID>
 <m:IssueDateTime><d:DateTimeString format="102">20261210</d:DateTimeString></m:IssueDateTime>
 </r:ExchangedDocument>
 <r:SupplyChainTradeTransaction>
 <m:IncludedSupplyChainTradeLineItem>
 <m:SpecifiedTradeProduct><m:Name>Cable</m:Name></m:SpecifiedTradeProduct>
 <m:SpecifiedLineTradeDelivery><m:BilledQuantity unitCode="C62">10</m:BilledQuantity>
 </m:SpecifiedLineTradeDelivery>
 </m:IncludedSupplyChainTradeLineItem>
 <m:ApplicableHeaderTradeAgreement><m:SellerTradeParty><m:Name>Demo Technik GmbH</m:Name>
 <m:SpecifiedTaxRegistration><m:ID schemeID="VA">DE001</m:ID></m:SpecifiedTaxRegistration>
 </m:SellerTradeParty></m:ApplicableHeaderTradeAgreement>
 </r:SupplyChainTradeTransaction>
 </r:CrossIndustryInvoice>"""

UBL = f"""<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:c="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
 xmlns:a="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">
 <c:CustomizationID>{XR}</c:CustomizationID><c:ID>INV-001</c:ID>
 <c:IssueDate>2026-12-10</c:IssueDate><c:DocumentCurrencyCode>EUR</c:DocumentCurrencyCode>
 <a:OrderReference><c:ID>PO-001</c:ID></a:OrderReference>
 <a:TaxTotal><c:TaxAmount currencyID="USD">250</c:TaxAmount></a:TaxTotal>
 <a:TaxTotal><c:TaxAmount currencyID="EUR">228</c:TaxAmount></a:TaxTotal>
 <a:LegalMonetaryTotal><c:TaxExclusiveAmount>1200</c:TaxExclusiveAmount>
 <c:TaxInclusiveAmount>1428.00</c:TaxInclusiveAmount></a:LegalMonetaryTotal>
 <a:InvoiceLine><c:InvoicedQuantity unitCode="C62">10</c:InvoicedQuantity>
 <a:Price><c:PriceAmount>120.00</c:PriceAmount></a:Price></a:InvoiceLine>
 </Invoice>""".encode()


def pdf(xml=None, encrypted=False):
    stream = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    if xml:
        writer.add_attachment("factur-x.xml", xml)
    if encrypted:
        writer.encrypt("test")
    writer.write(stream)
    return stream.getvalue()


# The same CII fields must be obtained from standalone and hybrid invoices.
def test_cii_hybrid_equivalence():
    raw = extract(CII.replace(b"PROFILE", XR.encode()), "a.xml")
    hybrid = extract(pdf(CII.replace(b"PROFILE", EN.encode())), "b.PDF")
    assert raw == hybrid
    assert raw.invoice_number == "INV-001"
    assert raw.invoice_date == "2026-12-10"
    assert raw.supplier_vat_id == "DE001"
    assert raw.lines[0].quantity == "10"
    assert raw.lines[0].unit == "C62"


# UBL currency and basic totals must be interpreted consistently.
def test_ubl():
    data = extract(UBL, "invoice.xml")
    assert data.po_number == "PO-001"
    assert data.vat_total == "228"
    assert data.lines[0].unit_price == "120.00"
    assert not any("gross total" in warning for warning in validate_invoice(data))


# Invalid typed fields must not enter the relational store.
def test_invalid_fields_and_inconsistent_totals():
    malformed = (
        UBL.replace(b"2026-12-10", b"2026-02-31")
        .replace(b"120.00", b"NaN")
        .replace(b"1428.00", b"1427")
    )
    data = extract(malformed, "test.xml")
    assert data.invoice_date is data.lines[0].unit_price is None
    assert any("gross total" in warning for warning in validate_invoice(data))


# Reject dangerous XML, invalid profiles and unreadable files without sending them to Gemini.
@pytest.mark.parametrize(
    "body,name",
    [
        (b'<!DOCTYPE Invoice [<!ENTITY x "test">]>' + UBL, "inv.xml"),
        (b"<invalid>", "inv.xml"),
        (UBL.replace(XR.encode(), b"unknown"), "inv.xml"),
        (pdf(CII.replace(b"PROFILE", b"minimum")), "test.pdf"),
        (pdf(b"<bad>"), "test.pdf"),
        (pdf(), "empty.pdf"),
        (pdf(encrypted=True), "encrypted.pdf"),
        (b"not a pdf", "file.pdf"),
    ],
)
def test_bad_files(body, name):
    with patch("invoice_investigator.infrastructure.gemini.genai.Client") as client:
        with pytest.raises(ExtractionError):
            extract(body, name)
        client.assert_not_called()


# A plain PDF is read as text; model output is always checked locally.
def test_pdf(monkeypatch):
    file = Path(__file__).parents[3] / "evals/datasets/development/inputs/invoice.pdf"
    body = file.read_bytes()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ExtractionError, match="API key"):
        extract(body, file.name)
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test")
    monkeypatch.setattr("invoice_investigator.infrastructure.gemini.reserve_request", lambda: None)
    with patch("invoice_investigator.infrastructure.gemini.genai.Client") as client:
        generate = client.return_value.__enter__.return_value.models.generate_content
        generate.return_value.text = extract(UBL, "a.xml").model_dump_json()
        assert extract(body, file.name).invoice_number == "INV-001"
        assert "INV-DEMO-001" in generate.call_args.kwargs["contents"]
        generate.return_value.text = "{}"
        with pytest.raises(ExtractionError, match="valid invoice fields"):
            extract(body, file.name)


# UBL uses NA for a missing buyer order when a seller order is present.
def test_no_purchase_order():
    xml = UBL.replace(b"PO-001", b"NA")
    assert extract(xml, "invoice.xml").po_number is None
