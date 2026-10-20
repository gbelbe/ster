Feature: Finding the agent page among other services
  ster looks for its agent page on a range of local ports, where other programs may also listen.

  Scenario: A program that does not speak HTTP does not stop the search
    Given a program on the first port that answers with something that is not HTTP
    And the agent page for the project on the next port
    When ster looks for the agent page
    Then it finds the page on the next port
