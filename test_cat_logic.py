import math
import unittest

import cat_logic as L
from cat_logic import Cat, Inputs

BOUNDS = (-1920, 0, 1920, 1080)
DT = 1 / 60


def run(cat, seconds, cursor, **kw):
    states = []
    for _ in range(round(seconds / DT)):
        cat.update(DT, Inputs(cursor, **kw))
        states.append(cat.state)
    return states


def dist(cat, cursor):
    return math.dist((cat.x, cat.y), cursor)


class CatTest(unittest.TestCase):
    def test_follows_and_keeps_distance(self):
        for scale in (1.0, 2.0):
            cat = Cat(300, 500, BOUNDS, scale)
            states = run(cat, 5, (1500, 500))
            self.assertEqual(states[0], L.RUN)
            self.assertEqual(states[-1], L.SIT)
            self.assertAlmostEqual(dist(cat, (1500, 500)), L.STOP * scale, delta=2)

    def test_faces_direction_and_reaches_negative_monitor(self):
        cat = Cat(500, 500, BOUNDS)
        run(cat, 5, (-1500, 500))
        self.assertEqual(cat.facing, -1)
        self.assertLess(cat.x, -1300)

    def test_backs_off_when_cursor_is_on_cat(self):
        cat = Cat(500, 500, BOUNDS)
        run(cat, 3, (500, 500))
        self.assertGreater(dist(cat, (500, 500)), L.NEAR)

    def test_does_not_move_inside_comfort_zone(self):
        cat = Cat(500, 500, BOUNDS)
        self.assertEqual(set(run(cat, 1, (620, 500))), {L.SIT})
        self.assertEqual((cat.x, cat.y), (500, 500))

    def test_cornered_cat_stays_in_bounds_and_stops_running(self):
        cat = Cat(1920, 1080, BOUNDS)
        states = run(cat, 3, (1900, 1060))
        self.assertEqual(states[-1], L.SIT)
        self.assertLessEqual(cat.x, 1920)
        self.assertLessEqual(cat.feet[1], 1080)

    def test_starts_on_screen_even_if_spawned_outside(self):
        cat = Cat(-2030, 500, BOUNDS)
        cat.update(DT, Inputs((-1920, 500)))
        self.assertGreaterEqual(cat.x, -1920)

    def test_click_paws_toward_cursor_then_ends(self):
        cat = Cat(500, 500, BOUNDS)
        cat.update(DT, Inputs((400, 500), clicking=True))
        self.assertEqual(cat.state, L.PAW)
        self.assertEqual(cat.facing, -1)
        self.assertEqual(run(cat, 1, (400, 500))[-1], L.SIT)

    def test_holding_button_keeps_paw_extended_then_finishes(self):
        cat = Cat(500, 500, BOUNDS)
        run(cat, 2, (620, 500), clicking=True)
        self.assertEqual((cat.state, cat.anim_time), (L.PAW, cat.paw_peak))
        run(cat, 0.3, (620, 500))
        self.assertGreater(cat.anim_time, cat.paw_peak)
        cat.update(DT, Inputs((620, 500), clicking=True))  # 收回途中再點，重新伸出
        self.assertEqual(cat.anim_time, cat.paw_peak)
        self.assertEqual(run(cat, 1, (620, 500))[-1], L.SIT)

    def test_animation_restarts_when_action_changes(self):
        cat = Cat(500, 500, BOUNDS)
        run(cat, 2, (620, 500))
        self.assertGreater(cat.anim_time, 1.9)
        cat.update(DT, Inputs((1500, 500)))
        self.assertEqual((cat.action, cat.anim_time), ("run", 0.0))

    def test_feet_stay_put_across_actions_and_typing(self):
        cat = Cat(500, 500, BOUNDS)
        feet = cat.feet
        run(cat, 1, (620, 500), clicking=True)
        run(cat, 2, (620, 500), typing=True)
        run(cat, L.SLEEP_AFTER + 1, (620, 500))
        self.assertEqual(cat.state, L.SLEEP)
        self.assertEqual(cat.feet, feet)

    def test_typing_shrinks_and_fades_then_recovers(self):
        cat = Cat(500, 500, BOUNDS)
        run(cat, 2, (620, 500), typing=True)
        self.assertAlmostEqual(cat.size, L.TYPING_SIZE, delta=0.01)
        self.assertAlmostEqual(cat.alpha, L.TYPING_ALPHA, delta=0.01)
        run(cat, 4, (620, 500))
        self.assertAlmostEqual(cat.size, 1, delta=0.01)
        self.assertAlmostEqual(cat.alpha, 1, delta=0.01)

    def test_idle_plays_sleeps_and_wakes(self):
        cat = Cat(500, 500, BOUNDS)
        self.assertEqual(run(cat, L.PLAY_AFTER + 0.5, (620, 500))[-1], L.PLAY)
        self.assertEqual(run(cat, L.SLEEP_AFTER, (620, 500))[-1], L.SLEEP)
        self.assertEqual(run(cat, 1, (621, 500))[-1], L.SLEEP)  # 1px 雜訊不吵醒
        states = run(cat, 1, (640, 500))
        self.assertEqual(states[0], L.WAKE)
        self.assertEqual(states[-1], L.SIT)

    def test_click_while_sleeping_reacts_immediately(self):
        cat = Cat(500, 500, BOUNDS)
        run(cat, L.SLEEP_AFTER + 1, (620, 500))
        cat.update(DT, Inputs((620, 500), clicking=True))
        self.assertEqual(cat.state, L.PAW)


if __name__ == "__main__":
    unittest.main()
