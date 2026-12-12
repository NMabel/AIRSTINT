import unittest
from pathlib import Path

import single_instance as si

EXE = str(Path(__file__).resolve().parent.parent / 'AIRSTINT.exe')


def proc(pid, ppid, path=EXE):
    return {'pid': pid, 'ppid': ppid, 'path': path}


# one-file launchers are two processes each (stub + the real one), and the real one starts a bridge (stub + real)
TREE = [proc(1, 0, r'C:\Windows\explorer.exe'),
        proc(10, 1), proc(11, 10), proc(12, 11), proc(13, 12),        # copy A: stub, app, bridge stub, bridge
        proc(20, 1), proc(21, 20),                                    # copy B: stub, app
        proc(30, 1, r'C:\Games\other.exe'), proc(31, 1, r'C:\Other\AIRSTINT.exe')]


class FindingTests(unittest.TestCase):
    def test_my_family_is_my_stub_me_and_my_bridge(self):
        self.assertEqual(si.family(TREE, 21), {20, 21})
        self.assertEqual(si.family(TREE, 11), {10, 11, 12, 13})

    def test_the_other_copy_is_found_including_its_bridge_but_nothing_else(self):
        self.assertEqual(si.others(TREE, 21), [10, 11, 12, 13])
        self.assertEqual(si.others(TREE, 11), [20, 21])

    def test_other_programs_and_other_installs_are_left_alone(self):
        found = si.others(TREE, 21)
        self.assertNotIn(30, found)
        self.assertNotIn(31, found)                                   # an AIRSTINT.exe somewhere else is a different program

    def test_no_other_copy_means_nothing_to_do(self):
        self.assertEqual(si.others([proc(1, 0, 'x.exe'), proc(20, 1), proc(21, 20)], 21), [])

    def test_unknown_own_program_closes_nothing(self):
        self.assertEqual(si.others([proc(21, 1, '')], 21), [])
        self.assertEqual(si.others(TREE, 999), [])

    def test_paths_compare_without_regard_to_case(self):
        tree = [proc(1, 0, 'e.exe'), proc(5, 1, EXE.upper()), proc(6, 1, EXE.lower())]
        self.assertEqual(si.others(tree, 6), [5])


class ClosingTests(unittest.TestCase):
    def run_close(self, stubborn=()):
        state = {'alive': {10, 11}, 'posted': None, 'ended': [], 'now': 0.0}

        def post_close(pids):
            state['posted'] = list(pids)
            state['alive'] -= {p for p in pids if p not in stubborn}     # polite ones leave at once

        def terminate(pid):
            state['ended'].append(pid)
            state['alive'].discard(pid)

        def sleep(seconds): state['now'] += seconds
        forced = si.close_others([10, 11], post_close, lambda p: p in state['alive'], terminate, wait=2, sleep=sleep, clock=lambda: state['now'])
        return forced, state

    def test_polite_copies_are_asked_and_nothing_is_forced(self):
        forced, state = self.run_close()
        self.assertEqual((forced, state['ended'], state['posted']), ([], [], [10, 11]))

    def test_only_a_copy_that_ignores_the_request_is_ended(self):
        forced, state = self.run_close(stubborn={11})
        self.assertEqual((forced, state['ended']), ([11], [11]))
        self.assertFalse(state['alive'])

    def test_the_request_comes_before_any_ending(self):
        order = []
        si.close_others([5], lambda p: order.append('ask'), lambda p: bool(order) and order[-1] == 'ask' or False,
                        lambda p: order.append('end'), wait=.3, sleep=lambda s: None, clock=iter([0, 0, .1, .5, .5, 9, 9]).__next__)
        self.assertEqual(order[0], 'ask')


class ResolveTests(unittest.TestCase):
    def test_nothing_running_means_no_question(self):
        original = si.other_copies
        si.other_copies = lambda: []
        try:
            self.assertTrue(si.resolve(lambda n: self.fail('asked with nothing to ask about')))
        finally:
            si.other_copies = original

    def test_saying_no_keeps_the_other_copy_and_stops_this_one(self):
        original = si.other_copies
        si.other_copies = lambda: [10, 11]
        try:
            self.assertFalse(si.resolve(lambda n: False))
        finally:
            si.other_copies = original

    def test_running_from_source_never_touches_anything(self):
        self.assertEqual(si.other_copies(), [])                       # not frozen under the test runner


if __name__ == '__main__':
    unittest.main()
