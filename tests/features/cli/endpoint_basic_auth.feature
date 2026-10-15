Feature: Open a SPARQL endpoint with a login and password
  As someone whose triple store asks for a login
  I want to give a login and password instead of building an HTTP header
  So that I can open it, and not type them again next time

  Scenario: A login and password are sent as Basic authentication
    Given a SPARQL endpoint that holds two concepts
    When I print the tree giving the login "alice" and the password "s3cret"
    Then the endpoint received a Basic Authorization header for "alice" and "s3cret"

  Scenario: No login means no Authorization header
    Given a SPARQL endpoint that holds two concepts
    When I print the tree giving no login
    Then the endpoint received no Authorization header

  Scenario: An endpoint that loaded properly remembers its login and password
    Given a SPARQL endpoint that holds two concepts
    When I print the tree giving the login "alice" and the password "s3cret"
    Then the login "alice" and the password "s3cret" are remembered for that endpoint

  Scenario: A rejected login is not remembered
    Given a SPARQL endpoint that answers 401
    When I try to print the tree giving the login "alice" and the password "wrong"
    Then no login is remembered
