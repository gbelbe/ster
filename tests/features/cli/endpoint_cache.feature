Feature: Start from the saved copy of an endpoint's graph
  As someone who reopens the same triple store
  I want ster to keep what it fetched and tell me how it compares with the endpoint now
  So that I can load the saved copy instantly or fetch again, knowing how old it is

  Background:
    Given a SPARQL endpoint that holds two concepts

  Scenario: A loaded endpoint is saved
    When I print the endpoint's tree
    Then a saved copy of the endpoint exists

  Scenario: The saved copy loads without asking the endpoint
    Given the endpoint was loaded and saved
    When I load the saved copy
    Then the endpoint was not asked again
    And the tree shows the concept "Tent"

  Scenario: Fetching again replaces the saved copy
    Given the endpoint was loaded and saved
    And the saved copy is two days old
    When I print the endpoint's tree
    Then the saved copy is newer than two days

  Scenario: Different graphs of one endpoint have their own copies
    Given the endpoint was loaded and saved
    Then there is no saved copy of the named graph "https://example.org/graphs/arch"

  Scenario: The menu says how old the saved copy is and how the endpoint has grown
    Given the endpoint was loaded and saved
    And the saved copy is two days old
    When I am offered the saved copy while the endpoint holds 1240 more triples
    Then the menu says "2 days"
    And the menu says "+1,240 triples"

  Scenario: The menu says when the endpoint has not changed in size
    Given the endpoint was loaded and saved
    When I am offered the saved copy while the endpoint holds 0 more triples
    Then the menu says "no change in size"

  Scenario: The menu says when the endpoint's size is unknown
    Given the endpoint was loaded and saved
    When I am offered the saved copy while the endpoint's size is unknown
    Then the menu says "current size is unknown"

  Scenario Outline: The reader chooses between the saved copy and a fresh fetch
    Given the endpoint was loaded and saved
    When I am offered the saved copy and answer "<answer>"
    Then the saved copy is <outcome>

    Examples:
      | answer | outcome  |
      | saved  | loaded   |
      | fetch  | refetched |

  Scenario: The saved copy is the default answer
    Given the endpoint was loaded and saved
    When I am offered the saved copy and just press Enter
    Then the saved copy is loaded

  Scenario: A copy cut short by the limit only serves that same limit
    Given the endpoint was loaded with a row limit of 1
    Then the saved copy serves a read with a row limit of 1
    And the saved copy does not serve a read with the default row limit

  Scenario: Only the five latest copies are kept
    When I load six different graphs of the endpoint
    Then 5 saved copies exist
    And the first graph's copy is gone

  Scenario: Starting from the saved copy says how old it is and offers a refresh
    Given the endpoint was loaded and saved
    And the saved copy is two days old
    When I start the viewer from the saved copy
    Then the notice says "saved copy from 2 days"
    And the notice says "Press R to fetch it again"
    And the session records that the graph came from the "saved copy"

  Scenario: A fresh fetch is recorded as coming from the endpoint
    When I start the viewer from the endpoint
    Then there is no notice
    And the session records that the graph came from the "endpoint"

  Scenario: A read cut short by the limit says so
    When I start the viewer from the endpoint with a row limit of 1
    Then the notice says "the row limit"
