"""Tests of helpers.py, the functions that the games share."""

import json
import math
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pgpuzzles import helpers
from pgpuzzles.helpers import (
    create_round_rect, create_star, ease, enable_dpi_awareness, get_key, get_monitor, get_system_theme,
    get_text_color, load_progress, mix_color, pick_font_family, set_text_scaling, set_title_bar,
)


def press(keysym, keycode):
    """Returns a key event with only the fields that get_key() reads."""
    return SimpleNamespace(keysym=keysym, keycode=keycode)


class TestMixColor(unittest.TestCase):
    def test_zero_gives_the_first_color(self):
        self.assertEqual(mix_color("#000000", "#ffffff", 0), "#000000")
        self.assertEqual(mix_color("#102030", "#ffffff", 0), "#102030")

    def test_one_gives_the_other_color(self):
        self.assertEqual(mix_color("#000000", "#ffffff", 1), "#ffffff")

    def test_half_is_in_the_middle(self):
        self.assertEqual(mix_color("#000000", "#ffffff", 0.5), "#808080")

    def test_each_channel_moves_alone(self):
        self.assertEqual(mix_color("#ff0000", "#0000ff", 0.5), "#800080")


class TestGetKey(unittest.TestCase):
    def test_keys_are_named_in_lowercase(self):
        self.assertEqual(get_key(press("Left", 37)), "left")
        self.assertEqual(get_key(press("Return", 13)), "return")
        self.assertEqual(get_key(press("Shift_L", 16)), "shift_l")
        self.assertEqual(get_key(press("U", 85)), "u")
        self.assertEqual(get_key(press("U", 0)), "u")

    def test_letter_keys_work_with_a_greek_layout_on_windows(self):
        cases = (("Greek_theta", 85, "u"), ("Greek_eta", 72, "h"), ("Greek_tau", 84, "t"),
                 ("Greek_pi", 80, "p"), ("Greek_psi", 67, "c"), ("Greek_phi", 70, "f"))
        with mock.patch.object(helpers.sys, "platform", "win32"):
            for keysym, keycode, key in cases:
                self.assertEqual(get_key(press(keysym, keycode)), key)

    def test_the_keysym_is_used_with_a_greek_layout_elsewhere(self):
        with mock.patch.object(helpers.sys, "platform", "linux"):
            self.assertEqual(get_key(press("Greek_theta", 85)), "greek_theta")
            self.assertEqual(get_key(press("U", 85)), "u")

    def test_keys_that_are_not_letters_keep_their_name_on_windows(self):
        with mock.patch.object(helpers.sys, "platform", "win32"):
            self.assertEqual(get_key(press("Left", 37)), "left")
            self.assertEqual(get_key(press("Return", 13)), "return")
            # The codes just outside A to Z are not letters.
            self.assertEqual(get_key(press("Foo", ord("A") - 1)), "foo")
            self.assertEqual(get_key(press("Foo", ord("Z") + 1)), "foo")
            self.assertEqual(get_key(press("Greek_alpha", ord("A"))), "a")
            self.assertEqual(get_key(press("Greek_omega", ord("Z"))), "z")

    def test_the_enter_key_of_the_number_pad_is_return(self):
        for platform in ("linux", "darwin", "win32"):
            with mock.patch.object(helpers.sys, "platform", platform):
                self.assertEqual(get_key(press("KP_Enter", 13)), "return", platform)


class TestLoadProgress(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "progress.json"

    def read(self, text):
        """Saves text in the file and returns what load_progress() makes of it."""
        self.path.write_text(text, encoding="utf-8")
        return load_progress(self.path)

    def test_a_missing_file_gives_an_empty_dictionary(self):
        self.assertEqual(load_progress(self.path), {})

    def test_a_folder_instead_of_a_file_gives_an_empty_dictionary(self):
        self.path.mkdir()
        self.assertEqual(load_progress(self.path), {})

    def test_a_damaged_file_gives_an_empty_dictionary(self):
        for text in ("", "not json", "{", '{"level": 3'):
            self.assertEqual(self.read(text), {}, text)

    def test_a_file_that_is_not_utf8_gives_an_empty_dictionary(self):
        self.path.write_bytes(b"\xff\xfe\x00")
        self.assertEqual(load_progress(self.path), {})

    def test_a_file_that_is_not_a_dictionary_gives_an_empty_dictionary(self):
        for text in ("[1]", "[1, 2]", "3", '"x"', "null", "true"):
            self.assertEqual(self.read(text), {}, text)

    def test_a_good_file_is_returned_as_it_is(self):
        self.assertEqual(self.read('{"level": 3}'), {"level": 3})
        saved = {"level": 3, "theme": "dark", "stars": {"1": 2, "3": 1}}
        self.assertEqual(self.read(json.dumps(saved)), saved)

    def test_a_level_that_is_not_a_whole_number_is_left_out(self):
        for text in ('{"level": 2.5}', '{"level": 3.0}', '{"level": true}', '{"level": "3"}', '{"level": null}',
                     '{"level": [1]}'):
            self.assertNotIn("level", self.read(text), text)
        self.assertEqual(self.read('{"level": 4}')["level"], 4)

    def test_stars_that_are_not_a_dictionary_are_left_out(self):
        for text in ('{"stars": 3}', '{"stars": [1, 2]}', '{"stars": []}', '{"stars": "abc"}', '{"stars": null}'):
            self.assertEqual(self.read(text), {}, text)

    def test_only_whole_stars_from_1_to_3_by_level_are_kept(self):
        text = '{"stars": {"1": 3, "2": 0, "3": 4, "4": 2.0, "5": "2", "x": 2, "6": true, "7": 1, "8": 2.5}}'
        self.assertEqual(self.read(text), {"stars": {"1": 3, "7": 1}})

    def test_stars_with_nothing_to_keep_stay_an_empty_dictionary(self):
        self.assertEqual(self.read('{"stars": {"1": 0, "2": 1.0}}'), {"stars": {}})

    def test_a_file_nested_too_deep_gives_an_empty_dictionary(self):
        self.assertEqual(self.read("[" * 100000), {})
        self.assertEqual(self.read('{"a": ' * 100000), {})

    def test_stars_of_a_level_not_written_in_the_digits_0_to_9_are_left_out(self):
        # An Arabic-Indic 3, a superscript 2 and a full-width 7 are digits to Python, but not levels.
        text = '{"stars": {"1": 3, "\\u0663": 2, "\\u00b2": 1, "\\uff17": 3}}'
        self.assertEqual(self.read(text), {"stars": {"1": 3}})

    def test_a_number_too_big_for_a_float_is_left_out(self):
        self.assertEqual(self.read('{"stars": {"1": 1e999}}'), {"stars": {}})

    def test_the_wrong_values_go_and_the_others_stay(self):
        text = '{"level": "7", "theme": "light", "stars": {"1": 2, "x": 3}, "board": 3}'
        self.assertEqual(self.read(text), {"theme": "light", "stars": {"1": 2}, "board": 3})
        self.assertEqual(self.read('{"level": 7, "stars": [1, 2]}'), {"level": 7})


class TestEase(unittest.TestCase):
    def test_it_starts_at_0_and_ends_at_1(self):
        self.assertEqual(ease(0), 0)
        self.assertEqual(ease(1), 1)
        self.assertEqual(ease(0.5), 0.5)

    def test_it_stays_inside_0_and_1(self):
        self.assertEqual(ease(-3), 0)
        self.assertEqual(ease(7), 1)

    def test_it_rises_and_is_slow_at_the_ends(self):
        values = [ease(i / 10) for i in range(11)]
        self.assertEqual(values, sorted(values))
        self.assertLess(ease(0.1), 0.1)
        self.assertGreater(ease(0.9), 0.9)


class TestGetTextColor(unittest.TestCase):
    def test_dark_colors_get_white_text(self):
        for color in ("#000000", "#101830", "#0000ff", "#8b0000", "#808080"):
            self.assertEqual(get_text_color(color), "#ffffff", color)

    def test_light_colors_get_black_text(self):
        for color in ("#ffffff", "#ffff00", "#00ff00", "#dddddd", "#909090", "#959595"):
            self.assertEqual(get_text_color(color), "#000000", color)


class TestShapes(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.canvas = tk.Canvas(self.root, width=200, height=200)

    def test_round_rect_is_a_smooth_polygon_with_the_given_options(self):
        item = create_round_rect(self.canvas, 10, 20, 110, 80, 8, fill="#123456", tags="box")
        self.assertEqual(self.canvas.type(item), "polygon")
        self.assertEqual(self.canvas.itemcget(item, "fill"), "#123456")
        self.assertEqual(self.canvas.find_withtag("box"), (item,))
        self.assertTrue(self.root.tk.getboolean(self.canvas.itemcget(item, "smooth")))

    def test_round_rect_stays_inside_the_rectangle_and_touches_its_sides(self):
        item = create_round_rect(self.canvas, 10, 20, 110, 80, 8)
        coords = self.canvas.coords(item)
        xs, ys = coords[0::2], coords[1::2]
        self.assertEqual((min(xs), max(xs), min(ys), max(ys)), (10, 110, 20, 80))
        # The corners are cut: the corner points are not alone, and the sides start r in from them.
        for point in ((18, 20), (102, 20), (110, 28), (110, 72), (102, 80), (18, 80), (10, 72), (10, 28)):
            self.assertIn(point, list(zip(xs, ys)))

    def test_star_has_five_points_and_five_dents(self):
        item = create_star(self.canvas, 100, 100, 40, "#ffcc00", tags="star")
        self.assertEqual(self.canvas.type(item), "polygon")
        self.assertEqual(self.canvas.find_withtag("star"), (item,))
        coords = self.canvas.coords(item)
        self.assertEqual(len(coords), 20)
        reaches = [math.hypot(x - 100, y - 100) for x, y in zip(coords[0::2], coords[1::2])]
        self.assertEqual([round(r) for r in reaches[0::2]], [40] * 5)
        self.assertEqual([round(r) for r in reaches[1::2]], [20] * 5)

    def test_star_points_up_and_has_the_color_of_the_fill_and_the_outline(self):
        item = create_star(self.canvas, 100, 100, 40, "#ffcc00")
        x, y = self.canvas.coords(item)[:2]
        self.assertAlmostEqual(x, 100)
        self.assertAlmostEqual(y, 60)
        self.assertEqual(self.canvas.itemcget(item, "fill"), "#ffcc00")
        self.assertEqual(self.canvas.itemcget(item, "outline"), "#ffcc00")

    def test_pick_font_family_gives_an_installed_font_or_helvetica(self):
        family = pick_font_family(self.root)
        self.assertIsInstance(family, str)
        self.assertTrue(family == "Helvetica" or family in helpers.tkfont.families(self.root))

    def test_pick_font_family_takes_the_first_of_the_list_that_is_installed(self):
        with mock.patch.object(helpers.tkfont, "families", return_value=("Cantarell", "Ubuntu", "Other")):
            self.assertEqual(pick_font_family(self.root), "Ubuntu")
        with mock.patch.object(helpers.tkfont, "families", return_value=("Other",)):
            self.assertEqual(pick_font_family(self.root), "Helvetica")

    def test_text_is_as_large_as_its_font_says_after_the_text_scaling_is_set(self):
        family = pick_font_family(self.root)
        set_text_scaling(self.root, family)
        text = "Turn the mirrors to light every target."
        drawn = helpers.tkfont.Font(root=self.root, family=family, size=-60, weight="bold").measure(text)
        exact = self.root.tk.call("font", "measure", f"-*-{family}-bold-r-normal--60-*-*-*-*-*-*-*", text)
        self.assertAlmostEqual(drawn / exact, 1, delta=0.02)


class LinuxTk:
    """The parts of Tk on Linux that set_text_scaling() uses, with the resolutions of desktop and screen.

    With keeps_pixels=True it leaves a font size in pixels as it is, as the Tk of Ubuntu 24.04 does.
    """

    def __init__(self, desktop, screen=96, keeps_pixels=False):
        self.desktop = desktop
        self.scaling = screen / 72
        self.keeps_pixels = keeps_pixels

    def call(self, *words):
        if words == ("tk", "windowingsystem"):
            return "x11"
        if words[:2] == ("tk", "scaling"):
            if len(words) == 3:
                self.scaling = words[2]
            return self.scaling
        font, text = words[2:]
        in_old_notation = isinstance(font, str)
        points = 100 / self.scaling
        pixels = 100 if in_old_notation or self.keeps_pixels else points * self.desktop / 72
        return round(len(text) * pixels / 2)


class TestTextScaling(unittest.TestCase):
    def test_tk_gets_the_resolution_of_the_desktop(self):
        for desktop, screen in ((192, 96), (120, 96), (96, 96), (96, 109)):
            tk_there = LinuxTk(desktop, screen)
            set_text_scaling(SimpleNamespace(tk=tk_there), "Ubuntu")
            self.assertAlmostEqual(tk_there.scaling, desktop / 72, delta=0.01, msg=(desktop, screen))

    def test_a_tk_that_keeps_the_pixels_stays_as_it_is(self):
        tk_there = LinuxTk(192, keeps_pixels=True)
        set_text_scaling(SimpleNamespace(tk=tk_there), "Ubuntu")
        self.assertAlmostEqual(tk_there.scaling, 96 / 72)

    def test_windows_and_macos_are_left_alone(self):
        for system in ("win32", "aqua"):
            root = mock.Mock()
            root.tk.call.return_value = system
            set_text_scaling(root, "Segoe UI")
            root.tk.call.assert_called_once_with("tk", "windowingsystem")


class TestGetMonitor(unittest.TestCase):
    ONE = "Monitors: 1\n 0: +*HDMI-1 1920/527x1080/296+0+0  HDMI-1\n"
    TWO = ("Monitors: 2\n 0: +*HDMI-1 1920/527x1080/296+0+0  HDMI-1\n"
           " 1: +DP-1 2560/597x1440/336+1920+0  DP-1\n")

    def make_root(self, pointer=(5, 5)):
        return SimpleNamespace(winfo_screenwidth=lambda: 4480, winfo_screenheight=lambda: 1440,
                               winfo_pointerxy=lambda: pointer)

    def run_xrandr(self, root, output):
        with mock.patch.object(helpers.sys, "platform", "linux"), \
                mock.patch.object(helpers.subprocess, "run", return_value=SimpleNamespace(stdout=output)) as run:
            result = get_monitor(root)
        self.assertEqual(run.call_args[0][0], ["xrandr", "--listactivemonitors"])
        return result

    def test_one_monitor_is_returned_with_its_place_and_size(self):
        self.assertEqual(self.run_xrandr(self.make_root(), self.ONE), (0, 0, 1920, 1080))

    def test_the_monitor_under_the_pointer_of_two_is_returned(self):
        self.assertEqual(self.run_xrandr(self.make_root((100, 100)), self.TWO), (0, 0, 1920, 1080))
        self.assertEqual(self.run_xrandr(self.make_root((1920, 0)), self.TWO), (1920, 0, 2560, 1440))
        self.assertEqual(self.run_xrandr(self.make_root((4479, 1439)), self.TWO), (1920, 0, 2560, 1440))

    def test_the_first_monitor_is_returned_when_the_pointer_is_on_none(self):
        self.assertEqual(self.run_xrandr(self.make_root((9000, 9000)), self.TWO), (0, 0, 1920, 1080))

    def test_the_whole_desktop_is_returned_when_xrandr_fails(self):
        root = self.make_root()
        for error in (FileNotFoundError("xrandr"), subprocess.TimeoutExpired("xrandr", 2),
                      subprocess.CalledProcessError(1, "xrandr")):
            with mock.patch.object(helpers.sys, "platform", "linux"), \
                    mock.patch.object(helpers.subprocess, "run", side_effect=error):
                self.assertEqual(get_monitor(root), (0, 0, 4480, 1440))

    def test_the_whole_desktop_is_returned_when_xrandr_says_nothing_useful(self):
        for output in ("", "Monitors: 0\n", "garbage"):
            self.assertEqual(self.run_xrandr(self.make_root(), output), (0, 0, 4480, 1440), output)

    def test_the_whole_desktop_is_returned_without_asking_off_linux(self):
        for platform in ("win32", "darwin"):
            with mock.patch.object(helpers.sys, "platform", platform), \
                    mock.patch.object(helpers.subprocess, "run") as run:
                self.assertEqual(get_monitor(self.make_root()), (0, 0, 4480, 1440))
            run.assert_not_called()


class TestSystem(unittest.TestCase):
    def test_title_bar_is_left_alone_off_windows(self):
        root = mock.Mock()
        with mock.patch.object(helpers.sys, "platform", "linux"):
            set_title_bar(root, True)
            set_title_bar(root, False)
        self.assertEqual(root.mock_calls, [])

    def test_title_bar_asks_windows_for_the_dark_mode_and_tries_the_old_number_next(self):
        root = mock.Mock()
        root.wm_frame.return_value = "0x1f"
        windll = mock.Mock()
        windll.dwmapi.DwmSetWindowAttribute.side_effect = [1, 0]
        with mock.patch.object(helpers.sys, "platform", "win32"), \
                mock.patch.object(helpers.ctypes, "windll", windll, create=True):
            set_title_bar(root, True)
        calls = windll.dwmapi.DwmSetWindowAttribute.call_args_list
        self.assertEqual([call[0][1] for call in calls], [20, 19])
        self.assertEqual(calls[0][0][0], 0x1f)
        self.assertEqual(calls[0][0][2]._obj.value, 1)

    def test_title_bar_stops_after_the_first_number_that_works(self):
        root = mock.Mock()
        root.wm_frame.return_value = "0x1f"
        windll = mock.Mock()
        windll.dwmapi.DwmSetWindowAttribute.return_value = 0
        with mock.patch.object(helpers.sys, "platform", "win32"), \
                mock.patch.object(helpers.ctypes, "windll", windll, create=True):
            set_title_bar(root, False)
        calls = windll.dwmapi.DwmSetWindowAttribute.call_args_list
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0][2]._obj.value, 0)

    def test_title_bar_survives_a_failing_call(self):
        root = mock.Mock()
        root.wm_frame.return_value = "not a number"
        with mock.patch.object(helpers.sys, "platform", "win32"):
            set_title_bar(root, True)

    def test_the_theme_is_dark_off_windows(self):
        for platform in ("linux", "darwin"):
            with mock.patch.object(helpers.sys, "platform", platform):
                self.assertEqual(get_system_theme(), "dark")

    def test_the_theme_is_read_from_the_registry_on_windows(self):
        winreg = mock.MagicMock()
        for light, theme in ((1, "light"), (0, "dark")):
            winreg.QueryValueEx.return_value = (light, 4)
            with mock.patch.object(helpers.sys, "platform", "win32"), \
                    mock.patch.dict(sys.modules, {"winreg": winreg}):
                self.assertEqual(get_system_theme(), theme)

    def test_the_theme_is_dark_on_windows_when_the_registry_has_no_answer(self):
        winreg = mock.MagicMock()
        winreg.OpenKey.side_effect = OSError
        with mock.patch.object(helpers.sys, "platform", "win32"), \
                mock.patch.dict(sys.modules, {"winreg": winreg}):
            self.assertEqual(get_system_theme(), "dark")

    def test_dpi_awareness_does_nothing_off_windows(self):
        with mock.patch.object(helpers.sys, "platform", "linux"), \
                mock.patch.object(helpers.ctypes, "windll", create=True) as windll:
            enable_dpi_awareness()
        self.assertEqual(windll.mock_calls, [])

    def test_dpi_awareness_asks_windows_and_survives_a_failure(self):
        windll = mock.Mock()
        with mock.patch.object(helpers.sys, "platform", "win32"), \
                mock.patch.object(helpers.ctypes, "windll", windll, create=True):
            enable_dpi_awareness()
            windll.shcore.SetProcessDpiAwareness.assert_called_once_with(1)
            windll.shcore.SetProcessDpiAwareness.side_effect = OSError
            enable_dpi_awareness()


if __name__ == "__main__":
    unittest.main()
