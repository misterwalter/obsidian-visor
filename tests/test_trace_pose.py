#!/usr/bin/env python3
"""Tests for where the pose tracer says the hands are (media/trace_pose.py), without the tools it runs with.

    python3 tests/test_trace_pose.py
"""

import importlib.util
import os
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def tracer():
    stand_ins = {name: types.ModuleType(name) for name in ("cv2", "numpy", "rtmlib")}
    stand_ins["rtmlib"].Wholebody = stand_ins["rtmlib"].draw_skeleton = None
    spec = importlib.util.spec_from_file_location("trace_pose", os.path.join(HERE, "media", "trace_pose.py"))
    program = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, stand_ins):
        spec.loader.exec_module(program)
    return program


class HandBoxesTest(unittest.TestCase):
    def test_each_hand_is_boxed_by_its_own_points_and_no_face_or_other_hand(self):
        # In OpenPose order: 24 of the body and feet, 68 of the face, then 21 of each hand.
        person = [(400, 600)] * 24 + [(400, 300)] * 68 + [(700 + i, 400 + i) for i in range(21)] + [
            (100 + i, 350 + i) for i in range(21)]
        boxes = tracer().hand_boxes(person, [0.9] * 134, (1216, 832, 3), 0.3)
        self.assertEqual(boxes, [{"hand": "left", "x": 682, "y": 382, "w": 56, "h": 56},
                                 {"hand": "right", "x": 82, "y": 332, "w": 56, "h": 56}])

    def test_a_box_stays_in_the_picture_and_a_hand_hardly_seen_has_none(self):
        person = [(0, 0)] * 92 + [(820, 5)] * 21 + [(50, 50)] * 21
        scores = [0.9] * 113 + [0.9] * 7 + [0.1] * 14
        self.assertEqual(tracer().hand_boxes(person, scores, (1216, 832, 3), 0.3),
                         [{"hand": "left", "x": 812, "y": 0, "w": 16, "h": 13}])


if __name__ == "__main__":
    unittest.main()
