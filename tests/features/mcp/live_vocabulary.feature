Feature: An agent learns the vocabulary of a live endpoint from a few aggregate queries
  Counting predicates and types cannot walk the graph when the graph stays at the endpoint, so the endpoint is
  asked to count (GROUP BY), once, and the answer is remembered for a while.

  Background:
    Given a live SPARQL endpoint that counts its predicates and types

  Scenario: The vocabulary is the endpoint's own counts
    When an agent asks for the vocabulary
    Then the predicates come with the counts the endpoint gave
    And the types come with the counts the endpoint gave
    And the shape says the graph is a SKOS taxonomy

  Scenario: The endpoint is asked to count, not to hand over triples
    When an agent asks for the vocabulary
    Then every request the endpoint received is an aggregate

  Scenario: A second ask is answered from memory
    When an agent asks for the vocabulary twice
    Then the endpoint received its requests only once

  Scenario: An old answer is asked for again
    When an agent asks for the vocabulary and the remembered answer has expired
    Then the endpoint is asked again

  Scenario: An endpoint that cannot count tells the agent so
    Given the endpoint refuses to count
    When an agent asks for the vocabulary
    Then the answer is an error naming the endpoint's complaint

  Scenario: The REST vocabulary comes from the endpoint too
    When a page asks the REST API for the vocabulary
    Then the REST predicates come with the counts the endpoint gave

  Scenario: Running a query does not make the endpoint count
    When an agent runs a query on the endpoint
    Then the endpoint received only that query

  Scenario: Once the vocabulary was asked, answers write URIs short
    Given the vocabulary was asked
    When an agent runs a query on the endpoint
    Then the answer writes the SKOS namespace as a prefix
