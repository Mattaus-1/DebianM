"""Interactive volume slider opened from Waybar."""
from gi.repository import Gtk, Gdk, GLib, GtkLayerShell
import json


class VolumePopup:
    def __init__(self, command, status, reload_css):
        self.command, self.status, self.reload_css = command, status, reload_css
        self.updating = False
        self.pending = None
        self.hide_timer = None
        self.window = Gtk.Window()
        self.window.set_name('volume-popup')
        GtkLayerShell.init_for_window(self.window)
        GtkLayerShell.set_namespace(self.window, 'volume-popup')
        GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
        GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.ON_DEMAND)
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(self.window, edge, True)
        GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.TOP, 48)
        GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.RIGHT, 20)
        GtkLayerShell.set_exclusive_zone(self.window, -1)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for setter in (box.set_margin_top, box.set_margin_bottom): setter(14)
        for setter in (box.set_margin_start, box.set_margin_end): setter(16)
        row = Gtk.Box(spacing=10)
        self.mute = Gtk.Button()
        self.mute.set_relief(Gtk.ReliefStyle.NONE)
        self.mute.connect('clicked', self.toggle_mute)
        self.mute.set_tooltip_text('Ativar/desativar mudo')
        row.pack_start(self.mute, False, False, 0)
        title = Gtk.Label(label='Volume'); title.set_xalign(0)
        row.pack_start(title, True, True, 0)
        self.percent = Gtk.Label()
        row.pack_start(self.percent, False, False, 0)
        close = Gtk.Button.new_from_icon_name('window-close-symbolic', Gtk.IconSize.MENU)
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_tooltip_text('Fechar')
        close.connect('clicked', lambda *_: self.hide())
        row.pack_end(close, False, False, 0)
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.scale.set_draw_value(False)
        self.scale.set_size_request(240, 22)
        self.scale.connect('value-changed', self.changed)
        box.pack_start(row, False, False, 0)
        box.pack_start(self.scale, False, False, 0)
        self.window.add(box)
        self.window.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.window.connect('enter-notify-event', self.enter)
        self.window.connect('leave-notify-event', self.leave)
        self.window.connect('key-press-event', self.key)
        GLib.timeout_add(500, self.refresh)

    def key(self, window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.hide()
            return True
        return False

    def arm_hide(self, milliseconds):
        if self.hide_timer:
            GLib.source_remove(self.hide_timer)
        self.hide_timer = GLib.timeout_add(milliseconds, self.hide)

    def enter(self, *_):
        if self.hide_timer:
            GLib.source_remove(self.hide_timer)
            self.hide_timer = None
        return False

    def leave(self, window, event):
        if event.detail != Gdk.NotifyType.INFERIOR:
            self.arm_hide(500)
        return False

    def hide(self):
        if self.hide_timer:
            GLib.source_remove(self.hide_timer)
            self.hide_timer = None
        self.window.hide()
        return False

    def toggle(self):
        if self.window.get_visible():
            self.hide()
            return
        self.reload_css()
        monitors = json.loads(self.command(['hyprctl', 'monitors', '-j']))
        focused = next(m for m in monitors if m.get('focused'))
        display = Gdk.Display.get_default()
        for index in range(display.get_n_monitors()):
            monitor = display.get_monitor(index)
            geometry = monitor.get_geometry()
            if (geometry.x, geometry.y) == (focused['x'], focused['y']):
                GtkLayerShell.set_monitor(self.window, monitor)
                break
        self.update()
        self.window.show_all()
        self.arm_hide(15000)

    def update(self):
        level, muted = self.status()
        self.updating = True
        try:
            self.scale.set_value(min(100, round(level * 100)))
            self.percent.set_text('Mudo' if muted else f'{round(level * 100)}%')
            icon = 'audio-volume-muted-symbolic' if muted else 'audio-volume-high-symbolic'
            self.mute.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU))
        finally:
            self.updating = False

    def refresh(self):
        if self.window.get_visible() and not self.pending:
            try:
                self.reload_css()
                self.update()
            except Exception as error:
                print(f'Volume: {error}', flush=True)
        return True

    def toggle_mute(self, *_):
        try:
            self.command(['wpctl', 'set-mute', '@DEFAULT_AUDIO_SINK@', 'toggle'])
            self.update()
        except Exception as error:
            print(f'Volume: {error}', flush=True)

    def changed(self, *_):
        if self.updating:
            return
        self.percent.set_text(f'{round(self.scale.get_value())}%')
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(40, self.apply)

    def apply(self):
        self.pending = None
        try:
            self.command(['wpctl', 'set-volume', '--limit', '1.0', '@DEFAULT_AUDIO_SINK@', f'{round(self.scale.get_value())}%'])
            self.command(['wpctl', 'set-mute', '@DEFAULT_AUDIO_SINK@', '0'])
        except Exception as error:
            print(f'Volume: {error}', flush=True)
        return False
