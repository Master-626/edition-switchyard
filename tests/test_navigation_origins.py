"""Reader origins compare hosts and effective ports, without allowing credentials."""

from copy import deepcopy
from html import escape
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from edition_switchyard.engine import RouteError, audit, validate_contract
from edition_switchyard.fixtures import CONTRACT, P, archive, bodies


@pytest.fixture
def route_status():
    def check(origin, authority):
        contract = deepcopy(CONTRACT)
        contract["origin"] = origin
        contract["journeys"] = contract["journeys"][:1]
        contract["alternates"] = []
        landing = P["fr20.install"]["url"] + "#linux"
        source = P["fr14.install"]["member"]
        members = bodies("old")
        members[source] = members[source].replace(
            f'href="{landing}"'.encode(),
            f'href="{escape(authority + landing, quote=True)}"'.encode(),
        )
        candidate = BytesIO()
        with ZipFile(candidate, "w", ZIP_DEFLATED) as bundle:
            for member, data in members.items():
                bundle.writestr(member, data)
        report = audit(archive("old"), candidate.getvalue(), contract)
        return report["checks"][0]["new"]["status"]

    return check


@pytest.mark.parametrize(
    ("origin", "authority"),
    [
        ("https://edition.invalid", "https://edition.invalid:443"),
        ("https://edition.invalid:443", "https://edition.invalid"),
        ("http://edition.invalid", "http://edition.invalid:80"),
        ("http://edition.invalid:80", "http://edition.invalid"),
        ("https://edition.invalid", "HTTPS://EDITION.INVALID:0443"),
        ("https://edition.invalid", "//edition.invalid:443"),
        ("http://edition.invalid", "//edition.invalid:80"),
        ("https://edition.invalid:8443", "https://edition.invalid:8443"),
        ("https://edition.invalid:0", "https://edition.invalid:0"),
    ],
)
def test_equivalent_origins_reach_the_expected_section(route_status, origin, authority):
    assert route_status(origin, authority) == "exact"


@pytest.mark.parametrize(
    "authority",
    [
        "http://edition.invalid",
        "https://edition.invalid:80",
        "https://edition.invalid:8443",
        "https://other.invalid:443",
        "https://user@edition.invalid:443",
        "https://user:password@edition.invalid",
        "https://@edition.invalid:443",
    ],
)
def test_other_origins_and_credentials_still_fail_closed(route_status, authority):
    assert route_status("https://edition.invalid", authority) == "outside_mount"


@pytest.mark.parametrize("port", ["65536", "99999", "not-a-port", "-1"])
def test_invalid_link_ports_are_unsupported_navigation(route_status, port):
    assert (
        route_status("https://edition.invalid", f"https://edition.invalid:{port}")
        == "unsupported_navigation"
    )


@pytest.mark.parametrize("port", ["65536", "99999"])
def test_invalid_contract_ports_are_rejected_before_audit(port):
    contract = deepcopy(CONTRACT)
    contract["origin"] = f"https://edition.invalid:{port}"
    with pytest.raises(RouteError) as error:
        validate_contract(contract)
    assert error.value.code == "invalid_contract"
