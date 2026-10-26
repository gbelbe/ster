Feature: A result is offered the charts that fit it
  As someone looking at the rows a query returned
  I want to be offered the charts that suit them, with the one to start from
  So that I do not have to guess whether bars, a line or a key figure says it best

  Scenario: A count per category is offered as bars, with a doughnut as the alternative
    Given a result with the columns "brand" and "n" and the rows "A, 30", "B, 13" and "C, 4"
    When the fitting charts are listed
    Then the charts are "bar" and "donut"
    And the chart to start from is "bar"

  Scenario: A figure over time is offered as a line
    Given a result with the columns "year" and "n" and the rows "2021, 1", "2022, 2" and "2023, 3"
    When the fitting charts are listed
    Then the charts are "line" and "bar"
    And the chart to start from is "line"

  Scenario: A single value is offered as a key figure
    Given a result with the columns "n" and the rows "18"
    When the fitting charts are listed
    Then the charts are "kpi"
    And the chart to start from is "kpi"

  Scenario: Names alone are not offered any chart
    Given a result with the columns "store" and the rows "A" and "B"
    When the fitting charts are listed
    Then no chart is offered
