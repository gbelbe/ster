Feature: The conformance suite catches a viz tool that does not plug in
  Every viz tool runs the same checks against itself. A check that cannot fail proves nothing, so each
  one is shown failing on a tool built to break it.

  Scenario: A well-formed tool passes every check
    Given a well-formed viz tool
    When the conformance suite runs against it
    Then all 8 checks pass

  Scenario: A tool that builds links on localhost is refused
    Given a viz tool that builds its links on localhost
    When the conformance suite runs against it
    Then the check "offer" fails saying that the public base URL is ignored
    And the other 7 checks pass

  Scenario: A tool that loads a library from a CDN is refused
    Given a viz tool whose assets load a script from a CDN
    When the conformance suite runs against it
    Then the check "mount" fails saying that an external address is loaded
