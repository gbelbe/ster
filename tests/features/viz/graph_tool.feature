Feature: The server draws a query's triples as a graph
  As someone who ran a CONSTRUCT or DESCRIBE query
  I want a link to a graph of what it returned, served by ster itself
  So that I see how things connect without leaving ster, and without being able to change them

  Scenario: A query that returned triples is offered a graph
    Given a server with the viz tools it ships
    When the viz tools are asked about the triples of a CONSTRUCT
    Then the graph tool offers a link under "/views/graph/"

  Scenario: Plain rows are not offered a graph
    Given a server with the viz tools it ships
    When the viz tools are asked about the rows of a SELECT
    Then the graph tool offers no link

  Scenario: The graph page is served with the means to call its own data route
    Given a server over an ontology with a located place
    When the client opens the graph page
    Then the response status is 200
    And the page carries the API token
    And the page asks "/views/graph/api/payload" for its nodes

  Scenario: The data route turns triples into nodes and edges
    Given a server over an ontology with a located place
    When the client sends the graph a triple with the token
    Then the response status is 200
    And the graph has 2 nodes and 1 edge

  Scenario: A node the query did not name is named from the session's graph
    Given a server over an ontology with a located place
    When the client sends the graph a triple about the located place with the token
    Then the located place is called "Nantes"

  Scenario: The data route refuses a caller without the token
    Given a server over an ontology with a located place
    When the client sends the graph a triple without the token
    Then the response status is 401
