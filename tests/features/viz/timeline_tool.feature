Feature: The server draws a result as a timeline
  As someone looking at rows that carry dates, or entities that do
  I want a link to a timeline of them, served by ster itself
  So that I see when things happen without leaving ster

  Scenario: A result with a date column is offered a timeline
    Given a server with the viz tools it ships
    When the viz tools are asked about rows dated by month
    Then the timeline tool offers a link under "/views/timeline/"

  Scenario: Names alone are not offered a timeline
    Given a server with the viz tools it ships
    When the viz tools are asked about a list of names
    Then the timeline tool offers no link

  Scenario: The timeline page is served with the means to call its own data route
    Given a server over an ontology with a dated place
    When the client opens "/views/timeline/"
    Then the response status is 200
    And the page carries the API token
    And the page asks "/views/timeline/api/items" for its items

  Scenario: The timeline page can be opened on one entity
    Given a server over an ontology with a dated place
    When the client opens the timeline on the dated place
    Then the response status is 200
    And the page is primed with a query over that place

  Scenario: The data route dates the entities it is given
    Given a server over an ontology with a dated place
    When the client asks the timeline for the dated place with the token
    Then the response status is 200
    And one item comes back

  Scenario: The data route refuses a caller without the token
    Given a server over an ontology with a dated place
    When the client asks the timeline for the dated place without the token
    Then the response status is 401
