Feature: A live vocabulary is learnt from the endpoint's own types, quickly
  An endpoint that infers its own schema lists the types of the W3C vocabularies (rdf:Property, owl:Class,
  rdfs:Datatype, …) among the first it knows. The vocabulary gives an example subject of the types of the reader's
  own domain, and asks for those examples together.

  Scenario: Types of the reader's domain are given an example before any W3C vocabulary type
    Given an endpoint listing rdf:Property, owl:Class and two types of its own domain
    When an agent asks for the vocabulary
    Then an example of each of the two domain types was asked for
    And no example of rdf:Property or owl:Class was asked for

  Scenario: An endpoint holding only W3C vocabulary types is still described
    Given an endpoint listing only owl:Class and rdf:Property
    When an agent asks for the vocabulary
    Then an example of each of those types was asked for

  Scenario: The example questions are asked together, not one after the other
    Given an endpoint listing eight types of its own domain, each slow to answer
    When an agent asks for the vocabulary
    Then the questions overlapped in time
    And the vocabulary lists the examples in the order the endpoint named the types

  Scenario: A type whose example cannot be had does not spoil the others
    Given an endpoint listing three domain types, one of which fails
    When an agent asks for the vocabulary
    Then the examples of the other two types are listed

  Scenario: No more than the usual number of types is given an example
    Given an endpoint listing twenty types of its own domain
    When an agent asks for the vocabulary
    Then at most eight example questions were sent

  Scenario: Starting a live session warms the vocabulary once
    Given an endpoint listing two types of its own domain
    When a live session starts and the warm-up finishes
    Then an agent's first vocabulary request sends nothing to the endpoint
