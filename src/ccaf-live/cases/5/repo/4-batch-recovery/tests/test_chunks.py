"""C5.4: a long file is cut between its functions, and nothing gets lost."""

import unittest

from recovery.chunks import chunks, split, take_apart
from recovery.request import ROOM
from tests.helpers import PULLS, small_night

LONG = PULLS[1064].source  # freight in France, 95 postal areas
MIXED = '''import os

RATE = 2


# The first one.
@staticmethod
def one():
    return _twice(RATE)


LIMIT = 9  # the helper needs it


def _twice(n):
    return min(n * 2, LIMIT)
\x0c

class Two:
    """A class is a piece too."""


async def three():
    pass
'''


def names(source: str) -> list[str]:
    return [name for name, _ in take_apart(source)[1]]


class ChunksTest(unittest.TestCase):
    def test_every_function_is_whole_and_in_exactly_one_chunk(self):
        for of in (1, 2, 3, 7, 95):
            made = chunks(LONG, of)
            self.assertEqual(len(made), of)
            self.assertEqual([name for chunk in made for name in chunk.names], names(LONG))
            for chunk in made:
                self.assertEqual(names(chunk.text), list(chunk.names))
                self.assertIn("def _price(", chunk.text)  # the helper that all of them call

    def test_a_cut_after_so_many_lines_can_go_through_a_function(self):
        lines = LONG.splitlines(keepends=True)
        half = len(lines) // 2 + 1  # the case study's `split -l`
        found = [name for text in ("".join(lines[:half]), "".join(lines[half:])) for name in self.whole(text)]
        self.assertEqual(len(names(LONG)) - len(found), 1)  # one function is whole in no chunk

    def whole(self, text: str) -> list[str]:
        """The functions of a text that are there from their first line to their return."""
        blocks = ["def " + block for block in ("\n" + text).split("\ndef ")[1:]]
        return [block[4:11] for block in blocks if block.startswith("def area_") and "    return price" in block]

    def test_constants_helpers_comments_and_decorators_stay_where_they_are_needed(self):
        top, public = take_apart(MIXED)
        self.assertEqual([name for name, _ in public], ["one", "Two", "three"])
        for part in ("import os", "RATE = 2", "LIMIT = 9", "def _twice"):
            self.assertIn(part, top)
        self.assertIn("# The first one.\n@staticmethod\ndef one", public[0][1])
        self.assertEqual("".join(sorted(top + "".join(text for _, text in public))).strip(), "".join(sorted(MIXED)).strip())

    def test_the_same_number_gives_the_same_chunks(self):
        self.assertEqual(chunks(LONG, 3), chunks(LONG, 3))
        with self.assertRaises(ValueError):
            chunks(LONG, 96)

    def test_no_cut_helps(self):
        always, never = (lambda *_: True), (lambda *_: False)
        self.assertEqual(split("def one():\n    pass\n", always), 0)
        self.assertEqual(split("def one(:", always), 0)  # not Python
        self.assertEqual(split("def one():\n    pass\n\0", always), 0)
        self.assertEqual(split(LONG, never), 0)
        self.assertEqual(split(LONG, always), 2)

    def test_every_chunk_leaves_room_for_the_answer(self):
        for window in (4000, 1_000_000):
            _, night = small_night(1064, window=4000)
            night.window = window
            made = night.in_chunks(PULLS[1064])
            self.assertTrue(made)
            for request in made.values():
                self.assertLessEqual(night.count(request), min(window, ROOM) // 2)

    def test_a_file_that_no_cut_helps_goes_to_a_person(self):
        _, night = small_night(1064, window=300)  # the top of the file alone is over half of that
        self.assertIn("no cut between two functions helps", night.next_batch().person[1064])


if __name__ == "__main__":
    unittest.main()
