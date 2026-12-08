#!/usr/bin/python3
"""Small, wallpaper-aware Wayland OSD. No keyboard focus or notification history."""
import os
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time

ROOT = Path.home() / '.local/share/desktop-osd'
RUNTIME = Path(os.environ['XDG_RUNTIME_DIR'])
SOCKET = RUNTIME / 'desktop-osd.sock'
ACTIONS = {'volume-up', 'volume-down', 'mute', 'mic-mute', 'brightness-up', 'brightness-down', 'show-volume', 'toggle-volume'}


def command(args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=3).stdout.strip()


def audio_status(source=False):
    target = '@DEFAULT_AUDIO_SOURCE@' if source else '@DEFAULT_AUDIO_SINK@'
    status = command(['wpctl', 'get-volume', target])
    match = re.search(r'Volume:\s*([0-9.]+)', status)
    if not match:
        raise ValueError('Volume indisponível')
    return float(match.group(1)), '[MUTED]' in status


def client(action):
    if action not in ACTIONS:
        raise SystemExit('Ação inválida')
    for attempt in range(30):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as connection:
                connection.sendto(action.encode(), str(SOCKET))
            return
        except (FileNotFoundError, ConnectionRefusedError):
            if attempt == 0:
                variables = [name for name in ('WAYLAND_DISPLAY', 'DISPLAY', 'HYPRLAND_INSTANCE_SIGNATURE') if name in os.environ]
                subprocess.run(['systemctl', '--user', 'import-environment', *variables], check=True)
                subprocess.run(['systemctl', '--user', 'start', 'desktop-osd.service'], check=True)
            time.sleep(.04)
    raise SystemExit('Indicador indisponível')


def server():
    typelib = ROOT / 'runtime/usr/lib/x86_64-linux-gnu/girepository-1.0'
    if typelib.is_dir():
        os.environ['GI_TYPELIB_PATH'] = str(typelib) + os.pathsep + os.environ.get('GI_TYPELIB_PATH', '')
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import Gtk, Gdk, GLib, GtkLayerShell

    class OSD:
        def __init__(self):
            self.timeout = None
            self.window = Gtk.Window()
            self.window.set_name('desktop-osd')
            self.window.set_default_size(310, -1)
            GtkLayerShell.init_for_window(self.window)
            GtkLayerShell.set_namespace(self.window, 'desktop-osd')
            GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.NONE)
            GtkLayerShell.set_anchor(self.window, GtkLayerShell.Edge.BOTTOM, True)
            GtkLayerShell.set_margin(self.window, GtkLayerShell.Edge.BOTTOM, 80)
            GtkLayerShell.set_exclusive_zone(self.window, -1)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(20)
            box.set_margin_end(20)
            header = Gtk.Box(spacing=12)
            self.icon = Gtk.Image.new_from_icon_name('audio-volume-high-symbolic', Gtk.IconSize.LARGE_TOOLBAR)
            self.label = Gtk.Label(label='Volume')
            self.label.set_xalign(0)
            self.value = Gtk.Label()
            self.value.set_name('osd-value')
            header.pack_start(self.icon, False, False, 0)
            header.pack_start(self.label, True, True, 0)
            header.pack_end(self.value, False, False, 0)
            self.bar = Gtk.ProgressBar()
            self.bar.set_size_request(260, 6)
            box.pack_start(header, False, False, 0)
            box.pack_start(self.bar, False, False, 0)
            self.window.add(box)
            self.provider = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.provider, 800)
            self.palette_mtime = None
            self.reload_css()
            from volume_popup import VolumePopup
            self.popup = VolumePopup(command, audio_status, self.reload_css)
            SOCKET.unlink(missing_ok=True)
            self.connection = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self.connection.bind(str(SOCKET))
            os.chmod(SOCKET, 0o600)
            GLib.io_add_watch(self.connection.fileno(), GLib.IO_IN, self.receive)

        def reload_css(self):
            palette = Path.home() / '.cache/wal/colors-waybar.css'
            style = Path.home() / '.config/desktop-osd/style.css'
            identity = (palette.stat().st_mtime_ns, style.stat().st_mtime_ns)
            if identity != self.palette_mtime:
                self.provider.load_from_path(str(style))
                self.palette_mtime = identity

        def hide(self):
            self.window.hide()
            self.timeout = None
            return False

        def show(self, label, value, fraction, icon):
            self.reload_css()
            try:
                monitors = json.loads(command(['hyprctl', 'monitors', '-j']))
                focused = next(item['name'] for item in monitors if item.get('focused'))
                display = Gdk.Display.get_default()
                for index in range(display.get_n_monitors()):
                    monitor = display.get_monitor(index)
                    # Match geometry; GDK's monitor model isn't always the connector name.
                    target = next(item for item in monitors if item['name'] == focused)
                    geometry = monitor.get_geometry()
                    if geometry.x == target['x'] and geometry.y == target['y']:
                        GtkLayerShell.set_monitor(self.window, monitor)
                        break
            except (OSError, ValueError, StopIteration, subprocess.SubprocessError):
                pass
            self.label.set_text(label)
            self.value.set_text(value)
            self.icon.set_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
            self.bar.set_fraction(max(0, min(1, fraction)))
            self.window.show_all()
            if self.timeout:
                GLib.source_remove(self.timeout)
            self.timeout = GLib.timeout_add(1400, self.hide)

        def receive(self, source, condition):
            action = self.connection.recv(128).decode()
            if action not in ACTIONS:
                return True
            try:
                if action == 'toggle-volume':
                    self.popup.toggle()
                    return True
                if action.startswith('brightness-'):
                    if not shutil.which('brightnessctl') or not list(Path('/sys/class/backlight').iterdir()):
                        self.show('Brilho', 'Ajuste no monitor', 0, 'display-brightness-symbolic')
                        return True
                    command(['brightnessctl', 'set', '+5%' if action.endswith('up') else '5%-'])
                    current = int(command(['brightnessctl', 'get']))
                    maximum = int(command(['brightnessctl', 'max']))
                    self.show('Brilho', f'{round(current / maximum * 100)}%', current / maximum, 'display-brightness-symbolic')
                    return True
                target = '@DEFAULT_AUDIO_SOURCE@' if action == 'mic-mute' else '@DEFAULT_AUDIO_SINK@'
                if action in ('mute', 'mic-mute'):
                    command(['wpctl', 'set-mute', target, 'toggle'])
                elif action in ('volume-up', 'volume-down'):
                    command(['wpctl', 'set-volume', '--limit', '1.0', target, '5%+' if action.endswith('up') else '5%-'])
                level, muted = audio_status(action == 'mic-mute')
                title = 'Microfone' if action == 'mic-mute' else 'Volume'
                if action == 'mic-mute':
                    icon = 'microphone-sensitivity-muted-symbolic' if muted else 'microphone-sensitivity-high-symbolic'
                else:
                    icon = 'audio-volume-muted-symbolic' if muted or level == 0 else ('audio-volume-low-symbolic' if level < .35 else 'audio-volume-high-symbolic')
                self.show(title, 'Mudo' if muted else f'{round(level * 100)}%', 0 if muted else level, icon)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                print(error, file=sys.stderr, flush=True)
                self.show('Controle indisponível', '', 0, 'dialog-information-symbolic')
            return True

    indicator = OSD()
    try:
        Gtk.main()
    finally:
        indicator.connection.close()
        SOCKET.unlink(missing_ok=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['--server']:
        server()
    else:
        client(sys.argv[1] if len(sys.argv) > 1 else 'show-volume')
