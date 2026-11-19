Feature: ster-query serves one SPARQL endpoint over MCP and HTTP
  A machine that only answers questions needs an endpoint address and the credentials to ask it, nothing else: no
  terminal interface, no file, and no state in the home folder. It is configured by flags or the environment.

  Scenario: A client that sends the token can list and call the tools
    Given ster-query started on an endpoint with the token "dev-token"
    When a client asks for the tools with the token "dev-token"
    Then the answer lists the query tools
    And a query is answered by the endpoint

  Scenario: A client without the right token is refused
    Given ster-query started on an endpoint with the token "dev-token"
    When a client asks for the tools with the token "another-token"
    Then the client is refused

  Scenario: A token that is not given is generated, shown once and kept nowhere
    Given ster-query started on an endpoint without a token
    Then the generated token is printed once and opens the door
    And nothing was written to the home folder

  Scenario: Starting without an endpoint is a usage error
    When ster-query is started without an endpoint
    Then it stops with a usage error that names the flag and the variable
