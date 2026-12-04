Feature: Opening the project folder in a code editor from ster

  ster edits Turtle through its model, but the files are text and an editor shows them best: with turtle-lsp's
  language server it marks the problems in the file itself. Ctrl+E (Explore ▸ "Open folder in editor") hands the
  folder of the open file's project to the editor it finds (VS Code, Cursor, Windsurf, VSCodium or Zed), asks which
  one when it finds several, and says which it used.
  The language server needs no project file, so the folder opens as it is and ster writes nothing into it.
  A VS Code editor shows the findings only through ster's extension: when the editor does not have it, ster offers to
  write, build and install it first, and opens the folder either way.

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

  Scenario: An editor that has the extension opens at once
    Given ster has a file open
    And the "code" command is on PATH
    And VS Code has turtle-lsp's extension
    When e is pressed
    Then "code" was started with the folder of the file
    And the extension was not set up

  Scenario: An editor without the extension is offered the setup and opened after it
    Given ster has a file open
    And the "code" command is on PATH
    And VS Code lacks turtle-lsp's extension
    When e is pressed and "Set up and open" is chosen
    Then ster offers "Set up and open" and "Open as it is"
    And the extension was set up in "VS Code" with the program of turtle-lsp
    And "code" was started with the folder of the file
    And ster says "extension is installed" and "VS Code"

  Scenario: The setup can be declined and the folder opens as it is
    Given ster has a file open
    And the "code" command is on PATH
    And VS Code lacks turtle-lsp's extension
    When e is pressed and "Open as it is" is chosen
    Then the extension was not set up
    And "code" was started with the folder of the file

  Scenario: Escape on the offer starts nothing
    Given ster has a file open
    And the "code" command is on PATH
    And VS Code lacks turtle-lsp's extension
    When e is pressed and escape is pressed
    Then the extension was not set up
    And "code" was not started

  Scenario: Without Node.js ster says so and opens the folder
    Given ster has a file open
    And the "code" command is on PATH
    And VS Code lacks turtle-lsp's extension
    And Node.js is not installed
    When e is pressed
    Then ster says "Node.js" and "Language server for .ttl files"
    And the extension was not set up
    And "code" was started with the folder of the file

  Scenario: Without the turtle-lsp program ster says so and opens the folder
    Given ster has a file open
    And the "code" command is on PATH
    And VS Code lacks turtle-lsp's extension
    And ster has no turtle-lsp program
    When e is pressed
    Then ster says "turtle-lsp program" and "Language server for .ttl files"
    And the extension was not set up
    And "code" was started with the folder of the file

  Scenario: A setup that fails says why and the folder still opens
    Given ster has a file open
    And the "code" command is on PATH
    And VS Code lacks turtle-lsp's extension
    And the setup fails with "npm install failed: offline"
    When e is pressed and "Set up and open" is chosen
    Then ster says "Could not set up" and "npm install failed: offline"
    And "code" was started with the folder of the file

  Scenario: Zed is opened without asking about the extension
    Given ster has a file open
    And the "zed" command is on PATH
    And VS Code lacks turtle-lsp's extension
    When e is pressed
    Then "zed" was started with the folder of the file
    And the extension was not set up

  Scenario: The setup runs its commands in order and the editor ends up with the extension
    Given ster has a file open
    And the "code" command lists and installs extensions
    And npm and npx are on PATH
    When e is pressed and "Set up and open" is chosen
    Then ster offers "Set up and open" and "Open as it is"
    And the extension was written with the program of turtle-lsp
    And npm installed its dependencies, npx built the extension and the editor installed it
    And "code" was started with the folder of the file

  Scenario: An editor that lists the extension is not asked about it
    Given ster has a file open
    And the "code" command lists and installs extensions
    And the editor already lists turtle-lsp's extension
    And npm and npx are on PATH
    When e is pressed
    Then "code" was started with the folder of the file
    And nothing was built or installed

  Scenario: A build that fails stops the setup and the folder still opens
    Given ster has a file open
    And the "code" command lists and installs extensions
    And npm and npx are on PATH but npm fails with "registry unreachable"
    When e is pressed and "Set up and open" is chosen
    Then ster says "Could not set up" and "registry unreachable"
    And nothing was built or installed
    And "code" was started with the folder of the file
