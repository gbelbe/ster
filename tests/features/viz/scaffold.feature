Feature: A new viz tool starts from something that works
  "ster viz new" writes a tool that already passes the conformance suite, so an author changes a
  working tool and the suite says what each change breaks.

  Scenario: A tool is created from a name
    When I run "ster viz new demo"
    Then the folder "ster-viz-demo" holds a package, an entry point and a conformance test
    And the command says what to run next

  Scenario: An existing folder is never overwritten
    Given a folder "ster-viz-demo" holding my own file
    When I run "ster viz new demo"
    Then the command fails saying the folder already exists
    And my file is untouched

  Scenario: A name that is not a valid view name is refused
    When I run "ster viz new Bad Name"
    Then the command fails and nothing is created
