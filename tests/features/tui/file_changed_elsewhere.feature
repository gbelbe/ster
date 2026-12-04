Feature: ster follows a file that another program changed

  People edit the same file in another editor while ster is open. ster notices the change, reads the file again
  and says what it found, so they know the change is in ster and whether anything needs fixing.

  Background:
    Given an ontology file with the concept "Dog"
    And ster is open on it

  Scenario: A change without problems is announced as updated
    When another program adds the concept "Cat" to the file
    Then ster shows the concept "Cat"
    And ster says "Change on onto.ttl detected: updated in ster, no errors."

  Scenario: A change that brings errors says how many and how to fix them
    When another program adds two broken links to the file
    Then ster shows the concept "Dog"
    And ster says "Change on onto.ttl detected: updated in ster, with 2 errors: press ! to fix."

  Scenario: A file that cannot be read is announced and the previous version stays
    When another program saves the file with a syntax error
    Then ster says "cannot be read"
    And ster still shows the concept "Dog" and not "Cat"

  Scenario: ster's own save is not announced as a change
    When I change the label of "Dog" in ster
    Then ster says nothing about a change on the file

  Scenario: The open web views are given the new model and told which file changed
    Given the graph, map and timeline pages are open
    When another program adds the concept "Cat" to the file
    Then the web views are given a model with the concept "Cat"
    And the web views are told that "onto.ttl" changed

  Scenario: A file that cannot be read leaves the web views as they are
    Given the graph, map and timeline pages are open
    When another program saves the file with a syntax error
    Then the web views are given nothing

  Scenario: ster's own save is not announced to the web views as a change
    Given the graph, map and timeline pages are open
    When I change the label of "Dog" in ster
    Then the web views are told of no changed file
