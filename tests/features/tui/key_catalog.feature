Feature: Every key means one thing

  The keys ster offers are declared once, in a catalog. Two actions that claimed the same
  key would make one of them unreachable, so the catalog is checked for it.

  Scenario: The catalog gives no key to two actions
    When the catalog of keyed actions is checked
    Then no key is claimed by two actions

  Scenario: A key claimed twice is reported
    When a catalog gives the key "b" to two actions
    Then the key "b" is reported as claimed twice
