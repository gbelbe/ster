Feature: An agent learns the vocabulary of a live endpoint from a few bounded questions
  Counting predicates and types would be a full scan of the graph, which on a virtual store is a full scan of the
  warehouse behind it, and an agent needs names, not counts. The endpoint is asked which types exist and which
  object properties it declares, once, and the answer is remembered for a while.

  Background:
    Given a live SPARQL endpoint that names its types and predicates

  Scenario: The vocabulary is the endpoint's own names
    When an agent asks for the vocabulary
    Then the predicates are the object properties the endpoint declares, with no count
    And the types are the names the endpoint gave, with no count
    And the shape says the graph is a SKOS taxonomy

  Scenario: The endpoint is never asked to count or to group
    When an agent asks for the vocabulary
    Then every request the endpoint received is a bounded select

  Scenario: A second ask is answered from memory
    When an agent asks for the vocabulary twice
    Then the endpoint received its requests only once

  Scenario: An old answer is asked for again
    When an agent asks for the vocabulary and the remembered answer has expired
    Then the endpoint is asked again

  Scenario: An endpoint that cannot list its types tells the agent so
    Given the endpoint refuses to answer
    When an agent asks for the vocabulary
    Then the answer is an error naming the endpoint's complaint

  Scenario: The REST vocabulary comes from the endpoint too
    When a page asks the REST API for the vocabulary
    Then the REST predicates are the names the endpoint gave

  Scenario: Running a query does not make the endpoint list its vocabulary
    When an agent runs a query on the endpoint
    Then the endpoint received only that query

  Scenario: Once the vocabulary was asked, answers write URIs short
    Given the vocabulary was asked
    When an agent runs a query on the endpoint
    Then the answer writes the SKOS namespace as a prefix
