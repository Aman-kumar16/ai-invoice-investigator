"""Generate minimal synthetic UBL parser inputs, not conformant tax documents."""

from pathlib import Path


def invoice(number: str, order: str, quantity: int) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
 xmlns:b="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
 xmlns:a="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">
 <b:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0</b:CustomizationID>
 <b:ID>{number}</b:ID>
 <b:IssueDate>2026-12-10</b:IssueDate>
 <b:InvoiceTypeCode>380</b:InvoiceTypeCode>
 <b:Note>Synthetic development sample only</b:Note>
 <b:DocumentCurrencyCode>EUR</b:DocumentCurrencyCode>
 <a:OrderReference><b:ID>{order}</b:ID></a:OrderReference>
 <a:AccountingSupplierParty><a:Party><a:PartyName><b:Name>Demo Technik GmbH</b:Name></a:PartyName></a:Party></a:AccountingSupplierParty>
 <a:AccountingCustomerParty><a:Party><a:PartyName><b:Name>Demo Einkauf GmbH</b:Name></a:PartyName></a:Party></a:AccountingCustomerParty>
 <a:TaxTotal><b:TaxAmount currencyID="EUR">{quantity * 19}</b:TaxAmount></a:TaxTotal>
 <a:LegalMonetaryTotal>
  <b:TaxExclusiveAmount currencyID="EUR">{quantity * 100}</b:TaxExclusiveAmount>
  <b:TaxInclusiveAmount currencyID="EUR">{quantity * 119}</b:TaxInclusiveAmount>
 </a:LegalMonetaryTotal>
 <a:InvoiceLine>
  <b:ID>1</b:ID>
  <b:InvoicedQuantity unitCode="C62">{quantity}</b:InvoicedQuantity>
  <b:LineExtensionAmount currencyID="EUR">{quantity * 100}</b:LineExtensionAmount>
  <a:OrderLineReference><b:LineID>1</b:LineID></a:OrderLineReference>
  <a:Item><b:Name>USB-C docking station</b:Name><a:ClassifiedTaxCategory><b:Percent>19</b:Percent></a:ClassifiedTaxCategory></a:Item>
  <a:Price><b:PriceAmount currencyID="EUR">100</b:PriceAmount></a:Price>
 </a:InvoiceLine>
</Invoice>
"""


if __name__ == "__main__":
    directory = Path(__file__).parent / "inputs"
    for name, order, qty in [
        ("partial", "PO-001", 6),
        ("over", "PO-001", 11),
        ("waiting", "PO-002", 2),
    ]:
        (directory / f"{name}.xml").write_text(
            invoice("DEMO-" + name.upper(), order, qty), encoding="utf-8"
        )
