Feature: Opening the project folder in a code editor from ster

  ster edits Turtle through its model, but the files are text and an editor shows them best: with turtle-lsp's
  language server it marks the problems in the file itself. Ctrl+E (Explore ▸ "Open folder in editor") hands the
  folder of the open file's project to the editor it finds (VS Code, Cursor, Windsurf, VSCodium or Zed), asks which
  one when it finds several, and says which it used.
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

  Scenario Outline: A VS Code fork is used when it is the only editor
    Given ster has a file open
    And the "<program>" command is on PATH
    When e is pressed
    Then "<program>" was started with the folder of the file
    And ster says "Opened" and "<label>"

    Examples:
      | program  | label    |
      | cursor   | Cursor   |
      | windsurf | Windsurf |
      | codium   | VSCodium |

  Scenario: With several editors ster asks which one
    Given ster has a file open
    And the "code" command is on PATH
    And the "cursor" command is on PATH
    When e is pressed
    Then ster offers "VS Code" and "Cursor"
    And "code" was not started
    And "cursor" was not started

  Scenario: The editor chosen is the only one started
    Given ster has a file open
    And the "code" command is on PATH
    And the "cursor" command is on PATH
    When e is pressed and "Cursor" is chosen
    Then "cursor" was started with the folder of the file
    And "code" was not started
    And ster says "Opened" and "Cursor"

  Scenario: Escape on the choice starts nothing
    Given ster has a file open
    And the "code" command is on PATH
    And the "zed" command is on PATH
    When e is pressed and escape is pressed
    Then "code" was not started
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

  Scenario Outline: An editor installed as an application but not on PATH comes with the command that puts it there
    Given ster has a file open
    And <label> is installed as an application but its command is not on PATH
    When e is pressed
    Then ster shows steps that include "<label> is installed" and "ln -s"
    And the steps include the command inside the application
    And "<program>" was not started

    Examples:
      | program | label    |
      | code    | VS Code  |
      | cursor  | Cursor   |
