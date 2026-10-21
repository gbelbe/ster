Feature: The server says which viz tools it offers
  A viz tool that is installed appears in the capabilities only once a setting turns it on, so a
  server offers exactly the views it was configured for.

  Scenario: An installed tool that is not enabled is not listed
    Given a server with the viz tools "map" and "graph" installed
    And the setting enables only "map"
    When a client asks for the capabilities with the token
    Then the capabilities list "map"
    And the capabilities do not list "graph"

  Scenario: Without a setting every installed tool is listed
    Given a server with the viz tools "map" and "graph" installed
    When a client asks for the capabilities with the token
    Then the capabilities list "map"
    And the capabilities list "graph"

  Scenario: The capabilities are for clients that hold the token
    Given a server with the viz tools "map" and "graph" installed
    When a client asks for the capabilities without the token
    Then the server answers that the client is not authorised
