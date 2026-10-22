Feature: An endpoint that keeps no prefixes is read with prefixes ster chose, and says so
  The ontology of an endpoint is written, name after name, as a full address when the endpoint keeps no prefix for
  it, and a vocabulary repeats that address hundreds of times. A namespace written more than once gets a short prefix
  that starts with ster_, so it cannot be taken for one the endpoint defines; the prefixes the endpoint keeps come
  first and are never replaced, and a query written with a chosen prefix runs with the prefix declared for it.

  Scenario: A namespace with no prefix is given one that starts with ster_
    Given an endpoint that keeps no prefix for its ontology
    When an agent asks for the vocabulary of a live session
    Then its names are written with a prefix that starts with ster_
    And the vocabulary says that prefix was chosen by ster

  Scenario: A prefix the endpoint keeps is used and nothing is chosen
    Given an endpoint that keeps a prefix for its ontology
    When an agent asks for the vocabulary of a live session
    Then its names are written with the prefix the endpoint keeps
    And the vocabulary chose no prefix

  Scenario: A query written with a chosen prefix runs with the prefix declared for it
    Given an endpoint that keeps no prefix for its ontology
    When an agent runs a query written with the chosen prefix
    Then the endpoint received the query with its prefix declared
    And the answer says which prefix was declared

  Scenario: A file keeps the prefixes it wrote
    Given a file whose ontology has its own prefix
    When an agent asks for the vocabulary of that file
    Then no prefix starting with ster_ appears
