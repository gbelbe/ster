Feature: A query result is recognised for what it holds
  Every view decides from the shape of a result whether it can draw it. One set of rules says what
  the columns are, so a chart, a map and a timeline never disagree about the same table.

  Scenario: A count per category is recognised as an aggregate
    Given a result with the columns "region" and "total" and the rows "North, 5" and "South, 7"
    When the result is profiled
    Then "region" is a category and "total" is a measure
    And the result is an aggregate

  Scenario: Latitude and longitude columns are recognised as coordinates
    Given a result with the columns "name", "lat" and "lon" and the rows "Lille, 50.6, 3.06"
    When the result is profiled
    Then the result has coordinates
    And the result is not an aggregate

  Scenario: Dated rows are recognised
    Given a result with the columns "month" and "total" and the rows "2024-01, 5" and "2024-02, 7"
    When the result is profiled
    Then "month" is a date and "total" is a measure

  Scenario: A column that only repeats a label is hidden
    Given a result of entities with the labels "A" and "B"
    When the result is profiled
    Then only the label is offered as a category
    And the entities stay available for lookup
