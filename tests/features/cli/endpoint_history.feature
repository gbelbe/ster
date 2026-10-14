Feature: Remember the SPARQL endpoints that worked
  As someone who opens the same triple stores again and again
  I want ster to offer the endpoints that loaded properly before
  So that I pick one instead of retyping its address

  Scenario: An endpoint that loaded properly is remembered
    Given a SPARQL endpoint that holds two concepts
    When I print the endpoint's tree
    Then the endpoint is the first one remembered

  Scenario: An endpoint that could not be reached is not remembered
    When I try to print the tree of an endpoint nobody listens on
    Then no endpoint is remembered

  Scenario: Only the ten latest endpoints are kept
    Given eleven endpoints were remembered one after the other
    Then ten endpoints are remembered and the first one is gone

  Scenario: Using a remembered endpoint again moves it to the top
    Given two endpoints were remembered
    When the older one is remembered again
    Then the older one is listed first, once
