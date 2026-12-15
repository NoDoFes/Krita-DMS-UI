# DMS Modern UI for Krita

English | [简体中文](README.zh-CN.md)

A Krita UI plugin for dynamic theming in a **dank material shell + niri** environment.

Its main job is to restyle Krita's UI: rounded corners, a modern look, hover highlights and more.

It can read the theme colors directly, so it works best with a DankMaterialShell (matugen) theme.

## Why "DMS UI"

**DMS** stands for **DankMaterialShell**. The whole plugin was developed and tuned in a **niri + DankMaterialShell** setup. The goal is not to rebuild Krita, but to make its interface, colors and interactions fit into a modern Linux desktop, so it no longer feels like a leftover legacy app in a daily painting workflow.

## Background

When I started painting on Linux with Krita, I was not happy with the UI on a laptop running niri + DMS. Dank Shell themes let Krita pick up the wallpaper colors dynamically, so the colors matched, but the UI itself was neither modern nor flat. So, out of a desire for harmony, I started modding Krita's UI.

I looked at Style Sheet Loader, Krita-MorandiUI and Krita UI Redesign, but none of them was quite right:

- Style Sheet Loader can load styles, but it adds a noticeable delay on every Krita start.
- Krita UI Redesign does not seem to run on Krita 6.x.
- Krita-MorandiUI's colors cannot follow niri + DMS dynamically.

That is how krita-DMS-UI was born. I used Deepseek V4.1 Flash and MiniMax M4 to help build it.

> My painting setup: laptop, CachyOS + niri + DMS, Krita 6.x, Wacom tablet.

Current version: **1.14.2**

## Screenshots

Main window:

![Main window](krita_dms_ui/assets/examples/main.png)

Settings:

![Settings](krita_dms_ui/assets/examples/menu.png)

## Features

- A fully modern UI: menu bar, toolbars, menus, tabs, panels, input fields and scrollbars all share rounded corners.
- Dynamic colors that follow matugen / DankMaterialShell (you need to pick a matugen theme).
- Hot-reload theme colors without restarting Krita.
- A DMS UI toolbox entry above lets you fine-tune the left toolbox, split it into groups and fully customize it, so the column is no longer crowded.
- Floating zoom HUD with animated transitions.

## Feature list

See [UI_STYLE_GUIDE.md](UI_STYLE_GUIDE.md) for the full one-line feature list.

## Installation

Copy `krita_dms_ui/` and `krita_dms_ui.desktop` into Krita's `pykrita/` directory:

| Platform | Path |
| :--- | :--- |
| Linux | `~/.local/share/krita/pykrita/` |
| Windows | `%APPDATA%\krita\pykrita\` |
| macOS | `~/Library/Application Support/Krita/pykrita/` |

On Linux you can symlink directly from a source checkout:

```bash
git clone https://github.com/NoDoFes/Krita-DMS-UI.git
cd Krita-DMS-UI
mkdir -p ~/.local/share/krita/pykrita
ln -sfn "$PWD/krita_dms_ui" ~/.local/share/krita/pykrita/krita_dms_ui
ln -sfn "$PWD/krita_dms_ui.desktop" ~/.local/share/krita/pykrita/krita_dms_ui.desktop
```

Then open **Settings → Configure Krita → Python Plugin Manager**, enable **DMS Modern UI**, and restart Krita.

## Usage

Clicking **DMS UI** at the far right of the menu bar opens the single-page settings window directly; interface and toolbar settings live together:

- **Interface**: show / hide top-level menus; hide menu shortcut hints; toggle menu and dropdown animations; enable **Compatibility mode** to disable patches that rely on private Krita widget classes while keeping the global QSS and palette.
- **Toolbox**: adjust the group bar width; enable or disable DMS ToolKit. The group editor supports creating, deleting and reordering groups, adding and removing tools, choosing a default tool, and creating a group from any tool. Single-click uses the group's default tool; double-click opens a compact icon-only tool picker. Picking a tool updates the group icon in the current window but is not saved as the new default — saved group changes are made on the settings page. The group bar reflows its columns and rows depending on whether the docker is vertical or horizontal; double-click empty space to float or dock it.

The **Restore Defaults** button at the bottom resets both interface and toolbox defaults. **OK** writes everything to `kritarc` and applies it to all windows; **Cancel** discards the changes.

Colors refresh automatically after changing the wallpaper, with no manual reload needed.

## Known issues

- Mostly tested on Krita 6.x / Linux; Krita 5 is not thoroughly tested.
- On non-KDE desktops, enable **Compatibility mode** if menus show black corners, missing shadows or animation ghosts.
- Do not enable it together with other UI plugins such as Krita-MorandiUI or Style Sheet Loader.
- Some widgets drawn by Krita itself can only be patched individually (for example, the arrows for opacity and brush size use custom SVGs).
- After a hot reload, colors and QSS update immediately, but some KDE icons may need a Krita restart.

## Credits and license

- This project: [Krita-DMS-UI](https://github.com/NoDoFes/Krita-DMS-UI)
- Based on: [Krita-MorandiUI](https://github.com/LanRhyme/Krita-MorandiUI)
- MorandiUI is based on **Krita UI Redesign** from 2020
  - Authors: Kapyia, Pedro Reis
  - Copyright (C) 2020
  - GNU General Public License v3

- The toolbox grouping and double-click tool picker interaction are inspired by [scottpetrovic/krita-toolbox](https://github.com/scottpetrovic/krita-toolbox), which in turn builds on [tubaca/ToolKit](https://github.com/tubaca/ToolKit).

This project is also distributed under **GPL-3.0**, see [LICENSE](LICENSE). It would not exist without the projects above; I am sincerely grateful to their authors.
