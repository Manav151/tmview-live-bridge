import json
from pathlib import Path
from tmview import mask_proxy, parse_item, parse_search_response

FIXTURE = Path(__file__).parent / "fixtures" / "tmview_sample.json"


def test_parse_sample_fixture():
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    out = parse_search_response(raw, "nike", 1, "203.0.113.10", "2026-12-02T12:00:00Z")

    assert out["query"] == "nike"
    assert out["page"] == 1
    assert out["total_results"] == 15989
    assert out["count"] == 30
    assert out["egress_ip"] == "203.0.113.10"
    assert out["results"][0] == {
        "name": "NIKE",
        "office": "CR",
        "status": "Registered",
        "application_number": "2002-000163",
        "nice_classes": [9],
        "applicant": "NIKE INNOVATE C.V.",
        "application_date": "2002-01-10",
        "st13": "CR500002002000163",
        "source_url": "https://www.tmdn.org/tmdsview-cdc/trademark/data/CR500002002000163",
    }


def test_missing_fields_stay_null():
    item = parse_item({"ST13": "EM0000001", "niceClass": ["25", 35]})
    assert item["name"] is None
    assert item["applicant"] is None
    assert item["application_date"] is None
    assert item["nice_classes"] == [25, 35]


def test_mask_proxy_hides_credentials():
    masked = mask_proxy("http://myuser:mypassword@198.51.100.5:8080")
    assert masked == "http://***@198.51.100.5:8080"
    assert "mypassword" not in masked