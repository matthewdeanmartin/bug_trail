"""A nightly job, as sample data for the screenshot."""

import logging

logger = logging.getLogger("receipts")


def address_for(row):
    name = row.get("name", "customer")
    # Orders from the shop counter have no email
    return f"{name} <{row['email']}>"


def send_receipt(row, retries=3):
    total = sum(row["prices"])
    address = address_for(row)
    logger.info("Sending receipt for %.2f to %s", total, address)


def run_batch(orders):
    logger.info("Sending %d receipts", len(orders))
    for row in orders:
        if not row["prices"]:
            logger.warning("Order %s is empty, skipping", row["order"])
            continue
        try:
            send_receipt(row)
        except KeyError:
            logger.exception(
                "No receipt for order %s", row["order"], extra={"batch": "nightly"}
            )


run_batch(
    [
        {"order": 40, "name": "Ann", "email": "ann@example.com", "prices": [12.5]},
        {"order": 41, "name": "Raj", "email": "raj@example.com", "prices": []},
        {"order": 42, "name": "Kim", "prices": [4.25, 3.5]},
    ]
)
