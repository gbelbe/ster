Feature: The menu bar lists what ster can do

  A row of menu titles sits under the header. F10 opens the first menu, the arrows move
  between menus and entries, Enter runs an entry and Escape closes the menu. An entry runs
  exactly the action its shortcut runs, and shows that shortcut beside its name. An entry
  ster cannot run right now is greyed out instead of missing.

  Scenario: F10 opens the File menu with the shortcuts beside the entries
    Given ster is showing an ontology
    When F10 is pressed
    Then the File menu is open
    And the menu lists "Open file…" with the shortcut "o"
    And the menu lists "Quit" with the shortcut "q"

  Scenario: The arrow keys move to the neighbouring menu
    Given ster is showing an ontology
    When F10 is pressed
    And the right arrow is pressed
    Then the View menu is open

  Scenario: The left arrow wraps round to the last menu
    Given ster is showing an ontology
    When F10 is pressed
    And the left arrow is pressed
    Then the Help menu is open

  Scenario: Escape closes the menu
    Given ster is showing an ontology
    When F10 is pressed
    And Escape is pressed
    Then no menu is open

  Scenario: F10 again closes the menu
    Given ster is showing an ontology
    When F10 is pressed
    And F10 is pressed
    Then no menu is open

  Scenario: Clicking a title opens its menu
    Given ster is showing an ontology
    When the title "Explore" is clicked
    Then the Explore menu is open

  Scenario: Choosing an entry runs the action its shortcut runs
    Given ster is showing an ontology
    When F10 is pressed
    And the right arrow is pressed
    And the entry "Expand all" is chosen
    Then the action "expand_all" has run

  Scenario: An entry ster cannot run now is greyed out
    Given ster is showing an ontology
    And the "open_map" action is not available
    When the title "Explore" is clicked
    Then the entry "Map" is greyed out
    And the entry "Graph" is not greyed out

  Scenario: A greyed entry says what to do about it
    Given ster is showing an ontology
    And the "open_agent" action is not available
    When the title "Explore" is clicked
    Then the entry "Ask the agent" is greyed out
    And the entry "Ask the agent" says "Turn on the talk-to-graph plugin in Settings ▸ Plugins."

  Scenario: Alt and the underlined letter open a menu from anywhere
    Given ster is showing an ontology
    When "alt+e" is pressed
    Then the Explore menu is open

  Scenario: With a menu open, the bare letter of another title opens that menu
    Given ster is showing an ontology
    When F10 is pressed
    And "s" is pressed
    Then the Settings menu is open

  Scenario: Each title shows the letter that opens it, underlined
    Given ster is showing an ontology
    Then the titles underline the letters "F", "V", "E", "C", "S" and "H"

  Scenario: A veil covers the screen under the bar while a menu is open
    Given ster is showing an ontology
    When F10 is pressed
    Then the screen under the menu bar is veiled

  Scenario: The veil goes when the menu closes
    Given ster is showing an ontology
    When F10 is pressed
    And Escape is pressed
    Then the screen is not veiled

  Scenario: Option and F opens the File menu even though terminals send it as ctrl+right
    Given ster is showing an ontology
    When "ctrl+right" is pressed
    Then the File menu is open
