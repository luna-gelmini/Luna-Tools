# Luna Tools

![Luna Tools](Documentation~/header.png)

Tools for turning an avatar extracted with AssetRipper back into a working VRChat avatar project.
Only use it on avatars you own or have the rights to.

AssetRipper exports the VRChat SDK components as empty placeholder scripts, renames blend shapes
in animations to hashes, and leaves materials and animator layers half broken. Luna Tools fixes
those in two steps: one script that runs on the project folder before Unity opens it, and one
menu inside Unity.

## Requirements

- Unity 2022.3 with the VRChat Avatars SDK 3.7 or newer
- Python 3.9+ for the project script
- A working VRChat avatar project to copy packages from (the *template*)
- Optional: Poiyomi Toon 9.3, Modular Avatar, GoGo Loco

## Install

In Unity, open **Window > Package Manager**, press **+**, choose **Add package from git URL** and
enter:

```
https://github.com/luna-gelmini/Luna-Tools.git
```

## 1. Prepare the project (Unity closed)

```
python Tools~/rip_prep.py <path to ripped project> --template <path to a working avatar project>
```

| Option | What it does |
| --- | --- |
| `--name <Name>` | Avatar name used in the log and backup folder |
| `--template <path>` | Required. Project whose packages (and Poiyomi, if it has it) are copied in |
| `--archive <path>` | Where the backup and the replaced placeholder scripts go (default: `_archive` next to the project) |
| `--dry` | Show what would change without writing anything |

It:

1. Backs up the whole project first.
2. Points every placeholder script at the real SDK component (PhysBones, contacts, constraints,
   avatar descriptor), so the components and their settings come back.
3. Copies the packages from the template project.
4. Switches materials to Poiyomi 9.3 if present and fixes common material problems: locked
   shaders, wrong alpha settings, empty shade maps that render white.
5. Moves the placeholder scripts out of the project.
6. Lists animations with hashed blend shape names, and writes everything it did to
   `LunaTools_rip_prep.log`.

## 2. Fix the avatar (in Unity)

Select the avatar's root object and run **Tools > Luna Tools > Rip Prep**. It:

- Renames hashed blend shape bindings in animations back to the real shape names.
- Fills empty playable layer slots (GoGo Loco base, action and sitting layers if installed, the
  SDK hands layer for Gesture) and gives the Gesture layer a hands-only mask.
- Replaces a GoGo Loco that came baked into the rip with the clean GoGo Loco controllers (base,
  action and sitting). The old controllers stay in the project.
- Adds the GoGo Loco parameters when GoGo Loco is used, if they fit, and points the menu at the
  package's GoGo Loco menu (repointing a ripped GoGo submenu, or adding one if there is room).
- Converts Unity constraints to VRChat constraints (needs Modular Avatar).
- Adds an empty clip for animator states that have none, so Write Defaults Off states don't break.

Then check the avatar in the VRChat SDK control panel and upload as usual. For a Quest version,
see [QuestKit](https://github.com/luna-gelmini/QuestKit).

## License

MIT

## Support

If this tool helps you, you can support me on [Ko-fi](https://ko-fi.com/luna_wolf).
