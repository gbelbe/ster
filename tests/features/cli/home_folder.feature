Feature: The terminal home screen opens the folder as one

  In a terminal, `ster` and `ster FOLDER` offer the folder itself: every RDF file under it, at any depth,
  opens together in the editor, which asks for the metamodel file the first time. There is no list of files to
  pick one from.

  Scenario: The home screen counts every RDF file under the folder
    Given a folder holding "a.ttl", "vocab/b.ttl" and "vocab/deep/c.owl"
    When the home screen looks at the folder
    Then it found "a.ttl", "vocab/b.ttl" and "vocab/deep/c.owl"

  Scenario: The folder is one entry of the first menu
    Given a folder holding "a.ttl", "vocab/b.ttl" and "vocab/deep/c.owl"
    When the home menu is shown and the person takes the first entry
    Then the folder was chosen

  Scenario: Choosing the folder opens the editor on the folder
    Given a folder holding "a.ttl" and "vocab/b.ttl"
    When the home menu is shown and the person takes the first entry and opens it
    Then the editor was opened to choose among the files of the folder

  Scenario: A folder with no RDF file offers the demo first
    Given a folder holding no RDF file
    When the home menu is shown and the person takes the first entry
    Then the demo was chosen

  Scenario: A mistyped answer opens the folder
    Given a folder holding "a.ttl" and "vocab/b.ttl"
    When the home menu is shown and the person types "abc"
    Then the folder was chosen

  Scenario: An action on the folder acts on every file of it
    Given a folder holding "a.ttl" and "vocab/b.ttl"
    When the person chooses the graph action on the folder
    Then the action was given "a.ttl" and "vocab/b.ttl"

  Scenario: An action on the one file named at launch acts on that file only
    Given a folder holding "a.ttl" and "b.ttl"
    When the person chooses the graph action on the file "a.ttl"
    Then the action was given "a.ttl"

  Scenario: Opening the one file named at launch keeps what the project remembers
    Given a folder holding "a.ttl" and "b.ttl"
    And the project remembers the language "fr" and the metamodel "b.ttl"
    When the person opens the file "a.ttl" in the editor
    Then the project still remembers the language "fr" and the metamodel "b.ttl"

  Scenario: An editor that cannot start is reported, not raised
    Given a folder holding "a.ttl"
    When the editor fails to start on the folder with "boom"
    Then the person is told "Viewer error: boom"

  Scenario: The menus name the folder
    Given a folder holding "a.ttl"
    When the folder's action menu is shown without a terminal
    Then the menu names the folder and offers the folder entry in the file picker

  Scenario: Opening the one file named at launch from the menu opens it in the editor
    Given a folder holding "a.ttl" and "b.ttl"
    When the person opens the file "a.ttl" from the home menu
    Then the editor was given "a.ttl"

  Scenario: A workspace that cannot be loaded is reported, not opened
    Given a folder holding "a.ttl"
    When the file "a.ttl" is opened but its workspace cannot be loaded with "bad mapping"
    Then the person is told "Failed to load workspace: bad mapping"

  Scenario: A single-file editor that cannot start is reported, not raised
    Given a folder holding "a.ttl"
    When the file "a.ttl" is opened but the editor fails with "crash"
    Then the person is told "Viewer error: crash"
