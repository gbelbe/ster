Feature: Opening the project folder in a code editor from ster

  ster edits Turtle through its model, but the files are text and an editor shows them best: with the toolkit's
  language server it marks the problems in the file itself. Ctrl+E (Explore ▸ "Open folder in editor") hands the
  folder of the open file's project to VS Code, or to Zed when VS Code is not there, and says which it used.
  The toolkit's language server shows nothing in a folder without an ontology.yml, so ster offers to create one first.

  Scenario: The folder opens in VS Code
    Given ster has a file open
    And the folder holds an ontology.yml
    And the "code" command is on PATH
    When e is pressed
    Then "code" was started with the folder of the file
    And ster says "Opened" and "VS Code"

  Scenario: Zed is used when VS Code is not there
    Given ster has a file open
    And the folder holds an ontology.yml
    And the "zed" command is on PATH
    When e is pressed
    Then "zed" was started with the folder of the file
    And ster says "Opened" and "Zed"

  Scenario: VS Code comes first when both are there
    Given ster has a file open
    And the folder holds an ontology.yml
    And the "code" command is on PATH
    And the "zed" command is on PATH
    When e is pressed
    Then "code" was started with the folder of the file
    And "zed" was not started

  Scenario: Without an editor ster says what to install
    Given ster has a file open
    And no code editor command is on PATH
    When e is pressed
    Then ster says "No code editor found" and "PATH"

  Scenario: Without an open file there is no folder to open
    Given ster has no file open
    And the "code" command is on PATH
    When e is pressed
    Then "code" was not started

  Scenario: A command that cannot be started is reported
    Given ster has a file open
    And the folder holds an ontology.yml
    And the "code" command is on PATH but cannot be run
    When e is pressed
    Then ster says "Couldn't start" and "VS Code"

  Scenario: The action asked for directly without a file says there is no folder
    Given ster has no file open
    When the open-editor action is run
    Then ster says "no file open" and "no folder"

  Scenario: A folder without ontology.yml is offered one before it opens
    Given ster has a file open
    And the "code" command is on PATH
    When e is pressed
    Then ster offers "Create ontology.yml, then open the folder" and "Open the folder as it is"
    And "code" was not started

  Scenario: Creating it writes the project file and opens the folder
    Given ster has a file open
    And the "code" command is on PATH
    When e is pressed and "Create ontology.yml, then open the folder" is chosen
    Then the folder holds an ontology.yml that checks "**/*.ttl" for "project"
    And "code" was started with the folder of the file
    And ster says "Created" and "ontology.yml"

  Scenario: Opening it as it is leaves the folder without a project file
    Given ster has a file open
    And the "code" command is on PATH
    When e is pressed and "Open the folder as it is" is chosen
    Then the folder holds no ontology.yml
    And "code" was started with the folder of the file

  Scenario: Escape on the offer does nothing
    Given ster has a file open
    And the "code" command is on PATH
    When e is pressed and escape is pressed
    Then the folder holds no ontology.yml
    And "code" was not started

  Scenario: A project file that cannot be written is reported and nothing is opened
    Given ster has a file open
    And the "code" command is on PATH
    And the project file cannot be written
    When e is pressed and "Create ontology.yml, then open the folder" is chosen
    Then ster says "Couldn't write" and "ontology.yml"
    And "code" was not started

  Scenario: An editor installed as an application but not on PATH comes with the command that puts it there
    Given ster has a file open
    And VS Code is installed as an application but its command is not on PATH
    When e is pressed
    Then ster shows steps that include "VS Code is installed" and "ln -s"
    And the steps include the command inside the application
    And "code" was not started
