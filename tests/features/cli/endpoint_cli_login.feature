Feature: Signing in to an endpoint from the command line, the way curl and docker do
  A login is given with --user. The password is never a command-line value (it would stay in the shell history
  and in the process list): it is read from standard input with --password-stdin, from STER_ENDPOINT_PASSWORD,
  from what ster remembered for that endpoint, or asked for with nothing shown on screen.

  Scenario: The password is asked for, hidden, when only a login is given
    Given an endpoint that needs a login
    When the reader gives the login "registry" in a terminal and types the password
    Then the endpoint receives a Basic authorization for "registry"
    And the password was not echoed

  Scenario: The password is read from standard input for scripts
    Given an endpoint that needs a login
    When the reader gives the login "registry" and --password-stdin with the password on standard input
    Then the endpoint receives a Basic authorization for "registry"

  Scenario: The password is read from the environment in a pipeline
    Given an endpoint that needs a login
    And STER_ENDPOINT_PASSWORD holds the password
    When the reader gives the login "registry" with no terminal
    Then the endpoint receives a Basic authorization for "registry"

  Scenario: What ster remembered for the endpoint is used when no login is given
    Given an endpoint that needs a login
    And ster remembers the login "registry" for that endpoint
    When the reader gives no login
    Then the endpoint receives a Basic authorization for "registry"

  Scenario: A login with no password and no terminal is refused instead of waiting
    Given an endpoint that needs a login
    When the reader gives the login "registry" with no terminal and no password
    Then the command stops saying a password is needed
    And nothing was sent to the endpoint

  Scenario: A password written into the address is still refused
    When the reader gives the address "https://registry:secret@example.org/sparql"
    Then the command stops saying credentials do not belong in the address
