Feature: A model is given small answers, and the way to ask for more
  A model pays for every token it reads. The MCP tools give it a first page, URIs
  written short, the most used terms of the vocabulary and a reminder only once;
  the REST API, which feeds pages that want every row, keeps answering whole.

  Background:
    Given a graph with 30 concepts

  Scenario: A long answer is a first page of 25 rows with the full count
    When an agent runs a query matching more than 25 rows
    Then the answer holds 25 rows
    And the answer says how many rows matched in all
    And the answer says the next page starts at row 25

  Scenario: A small answer is returned whole, with nothing about paging
    When an agent asks whether anything is in the graph
    Then the answer carries no paging keys

  Scenario: An agent reads on with the offset it was given
    Given an agent has run a query matching more than 25 rows
    When the agent asks for the next page
    Then the answer starts at row 25
    And its first row is the 26th row of the whole answer

  Scenario: An agent asks for more rows in one call
    When an agent runs a query matching more than 25 rows asking for 40
    Then the answer holds 40 rows

  Scenario: URIs of known namespaces are written short
    When an agent lists the predicates in use
    Then the rows write the rdf namespace as a prefix
    And the answer lists the prefixes it used and no others

  Scenario: A prefix the query forgot to declare is declared once, and the answer says so
    When an agent runs a query that uses rdf and skos without declaring them
    Then the query is answered
    And the answer lists the prefixes that were declared for it

  Scenario: A prefix nobody knows keeps the engine's error
    When an agent runs a query that uses an unknown prefix
    Then the answer is the engine's error
    And no prefix was declared

  Scenario: The vocabulary is the most used terms, without their duplicate URI
    When an agent asks for the vocabulary
    Then each predicate is a name and a count
    And no full URI is repeated beside the names

  Scenario: An agent asks for fewer terms and is told how many were left out
    When an agent asks for the vocabulary with 1 predicate
    Then the answer holds 1 predicate
    And the answer says how many predicates were left out

  Scenario: The reminder about question metadata is spelled out once per session
    Given an agent session that sends no question metadata
    When the agent runs two queries in that session
    Then the first answer spells out what to send and where
    And the second answer only flags that it is still missing

  Scenario: Answers are compact JSON
    When an agent runs a query matching more than 25 rows
    Then the text of the answer has no indentation

  Scenario: On a real-sized result a default answer is a fraction of the full one
    Given a graph with 100 concepts
    When an agent runs a query matching more than 25 rows
    Then the text of the answer is under a quarter of the size of the REST answer

  Scenario: The REST API still answers whole, and can be paged on request
    When a page asks the REST API for every row
    Then it receives every row and no paging keys
    And asking the REST API for 4 rows at offset 4 gives rows 5 to 8 of the same answer
