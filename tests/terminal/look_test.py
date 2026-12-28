"""The look of lumen-terminal: what is kept, what the settings window sets, and what the effects paint. On Xvfb."""
import json, os, sys, unittest
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
import cairo
from gi.repository import Gdk, GLib, Gtk

import lumen_store as store
import lumen_terminal_look as looks
from lumen_terminal_prefs import Prefs
from lumen_theme import theme


def spin(ms=80):
    done = []
    GLib.timeout_add(ms, lambda: done.append(1))
    while not done:
        Gtk.main_iteration()


def walk(w, found):
    if w.get_name():
        found[w.get_name()] = w
    if isinstance(w, Gtk.Container):
        w.forall(walk, found)
    return found


class App:
    def __init__(self):
        self.changes, self.colours = 0, theme()
        self.look = looks.Look(self.count)

    def count(self):
        self.changes += 1


class LookTest(unittest.TestCase):
    def setUp(self):
        if os.path.exists(store.PATH):
            os.unlink(store.PATH)
        self.app = App()

    def kept(self):
        with open(store.PATH) as f:
            return json.load(f)["terminal"]

    def test_kept_and_read_again(self):
        self.app.look.update({"outline": True, "outline-color": "#ff0000", "size": 15})
        self.app.look.save()
        self.assertEqual(self.kept(), {"/outline": True, "/outline-color": "#ff0000", "/size": 15})
        again = looks.Look(lambda: None)
        self.assertEqual((again["outline"], again["outline-color"], again["size"]), (True, "#ff0000", 15))

    def test_a_drag_is_written_once(self):
        for n in range(10, 30):
            self.app.look.update({"size": n})
        self.assertFalse(os.path.exists(store.PATH))
        spin(600)
        self.assertEqual(self.kept(), {"/size": 29})

    def test_nonsense_in_the_file_is_the_default(self):
        store.set("terminal", "/outline-color", "string", "no colour")
        store.set("terminal", "/outline-width", "int", 999)
        store.set("terminal", "/scheme", "string", "gone")
        store.set("terminal", "/glow", "string", "maybe")
        look = looks.Look(lambda: None)
        self.assertEqual((look["outline-color"], look["outline-width"], look["scheme"], look["glow"]),
                         ("#000000", 5, "theme", False))

    def test_styles_are_valid_and_leave_the_font(self):
        self.app.look.update({"font": "Some Mono", "vignette": True})
        for name, values in looks.STYLES.items():
            self.app.look.style(name)
            for k, v in values.items():
                self.assertEqual(self.app.look[k], v, name)
            self.assertEqual(self.app.look["font"], "Some Mono")
        self.app.look.style("plain")
        self.assertFalse(self.app.look.effects())

    def test_schemes_have_sixteen_colours(self):
        for name, (_n, *colours, palette) in looks.SCHEMES.items():
            self.assertEqual(len(palette.split()), 16, name)
            for c in colours + palette.split():
                self.assertTrue(Gdk.RGBA().parse(c), name)

    def test_the_window_sets_and_shows(self):
        w = Prefs(self.app, None)
        w.show()
        named = walk(w, {})
        for key in looks.DEFAULTS:      # everything there is to set is in it
            self.assertIn(key, named)
        look = self.app.look
        self.assertFalse(self.app.changes, "opening it changes nothing")
        self.assertFalse(named["more:outline"].get_reveal_child())
        named["outline"].set_active(True)
        self.assertTrue(look["outline"] and named["more:outline"].get_reveal_child())
        named["outline-width"].set_value(4)
        self.assertEqual(look["outline-width"], 4)
        named["scheme"].set_active_id("matrix")
        self.assertEqual(look.colours(self.app.colours)[0], "#39ff14")
        named["own-opacity"].set_active(True)
        self.assertEqual(look["opacity"], round(float(self.app.colours["glass"]) * 100))
        named["opacity"].set_value(40)
        self.assertEqual(look["opacity"], 40)
        named["own-opacity"].set_active(False)
        self.assertEqual(look["opacity"], -1)
        named["style:subtitles"].clicked()
        self.assertTrue(named["shadow"].get_active() and look["scheme"] == "theme")
        named["reset"].clicked()
        self.assertEqual(look.values, looks.DEFAULTS)
        if os.environ.get("SHOTS"):
            named["style:night-city"].clicked()
            for page in ("styles", "text", "colours", "effects"):
                w.stack.set_visible_child_name(page)
                spin(500)
                g = w.get_window()
                Gdk.pixbuf_get_from_window(g, 0, 0, g.get_width(), g.get_height()).savev(
                    "%s/terminal-%s.png" % (os.environ["SHOTS"], page), "png", [], [])
        w.destroy()

    def test_a_pressed_button_shows(self):
        w = Prefs(self.app, None)
        w.present()
        spin(300)
        b = walk(w, {})["style:neon"]

        def drawn(state):
            b.set_state_flags(state, True)
            spin(400)       # the theme's transitions
            size = b.get_allocation()
            image = cairo.ImageSurface(cairo.FORMAT_ARGB32, size.width, size.height)
            b.draw(cairo.Context(image))
            image.flush()
            b.unset_state_flags(state)
            return bytes(image.get_data())
        for also in Gtk.StateFlags.NORMAL, Gtk.StateFlags.CHECKED:      # that one is on the accent
            hover = drawn(Gtk.StateFlags.PRELIGHT | also)
            self.assertNotEqual(drawn(Gtk.StateFlags.PRELIGHT | Gtk.StateFlags.ACTIVE | also), hover)
        w.destroy()

    def test_lumens_own_letters_unless_it_has_its(self):
        import lumen_theme
        look = self.app.look
        look.lumen = lumen_theme.letters({"textOutline": "yes", "textOutlineColor": "#ff0000", "textOutlineWidth": "3"})
        now = look.drawn()
        self.assertEqual((now["outline"], now["outline-color"], now["outline-width"], now["shadow"]),
                         (True, "#ff0000", 3, False))
        self.assertTrue(look.effects())
        look.update({"shadow": True})
        self.assertFalse(look.drawn()["outline"])
        look.update({"shadow": False, "lumen": False})
        self.assertFalse(look.effects())

    def painted(self, **values):
        """How many pixels there are of each colour with these settings: a white text on blue."""
        self.app.look.reset()
        self.app.look.update({k.replace("_", "-"): v for k, v in values.items()})
        win = Gtk.OffscreenWindow()
        term = looks.Letters(self.app.look)
        term.set_size_request(300, 100)
        ground = looks.rgba("#0000ff")
        term.set_colors(looks.rgba("#ffffff"), ground, [looks.rgba(c) for c in looks.PALETTE])
        term.set_font(self.app.look.font(2))
        term.restyle(ground)
        win.add(term)
        win.show_all()
        term.feed(b"\x1b[?25lHola")
        spin(300)
        s = win.get_surface()
        image = cairo.ImageSurface(cairo.FORMAT_RGB24, 300, 100)
        c = cairo.Context(image)
        c.set_source_surface(s, 0, 0)
        c.paint()
        image.flush()
        data, count = bytes(image.get_data()), {}
        for i in range(0, len(data), 4):
            p = data[i + 2], data[i + 1], data[i]
            count[p] = count.get(p, 0) + 1
        win.destroy()
        return count

    def test_effects_paint(self):
        plain = self.painted()
        white, blue, red = (255, 255, 255), (0, 0, 255), (255, 0, 0)
        self.assertGreater(plain.get(white, 0), 50)
        self.assertNotIn(red, plain)
        thin = self.painted(outline=True, outline_color="#ff0000", outline_width=1)
        thick = self.painted(outline=True, outline_color="#ff0000", outline_width=4)
        self.assertGreater(thin.get(red, 0), 50)
        self.assertGreater(thick[red], thin[red] * 1.5)
        self.assertEqual(thick.get(white), plain[white], "the letters stay whole")
        for effect in looks.EFFECTS:
            some = self.painted(**{effect: True})
            self.assertLess(some.get(blue, 0), plain[blue], effect)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
