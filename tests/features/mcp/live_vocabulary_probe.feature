Feature: A live vocabulary is learnt from the endpoint's own types, quickly
  An endpoint that infers its own schema lists the types of the W3C vocabularies (rdf:Property, owl:Class,
  rdfs:Datatype, …) among the first it knows, and asking which predicates their instances carry is the slowest
  question there is. The vocabulary asks about the types of the reader's own domain, and asks about them together.

  Scenario: Types of the reader's domain are asked about before any W3C vocabulary type
    Given an endpoint listing rdf:Property, owl:Class and two types of its own domain
    When an agent asks for the vocabulary
    Then the predicates of the two domain types were asked for
    And the predicates of rdf:Property and owl:Class were not asked for

  Scenario: An endpoint holding only W3C vocabulary types is still described
    Given an endpoint listing only owl:Class and rdf:Property
    When an agent asks for the vocabulary
    Then the predicates of those types were asked for

  Scenario: The predicate questions are asked together, not one after the other
    Given an endpoint listing eight types of its own domain, each slow to answer
    When an agent asks for the vocabulary
    Then the questions overlapped in time
    And the vocabulary lists the predicates of every type in the order the endpoint named the types

  Scenario: A type that cannot be asked about does not spoil the others
    Given an endpoint listing three domain types, one of which fails
    When an agent asks for the vocabulary
    Then the predicates of the other two types are listed

  Scenario: No more than the usual number of types is asked about
    Given an endpoint listing twenty types of its own domain
    When an agent asks for the vocabulary
    Then at most eight predicate questions were sent

  Scenario: Starting a live session warms the vocabulary once
    Given an endpoint listing two types of its own domain
    When a live session starts and the warm-up finishes
    Then an agent's first vocabulary request sends nothing to the endpoint
