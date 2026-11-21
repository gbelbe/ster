Feature: Housekeeping on the open file from the menus

  Three things that used to need the command line are in the menus: saving a copy of the open
  file in another format (File), clearing ster's saved graphs (Settings), and adding a CI
  workflow to the project (Check). Each tells the person what happened, or why it could not.

  Scenario: Save a copy as… asks for a name next to the file and saves it
    Given ster has a file open
    When "Save a copy as…" is chosen and the proposed name is accepted
    Then a copy is saved next to the file as "onto-copy.ttl"
    And ster says "Saved a copy as onto-copy.ttl"

  Scenario: A copy that cannot be saved says why
    Given ster has a file open
    And saving a copy fails with "onto-copy.ttl already exists; pick another name."
    When "Save a copy as…" is chosen and the proposed name is accepted
    Then ster says "onto-copy.ttl already exists; pick another name."

  Scenario: Clear saved graphs asks first, then clears
    Given ster has a file open
    When "Clear saved graphs" is chosen and confirmed
    Then ster says "Cleared 3 saved files."

  Scenario: Declining leaves the saved graphs alone
    Given ster has a file open
    When "Clear saved graphs" is chosen and declined
    Then nothing is cleared

  Scenario: Create CI workflow writes it beside the file
    Given ster has a file open
    When "Create CI workflow" is chosen
    Then the workflow is created in the file's folder
    And ster says "Created .github/workflows/taxonomy-ci.yml"

  Scenario: Without a file, the file entries are greyed out
    Given ster has no file open
    When the menu bar is opened on "File"
    Then the entry "Save a copy as…" is greyed out

  Scenario: With the real tools, a copy is written in the format of its name
    Given ster has a file open
    And the real tools are installed
    When "Save a copy as…" is chosen and the proposed name is accepted
    Then the file "onto-copy.ttl" exists next to it

  Scenario: With the real tools, the CI workflow file is written
    Given ster has a file open
    And the real tools are installed
    When "Create CI workflow" is chosen
    Then the file ".github/workflows/taxonomy-ci.yml" exists next to it
    And ster says "Created .github/workflows/taxonomy-ci.yml"

  Scenario: With the real tools, the saved graphs are cleared
    Given ster has a file open
    And the real tools are installed
    And 3 saved graph files exist
    When "Clear saved graphs" is chosen and confirmed
    Then ster says "Cleared 3 saved files."

  Scenario: With the real tools, a copy that would replace a file is refused
    Given ster has a file open
    And the real tools are installed
    And a file named "onto-copy.ttl" already exists next to it
    When "Save a copy as…" is chosen and the proposed name is accepted
    Then ster says "onto-copy.ttl already exists; pick another name."
