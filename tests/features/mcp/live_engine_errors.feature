Feature: An agent is told when the endpoint's own engine is failing
  A live endpoint can answer a perfectly good query with a server error of its own (HTTP 500, "NOT YET
  IMPLEMENTED"). An agent that reads that as a fault in its SPARQL keeps rewording the same query. The answer
  therefore says, from the first server error, that the engine failed and not the syntax, and from the second in a
  row suggests changing the structure of the query. No query is ever refused because of it.

  Scenario: A healthy endpoint gets no extra words
    Given a live SPARQL endpoint that answers every query
    When an agent runs 5 queries
    Then no answer carries an engine note

  Scenario: The first server error says it is not the agent's syntax
    Given a live SPARQL endpoint that fails with HTTP 500
    When an agent runs a query
    Then the answer keeps the endpoint's message
    And it adds that the endpoint's engine failed, not the query's syntax

  Scenario: The second one in a row suggests simplifying the structure
    Given a live SPARQL endpoint that fails with HTTP 500
    When an agent runs 2 queries
    Then the second answer suggests one pattern per query and dropping the type constraint

  Scenario: Every query is still sent
    Given a live SPARQL endpoint that fails with HTTP 500
    When an agent runs 6 queries
    Then all 6 were sent to the endpoint

  Scenario: An answer starts the count again
    Given a live SPARQL endpoint that fails, answers, then fails again
    When an agent runs 3 queries
    Then the third answer carries only the first note

  Scenario: A mistake in the query's own syntax is not blamed on the endpoint
    Given a live SPARQL endpoint that refuses a query with HTTP 400
    When an agent runs a query
    Then the answer carries no engine note
