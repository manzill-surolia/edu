"""The only tests Depot has. Run: python tests.py"""
import sys

from shop.pricing import return_fee, shipping_fee

CASES = [
    ("light parcel, zone A", shipping_fee(3, "A"), 4.0),
    ("heavy parcel, zone A", shipping_fee(25, "A"), 13.0),
    ("light return, zone A", return_fee(3, "A"), 2.0),
    ("heavy return, zone A", return_fee(25, "A"), 6.0),
]

failed = 0
for name, got, want in CASES:
    ok = got == want
    failed += not ok
    print(("ok     " if ok else "wrong  ") + name + ("" if ok else f": got {got}, want {want}"))
print(f"{len(CASES) - failed} of {len(CASES)} passed")
sys.exit(1 if failed else 0)
