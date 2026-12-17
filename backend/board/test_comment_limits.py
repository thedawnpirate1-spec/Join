from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from .comment_limits import retry_seconds


class CommentLimitTests(SimpleTestCase):
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)

    def wait(self, history, recipients=0):
        events = [(self.now - timedelta(seconds=age), count) for age, count in history]
        return retry_seconds(events, recipients, self.now)

    def test_reject_invalid_recipient_counts(self):
        for count in (-1, 101):
            with self.assertRaises(ValueError):
                self.wait([], count)

    def test_twentieth_post_fits_and_oldest_slot_expires_exactly_at_sixty(self):
        recent = [(1, 0)] * 19
        self.assertEqual(self.wait(recent), 0)
        self.assertEqual(self.wait(recent + [(59.99, 0)]), 1)
        self.assertEqual(self.wait(recent + [(60, 0)]), 0)

    def test_two_hundred_deliveries_allow_plain_comments(self):
        history = [(12, 100), (41.5, 100)]
        self.assertEqual(self.wait(history[:1], 100), 0)
        self.assertEqual(self.wait(history, 0), 0)
        self.assertEqual(self.wait(history, 1), 19)
        self.assertEqual(self.wait([(60, 100), (12, 100)], 1), 0)

    def test_wait_until_both_budgets_fit_the_entire_post(self):
        history = [(55, 10), (40, 90), (5, 100)] + [(3, 0)] * 17
        self.assertEqual(self.wait(history, 10), 5)
        self.assertEqual(self.wait(history, 11), 20)
        self.assertEqual(self.wait(history, 100), 20)
