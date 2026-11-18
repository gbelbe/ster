Feature: The tabs of the desktop window

  The desktop app shows ster in a window. The views ster would open in a browser (the graph, the map, the
  timeline, the agent page) open as tabs of that window instead. The first tab holds ster itself and stays.

  Scenario: The window starts with ster alone
    Given a new desktop window
    Then the tabs are "ster"
    And the tab showing is "ster"

  Scenario: Opening a view adds a tab and shows it
    Given a new desktop window
    When the "Map" view is opened at "http://127.0.0.1:8765/views/map/"
    Then the tabs are "ster, Map"
    And the tab showing is "Map"

  Scenario: Opening a page that is already open shows its tab instead of adding another
    Given a new desktop window
    And the "Map" view is opened at "http://127.0.0.1:8765/views/map/"
    And the "Timeline" view is opened at "http://127.0.0.1:8765/views/timeline/"
    When the "Map" view is opened at "http://127.0.0.1:8765/views/map/"
    Then the tabs are "ster, Map, Timeline"
    And the tab showing is "Map"

  Scenario: A page opened without a name is named for the address it comes from
    Given a new desktop window
    When a page is opened at "http://127.0.0.1:8790/chat"
    Then the tabs are "ster, 127.0.0.1:8790"

  Scenario: Closing the tab that is showing brings back the one to its left
    Given a new desktop window
    And the "Map" view is opened at "http://127.0.0.1:8765/views/map/"
    And the "Timeline" view is opened at "http://127.0.0.1:8765/views/timeline/"
    When the "Timeline" tab is closed
    Then the tabs are "ster, Map"
    And the tab showing is "Map"

  Scenario: Closing a tab that is not showing leaves the showing tab alone
    Given a new desktop window
    And the "Map" view is opened at "http://127.0.0.1:8765/views/map/"
    And the "Timeline" view is opened at "http://127.0.0.1:8765/views/timeline/"
    When the "Map" tab is closed
    Then the tabs are "ster, Timeline"
    And the tab showing is "Timeline"

  Scenario: The ster tab cannot be closed
    Given a new desktop window
    When the "ster" tab is closed
    Then the tabs are "ster"
    And closing was refused
