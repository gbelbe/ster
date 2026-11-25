Feature: The desktop app shows ster in a window and stops with it

  `ster desktop` serves the terminal UI, shows a window on a page that holds it as the first tab, and
  stops everything it started when the window closes.

  Scenario: The window opens on a page whose first tab is ster
    Given the desktop app is started in the folder "notes"
    Then the window is shown a page with the tab "ster"
    And the terminal UI was started in the folder "notes"

  Scenario: A view ster opens while the window is up becomes a tab
    Given the desktop app is started and ster opens the "Map" view meanwhile
    Then the window showed the tabs "ster, Map"

  Scenario: Closing the window stops the terminal UI and the page server
    Given the desktop app is started in the folder "notes"
    Then the terminal UI is stopped
    And the page no longer answers

  Scenario: Without a window the app says where its page is and keeps serving
    Given the desktop app is started without a window
    Then the person is told where the page is
    And the app keeps serving until it is interrupted

  Scenario: The terminal UI is served by a child process that is waited for and then ended
    Given the terminal UI's server will answer
    When the app starts the terminal UI in the folder "notes" on port 4321
    Then the child process serves "the-tui" in "notes" on port 4321 with the link address in its environment
    And stopping the terminal UI ends the child process

  Scenario: A terminal UI that never answers is reported and ended
    Given the terminal UI's server will not answer
    When the app starts the terminal UI in the folder "notes" on port 4321
    Then the app is told the terminal UI did not start
    And the child process was ended

  Scenario: The native window shows the page
    When the native window is asked to show "http://127.0.0.1:9/secret/" titled "ster"
    Then the web view opens a window on that page and starts

  Scenario: The terminal UI server serves the command on its port
    When the terminal UI server is started for the folder "notes" on port 4321 with the command "the-tui"
    Then textual-serve serves "the-tui" on port 4321 from the folder "notes" with the right-click menu left to the terminal UI

  Scenario: `ster desktop` opens the window on a folder
    When the person runs `ster desktop notes`
    Then the app is run on the folder "notes" with a native window

  Scenario: `ster desktop --no-window` only says where the page is
    When the person runs `ster desktop notes --no-window`
    Then the app is run on the folder "notes" with no window

  Scenario: A built app checks that it can serve itself
    Given a window page whose first tab is a terminal UI that answers
    When the smoke window looks at the app
    Then it says the app serves its page and its terminal UI

  Scenario: A view that cannot be loaded fails the check by name
    Given a view that cannot be loaded
    When the smoke window looks at the app
    Then the check fails naming the view

  Scenario: A terminal UI that is listening is seen to answer
    Given a window page whose first tab is a terminal UI that answers
    Then the app sees that the terminal UI answers

  Scenario: The program starts its children by flag
    When the program is started with the flag "--serve-tui"
    Then it serves the terminal UI
    When the program is started with the flag "--tui"
    Then it wires ster and opens the terminal UI
    When the program is started with the flag "--smoke"
    Then it runs the smoke window
    When the program is started with no flag
    Then it opens the native window

  Scenario: A built app starts its children as itself
    Given the program is a built app
    Then it starts its children with its own executable

  Scenario: Closing the app by terminating it stops what it started
    When a terminate signal reaches the launcher
    Then the launcher exits cleanly

  Scenario: Without a window the app waits for as long as it runs
    When the app waits with no window
    Then it blocks on an event nothing sets

  Scenario: The ster command line learns the desktop command
    When the ster command line starts
    Then it can run `ster desktop`

  Scenario: The terminal UI gets a viewer-server port of its own
    Given the desktop app is started in the folder "notes"
    Then the terminal UI was given a viewer-server port that is not the one it is served on

  Scenario: A viewer-server port named in the environment wins over the saved one
    Given a saved viewer-server port of 9000
    When the environment names the viewer-server port 54321
    Then the server settings answer port 54321

  Scenario: A viewer-server port that is not a port is ignored
    Given a saved viewer-server port of 9000
    When the environment names the viewer-server port "not-a-port"
    Then the server settings answer port 9000

  Scenario: A built app starts the agent page as itself
    Given the program is a built app
    When the agent page's start command is asked for
    Then it is the app itself with the agent-page flag

  Scenario: The agent-page flag runs the agent page instead of the window
    When the app is started with the agent-page flag and the project "notes"
    Then the agent page ran for the project "notes"
    And no window was opened
