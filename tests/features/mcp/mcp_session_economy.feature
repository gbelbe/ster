Feature: A model is not told twice what it already knows, and is told what its empty answers mean
  Within one session the prefix table of an answer is sent once and then only what is new. A search writes
  its URIs short. A query that finds nothing is told which of its names the graph has never heard of, and
  what was probably meant: advice only, the answer itself does not change.

  Background:
    Given a graph with 30 concepts

  Scenario: The prefix table is told once to a session, then only what is new
    Given an agent session
    When the agent lists the predicates in use twice
    Then the first answer carries the prefix table
    But the second answer does not repeat it

  Scenario: Without a session the table is sent every time
    When the agent lists the predicates in use twice
    Then the first answer carries the prefix table
    And the second answer carries it too

  Scenario: A search writes its URIs short and gives the table once
    Given a graph read from a file that binds the zoo prefix
    And an agent session
    When the agent searches for "do" twice
    Then the hits have short URIs
    And the first search carries the prefix table
    But the second search does not repeat it

  Scenario: A query that finds nothing is told which name is a typo
    When the agent runs a query with the misspelt predicate "skos:prefLable"
    Then the answer has no rows
    And it says "skos:prefLable" is unknown and suggests "skos:prefLabel"

  Scenario: A query that finds rows is not checked
    When the agent runs a query that finds concepts
    Then the answer has rows
    And it says nothing about unknown names

  Scenario: A name that is only a subject is not blamed
    When the agent asks for the broader concept of a concept that exists
    Then the answer has no rows
    And only the predicate "skos:broader" is reported as unknown

  Scenario: The list of tools stays small
    When the agent lists the tools
    Then the list is under 7200 characters
