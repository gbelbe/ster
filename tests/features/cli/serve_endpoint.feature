Feature: Serving an endpoint live to an agent, without the terminal viewer
  `ster serve --endpoint URL` does for a SPARQL endpoint what `ster serve FILE` does for a file: it starts the
  API and the MCP server. The endpoint is not copied; the agent's queries go to it, and it can be neither
  edited nor saved from here.

  Scenario: The endpoint is served live and the agent's query reaches it
    Given an endpoint that answers
    When the reader serves it with --endpoint
    And an agent runs a SELECT through the MCP server
    Then the query reached the endpoint
    And the endpoint was not copied

  Scenario: The reader is told where the MCP server is, as for a file
    Given an endpoint that answers
    When the reader serves it with --endpoint
    Then the banner shows the MCP address and the token

  Scenario: A file and an endpoint together are refused
    When the reader serves a file and gives --endpoint
    Then the command stops saying to give a file or --endpoint, not both

  Scenario: Neither a file nor an endpoint is refused
    When the reader serves with neither a file nor --endpoint
    Then the command stops saying a file or --endpoint is needed

  Scenario: Context files only make sense with a file
    When the reader serves an endpoint and gives --context-files
    Then the command stops saying context files need a file

  Scenario: Editing is unavailable on a served endpoint
    Given an endpoint that answers
    When the reader serves it with --endpoint
    And a client asks the API to add a class
    Then the API answers that editing is unavailable

  Scenario: A refused login stops the server before it starts
    Given an endpoint that refuses the login
    When the reader serves it with --endpoint
    Then the command stops with the refusal
    And no server was started

  Scenario: Serving a file and serving an endpoint start the same server
    Given a file and an endpoint that answers
    When each is served in turn
    Then both start the API with the same token, routes and MCP address
