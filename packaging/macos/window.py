"""Finder settings for the ChemPipe drag-to-Applications window (dmgbuild)."""
from pathlib import Path

app = Path(defines["app"]).resolve()
files = [str(app)]
symlinks = {"Applications": "/Applications"}
background = str(Path(defines["art"]).resolve())
icon = str(app / "Contents/Resources/ChemPipe.icns")
window_rect = ((180, 130), (580, 300))
icon_locations = {"ChemPipe.app": (150, 138), "Applications": (430, 138)}
icon_size = 88
text_size = 14
default_view = "icon-view"
arrange_by = None
show_toolbar = False
show_sidebar = False
show_status_bar = False
show_pathbar = False
show_tab_view = False
format = "UDZO"
filesystem = "HFS+"
