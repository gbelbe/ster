# Keyboard shortcuts and menus

Generated from `ster/nav/actions.py` by `python -m ster.nav.shortcuts_doc`; do not edit by hand.
F10 opens the menu bar. Every entry runs the same action as its key.

## File

| Entry | Key |
| --- | --- |
| Open file… | `o` |
| Open endpoint… |  |
| Files… | `f` |
| Re-fetch from endpoint | `R` |
| Save a copy as… |  |
| Quit | `q` |

## View

| Entry | Key |
| --- | --- |
| Search… | `/` |
| Actions for the selected item… | `.` |
| Expand all | `E` |
| Collapse all | `c` |
| Theme | `d` |
| Overview / Source | `r` |

## Explore

| Entry | Key |
| --- | --- |
| Graph | `g` |
| Query (SPARQL) | `s` |
| Ask the agent | `a` |
| Open folder in editor | `e` |
| Timeline | `t` |
| Map | `m` |

## Check

| Entry | Key |
| --- | --- |
| Problems | `!` |
| Create CI workflow |  |

## Settings

| Entry | Key |
| --- | --- |
| Preferences… | `,` |
| Clear saved graphs |  |
| Language server for .ttl files… |  |

## Help

| Entry | Key |
| --- | --- |
| Keyboard shortcuts | `?` |

## Keys that are in no menu

| Action | Key |
| --- | --- |
| Menu | `F10` |
| Copy | `ctrl+c` |
| clear_text_selection | `escape` |
| File menu | `alt+f` |
| View menu | `alt+v` |
| Explore menu | `alt+e` |
| Check menu | `alt+c` |
| Settings menu | `alt+s` |
| Help menu | `alt+h` |

## Command line

| Command | In the app |
| --- | --- |
| `ster show` | opens this editor |
| `ster add` | Add subclass, Add narrower concept… in the Actions menu |
| `ster remove` | Delete… in the Actions menu |
| `ster move` | Move under a different parent… in the Actions menu |
| `ster subclass` | Add superclass… in the Actions menu |
| `ster label` | edit the label in the detail pane (Enter on the value) |
| `ster define` | edit the definition in the detail pane (Enter on the value) |
| `ster relate` | Add related… in the Actions menu |
| `ster rename` | Rename URI… in the Actions menu |
| `ster handles` | prints an index for scripts |
| `ster validate` | for scripts and CI: exit code 1 when it finds problems |
| `ster lint` | for scripts and CI: exit code 1 when a finding reaches --fail-on |
| `ster convert` | File ▸ Save a copy as… |
| `ster inspect` | probes an endpoint before it is opened |
| `ster init-ci` | Check ▸ Create CI workflow |
| `ster serve` | a long-running server |
| `ster desktop` | starts the desktop window |
| `ster cache` | Settings ▸ Clear saved graphs |
| `ster viz` | writes and checks viz tools |
