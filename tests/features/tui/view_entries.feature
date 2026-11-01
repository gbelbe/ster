Feature: The editor offers a view key only for a view the install has
  As someone running ster with or without the viz tools
  I want the map, timeline and graph keys to exist only when their views do
  So that an install with no viz shows no view entries, instead of keys that fail

  Scenario: With no viz installed the editor binds no view key
    Given no view catalog is installed
    Then the editor offers no map key, no timeline key and no graph key
    And the query workspace offers no map key, no timeline key and no graph key

  Scenario: With the views installed every view key is offered
    Given the real view catalog is installed
    Then the editor offers the map key and the timeline key
    And the query workspace offers the map key, the timeline key and the graph key

  Scenario: Keys that open no view are not touched
    Given no view catalog is installed
    Then the key "run" is left to the screen
