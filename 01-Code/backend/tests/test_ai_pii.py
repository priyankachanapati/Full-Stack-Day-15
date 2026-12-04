import pytest

from ticket_api.ai.pii import mask


@pytest.mark.parametrize(
    "email",
    ["asha@example.com", "first.last+it@sub.example.co.uk", "A_B-9@Example.ORG"],
)
def test_email_addresses_are_masked(email):
    result = mask(f"Contact me at {email}, thanks")
    assert result.text == "Contact me at [EMAIL], thanks"
    assert (result.emails, result.phones) == (1, 0)


@pytest.mark.parametrize(
    "phone",
    [
        "+44 20 7946 0958",
        "020 7946 0958",
        "(555) 010-4477",
        "555-010-4477",
        "+1.555.010.4477",
        "0049 30 1234567",
        "07700900123",
    ],
)
def test_phone_numbers_are_masked(phone):
    result = mask(f"Call {phone} after 3pm.")
    assert result.text == "Call [PHONE] after 3pm."
    assert (result.emails, result.phones) == (0, 1)


@pytest.mark.parametrize(
    "text",
    [
        "Since 2026-12-02 the printer jams.",
        "Room 204, floor 3, ticket 4512.",
        "Error 0x80070005 in Outlook 2021.",
        "Windows 11 build 22631 update",
        "Dates 02/12/2026 and 12.02.2026",
    ],
)
def test_dates_codes_and_short_numbers_are_kept(text):
    result = mask(text)
    assert result.text == text
    assert result.phones == 0


def test_several_values_are_all_masked_and_counted():
    result = mask("Mail a@example.com or b@example.com, phone +44 20 7946 0958 or 555-010-4477.")
    assert "@" not in result.text
    assert "7946" not in result.text and "4477" not in result.text
    assert (result.emails, result.phones) == (2, 2)
