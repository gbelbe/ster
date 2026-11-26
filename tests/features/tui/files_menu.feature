Feature: The files menu in the header

  The header names the files of the session. Opening its menu lists every open file with what it may do,
  and says how to lock or unlock one.

  Scenario: The menu lists every open file and says how to lock or unlock one
    Given a session on "gear.ttl" with "places.ttl" read beside it
    When the files menu is opened
    Then the menu lists "gear.ttl" and "places.ttl"
    And the menu says that enter locks or unlocks a file
