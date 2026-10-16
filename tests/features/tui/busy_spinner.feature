Feature: The busy spinner survives the loss of its overlay
  A save can still be running when the screen that shows the spinner closes. The spinner's timer then ticks
  with nothing to paint on: it must stop quietly instead of crashing the browser.

  Scenario: A tick after the overlay is gone stops the spinner
    Given the ontology browser is open with a save running
    When the busy overlay disappears and the spinner ticks
    Then the browser is still running
    And the spinner has stopped

  Scenario: A stray tick with nothing running changes nothing
    Given the ontology browser is open with nothing running
    When the busy overlay disappears and the spinner ticks
    Then the browser is still running
    And the spinner has stopped

  Scenario: A tick with the overlay present keeps painting
    Given the ontology browser is open with a save running
    When the spinner ticks
    Then the spinner moves to its next frame
    And the spinner is still running
