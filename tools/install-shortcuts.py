#!/usr/bin/env python3
"""Install or refresh this checkout's per-user Linux menu and desktop shortcuts."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess


def value(text):
    return str(text).replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-desktop', action='store_true', help='install only the application-menu entry')
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    launcher = repo / 'tribuutscan-viewer.sh'
    if not launcher.is_file() or not os.access(launcher, os.X_OK):
        parser.error('The checkout must contain an executable tribuutscan-viewer.sh')
    # Desktop Entry Exec quoting has its own escaping rules, independent of a shell.
    command = str(launcher).replace('\\', '\\\\\\\\').replace('"', '\\\\"').replace('`', '\\\\`').replace('$', '\\\\$').replace('%', '%%')
    entry = ('[Desktop Entry]\nType=Application\nName=triBUUTSCAN\n'
             'Comment=Creality Ferret Pro scanner with browser and phone control\n'
             f'Exec="{command}"\nPath={value(repo)}\nIcon=camera-photo\n'
             'Terminal=false\nCategories=Graphics;\nStartupNotify=true\n')
    applications = Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share') / 'applications'
    destinations = [applications]
    if not args.no_desktop:
        desktop = Path.home() / 'Desktop'
        if shutil.which('xdg-user-dir'):
            result = subprocess.run(['xdg-user-dir', 'DESKTOP'], capture_output=True, text=True)
            if result.returncode == 0 and result.stdout.strip():
                desktop = Path(result.stdout.strip())
        if desktop != Path.home():  # XDG uses HOME when the desktop folder is disabled.
            destinations.append(desktop)
    for folder in destinations:
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / 'tribuutscan.desktop'
        target.write_text(entry)
        target.chmod(0o755)
        print(f'Installed {target}')
    if shutil.which('update-desktop-database'):
        subprocess.run(['update-desktop-database', str(applications)], check=True)
    print('Launch triBUUTSCAN from the application menu or desktop. If prompted, choose Allow Launching.')


if __name__ == '__main__':
    main()
