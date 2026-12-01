import unittest

from pages import paginate

TEXT = ("The old lighthouse keeper climbed the stairs every evening to light the great lamp, "
        "and the ships far out at sea were guided safely home by its slow turning beam.")


def words(pages):
    return [w for page in pages for line in page for w in line.split()]


class PagesTest(unittest.TestCase):
    def test_no_line_is_wider_and_no_page_taller_than_asked(self):
        pages = paginate(TEXT, 20, 3)
        self.assertGreater(len(pages), 1)
        for page in pages:
            self.assertLessEqual(len(page), 3)
            for line in page:
                self.assertLessEqual(len(line), 20)

    def test_every_word_is_kept_in_order(self):
        self.assertEqual(words(paginate(TEXT, 17, 4)), TEXT.split())

    def test_lines_break_between_words_and_are_filled(self):
        pages = paginate("aaa bbb ccc ddd", 7, 10)
        self.assertEqual(pages, [["aaa bbb", "ccc ddd"]])

    def test_a_short_text_is_one_page(self):
        self.assertEqual(paginate("hello world", 40, 10), [["hello world"]])

    def test_a_blank_line_between_paragraphs_is_an_empty_line(self):
        pages = paginate("first paragraph\n\nsecond one", 40, 10)
        self.assertEqual(pages, [["first paragraph", "", "second one"]])

    def test_a_page_never_begins_with_an_empty_line(self):
        pages = paginate("one two\n\nthree four\n\nfive six", 20, 1)
        for page in pages:
            self.assertNotEqual(page[0], "")

    def test_pages_are_filled_before_the_next_begins(self):
        pages = paginate(" ".join(["word"] * 30), 9, 4)
        self.assertTrue(all(len(p) == 4 for p in pages[:-1]))
