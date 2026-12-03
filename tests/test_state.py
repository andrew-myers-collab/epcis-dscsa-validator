import json
import unittest

from epcisval import rules, samples
from epcisval.ids import canonical
from epcisval.parse import parse_text, parse_time
from tests.util import agg, com, good_events, item, sscc


def state(events):
    return rules.replay(parse_text(json.dumps(samples.document(events)), "s.json")[0])


K = canonical


class StateTests(unittest.TestCase):
    def test_add_sets_parent(self):
        st = state([com(1, 1, 2), agg(2, "ADD", sscc(1), [item(1), item(2)])])
        self.assertEqual(st.parent[K(item(1))], K(sscc(1)))
        self.assertEqual(st.children[K(sscc(1))], {K(item(1)), K(item(2))})

    def test_delete_with_children(self):
        st = state([com(1, 1, 2), agg(2, "ADD", sscc(1), [item(1), item(2)]),
                    agg(3, "DELETE", sscc(1), [item(1)])])
        self.assertNotIn(K(item(1)), st.parent)
        self.assertEqual(st.parent[K(item(2))], K(sscc(1)))

    def test_delete_without_children_clears_all(self):
        st = state([com(1, 1, 2), agg(2, "ADD", sscc(1), [item(1), item(2)]), agg(3, "DELETE", sscc(1), [])])
        self.assertEqual(st.parent, {})
        self.assertFalse(st.children.get(K(sscc(1))))

    def test_hierarchy_at_two_times(self):
        events = good_events()
        before = rules.replay(events, parse_time("2026-03-03T00:00:00Z"))
        after = rules.replay(events, parse_time("2026-03-05T00:00:00Z"))
        self.assertEqual(before.parent[K(sscc(1))], K(sscc(100)))
        self.assertNotIn(K(sscc(1)), after.parent)            # pallet unpacked on receipt
        self.assertEqual(after.parent[K(item(1))], K(sscc(1)))  # cases still hold items
        self.assertEqual(after.location[K(item(1))], K(samples.LOC2))


if __name__ == "__main__":
    unittest.main()
