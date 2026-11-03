Feature: Generate a SPARQL query from a natural-language question

  On the SPARQL page, a question typed in plain language is sent to the
  user's chosen local agent, which answers with a SPARQL query. The query
  is placed in the editor for review; it is never run automatically.

  Background:
    Given the SPARQL page is open on a loaded ontology

  Scenario: A question becomes a query in the editor
    Given a usable agent that answers with a SPARQL query
    When I ask "which classes have no instances?"
    Then the editor contains the agent's query
    And the query has not been run

  Scenario: The agent gets the ontology's vocabulary
    Given a usable agent that answers with a SPARQL query
    When I ask "anything"
    Then the prompt sent to the agent lists the ontology's prefixes and predicates

  Scenario: Talk to graph reads the vocabulary from the source the CLI installed
    Given a usable agent that answers with a SPARQL query
    And the MCP plugin is on
    And the vocabulary source is the CLI's
    When Talk to graph generates a query for "anything"
    Then the query is the agent's
    And the prompt sent to the agent lists the ontology's prefixes and predicates

  Scenario: Talk to graph refuses when no vocabulary source is installed
    Given the MCP plugin is on
    And no vocabulary source is installed
    When Talk to graph generates a query for "anything"
    Then I am told no vocabulary source is installed

  Scenario: No agent is available
    Given no usable agent
    When I ask "anything"
    Then I am told no agent is set up
    And the editor is unchanged

  Scenario: The answer holds no query
    Given a usable agent that answers with plain text only
    When I ask "anything"
    Then I am told the agent returned no query
    And the editor is unchanged

  Scenario: The global agent choice applies by default
    Given the config menu has "opencode.json" as the agent
    And the project has no agent of its own
    When the agent that would answer is looked up
    Then it is "opencode.json"

  Scenario: A project choice overrides the global one
    Given the config menu has "opencode.json" as the agent
    And the project chose "claude-code.json" on the agent page
    When the agent that would answer is looked up
    Then it is "claude-code.json"

  Scenario: Choosing the agent in the config menu
    When I pick "opencode.json" as the agent in the config menu
    Then the global agent file names "opencode.json"
