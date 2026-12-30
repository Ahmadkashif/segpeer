# segpeer: spec

**User.** A risk or treasury analyst at a futures broker, or a client choosing one, who wants to see how a broker's customer money cushion compares with its peers and with its own past.

**Core idea.** The regulator publishes month-end figures for every US futures broker. The cushion is the money held for customers divided by the money owed to them. segpeer gives a range for next month and flags falls that are unusual for that broker.

## Acceptance criteria

1. The Excel files are read as published, across changes in column titles. A record whose held, owed and excess figures do not add up is dropped and counted.
2. Different spellings of one broker's name are joined. Two different brokers are not.
3. A forecast for a month uses only earlier months. Later data never changes it.
4. On held-out months the 90% range holds close to 90% of results, and its penalty is compared with two simple baselines.
5. A fall is flagged only when it is rare for that broker. A broker whose cushion always swings is not flagged for a usual swing.
6. Each flag says whether many brokers fell in the same month and whether the money owed rose or the funds held fell.
7. The share of flagged falls that last is measured against the same number of largest percentage falls.

## Out of scope

- Daily figures, which are not public.
- Any view on whether a broker is safe.
- Causes beyond the two sides of the ratio.
