Feature: The shortcuts page and the command line follow the menus

  The keyboard-shortcuts page is written from the catalog of actions, and every command-line
  command says where it is in the app. Adding a key or a command without updating either is
  caught here, not by a reader.

  Scenario: The committed shortcuts page is what the catalog produces
    When the shortcuts page is rendered
    Then it is the page that is committed

  Scenario: The page lists every menu and the command line
    When the shortcuts page is rendered
    Then it has a section for each of "File", "View", "Explore", "Check", "Settings" and "Help"
    And it lists the command "ster convert" under "File ▸ Save a copy as…"

  Scenario: Every command-line command says where it is in the app
    When the command line's commands are listed
    Then each one has a place in the app or is marked as for scripts

  Scenario: A command that points at a menu entry points at one that exists
    When the command line's commands are listed
    Then each menu entry they name exists in the catalog

  Scenario: The page can be written to disk
    When the shortcuts page is written in an empty folder
    Then the file holds the rendered page
