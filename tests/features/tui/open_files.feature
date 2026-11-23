Feature: Choosing what to open, from inside the app
  When ster has nothing to open, or the person wants other files, they choose in a window of the app
  itself. The rule is the same however ster was started — from a terminal, a browser tab or a launcher —
  because it belongs to the app: no file, no model and no endpoint means it asks.

  Scenario: ster show finds nothing to open in a terminal
    Given a folder with no RDF files
    When ster show is run there in a terminal
    Then the editor is asked which files to open
    And no "No taxonomy file found" error is printed

  Scenario: A script never gets a window
    Given a folder with no RDF files
    When ster show is run there without a terminal
    Then the "No taxonomy file found" error is printed
    And the editor is not asked anything

  Scenario: The app starts with nothing to open
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the app starts with no file, no model and no endpoint
    Then the file chooser opens at that folder
    And nothing is loaded yet

  Scenario: The app starts with a file
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the app starts on "gear.ttl"
    Then the file chooser stays closed

  Scenario: Choosing one file and no context
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the app starts with nothing to open and the person picks "gear.ttl" and ticks nothing
    Then "gear.ttl" is open and editable
    And no file is open beside it

  Scenario: Choosing a file to edit and files to read beside it
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the app starts with nothing to open and the person picks "parts.ttl" and ticks "gear.ttl"
    Then "parts.ttl" is open and editable
    And "gear.ttl" is open beside it, read-only

  Scenario: Letting ster edit a file read beside the main one
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the app starts with nothing to open and the person picks "gear.ttl", ticks "parts.ttl" and marks "parts.ttl" editable
    Then "parts.ttl" is open beside "gear.ttl" and may be edited too

  Scenario: A file alone in its folder opens without a second question
    Given a folder holding only "gear.ttl"
    When the app starts with nothing to open and the person picks "gear.ttl"
    Then "gear.ttl" is open and editable
    And no file is open beside it

  Scenario: The second question names the file being edited and offers the others
    Given a folder holding "gear.ttl", "parts.ttl" and "places.ttl"
    When the file chooser is opened and the person picks "gear.ttl"
    Then the chooser asks for context beside "gear.ttl"
    And the chooser offers "parts.ttl" and "places.ttl", none ticked

  Scenario: What was read beside a file last time is ticked again
    Given a folder holding "gear.ttl", "parts.ttl" and "places.ttl"
    And "places.ttl" was read beside "gear.ttl" last time
    When the file chooser is opened and the person picks "gear.ttl"
    Then the chooser offers "parts.ttl" and "places.ttl", with "places.ttl" ticked

  Scenario: What is chosen is remembered for the next time
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the app starts with nothing to open and the person picks "gear.ttl" and ticks "parts.ttl"
    Then "parts.ttl" is remembered beside "gear.ttl"

  Scenario: Going back from the second question
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the file chooser is opened and the person picks "gear.ttl" and goes back
    Then the chooser lists the folder again

  Scenario: Leaving the chooser without choosing
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the app starts with nothing to open and the person cancels
    Then the app has closed with nothing opened

  Scenario: Choosing a folder
    Given a folder "vocab" holding "deep.ttl", inside a folder holding "gear.ttl"
    When the file chooser is opened and the person opens the folder "vocab"
    Then the chooser lists "deep.ttl" under "vocab"

  Scenario: Only files ster can read are offered
    Given a folder holding "gear.ttl", "notes.txt" and "photo.png"
    When the file chooser is opened on that folder
    Then the chooser lists "gear.ttl" and nothing else

  Scenario: Opening other files while the app is running
    Given a folder holding "gear.ttl" and "parts.ttl"
    When the app is running on "gear.ttl" and the person presses o and picks "parts.ttl" and ticks nothing
    Then "parts.ttl" is open and editable
    And no file is open beside it

  Scenario: A file made editable is editable again the next time
    Given a folder holding "gear.ttl" and "parts.ttl"
    And "parts.ttl" was read beside "gear.ttl" last time, and made editable
    When the file chooser is opened and the person picks "gear.ttl"
    Then the chooser offers "parts.ttl" ticked and marked editable
