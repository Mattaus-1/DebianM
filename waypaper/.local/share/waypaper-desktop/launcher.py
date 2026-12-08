#!/usr/bin/env python3
"""Waypaper reliability fixes, without changing widgets, CSS or preferences."""
import json
from pathlib import Path
import random
import subprocess
import sys
import unicodedata


def focus_existing():
    try:
        clients = json.loads(subprocess.check_output(['hyprctl', 'clients', '-j'], timeout=2))
        existing = next((c for c in clients if c.get('class', '').lower() == 'waypaper'), None)
        if existing:
            subprocess.run(['hyprctl', 'dispatch', 'focuswindow', 'address:' + existing['address']],
                           check=True, stdout=subprocess.DEVNULL, timeout=2)
            return True
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return False


if __name__ == '__main__' and len(sys.argv) == 1 and focus_existing():
    raise SystemExit(0)

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import GdkPixbuf, GLib, Gtk
GLib.set_prgname('waypaper')
from waypaper import __main__ as cli
from waypaper.common import (get_image_paths, get_wallpaperengine_preview,
                             get_cached_image_path, cache_image, get_image_name,
                             get_wallpaperengine_image_name, get_random_file)


def search_text(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value).casefold())
                   if not unicodedata.combining(c))


def thumbnail(path, cache):
    """Refresh edited images and retry once if the cached preview is broken."""
    source = Path(path)
    if source.stat().st_size == 0:
        raise ValueError('empty image')
    preview = get_cached_image_path(path, cache)
    cache.mkdir(parents=True, exist_ok=True)
    if not preview.exists() or preview.stat().st_mtime_ns < source.stat().st_mtime_ns:
        cache_image(path, cache)
    try:
        return GdkPixbuf.Pixbuf.new_from_file(str(preview))
    except GLib.Error:
        cache_image(path, cache)
        return GdkPixbuf.Pixbuf.new_from_file(str(preview))


class ReliableApp(cli.App):
    def set_selected_wallpaper(self, path):
        # The native worker finishes applying the image after the gallery closes.
        super().set_selected_wallpaper(path)
        if self.cf.selected_wallpaper:
            self.hide()
            Gtk.main_quit()

    def set_random_wallpaper(self):
        folders = ([self.cf.wallpaperengine_folder] if self.cf.backend == 'linux-wallpaperengine'
                   else self.cf.image_folder_list)
        path = get_random_file(self.cf.backend, folders, self.cf.include_subfolders,
                               self.cf.include_all_subfolders, self.cf.cache_dir)
        if path:
            self.set_selected_wallpaper(path)

    def process_images_inner(self):
        if self.cf.backend == 'linux-wallpaperengine':
            paths = get_wallpaperengine_preview(self.cf.wallpaperengine_folder)
        else:
            paths = get_image_paths(self.cf.backend, self.cf.image_folder_list,
                                    self.cf.include_subfolders, self.cf.include_all_subfolders,
                                    self.cf.show_hidden, self.cf.show_gifs_only)
        if self.cf.sort_option in ('name', 'namerev'):
            paths.sort(reverse=self.cf.sort_option == 'namerev')
        elif self.cf.sort_option in ('date', 'daterev'):
            def modified(path):
                try:
                    return Path(path).stat().st_mtime_ns
                except OSError:
                    return 0
            paths.sort(key=modified, reverse=self.cf.sort_option == 'daterev')
        elif self.cf.sort_option == 'random':
            random.shuffle(paths)
        valid, previews, names = [], [], []
        last_percent = -1
        for index, path in enumerate(paths):
            percent = int(index * 100 / len(paths))
            if percent != last_percent:
                GLib.idle_add(self.update_caching_label, index, len(paths))
                last_percent = percent
            try:
                preview = thumbnail(path, self.cf.cache_dir)
                name = (get_wallpaperengine_image_name(path) if self.cf.backend == 'linux-wallpaperengine'
                        else get_image_name(path, self.cf.image_folder_list, self.cf.show_path_in_tooltip))
                if not preview or not name:
                    continue
            except (OSError, ValueError, GLib.Error) as error:
                print(f'Waypaper: prévia ignorada ({Path(path).name}): {error}', file=sys.stderr)
                continue
            valid.append(path)
            previews.append(preview)
            names.append(name)
        # Keep every thumbnail, tooltip and click pointing to the same file.
        self.image_paths, self.thumbnails, self.image_names = valid, previews, names

    def get_filtered_images(self):
        query = search_text(self.search_entry.get_text())
        indexes = [i for i, name in enumerate(self.image_names) if query in search_text(name)]
        return ([self.thumbnails[i] for i in indexes], [self.image_names[i] for i in indexes],
                [self.image_paths[i] for i in indexes])

    def load_image_grid(self):
        if hasattr(self, 'image_paths'):
            paths = self.get_filtered_images()[2]
            self.selected_index = max(0, min(self.selected_index, len(paths) - 1))
        return super().load_image_grid()

    def on_search_entry_changed(self, entry, event=None):
        self.selected_index = 0
        self.load_image_grid()

    def on_image_clicked(self, widget, path):
        self.selected_index = self.get_filtered_images()[2].index(path)
        self.load_image_grid()
        self.set_selected_wallpaper(path)

    def on_key_pressed(self, widget, event):
        if event.keyval in self.keys.select_wallpaper and (
            not self.is_enering_text or self.search_entry.has_focus()
        ):
            paths = self.get_filtered_images()[2]
            if paths:
                self.set_selected_wallpaper(paths[min(self.selected_index, len(paths) - 1)])
            return True
        if not self.is_enering_text:
            paths = self.get_filtered_images()[2]
            navigation = (self.keys.navigation_left + self.keys.navigation_right +
                          self.keys.navigation_up + self.keys.navigation_down +
                          self.keys.scroll_to_top + self.keys.scroll_to_bottom)
            if not paths and event.keyval in navigation:
                return True
        return super().on_key_pressed(widget, event)


if __name__ == '__main__':
    cli.App = ReliableApp
    cli.run()
