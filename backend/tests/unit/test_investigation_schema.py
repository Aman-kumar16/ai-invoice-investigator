import json

import pytest
from pydantic import ValidationError

from invoice_investigator.investigation.v1_agent import Synthesis, synthesis_response_schema


def test_synthesis_schema_preserves_shape_and_enforces_length_limits_locally():
    # The provider receives the response shape while local validation enforces the bounds.
    schema = synthesis_response_schema()
    assert schema["required"] == ["findings"]
    assert schema["$defs"]["FindingDraft"]["properties"]["citations"]["type"] == "array"
    assert all(name not in json.dumps(schema) for name in ("minLength", "maxLength", "maxItems"))
    with pytest.raises(ValidationError, match="at most 40 items"):
        Synthesis.model_validate({"findings": [{}] * 41})
