"""What a parcel costs to send, and to send back."""

ZONES = {"A": 4.0, "B": 6.5, "C": 9.0}


def shipping_fee(weight, zone):
    fee = ZONES[zone]
    if weight > 20:
        fee += 9
    return round(fee, 2)


def return_fee(weight, zone):
    fee = ZONES[zone] / 2
    if weight > 20:
        fee += 9
    return round(fee, 2)
