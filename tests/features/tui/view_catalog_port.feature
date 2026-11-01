Feature: The editor asks a view catalog what it can show, never the modules that draw
  As a front-end beside the editor
  I want to ask for views by name and have the composition root say which exist
  So that an install with no viz shows no view, and one with viz shows the same views as before

  Scenario: With no catalog installed the editor offers no view
    Given no view catalog is installed
    Then the catalog lists no view
    And it can draw nothing, reaches nothing and opens nowhere

  Scenario: The installed catalog lists the views and says where each opens
    Given the real view catalog is installed
    Then the catalog lists the graph, the map and the timeline
    And the map opens at "/views/map/", the timeline at "/views/timeline/" and the graph at "/views/graph/"

  Scenario: A graph with places and dates has something for the map and the timeline
    Given the real view catalog is installed
    And a graph with a place and a date
    Then the map has something to draw and the timeline has something to draw
    And the place is reached by the map and not by the timeline

  Scenario: An empty graph has nothing for any view
    Given the real view catalog is installed
    And an empty graph
    Then neither the map nor the timeline has anything to draw

  Scenario: A view the catalog does not know draws nothing
    Given the real view catalog is installed
    Then the view "hologram" counts nothing, has nothing and opens nowhere
