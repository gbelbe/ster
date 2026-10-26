Feature: The server hosts the pages of the viz tools
  As someone who installs a viz tool
  I want the server to serve its pages under its own address
  So that a tool is added by installing it, and removed by turning it off

  Scenario: An installed tool's page is served under its own name
    Given a server with the viz tool "charts" installed
    When the client opens "/views/charts/"
    Then the response status is 200
    And the page is the one the tool drew

  Scenario: A tool that is turned off has no page
    Given a server with the viz tool "charts" installed but turned off
    When the client opens "/views/charts/"
    Then the response status is 404

  Scenario: The server starts with no viz tool at all
    Given a server with no viz tool installed
    When the client opens "/views/charts/"
    Then the response status is 404

  Scenario: A tool's data route answers a caller who has the token
    Given a server with the viz tool "dates" installed with a data route
    When the client posts to "/views/dates/api/count" with the token
    Then the response status is 200
    And the answer counts the triples the tool could read

  Scenario: A tool's data route refuses a caller without the token
    Given a server with the viz tool "dates" installed with a data route
    When the client posts to "/views/dates/api/count" without the token
    Then the response status is 401

  Scenario: A tool's data route can refuse a request and say why
    Given a server with the viz tool "dates" installed with a data route
    When the client posts to "/views/dates/api/refuse" with the token
    Then the response status is 422
    And the answer says "nothing to see"
