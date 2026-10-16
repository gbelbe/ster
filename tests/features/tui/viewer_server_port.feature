Feature: The TUI talks to the local server through a port
  The TUI never names the server. It asks whatever the start-up installed, and without one it behaves
  as if nothing were running, so an editor started without a server still opens.

  Scenario: no server was installed
    Given no viewer server is installed
    When the TUI asks whether the server is running
    Then the TUI is told it is not running and not serving

  Scenario Outline: an installed server answers for the TUI
    Given an installed viewer server that is running "<running>" and serving "<serving>"
    When the TUI asks whether the server is running
    Then the TUI is told running "<running>" and serving "<serving>"

    Examples:
      | running | serving |
      | yes     | yes     |
      | yes     | no      |
      | no      | no      |

  Scenario: the real server answers with the port it is bound to
    Given ster's own server is bound to port 9124
    When the TUI asks where the server listens
    Then the TUI is told port 9124
    And the TUI is told the server is running

  Scenario: the TUI hands the server a file to serve without naming it
    Given an installed viewer server that records what it is asked
    When the TUI starts the server for a file and publishes its working file
    Then the server was asked to start for that file
    And the server was asked to publish that working file

  Scenario: without a server nothing is started and nothing is pushed
    Given no viewer server is installed
    When the TUI tries to start the server and to publish a working file
    Then no server was started
    And the TUI is told no port is bound

  Scenario: the real server is asked through the port to start and to publish
    Given ster's own server functions are watched
    When the TUI starts the server for a file and publishes its working file
    Then ster's server was asked to start for that file
    And ster's server was asked to publish that working file
    And ster's server reports the port it is bound to and whether it serves
