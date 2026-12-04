Feature: Opening the project folder in a code editor from ster

  ster edits Turtle through its model, but the files are text and an editor shows them best: with turtle-lsp's
  language server it marks the problems in the file itself. Ctrl+E (Explore ▸ "Open folder in editor") hands the
  folder of the open file's project to VS Code, or to Zed when VS Code is not there, and says which it used.
  The language server needs no project file, so the folder opens as it is and ster writes nothing into it.

  Scenario: The folder opens in VS Code
    Given ster has a file open
    And the "code" command is on PATH
    When e is pressed
    Then "code" was started with the folder of the file
    And ster says "Opened" and "VS Code"

  Scenario: Zed is used when VS Code is not there
    Given ster has a file open
    And the "zed" command is on PATH
    When e is pressed
    Then "zed" was started with the folder of the file
    And ster says "Opened" and "Zed"

  Scenario: VS Code comes first when both are there
    Given ster has a file open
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
    And the "code" command is on PATH but cannot be run
    When e is pressed
    Then ster says "Couldn't start" and "VS Code"

  Scenario: The action asked for directly without a file says there is no folder
    Given ster has no file open
    When the open-editor action is run
    Then ster says "no file open" and "no folder"

  Scenario: A folder without a project file opens at once and nothing is written into it
    Given ster has a file open
    And the "code" command is on PATH
    When e is pressed
    Then "code" was started with the folder of the file
    And the folder holds no ontology.yml

  Scenario: An editor installed as an application but not on PATH comes with the command that puts it there
    Given ster has a file open
    And VS Code is installed as an application but its command is not on PATH
    When e is pressed
    Then ster shows steps that include "VS Code is installed" and "ln -s"
    And the steps include the command inside the application
    And "code" was not started
