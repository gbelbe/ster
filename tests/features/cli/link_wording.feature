Feature: ster tells the person where a view went, in the words of the thing that showed it

  A view that opens in the system browser comes with its address, which the person can copy into another
  browser. A browser that could not be opened is said to be one.

  Scenario: A view opened in the system browser comes with its address
    Given the system browser opens links
    When ster opens the "Map" view at "http://127.0.0.1:8765/views/map/"
    Then ster says "Map opened in your browser — http://127.0.0.1:8765/views/map/"

  Scenario: A browser that cannot be opened is said to be one
    Given the system browser opens nothing
    When ster opens the "Timeline" view at "http://127.0.0.1:8765/views/timeline/"
    Then ster says "Couldn't open a browser for the timeline."
