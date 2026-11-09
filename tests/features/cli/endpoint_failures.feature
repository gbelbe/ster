Feature: An endpoint that fails says what happened and what to check
  A person who opens an endpoint must not be left at a loading bar or with a bare "could not reach": the
  message names the cause (no connection, an unknown host name, a refused port, a refused login, a wrong
  path, a server that failed) and what to look at.

  Scenario Outline: An endpoint that answers with an error says what to check
    Given an endpoint that answers <status>
    When I print the endpoint's tree
    Then the command fails and says to check "<advice>"

    Examples:
      | status | advice                 |
      | 401    | the login and password |
      | 404    | the path               |
      | 503    | try again later        |

  Scenario: A host name that does not exist says what to check
    Given an endpoint on a host name that does not exist
    When I print the endpoint's tree
    Then the command fails and says to check "the spelling of the host name"

  Scenario: A refused port says nothing is listening there
    Given the endpoint is down
    When I print the endpoint's tree
    Then the command fails and says to check "the port number"

  Scenario: An unreachable endpoint is reported in the viewer instead of left loading
    Given the endpoint is down
    When I open the unreachable endpoint in the viewer
    Then the loading screen says the endpoint could not be reached and what to check
