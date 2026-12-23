"""Command line for the shipping desk: invoice, label, nightly."""
import sys

from shop import invoice, labels, nightly

COMMANDS = {"invoice": invoice.total, "label": labels.price_line, "nightly": nightly.run}


def main(args):
    if args[0] == "nightly":
        return nightly.run([(25, "A"), (3, "C")])
    return COMMANDS[args[0]](float(args[1]), args[2])


if __name__ == "__main__":
    print(main(sys.argv[1:]))
