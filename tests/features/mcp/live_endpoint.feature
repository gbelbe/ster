Feature: An agent queries an endpoint as it is, without copying it first
  Opening an endpoint in live mode keeps no copy of its triples. What an agent asks is sent to the endpoint,
  which is asked for one row more than the page, so that "there is more" is known without counting and without
  downloading what the agent will not read.

  Background:
    Given a live SPARQL endpoint holding 60 rows

  Scenario: Only the page asked for is requested from the endpoint
    When an agent runs a listing query
    Then the endpoint was asked for 26 rows, not 60
    And the answer holds 25 rows
    And the answer says more rows exist, without a total

  Scenario: The next page is asked for with an offset
    When an agent runs a listing query and then reads on with the offset it was given
    Then the second request carries an offset of 25
    And the second answer starts at row 25

  Scenario: A limit the agent wrote itself is respected
    When an agent runs a listing query that ends with LIMIT 10
    Then the endpoint was asked for 11 rows at most
    And the answer holds 10 rows

  Scenario: A limit the agent wrote is respected on the next page too
    When an agent reads the second page of a listing query that ends with LIMIT 30
    Then the answer holds 5 rows
    And the answer says nothing more exists

  Scenario: An ASK is sent as it is
    When an agent asks whether anything exists
    Then the endpoint received the ASK unchanged
    And the answer is true

  Scenario: The login of the endpoint travels with every request
    Given the endpoint wants a login
    When an agent runs a listing query
    Then the request carried a Basic Authorization header

  Scenario: A write query never reaches the endpoint
    When an agent sends an INSERT
    Then the answer is refused as a read-only violation
    And the endpoint received nothing

  Scenario: An endpoint that answers with an error is reported as the query's error
    Given the endpoint answers with an error
    When an agent runs a listing query
    Then the answer is a query error naming the endpoint's complaint

  Scenario: An endpoint that is too slow is reported as a timeout
    Given the endpoint does not answer in time
    When an agent runs a listing query
    Then the answer is a timeout

  Scenario: The agent's own short default does not cut a live query short
    Given the endpoint answers after a short wait
    When an agent runs a listing query
    Then the answer holds the rows

  Scenario: The REST API asks the endpoint for the page it was given
    When a page asks the REST API for 25 rows of the listing
    Then the endpoint was asked for 26 rows, not 60
    And the REST answer holds 25 rows

  Scenario: The REST API without a limit is held to a safety cap
    When a page asks the REST API for the listing with no limit
    Then the endpoint was asked for one row more than the safety cap
