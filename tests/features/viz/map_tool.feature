Feature: The server draws a result as a map
  As someone looking at rows that carry coordinates, or entities that do
  I want a link to a map of them, served by ster itself
  So that I see where things are without leaving ster

  Scenario: A result with coordinate columns is offered a map
    Given a server with the viz tools it ships
    When the viz tools are asked about rows with a latitude and a longitude
    Then the map tool offers a link under "/views/map/"

  Scenario: Names alone are not offered a map
    Given a server with the viz tools it ships
    When the viz tools are asked about a list of names
    Then the map tool offers no link

  Scenario: The map page is served with the means to call its own data route
    Given a server over an ontology with a located place
    When the client opens "/views/map/"
    Then the response status is 200
    And the page carries the API token
    And the page asks "/views/map/api/locate" for its places

  Scenario: The map page can be opened on one entity
    Given a server over an ontology with a located place
    When the client opens the map on the located place
    Then the response status is 200
    And the page is primed with a query over that place

  Scenario: The data route places the entities it is given
    Given a server over an ontology with a located place
    When the client asks the map for the located place with the token
    Then the response status is 200
    And one place comes back

  Scenario: The data route refuses a caller without the token
    Given a server over an ontology with a located place
    When the client asks the map for the located place without the token
    Then the response status is 401
