Feature: Every enabled viz tool is a show tool, and an answer links to the views that can draw it
  The MCP tools of the views are not written one by one: each enabled viz tool declares what it is,
  and the server lists a show_<view> tool for it. A query's answer carries a link for every tool
  that can draw its result.

  Background:
    Given a graph with a few concepts

  Scenario: The tool list holds a show tool per enabled viz tool
    Given the viz tools "fake" and "road-map" are enabled
    When a client lists the tools
    Then the list holds show_fake and show_road_map
    And the list still holds run_sparql

  Scenario: Without viz tools the list is the usual one
    When a client lists the tools
    Then no tool is a show tool

  Scenario: A show tool declares the options of its view
    Given the viz tool "fake" is enabled with the option "zoom"
    When a client lists the tools
    Then show_fake takes query, open and zoom

  Scenario: A result the view can draw is linked
    Given the viz tool "fake" is enabled
    When a client shows a query with 3 rows in "fake"
    Then the answer links the view "fake" with 3 items
    And the page was not opened

  Scenario: A page is opened when the caller can open it
    Given the viz tool "fake" is enabled
    And the caller can open a browser
    When a client shows a query with 3 rows in "fake"
    Then the page was opened

  Scenario: The options of the call reach the view
    Given the viz tool "fake" is enabled with the option "zoom"
    When a client shows a query with 3 rows in "fake" with zoom 7
    Then the view was asked with zoom 7

  Scenario: A result the view cannot draw says why
    Given the viz tool "fake" is enabled
    When a client shows a query with no rows in "fake"
    Then the answer says the view "fake" is unavailable because there are no rows

  Scenario: A show tool needs a query
    Given the viz tool "fake" is enabled
    When a client shows no query in "fake"
    Then the answer is the error "missing_argument"

  Scenario: A query that fails is reported as it is
    Given the viz tool "fake" is enabled
    When a client shows an update in "fake"
    Then the answer is the error "read_only"

  Scenario: A tool that is not enabled is unknown
    Given the viz tool "fake" is enabled
    When a client calls "show_other"
    Then the answer is the error "unknown_tool"

  Scenario: A query's answer links to the views that can draw it
    Given the viz tools "fake" and "road-map" are enabled
    When a client runs a query with 3 rows
    Then the answer links the views "fake" and "road-map"

  Scenario: A result no view can draw carries no links
    Given the viz tool "fake" is enabled
    When a client runs a query with no rows
    Then the answer has no links

  Scenario: Without viz tools an answer is unchanged
    When a client runs a query with 3 rows
    Then the answer has no links

  Scenario Outline: run_sparql returns data only and says where to go for a view
    When a client runs a query with the removed argument "<argument>"
    Then the answer is the error "argument_removed"
    And the answer names a show tool and open_view

    Examples:
      | argument |
      | view     |
      | open     |
      | after    |
