Feature: The data behind the map and the timeline
  As someone who opens a map or a timeline from a query result
  I want the server to place my rows and to group them in lanes
  So that the page shows where things are, when they happen, and what holds what

  Scenario: The places that contain a result come back as context for it
    Given an ontology of a shop in a city in a country
    When the map asks to place the shop
    Then the city and the country come back beside the shop
    And only the shop is marked as a result
    And the places carry their depth in the hierarchy

  Scenario: A place with nowhere to be drawn is kept rather than dropped
    Given an ontology of a shop in a city in a country
    When the map asks to place a city that has no shop and no shape
    Then the city comes back unmapped

  Scenario: Stories grouped by product fall into one swimlane per product
    Given a roadmap of three stories in two products
    When the timeline asks for the three stories grouped by product
    Then the swimlanes are "Checkout" with 2 and "Search" with 1
    And the stories sit in one lane of 3

  Scenario: A timeline opened on one entity is primed with a query over what it reaches
    Given a roadmap of three stories in two products
    When the timeline page is opened on one story
    Then the page carries a query asking for that story with its label
