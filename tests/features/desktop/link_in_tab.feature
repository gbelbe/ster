Feature: A link ster opens becomes a tab of the desktop window

  Inside the desktop app ster does not open the graph, the map, the timeline or the agent page in a browser.
  It hands the link to the window, which shows it as a tab next to ster.

  Scenario: A view opened from ster appears as a tab
    Given the desktop window is open on ster
    When ster opens the "Map" view at "http://127.0.0.1:8765/views/map/"
    Then the window shows the tabs "ster, Map"
    And the "Map" tab is the one showing

  Scenario: A page that does not know the window's secret cannot add a tab
    Given the desktop window is open on ster
    When a page tries to add the tab "Phishing" without the secret
    Then the window shows the tabs "ster"

  Scenario: Only web addresses become tabs
    Given the desktop window is open on ster
    When ster opens the "Script" view at "javascript:alert(1)"
    Then the window shows the tabs "ster"
    And ster is told the link was not shown

  Scenario: Clicking a tab shows it and closing it removes it
    Given the desktop window is open on ster
    And ster opens the "Map" view at "http://127.0.0.1:8765/views/map/"
    When the person clicks the "ster" tab
    Then the "ster" tab is the one showing
    When the person closes the "Map" tab
    Then the window shows the tabs "ster"

  Scenario: ster tells the person a view opened in a tab, not in a browser
    Given the desktop window is open on ster
    When ster opens the "Map" view at "http://127.0.0.1:8765/views/map/"
    Then ster says "Map opened in a tab"

  Scenario: ster tells the person the window could not show a view
    Given the desktop window is open on ster
    When ster opens the "Script" view at "javascript:alert(1)"
    Then ster says "Couldn't open the script in a tab."
