Feature: The help screen lists the keys of the menus

  The keys in the help screen are the ones in the menu bar. They come from the same catalog,
  so a key that is added, changed or removed shows up in both.

  Scenario: The help lists every menu with its shortcuts
    Given ster is showing an ontology
    When the help is opened
    Then the help lists the "Explore" menu with "Graph" on "g"
    And the help lists the "File" menu with "Open file…" on "o"
    And the help lists the "Explore" menu with "Open folder in editor" on "ctrl+e"

  Scenario: The footer shows the main keys
    Given ster is showing an ontology
    Then the footer shows "Search, Actions, Menu, GraphView, Help, Quit"
