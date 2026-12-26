"""Exercise the adjustment fields with small synthetic invoices."""

from pathlib import Path
from unittest.mock import patch

import pytest

from invoice_investigator.extraction import extract, validate_invoice
from invoice_investigator.extraction.pdf import _model_invoice
from invoice_investigator.invoices.schemas import Charge, InvoiceData

SAMPLE = Path(__file__).parents[3] / "evals/datasets/development/inputs/charge.xml"
UBL = SAMPLE.read_bytes()
CII = b"""<r:CrossIndustryInvoice
 xmlns:r="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
 xmlns:m="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
 xmlns:d="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
 <r:ExchangedDocumentContext><m:GuidelineSpecifiedDocumentContextParameter>
 <m:ID>urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0</m:ID>
 </m:GuidelineSpecifiedDocumentContextParameter></r:ExchangedDocumentContext>
 <r:SupplyChainTradeTransaction>
 <m:IncludedSupplyChainTradeLineItem>
 <m:SpecifiedLineTradeAgreement>
  <m:BuyerOrderReferencedDocument><m:LineID>1</m:LineID></m:BuyerOrderReferencedDocument>
  <m:NetPriceProductTradePrice><m:ChargeAmount>100</m:ChargeAmount></m:NetPriceProductTradePrice>
 </m:SpecifiedLineTradeAgreement>
 <m:SpecifiedLineTradeSettlement>
  <m:SpecifiedTradeAllowanceCharge>
   <m:ChargeIndicator><d:Indicator>1</d:Indicator></m:ChargeIndicator>
   <m:ActualAmount>2</m:ActualAmount><m:Reason>Handling</m:Reason>
  </m:SpecifiedTradeAllowanceCharge>
 </m:SpecifiedLineTradeSettlement>
 </m:IncludedSupplyChainTradeLineItem>
 <m:ApplicableHeaderTradeSettlement>
  <m:SpecifiedTradeAllowanceCharge>
   <m:ChargeIndicator><d:Indicator>true</d:Indicator></m:ChargeIndicator>
   <m:ActualAmount>10</m:ActualAmount><m:Reason>Freight</m:Reason>
  </m:SpecifiedTradeAllowanceCharge>
  <m:SpecifiedTradeSettlementHeaderMonetarySummation>
   <m:ChargeTotalAmount>10</m:ChargeTotalAmount>
  </m:SpecifiedTradeSettlementHeaderMonetarySummation>
 </m:ApplicableHeaderTradeSettlement>
 </r:SupplyChainTradeTransaction></r:CrossIndustryInvoice>"""


@pytest.mark.parametrize(
    "body",
    [
        CII,
        UBL.replace(
            b"<a:Item>",
            b"""<a:AllowanceCharge>
     <b:ChargeIndicator>1</b:ChargeIndicator>
     <b:AllowanceChargeReason>Handling</b:AllowanceChargeReason>
     <b:Amount>2</b:Amount></a:AllowanceCharge><a:Item>""",
        ),
    ],
)
def test_document_and_line_fees(body):
    # Unit prices and repeated totals must not become extra charges.
    data = extract(body, "invoice.xml")
    assert data.charges == [
        Charge(amount="10", reason="Freight", line_number=None),
        Charge(amount="2", reason="Handling", line_number="1"),
    ]
    assert not data.adjustments_need_review


@pytest.mark.parametrize("indicator", [b"false", b"0", b"unknown", b""])
def test_discount_or_unknown_indicator(indicator):
    # Unclear adjustments and discounts both need a reviewer.
    body = UBL.replace(b">true<", b">" + indicator + b"<").replace(
        b">10</b:ChargeTotalAmount>", b">0</b:ChargeTotalAmount>"
    )
    data = extract(body, "discount.xml")
    assert not data.charges
    assert validate_invoice(data)


@pytest.mark.parametrize(
    "body",
    [
        UBL.replace(b">10</b:Amount>", b">NaN</b:Amount>"),
        UBL.replace(b">10</b:ChargeTotalAmount>", b">14</b:ChargeTotalAmount>"),
        UBL.replace(b'<b:Amount currencyID="EUR">', b'<b:Amount currencyID="USD">'),
    ],
)
def test_inconsistent_charges(body):
    # Invalid amounts, total conflicts and mixed currencies block a clean match.
    assert validate_invoice(extract(body, "bad.xml"))


def test_discount_without_breakdown():
    # A summary-only discount needs review even when the totals happen to add up.
    body = UBL.replace(
        b"</a:LegalMonetaryTotal>",
        b"<b:AllowanceTotalAmount>1</b:AllowanceTotalAmount></a:LegalMonetaryTotal>",
    )
    data = extract(body, "discount.xml")
    assert validate_invoice(data)
    assert len(data.charges) == 1


def test_total_without_breakdown():
    # A declared invoice charge still counts when no detailed fee is provided.
    body = UBL[: UBL.index(b"<a:AllowanceCharge>")] + UBL[UBL.index(b"<a:TaxTotal>") :]
    assert extract(body, "total.xml").charges == [
        Charge(amount="10", reason=None, line_number=None)
    ]


def test_pdf_and_legacy_fields(monkeypatch):
    # The PDF model gets the same fee schema, while older invoices remain readable.
    data = extract(UBL, "fee.xml")
    assert not validate_invoice(data)
    monkeypatch.setenv("GEMINI_API_KEY", "unit-test")
    monkeypatch.setattr("invoice_investigator.infrastructure.gemini.reserve_request", lambda: None)
    with patch("invoice_investigator.infrastructure.gemini.genai.Client") as client:
        generate = client.return_value.__enter__.return_value.models.generate_content
        generate.return_value.text = data.model_dump_json()
        assert _model_invoice("Freight 10").charges == data.charges
        config = generate.call_args.kwargs["config"]
        assert {"charges", "adjustments_need_review"} <= set(
            config.response_json_schema["required"]
        )
    old = data.model_dump(exclude={"charges", "adjustments_need_review"})
    assert not InvoiceData.model_validate(old).charges
