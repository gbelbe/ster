Feature: The server draws a result as a chart
  As someone who ran a query that counts things
  I want a link to a chart of it, served by ster itself
  So that I see the counts as bars without any outside service

  Scenario: A count per category is offered a chart
    Given a server with the viz tools it ships
    When the viz tools are asked about a count of stores per brand
    Then the charts tool offers a link under "/views/charts/"
    And the link starts from "bar"

  Scenario: Names alone are not offered a chart
    Given a server with the viz tools it ships
    When the viz tools are asked about a list of store names
    Then the charts tool offers no link

  Scenario: The chart page is served with the means to call the read API
    Given a server with the viz tools it ships
    When the client opens "/views/charts/"
    Then the response status is 200
    And the page carries the API token
    And the page loads its scripts from the server

  Scenario: Chart.js is served by ster, not by a CDN
    Given a server with the viz tools it ships
    When the client opens "/views/charts/assets/chart.umd.min.js"
    Then the response status is 200
    And the body is the vendored Chart.js
